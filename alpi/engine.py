"""Agent turn runner."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from alpi import clock, config as cfg_mod
from alpi import llm, llm_errors, runaway, session, tools
from alpi.tools import _policy as _tool_policy
from alpi.tools._budget import apply as _budget_apply
from alpi.tools._paths import dispatch_tool_deny_reasons as _dispatch_tool_deny_reasons
from alpi.tools._sanitizer import sanitize_tool_payload
from alpi.tools.base import ToolResult, failure_payload as _failure_payload
from alpi.session import ASSISTANT_CAP, ToolLog, truncate_result


_CACHE_NOISE_RE = re.compile(
    r"^.*\.alpi(?:/profiles/[^/]+)?/cache/(?:tts|stt)/.*$\n?",
    re.MULTILINE,
)


def _cut_reply(guard: runaway.LoopGuard, emit: Callable, note_alone: bool = False) -> list[str]:
    kept = guard.kept()
    if not kept.strip():
        if not note_alone:
            return []
        emit(AgentEvent(kind="assistant_delta", text=f"\n\n{guard.note()}"))
        return [guard.note()]
    note = f"\n\n{guard.note()}"
    emit(AgentEvent(kind="assistant_delta", text=note))
    return [kept, note]


def _open_todos_text(todos: list[dict]) -> str:
    from alpi.tools import todo as todo_mod

    still_open = {id(t) for t in todo_mod.open_todos(todos)}
    return "\n".join(f"#{n} [{t.get('status')}] {t.get('content')}" for n, t in enumerate(todos) if id(t) in still_open)


def _length_cut(text: list[str], emit: Callable) -> list[str]:
    if not "".join(text).strip():
        return text
    note = f"\n\n{runaway.LENGTH_NOTE}"
    emit(AgentEvent(kind="assistant_delta", text=note))
    return [*text, note]


def _strip_cache_noise(text: str) -> str:
    return _CACHE_NOISE_RE.sub("", text).strip()


def _turn_budget_from_env() -> float | None:
    import os
    raw = os.environ.get("ALPI_TURN_BUDGET_S")
    if not raw:
        return None
    try:
        budget = float(raw)
    except ValueError:
        return None
    return budget if budget > 0 else None


def _turn_deadline_from_env(started: float) -> float | None:
    budget = _turn_budget_from_env()
    return started + budget if budget else None


class _TimeNotes:
    """The model cannot see the clock: one nudge at half the budget and one at 80% let it skip a long last step."""

    _MARKS = (0.5, 0.8)

    def __init__(self, budget_s: float, started: float) -> None:
        self._budget = budget_s
        self._started = started
        self._fired: set[float] = set()

    def note(self, now: float) -> str | None:
        used = (now - self._started) / self._budget
        due = [m for m in self._MARKS if used >= m and m not in self._fired]
        if not due:
            return None
        self._fired.update(due)
        remaining = max(0.0, self._budget - (now - self._started))
        left = "less than a minute" if remaining < 60 else f"about {round(remaining / 60)} minutes"
        head = f"[engine] Time check: {left} of this run's time budget remain ({int(max(due) * 100)}% used)."
        if max(due) < 0.8:
            return head
        return (
            f"{head} Wrap up: finish what is in progress and close the turn the way this "
            "task expects (final answer or handoff); do not start a step that may not "
            "complete in time."
        )


_PEER_USAGE_MARKER = "\n\n---\ntokens:"
_ESCALATE_AFTER_FAILURES = 3
_REPEAT_HINT_AFTER = 3
_REPEAT_EXHAUST_AFTER = 5
_FAILURE_KEY_CHARS = 160
# Their error is an exit status, not a cause: three different commands failing alike say nothing about the arguments.
_GENERIC_ERROR_TOOLS = frozenset({"terminal"})
# Past this many the hint did not help, so the escalation below is allowed to fire.
_SAME_ERROR_ESCALATE_AFTER = 5
_BUDGET_ESCALATION_GUARD = 0.8
_DELIVERY_TOOLS = frozenset({"notify", "workgroup_post", "attach_file", "pdf"})
_WORKGROUP_FINALIZE_SECONDS = 45.0


def _failure_key(name: str, args: dict, error: str) -> str:
    """Same tool, same arguments, same error: the only repeat that proves the model is not changing anything."""
    return f"{name}|{_args_key(args)}|" + " ".join((error or "").split())[:_FAILURE_KEY_CHARS]


def _canonical_call(tc: dict, tool_args, tool_policy) -> dict:
    from alpi import tools

    if tc.get("name") not in tool_policy.SHORTCUTS or tools.get(tc["name"]) is not None:
        return tc
    args, _error = tool_args.decode(tc.get("arguments"))
    if args is None:
        return {**tc, "name": tool_policy.SHORTCUTS[tc["name"]][0]}
    name, arguments = tool_policy.canonical(tc["name"], args)
    return {**tc, "name": name, "arguments": arguments}


def _as_sent(sent: dict, ran: dict, call_args: dict | None) -> dict | None:
    if call_args is None or sent.get("name") == ran.get("name"):
        return call_args
    return {k: v for k, v in call_args.items() if k != "action"}


def _args_key(args: dict) -> str:
    from alpi.tools._batch import args_key

    return args_key(args)


def _same_error_run(streak: list[tuple[str, str, str]]) -> int:
    if not streak:
        return 0
    name, _key, error = streak[-1]
    count = 0
    for n, _k, e in reversed(streak):
        if n != name or e != error:
            break
        count += 1
    return count


def _identical_run(streak: list[tuple[str, str, str]]) -> int:
    """Length of the run of identical failures at the end of the streak."""
    if not streak:
        return 0
    key = streak[-1][1]
    count = 0
    for _, k, _err in reversed(streak):
        if k != key:
            break
        count += 1
    return count


def _distinct_failures(streak: list[tuple[str, str, str]], count: int) -> bool:
    recent = streak[-count:]
    return len(recent) == count and len({k for _, k, _ in recent}) == count


def _delivered_by_tool(turn_tools: list) -> bool:
    for log in turn_tools:
        if not log.ok:
            continue
        if log.name in _DELIVERY_TOOLS:
            return True
        if log.name == "email" and str((log.args or {}).get("action") or "") == "send":
            return True
    return False


def _fallback_continuation(cause: str) -> str:
    return f"#working turn ended before its handoff ({cause}); saved work stays in the project, resuming from it on the next dispatch"


def _route_tier_from_env() -> str | None:
    import os
    tier = os.environ.get("ALPI_TIER", "").strip().lower()
    return tier if tier in cfg_mod.TIER_NAMES else None


def _peer_reply_from_payload(payload: str) -> str:
    text = (payload or "").strip()
    idx = text.rfind(_PEER_USAGE_MARKER)
    return text[:idx].strip() if idx != -1 else text


def _clip_text(text: str, cap: int) -> str:
    if len(text.encode("utf-8")) <= cap:
        return text
    out = ""
    used = 0
    suffix = "…"
    suffix_bytes = len(suffix.encode("utf-8"))
    for ch in text:
        size = len(ch.encode("utf-8"))
        if used + size > cap - suffix_bytes:
            break
        out += ch
        used += size
    return out + suffix


def _result_for_log(name: str, payload: str) -> str:
    if name == "ask_user":
        return _clip_text(payload, session.CLARIFICATION_CAP)
    if name != "peer":
        return truncate_result(payload)
    return _clip_text(_peer_reply_from_payload(payload), ASSISTANT_CAP)


def _last_peer_reply(turn_tools) -> str:
    """Return the reply when peer is the most recent successful tool."""
    for log in reversed(turn_tools):
        if not log.ok:
            continue
        if log.name != "peer":
            return ""
        return _peer_reply_from_payload(log.result or "")
    return ""


def _platform_hint() -> str:
    from alpi.prompt_cache import _platform_hint as _ph
    return _ph()


def _maybe_load_mcps(cfg: cfg_mod.Config) -> dict:
    from alpi.mcp import registry as mcp_registry
    return mcp_registry.mcp_tools_for(cfg)


def _live_mcp_pids() -> list[int]:
    from alpi.mcp import registry as mcp_registry
    return mcp_registry.live_server_pids()


def _profile_name(home: Path) -> str:
    from alpi.home import profile_name
    return profile_name(home)


@dataclass
class AgentEvent:
    kind: str                      # 'user' | 'reasoning_delta' | 'reasoning_done' | 'assistant_delta' | 'model_state' | 'assistant_done' | 'tool_start' | 'tool_state' | 'tool_end' | 'usage' | 'routing' | 'error' | 'done' | 'interrupted' | 'auto_compact' | 'engine_note'
    text: str = ""
    name: str = ""                 # tool name for tool_* events
    args: dict = field(default_factory=dict)
    output: str = ""               # tool output for tool_end
    ok: bool = True
    tokens_in: int = 0
    tokens_out: int = 0
    cached_in: int = 0
    context_tokens: int = 0       # non-zero only when this completion becomes the chat context meter
    cost: float = 0.0
    tool_id: str = ""
    transient: bool = False
    code: str = ""
    detail: str = ""
    # True only on the turn's terminal `assistant_done`; preamble emissions stay False. Contract in docs/ARCHITECTURE.md.
    final: bool = False
    attachments: list[dict] = field(default_factory=list)
    model: str = ""                # set on 'usage' and 'routing' events
    seconds: float = 0.0           # set on 'reasoning_done'


EventSink = Callable[[AgentEvent], None]


class _ReasoningSpans:
    _CLOSERS = frozenset({"assistant_delta", "tool_start", "assistant_done", "done", "interrupted", "error"})

    def __init__(self, emit: EventSink, started: float, tools: list) -> None:
        self._emit = emit
        self._tools = tools
        self._step_started = started
        self._step_spans = 0
        self._span_started: float | None = None
        self._span_text: list[str] = []
        self.spans: list[dict] = []
        self._attempt_spans = 0

    def __call__(self, ev: AgentEvent) -> None:
        if ev.kind in self._CLOSERS:
            self.close()
        elif ev.kind == "reasoning_delta":
            if self._span_started is None:
                # The first span of a step counts from the model call so it agrees with the stored reasoned_s.
                self._span_started = self._step_started if self._step_spans == 0 else time.time()
                self._step_spans += 1
            self._span_text.append(ev.text or "")
        self._emit(ev)

    def discard_attempt(self) -> None:
        del self.spans[self._attempt_spans:]
        self._step_spans = 0
        self._span_started = None
        self._span_text = []

    def new_step(self, first: bool) -> None:
        if not first:
            self._step_started = time.time()
            self._step_spans = 0
        self._attempt_spans = len(self.spans)

    def close(self) -> None:
        if self._span_started is None:
            return
        seconds = round(max(0.0, time.time() - self._span_started), 1)
        self._span_started = None
        text = "".join(self._span_text)
        self._span_text = []
        span = {"seconds": seconds, "before_tool": len(self._tools)}
        if text:
            span["text"] = text
        self.spans.append(span)
        self._emit(AgentEvent(kind="reasoning_done", seconds=seconds))


def _schema_name(schema: dict) -> str:
    return (schema.get("function") or {}).get("name") or schema.get("name") or ""


def _relay_fallback(peer: str) -> str:
    return f"I can only answer using '{peer}' and couldn't consult it for this. Please try again."


def _end_activity(run_context: Any) -> None:
    try:
        from alpi.host import activity
        activity.end_run(run_context.profile, run_context.run_id)
    except Exception:  # noqa: BLE001
        pass


def _unattended() -> bool:
    """No live observer, so replaying already-streamed text costs nothing and a transient stall stays retryable."""
    return bool(os.environ.get("ALPI_SCHEDULE_CHILD") or os.environ.get("ALPI_WORKGROUP_DISPATCH"))


class Engine:
    def __init__(self, home: Path, cfg: cfg_mod.Config):
        from alpi.host.connection_context import ConnectionContext, current
        self.home = home
        self.cfg = cfg
        self._summary_backoff: dict | None = None
        self.connection_context = current()
        env_connection = os.environ.get("ALPI_CONNECTION_ID", "").strip()
        if env_connection and self.connection_context.connection_id == "host":
            self.connection_context = ConnectionContext(
                connection_id=env_connection,
                source=os.environ.get("ALPI_CONNECTION_SOURCE", "schedule"),
            )
        self.session = session.Session(
            home=home,
            model=cfg.model,
            connection_id=self.connection_context.connection_id,
            device_id=self.connection_context.device_id or "",
        )
        from alpi import _timing
        self._mcp_tools = _maybe_load_mcps(cfg)
        _timing.mark_current("mcp_ready")
        self._system_prompt = self._render_system_prompt()
        _timing.mark_current("prompt_ready")
        self.session.messages.append({"role": "system", "content": self._system_prompt})
        # UI flips this on new input while a turn is still running.
        self.interrupt_requested: bool = False
        self.active_run_id: str = ""
        self.last_run_id: str = ""
        self.turn_in_flight: bool = False
        # Serialize turns so concurrent runs do not race on session state.
        self._turn_lock = threading.Lock()
        # Post-turn memory reviewer: counter resets when the daemon fires.
        self._turns_since_review: int = 0
        self._prefix_shape = None
        self._prefix_shape_loaded = False
        self._turn_prefix_reasons: set[str] = set()
        self._turn_cost_trail: dict[str, list[str]] = {}
        self._expected_rewrite: str = ""
        self._last_relay_peer: str = ""
        self.last_host_context: str = ""

    @property
    def _mcp_clients(self) -> list:
        from alpi.mcp import registry as mcp_registry
        return mcp_registry.cached_clients(self.cfg)

    def _cache_affinity(self, purpose: str = "") -> str:
        import os as _os

        from alpi import prefix_diag
        from alpi.home import profile_name
        peer_id = None
        conn = getattr(self.connection_context, "connection_id", "") or ""
        if conn.startswith("peer:"):
            peer_id = conn[len("peer:"):]
        return prefix_diag.affinity_id(
            profile_name(self.home),
            workgroup_id=_os.environ.get("ALPI_WORKGROUP_DISPATCH") or None,
            peer_id=peer_id,
            schedule_id=_os.environ.get("ALPI_SCHEDULE_ID") or None,
            session_id=self.session.id,
            purpose=purpose,
        )

    def _with_affinity(self, kwargs: dict, purpose: str = "") -> dict:
        if not str(kwargs.get("model", "")).startswith("openrouter/"):
            return kwargs
        from alpi.providers.reasoning import merge_into_kwargs
        return merge_into_kwargs(
            kwargs, {"extra_body": {"session_id": self._cache_affinity(purpose)}},
        )

    def _diagnose_prefix(self, call_kwargs: dict, schemas: list) -> None:
        try:
            from alpi import prefix_diag
            # Session-scoped diag key: cross-process comparison only makes sense for the SAME resumed conversation; the affinity alone would compare unrelated workgroup dispatches and report false rewrites.
            diag_key = f"{self._cache_affinity()}:{self.session.id}"
            if not self._prefix_shape_loaded:
                self._prefix_shape = prefix_diag.load_shape(self.home, diag_key)
                self._prefix_shape_loaded = True
            shape = prefix_diag.capture(call_kwargs, schemas, self.session.messages)
            reasons = prefix_diag.compare(self._prefix_shape, shape)
            if "history_rewrite" in reasons and self._expected_rewrite:
                reasons = [
                    self._expected_rewrite if r == "history_rewrite" else r
                    for r in reasons
                ]
            self._expected_rewrite = ""
            self._turn_prefix_reasons.update(
                r for r in reasons if r != prefix_diag.REASON_NONE
            )
            if reasons and reasons != [prefix_diag.REASON_NONE]:
                idx = (
                    prefix_diag.first_divergence(self._prefix_shape, shape)
                    if self._prefix_shape else None
                )
                logging.getLogger("alpi.engine").debug(
                    "prefix changed (%s) first_divergent_msg=%s", ",".join(reasons), idx,
                )
            self._prefix_shape = shape
            prefix_diag.save_shape(self.home, diag_key, shape)
        except Exception:  # noqa: BLE001
            pass

    def request_interrupt(self, reason: str = "unknown") -> None:
        """Ask the current turn to stop at the next checkpoint."""
        logging.getLogger("alpi.engine").warning("interrupt requested: %s", reason)
        self.interrupt_requested = True

    def _render_system_prompt(self) -> str:
        from alpi.home import reset_active_home, set_active_home
        # Tool availability is per profile: the prompt must be rendered against this engine's home, not the daemon's.
        home_token = set_active_home(self.home)
        try:
            with tools.use_mcp_tools(self._mcp_tools):
                return self._build_system_prompt()
        finally:
            reset_active_home(home_token)

    def reload_config(self, cfg: cfg_mod.Config) -> None:
        self.cfg = cfg
        self._system_prompt = self._render_system_prompt()

    def reset_session(self) -> None:
        try:
            self.save_session()
        except Exception:
            pass
        self.session = session.Session(
            home=self.home,
            model=self.cfg.model,
            connection_id=self.connection_context.connection_id,
            device_id=self.connection_context.device_id or "",
        )
        self.session.messages.append({"role": "system", "content": self._system_prompt})
        self.interrupt_requested = False
        self._prefix_shape = None
        self._prefix_shape_loaded = False
        self._turn_prefix_reasons = set()
        self._turn_cost_trail = {}
        self._expected_rewrite = "reset"
        self.last_host_context = ""

    def run_turn(
        self, user_text: str, emit: EventSink, *, source: str = "user",
        persist_inflight: bool = True, attachments: list[dict] | None = None,
        run_id: str | None = None,
    ) -> None:
        """Run one serialized turn and bind its execution context."""
        from alpi.providers.ollama import one_size_per_turn

        with self._turn_lock, one_size_per_turn():
            self._run_turn_serialized(
                user_text, emit, source=source,
                persist_inflight=persist_inflight, attachments=attachments,
                run_id=run_id,
            )

    def _run_turn_serialized(
        self, user_text: str, emit: EventSink, *, source: str = "user",
        persist_inflight: bool = True, attachments: list[dict] | None = None,
        run_id: str | None = None,
    ) -> None:
        """Run a full turn and bind ``self.home`` for the duration. ``source`` tags the trigger ("user" from desktop/mobile/TUI/CLI, "peer" from ALP link, etc.) and gates the ``chat.turn_done`` ambient-notification emit so peer-driven turns don't notify the local user. ``persist_inflight`` controls the early stub write; CLI ``--no-save`` callers must disable it."""
        self._refresh_turn_config()
        from alpi.home import (
            reset_active_home, reset_active_session,
            set_active_home, set_active_session,
        )

        from alpi.host.connection_context import use as use_connection
        from alpi.core.run_context import RunContext, use as use_run_context
        from alpi.core.tool_executor import ToolExecutor, use as use_tool_executor
        from alpi.core.execution_world import build as build_world, use as use_execution_world
        from alpi.home import profile_name

        run_context = RunContext.create(
            home=self.home,
            workspace=self.cfg.workspace_path or Path.cwd().resolve(),
            profile=profile_name(self.home),
            source=source,
            session_id=self.session.id,
            connection_id=self.connection_context.connection_id,
            device_id=self.connection_context.device_id,
            role=self.connection_context.role,
            job_id=os.environ.get("ALPI_SCHEDULE_ID") or None,
            workgroup_id=os.environ.get("ALPI_WORKGROUP_DISPATCH") or None,
            run_id=run_id or os.environ.get("ALPI_RUN_ID") or None,
            variables=self.session.variables,
        )
        preserve_interrupt = (
            self.interrupt_requested and self.active_run_id == run_context.run_id
        )
        self.interrupt_requested = bool(preserve_interrupt)
        self._interrupted_this_turn = False
        profile_denies = frozenset(self.cfg.tools.deny)
        with use_connection(self.connection_context), use_run_context(run_context):
            denies = _tool_policy.turn_denies(self.cfg)
            deny_reasons = _dispatch_tool_deny_reasons(profile_denies)
        executor = ToolExecutor(
            run_context,
            deny=denies,
            deny_reasons=deny_reasons,
            max_workers=self.cfg.tools.max_parallel_tool_calls,
            call_timeout_s=self.cfg.tools.call_timeout_s,
        )
        execution_world = build_world(run_context, self.cfg)
        from alpi import runs as runs_mod

        self.active_run_id = run_context.run_id
        self.last_run_id = run_context.run_id
        try:
            runs_mod.start(run_context, model=self.cfg.model, input_text=user_text)
        except OSError:
            pass
        # Shared by every run in this process, and only ever killed once that process is gone.
        for server_pid in _live_mcp_pids():
            runs_mod.record_child(run_context, server_pid)
        runs_mod.register_active(run_context, self)
        self.turn_in_flight = True
        self._track_activity(run_context, user_text)

        saw_error = False
        saw_final = False

        def recorded_emit(event: AgentEvent) -> None:
            nonlocal saw_error, saw_final
            try:
                runs_mod.record_agent_event(run_context, event)
            except OSError:
                pass
            saw_error = saw_error or event.kind == "error"
            saw_final = saw_final or (event.kind == "assistant_done" and event.final)
            self._note_provider_outcome(run_context.profile, event)
            emit(event)
        home_token = set_active_home(self.home)
        session_token = set_active_session(self.session.id)
        try:
            with use_run_context(run_context):
                with use_execution_world(execution_world), use_tool_executor(executor):
                    with use_connection(self.connection_context):
                        if self.session.variables and not self.connection_context.variables:
                            # The prompt was rendered before the conversation got its variables, with the memory in it.
                            self._system_prompt = self._render_system_prompt()
                            self.session.messages[0] = {"role": "system", "content": self._system_prompt}
                        with tools.use_mcp_tools(self._mcp_tools):
                            self._run_turn_locked(
                                user_text, recorded_emit, source=source,
                                persist_inflight=persist_inflight, attachments=attachments,
                            )
            outcome = (
                "interrupted" if getattr(self, "_interrupted_this_turn", False)
                else "failed" if saw_error and not saw_final
                else "completed"
            )
            try:
                runs_mod.finish(run_context, outcome)
            except OSError:
                pass
        except Exception:
            try:
                runs_mod.finish(run_context, "failed")
            except OSError:
                pass
            raise
        finally:
            from alpi.tools import _state as turn_state
            turn_state.reset_turn_attachments()
            self.active_run_id = ""
            self.turn_in_flight = False
            runs_mod.unregister_active(run_context)
            _end_activity(run_context)
            reset_active_session(session_token)
            reset_active_home(home_token)

    def _note_provider_outcome(self, profile: str, event: AgentEvent) -> None:
        # In-process state: it matters for chat turns the daemon runs itself; a `--once` child reports through its parent instead.
        try:
            from alpi import provider_pause
            if event.kind == "error" and event.code:
                opened = provider_pause.record_failure(profile, event.code)
                if opened is not None:
                    provider_pause.notify_opened(self.home, profile, opened)
            elif event.kind == "assistant_done" and event.final:
                closed = provider_pause.record_success(profile)
                if closed is not None:
                    provider_pause.notify_closed(self.home, profile, closed)
        except Exception:  # noqa: BLE001
            pass

    def _track_activity(self, run_context: Any, user_text: str) -> None:
        try:
            from alpi.host import activity
            turns = getattr(self.session, "turns", None) or []
            first_user = getattr(turns[0], "user", "") if turns else ""
            activity.start_run(
                run_context.profile, run_context.run_id,
                session_id=self.session.id,
                title=activity.title_of(first_user or user_text),
                source=(
                    "delegate" if self.connection_context.source == "local-delegate"
                    else "chat" if run_context.source == "user"
                    else run_context.source
                ),
                connection_id=getattr(self.session, "connection_id", run_context.connection_id),
                device_id=getattr(self.session, "device_id", run_context.device_id),
            )
        except Exception:  # noqa: BLE001
            pass

    def _note_cost_trail(
        self, *, cost_source: Any = None, provider: Any = None, generation_id: Any = None,
    ) -> None:
        for key, value in (
            ("cost_source", cost_source), ("provider", provider), ("generation_id", generation_id),
        ):
            if not value:
                continue
            sink = self._turn_cost_trail.setdefault(key, [])
            if str(value) not in sink:
                sink.append(str(value))

    def _refresh_turn_config(self) -> None:
        from alpi import config as config_mod

        try:
            fresh = config_mod.load(self.home)
        except Exception:  # noqa: BLE001
            return
        self.cfg.budget = fresh.budget
        self.cfg.tools.deny = fresh.tools.deny
        self.cfg.tools.write_paths = fresh.tools.write_paths
        self.cfg.tools.read_paths = fresh.tools.read_paths
        self.cfg.tools.max_parallel_tool_calls = fresh.tools.max_parallel_tool_calls
        self.cfg.tools.call_timeout_s = fresh.tools.call_timeout_s
        self.cfg.tools.execution = fresh.tools.execution
        self.cfg.tools.terminal.allow_network = fresh.tools.terminal.allow_network
        self.cfg.tiers = fresh.tiers
        self.cfg.relay = fresh.relay
        openrouter = self.cfg.providers.get("openrouter")
        if not isinstance(openrouter, dict):
            openrouter = {}
        ignore = config_mod.openrouter_ignore(fresh)
        if ignore:
            openrouter["ignore"] = ignore
        else:
            openrouter.pop("ignore", None)
        if openrouter or "openrouter" in self.cfg.providers:
            self.cfg.providers["openrouter"] = openrouter

    def _run_turn_locked(
        self, user_text: str, emit: EventSink, *, source: str = "user",
        persist_inflight: bool = True, attachments: list[dict] | None = None,
    ) -> None:
        from alpi import config as _cfg_mod
        from alpi import ledger
        try:
            ledger.check(self.home, self.cfg.budget)
        except ledger.BudgetExceeded as e:
            emit(AgentEvent(kind="error", text=str(e)))
            return

        # Accumulate this turn's state for the persistent log.
        turn_started = time.time()
        turn_deadline = _turn_deadline_from_env(time.monotonic())
        turn_budget = _turn_budget_from_env()
        from alpi.core.tool_executor import current as _current_executor
        _executor = _current_executor()
        if _executor is not None:
            _executor.turn_deadline = turn_deadline
        time_notes = _TimeNotes(turn_budget, time.monotonic()) if turn_budget else None
        turn_tools: list[ToolLog] = []
        turn_produced: list[dict] = []
        turn_reasoning_parts: list[str] = []
        reasoning_spans = _ReasoningSpans(emit, turn_started, turn_tools)
        emit = reasoning_spans
        first_tool_at: float | None = None
        first_text_delta_at: float | None = None
        final_assistant = ""
        turn_error = ""  # provider/abort reason for the run ledger when nothing was produced
        # Only natural completion (LLM produced a final reply with no further
        # tool calls) flips this. Interrupts, max-step aborts, provider
        # errors, and budget exhaustion leave it False so the post-turn
        # reviewer never fires on partial / abandoned context.
        turn_completed = False

        # CL.4 — volatile turn context becomes a suffix on the user message (never strippable system messages), so history stays append-only and the provider prefix survives across turns.
        clock_part = clock.now_block()
        host_parts: list[str] = [clock_part]
        relay_peer = str((self.cfg.relay or {}).get("peer") or "").strip()
        relay_consulted = False
        relay_retry_done = False
        relay_declined = ""
        relay_forwarded = False
        relay_part = ""
        if relay_peer:
            relay_part = (
                f"[relay] You are a read-only relay for peer '{relay_peer}' and hold no knowledge "
                f"of your own. Before any final answer you MUST consult '{relay_peer}' via "
                f"peer(peer_id='{relay_peer}', prompt=...) and answer only from its reply — never "
                "from your own or general knowledge. If the request asks for anything other than "
                f"an answer '{relay_peer}' can give (a change, an action, something out of scope), "
                "call decline(reason=...) instead of consulting it: a short reason in the user's "
                "language that does not answer the question."
            )
        elif self._last_relay_peer:
            relay_part = (
                "[relay] Relay mode is OFF — any earlier relay directive in this "
                "conversation is revoked; answer normally from your own knowledge and tools."
            )
        self._last_relay_peer = relay_peer
        dispatch_wg_id = os.environ.get("ALPI_WORKGROUP_DISPATCH") or None
        wg_budget = session.HOST_CONTEXT_CAP - len(clock_part) - 2
        if relay_part:
            wg_budget -= len(relay_part) + 2
        try:
            from alpi.alp import agent_context as _wg_ctx
            wg_block = _wg_ctx.build(
                self.home, wg_id=dispatch_wg_id, max_chars=max(0, wg_budget),
            )
        except Exception:  # noqa: BLE001
            if dispatch_wg_id:
                raise
            wg_block = None
        if dispatch_wg_id and not wg_block:
            raise RuntimeError(
                f"workgroup dispatch context unavailable: {dispatch_wg_id}"
            )
        if wg_block:
            host_parts.append(wg_block)

        # Detached workgroup prompts already carry their exact task and tool contract.
        hint = ""
        if not dispatch_wg_id:
            try:
                from alpi.tools.skill import keyword_match_hint as _kw_hint
                hint = _kw_hint(self.home, user_text)
            except Exception:  # noqa: BLE001
                hint = ""
        if hint:
            host_parts.append(hint)

        # The relay guardrail must survive an oversized workgroup block: cap only the elastic head, then append it.
        elastic = "\n\n".join(host_parts)
        if relay_part:
            elastic = elastic[: max(0, session.HOST_CONTEXT_CAP - len(relay_part) - 2)]
            host_context = f"{elastic}\n\n{relay_part}" if elastic else relay_part
        else:
            host_context = elastic[: session.HOST_CONTEXT_CAP]
        self.last_host_context = host_context

        # Reset per-turn workgroup usage tracking.
        from alpi.tools import _state as _wg_state
        _wg_state.reset_turn_usage()
        _wg_state.snapshot_write_scope()
        self._turn_prefix_reasons = set()
        self._turn_cost_trail = {}
        _wg_state.reset_skill_env()
        _wg_state.reset_turn_attachments()
        _wg_state.reset_turn_outputs()

        # MM.1: image/PDF attachments → multimodal content parts (kept in the
        # in-memory message only; session persists bytes-free metadata).
        att_meta: list[dict] = []
        user_content: Any = user_text
        if attachments:
            from alpi import attachments as att_mod
            try:
                validated = att_mod.validate(attachments)
                model_name = _cfg_mod.resolve_model(self.cfg).get("model", "")
                vstatus = att_mod.vision_status(model_name)
                parts = att_mod.build_content_parts(
                    user_text, validated, vision=(vstatus != "no"),
                    max_text_chars=att_mod.resolve_max_text_chars(
                        model_name, self.cfg.tools.attachments.max_text_tokens,
                    ),
                    on_progress=lambda msg: emit(AgentEvent(kind="tool_state", text=msg)),
                )
            except att_mod.AttachmentError as e:
                emit(AgentEvent(kind="error", text=str(e)))
                return
            att_meta = att_mod.session_metadata(validated)
            for _m, _a in zip(att_meta, validated):  # session_metadata omits path; re-add it for client thumbnails
                _m["path"] = str(_a.path)
            _wg_state.set_turn_attachments(
                [{"name": a.name, "path": str(a.path), "mime": a.mime} for a in validated]
            )
            user_content = parts
            if vstatus == "unknown" and any(att_mod.is_image(a.mime) for a in validated):
                logging.getLogger("alpi.engine").warning(
                    "model %r vision capability unknown; provider may reject image input",
                    model_name,
                )

        if host_context:
            if isinstance(user_content, str):
                user_content = session.with_host_context(user_content, host_context)
            else:
                user_content = list(user_content) + [
                    {"type": "text", "text": session.with_host_context("", host_context)},
                ]
        self.session.messages.append({"role": "user", "content": user_content})
        emit(AgentEvent(kind="user", text=user_text))

        # In-flight stub turn: paired clients reading session.json see the user message before the LLM replies; the finally block replaces it with the completed turn.
        self.session.log_turn(
            user=user_text, assistant="", tools=[],
            started_at=turn_started, attachments=att_meta,
            ended_at=0.0,  # the stub has not ended: a reply stamp here would read as "finished at turn start".
            host_context=host_context,
        )
        if persist_inflight:
            try:
                self.save_session()
            except Exception:  # noqa: BLE001
                pass

        deny_tools = _tool_policy.turn_denies(self.cfg)
        schemas = tools.schemas(deny=deny_tools)
        if relay_peer:
            schemas = [s for s in schemas if _schema_name(s) in ("peer", "decline")]
        else:
            schemas = [s for s in schemas if _schema_name(s) != "decline"]
        route_tier = _route_tier_from_env()
        routed_model = cfg_mod.tier_model(self.cfg, route_tier)
        call_kwargs = cfg_mod.resolve_model(self.cfg, tier=route_tier)
        turn_model = routed_model or self.cfg.model
        turn_effort = (
            getattr(self.cfg.tiers, route_tier).effort if routed_model
            else self.cfg.model_reasoning.effort
        )
        turn_routing: list[str] = []
        if routed_model:
            turn_routing.append(f"tier:{route_tier}")
        escalated = False
        consecutive_tool_failures = 0
        failure_streak: list[tuple[str, str, str]] = []
        hinted_failures: set[str] = set()
        exhausted_tools: set[str] = set()
        exhausted_calls: dict[str, set[str]] = {}
        failures_past_exhaustion: dict[str, int] = {}
        from alpi import prompt_cache as _pc
        call_kwargs.update(_pc.cache_kwargs_for_model(call_kwargs.get("model", ""), call_kwargs.get("api_base")))
        call_kwargs = self._with_affinity(call_kwargs)
        max_steps = self.cfg.tools.max_steps_per_turn

        # Bind session todos for this turn; reset in finally.
        from alpi.tools import todo as todo_mod
        todo_token = todo_mod.bind_store(self.session.todos)

        deadline_hit = False
        dispatch_handoff_text = ""
        dispatch_finalize_reason = ""
        _empty_retry_done = False

        def _post_workgroup_handoff(
            text: str, *, tool_id: str, reasoning: str = "",
        ) -> ToolResult:
            nonlocal first_tool_at

            final_args = {"wg_id": dispatch_wg_id, "text": text}
            emit(AgentEvent(
                kind="tool_start", name="workgroup_post",
                args=final_args, tool_id=tool_id,
            ))
            from alpi.tools import _state as tool_state_mod

            def _relay_final(label: str, is_error: bool = False) -> None:
                emit(AgentEvent(
                    kind="tool_state", name="workgroup_post",
                    tool_id=tool_id, text=label, ok=not is_error,
                ))

            tool_state_mod.set_emit(_relay_final)
            tool_started = time.time()
            try:
                result = tools.execute(
                    "workgroup_post", final_args, deny=deny_tools,
                )
            finally:
                tool_state_mod.set_emit(None)
            if first_tool_at is None:
                first_tool_at = tool_started
            payload = result.output if result.ok else _failure_payload(result)
            payload = _budget_apply("workgroup_post", payload)
            from alpi.runs import persisted_tool_arguments
            turn_tools.append(ToolLog(
                at=tool_started, name="workgroup_post",
                args=persisted_tool_arguments("workgroup_post", final_args),
                result=_result_for_log("workgroup_post", payload),
                ok=result.ok, duration_s=time.time() - tool_started,
                reasoning=reasoning,
            ))
            emit(AgentEvent(
                kind="tool_end", name="workgroup_post",
                args=final_args, output=payload, ok=result.ok,
                tool_id=tool_id,
                transient=getattr(result, "transient", False),
            ))
            return result

        try:
            for step_idx in range(max_steps):
                reasoning_spans.new_step(step_idx == 0)
                if self.interrupt_requested:
                    self._finalize_interrupt(emit)
                    return
                if turn_deadline is not None and time.monotonic() >= turn_deadline:
                    deadline_hit = True
                    break
                if time_notes is not None:
                    time_note = time_notes.note(time.monotonic())
                    if time_note:
                        self._engine_note(emit, time_note)
                # Every step, not only the first: a long tool loop grows the prompt until the provider rejects it.
                self._maybe_auto_compact(emit)
                # step 0 included: auto-compaction may have spent past the cap after the turn-start check.
                try:
                    ledger.check(self.home, self.cfg.budget)
                except ledger.BudgetExceeded as e:
                    emit(AgentEvent(kind="error", text=str(e)))
                    turn_error = str(e)
                    break
                accumulated_text: list[str] = []
                reasoning_text: list[str] = []
                final: dict = {}
                call_done = False
                first_text_at_step_start = first_text_delta_at
                while not call_done:
                    if self.interrupt_requested:
                        self._finalize_interrupt(emit)
                        return
                    if turn_deadline is not None and time.monotonic() >= turn_deadline:
                        deadline_hit = True
                        break
                    accumulated_text = []
                    reasoning_text = []
                    reasoning_spans.discard_attempt()
                    first_text_delta_at = first_text_at_step_start
                    final = {}
                    loop_guard = runaway.LoopGuard(self.cfg.runtime.max_reply_chars)
                    reasoning_guard = runaway.LoopGuard()
                    self._diagnose_prefix(call_kwargs, schemas)
                    try:
                        for chunk in llm.stream(
                            messages=self.session.messages, tools=schemas,
                            rt=self.cfg.runtime,
                            replay_visible=bool(dispatch_wg_id) or _unattended(),
                            absolute_deadline=turn_deadline,
                            stop_when=lambda: loop_guard.tripped or reasoning_guard.tripped, **call_kwargs,
                        ):
                            if self.interrupt_requested:
                                break
                            if chunk.get("final"):
                                final = chunk
                                continue
                            if turn_deadline is not None and time.monotonic() >= turn_deadline:
                                deadline_hit = True
                                break
                            if chunk.get("retry_reset"):
                                accumulated_text = []
                                reasoning_text = []
                                reasoning_spans.discard_attempt()
                                first_text_delta_at = first_text_at_step_start
                                loop_guard = runaway.LoopGuard(self.cfg.runtime.max_reply_chars)
                                reasoning_guard = runaway.LoopGuard()
                                continue
                            reasoning_delta = chunk.get("reasoning_delta") or ""
                            if reasoning_delta and not reasoning_guard.tripped:
                                if reasoning_guard.feed(reasoning_delta):
                                    reasoning_text = [reasoning_guard.kept()]
                                else:
                                    reasoning_text.append(reasoning_delta)
                                    emit(AgentEvent(kind="reasoning_delta", text=reasoning_delta))
                            text_delta = chunk.get("text_delta") or ""
                            if text_delta and not loop_guard.tripped:
                                if first_text_delta_at is None:
                                    first_text_delta_at = time.time()
                                if loop_guard.feed(text_delta):
                                    accumulated_text = _cut_reply(loop_guard, emit, note_alone=_empty_retry_done and not dispatch_wg_id)
                                else:
                                    accumulated_text.append(text_delta)
                                    emit(AgentEvent(kind="assistant_delta", text=text_delta))
                            if chunk.get("tool_calls_delta"):
                                emit(AgentEvent(kind="model_state"))
                        call_done = True
                    except Exception as e:  # noqa: BLE001
                        if (
                            isinstance(e, llm.TurnBudgetExceeded)
                            or turn_deadline is not None
                            and time.monotonic() >= turn_deadline
                        ):
                            deadline_hit = True
                            break
                        # Falls through to the interrupt exit below, which keeps any text already streamed.
                        if self.interrupt_requested:
                            break
                        explained = llm_errors.explain(e)
                        turn_error = explained.detail
                        logging.getLogger("alpi.engine").warning(
                            "turn failed (%s): %s", explained.code, explained.detail,
                        )
                        emit(AgentEvent(
                            kind="error", text=explained.message,
                            code=explained.code, detail=explained.detail,
                            transient=llm.is_transient(e),
                        ))
                        return
                reasoning_spans.close()
                if deadline_hit:
                    break

                if self.interrupt_requested:
                    partial = "".join(accumulated_text)
                    if partial:
                        self.session.messages.append(
                            {"role": "assistant", "content": partial}
                        )
                        # Preserve partial text so the turn log isn't empty.
                        final_assistant = partial
                    self._finalize_interrupt(emit)
                    return

                if final.get("finish_reason") == "repetition" and not loop_guard.tripped:
                    loop_guard.cut_repeated(final.get("repeated_chunk") or "")
                    accumulated_text = _cut_reply(loop_guard, emit, note_alone=_empty_retry_done and not dispatch_wg_id)
                if final.get("finish_reason") == "length" and not final.get("tool_calls") and not loop_guard.tripped:
                    accumulated_text = _length_cut(accumulated_text, emit)
                    # The one re-prompt is spent: a second cut with no text would close the turn with nothing shown.
                    if _empty_retry_done and not dispatch_wg_id and not "".join(accumulated_text).strip():
                        emit(AgentEvent(kind="assistant_delta", text=runaway.LENGTH_NOTE))
                        accumulated_text = [runaway.LENGTH_NOTE]
                if (reasoning_guard.tripped and _empty_retry_done and not dispatch_wg_id
                        and not final.get("tool_calls") and not "".join(accumulated_text).strip()):
                    emit(AgentEvent(kind="assistant_delta", text=runaway.LOOP_NOTE))
                    accumulated_text = [runaway.LOOP_NOTE]
                content = _strip_cache_noise("".join(accumulated_text))
                sent_calls = final.get("tool_calls", [])
                from alpi.tools import _args as tool_args
                from alpi.tools import _policy as tool_policy
                # Checks, events and the journal see the tool a shortcut stands for; the history keeps the name the model used.
                tool_calls = [_canonical_call(tc, tool_args, tool_policy) for tc in sent_calls]
                decoded_args = [
                    tool_args.prepare(tc["name"], tc.get("arguments"))
                    for tc in tool_calls
                ]
                from alpi.tools import _batch as tool_batch
                kept, fanout_note = tool_batch.bounded(tool_calls, decoded_args)
                cut_last = final.get("finish_reason") == "length" and bool(kept) and kept[-1] == len(tool_calls) - 1
                sent_calls = [sent_calls[i] for i in kept]
                tool_calls = [tool_calls[i] for i in kept]
                decoded_args = [decoded_args[i] for i in kept]
                cut_index = len(tool_calls) - 1 if cut_last else -1

                _rd = "".join(reasoning_text).strip()
                if _rd:
                    turn_reasoning_parts.append(_rd)
                if tool_calls:
                    if content.strip():
                        turn_reasoning_parts.append(content.strip())
                    if first_tool_at is None:
                        first_tool_at = time.time()

                # Bookkeeping
                self.session.record(
                    input_tokens=final.get("input_tokens", 0),
                    output_tokens=final.get("output_tokens", 0),
                    cost=final.get("cost_usd", 0.0),
                    cached_input_tokens=final.get("cached_tokens"),
                )
                from alpi.tools import _state as _wg_state
                _wg_state.bump_turn_usage(
                    int(final.get("input_tokens", 0)),
                    int(final.get("output_tokens", 0)),
                    float(final.get("cost_usd", 0.0)),
                    final.get("cached_tokens"),
                )
                from alpi import ledger as _ledger
                _ledger.record(
                    self.home,
                    usd=float(final.get("cost_usd", 0.0)),
                    tokens=int(final.get("input_tokens", 0))
                          + int(final.get("output_tokens", 0)),
                    tokens_in=int(final.get("input_tokens", 0)),
                    tokens_out=int(final.get("output_tokens", 0)),
                    tokens_cached=final.get("cached_tokens"),
                    cache_discount_usd=final.get("cache_discount"),
                    cost_source=final.get("cost_source"),
                    cfg_budget=self.cfg.budget,
                )
                self._note_cost_trail(
                    cost_source=final.get("cost_source"),
                    provider=final.get("provider"),
                    generation_id=final.get("generation_id"),
                )
                self.session.last_ctx_tokens = int(final.get("input_tokens", 0))

                emit(AgentEvent(
                    kind="usage",
                    tokens_in=final.get("input_tokens", 0),
                    tokens_out=final.get("output_tokens", 0),
                    cached_in=int(final.get("cached_tokens") or 0),
                    context_tokens=int(final.get("input_tokens", 0)),
                    cost=final.get("cost_usd", 0.0),
                    model=turn_model,
                ))

                if (
                    tool_calls
                    and turn_deadline is not None
                    and time.monotonic() >= turn_deadline
                ):
                    deadline_hit = True
                    break

                assistant_msg: dict = {"role": "assistant", "content": content}
                if str(turn_model).removeprefix("openrouter/").lstrip("~").startswith(("deepseek/", "deepseek-")):
                    assistant_msg["reasoning_content"] = "".join(reasoning_text)
                if tool_calls:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc["id"], "type": "function",
                            "function": {"name": tc["name"],
                                         "arguments": tool_args.wire(tc.get("arguments"), _as_sent(tc, ran, call_args))},
                        }
                        for tc, ran, (call_args, _) in zip(sent_calls, tool_calls, decoded_args)
                    ]
                self.session.messages.append(assistant_msg)

                if not tool_calls:
                    # Re-prompt if the model closes while todos are still open; costs one step from max_steps.
                    open_items = todo_mod.open_todos(self.session.todos)
                    if open_items:
                        remaining = max_steps - step_idx - 1
                        summary = ", ".join(
                            f"#{self.session.todos.index(t)} {t['content']!r} "
                            f"({t['status']})"
                            for t in open_items
                        )
                        self._engine_note(emit, (
                            "[engine] You returned without tool_calls but "
                            f"these todos are still open ({len(open_items)}): "
                            f"{summary}. Either continue with the next "
                            "tool_call, or `todo(action='complete')` each "
                            "outstanding item (or `todo(action='clear')` "
                            "the whole list) before your final reply. This "
                            f"continuation consumed one of your remaining "
                            f"{remaining} steps."
                        ))
                        continue
                    if relay_peer and not relay_consulted:
                        if not relay_retry_done:
                            relay_retry_done = True
                            remaining = max_steps - step_idx - 1
                            self._engine_note(emit, (
                                f"[engine] You must consult peer '{relay_peer}' before "
                                f"answering. Call peer(peer_id='{relay_peer}', prompt=...) now "
                                "and base your reply only on what it returns. This consumed "
                                f"one of your remaining {remaining} steps."
                            ))
                            continue
                        content = _relay_fallback(relay_peer)
                        if dispatch_wg_id:
                            turn_error = f"relay: no valid reply from '{relay_peer}'"
                            emit(AgentEvent(kind="error", text=turn_error))
                            return
                        emit(AgentEvent(kind="assistant_done", text=content, final=True))
                        final_assistant = content
                        turn_error = f"relay: no valid reply from '{relay_peer}'"
                        emit(AgentEvent(kind="done"))
                        return
                    empty_reply_is_fine = not dispatch_wg_id and (
                        _delivered_by_tool(turn_tools)
                        or os.environ.get("ALPI_SILENT_JOB") == "1"
                    )
                    if (
                        not content.strip() and not turn_produced and not _empty_retry_done
                        and not empty_reply_is_fine
                    ):
                        _empty_retry_done = True
                        # A no-text length cut spent the limit on reasoning; escalating spends more.
                        length_cut = final.get("finish_reason") == "length"
                        # Nobody reads an unattended turn live; only an attended chat earns a stronger model.
                        if not length_cut and not escalated and os.environ.get("ALPI_PLATFORM") != "cron" and not dispatch_wg_id:
                            routed = self._escalated_route(turn_model, turn_effort, "empty reply")
                            if routed is not None:
                                call_kwargs, turn_model, turn_effort, note = routed
                                escalated = True
                                turn_routing.append(note)
                                emit(AgentEvent(kind="routing", model=turn_model, text=note))
                        remaining = max_steps - step_idx - 1
                        if length_cut:
                            nudge = (
                                "[engine] Your reply was cut at the output limit before any of it "
                                "was written: the limit went on reasoning. Do not think it through "
                                "again. " + (
                                    "If the deliverable is complete and verified, call `workgroup_post` once with "
                                    "the handoff; otherwise keep working with your tools. Assistant text is not delivered. "
                                    if dispatch_wg_id else
                                    "Write the answer to the user now, short and direct, in the user's language. "
                                ) + f"This consumed one of your remaining {remaining} steps."
                            )
                        elif dispatch_wg_id:
                            nudge = (
                                "[engine] You ended this workgroup turn with an empty reply. "
                                "If the deliverable is complete and verified, call "
                                "`workgroup_post` once with the handoff; otherwise keep "
                                "working with your tools. Assistant text is not delivered. "
                                f"This consumed one of your remaining {remaining} steps."
                            )
                        else:
                            nudge = (
                                "[engine] You ended your turn with an empty reply. Write "
                                "your answer to the user now, in plain text and in the "
                                "user's language. If you don't have the information, say "
                                "so briefly. This consumed one of your remaining "
                                f"{remaining} steps."
                            )
                        self._engine_note(emit, nudge)
                        continue
                    if (
                        dispatch_wg_id
                        and os.environ.get("ALPI_WORKGROUP_CLOSURE_ONLY") == "1"
                    ):
                        turn_completed = True
                        emit(AgentEvent(kind="done"))
                        return
                    if (
                        dispatch_wg_id
                        and content.strip()
                        and os.environ.get("ALPI_WORKGROUP_MEMBER_TURN") == "1"
                        and not turn_tools
                    ):
                        turn_completed = True
                        emit(AgentEvent(kind="done"))
                        return
                    if dispatch_wg_id and content.strip():
                        dispatch_handoff_text = content.strip()
                        break
                    if dispatch_wg_id and turn_produced:
                        break
                    if dispatch_wg_id:
                        dispatch_finalize_reason = (
                            "You ended this detached workgroup turn without a handoff"
                        )
                        break
                    if content or turn_produced:
                        emit(AgentEvent(kind="assistant_done", text=content, final=True, attachments=turn_produced))
                    # Last assistant-only message wins as the final reply.
                    final_assistant = content
                    turn_completed = True
                    emit(AgentEvent(kind="done"))
                    return

                if content:
                    emit(AgentEvent(kind="assistant_done", text=content))

                from alpi.tools import _state as tool_state_mod
                tool_state_mod.set_interrupt_getter(lambda: self.interrupt_requested)

                def _absorb_usage(
                    in_tok: int, out_tok: int, cost: float,
                    cached: int | None = None,
                    discount: float | None = None,
                    source: str | None = None,
                    provider: str | None = None,
                    generation_id: str | None = None,
                ) -> None:
                    self._note_cost_trail(
                        cost_source=source, provider=provider, generation_id=generation_id,
                    )
                    self.session.record(
                        input_tokens=in_tok, output_tokens=out_tok, cost=cost,
                        cached_input_tokens=cached,
                    )
                    from alpi import ledger as _ledger
                    _ledger.record(
                        self.home, usd=float(cost),
                        tokens=int(in_tok) + int(out_tok),
                        tokens_in=int(in_tok), tokens_out=int(out_tok),
                        tokens_cached=cached,
                        cache_discount_usd=discount,
                        cost_source=source,
                        cfg_budget=self.cfg.budget,
                    )
                    emit(AgentEvent(
                        kind="usage", tokens_in=in_tok, tokens_out=out_tok,
                        cached_in=int(cached or 0), cost=cost,
                    ))
                tool_state_mod.set_usage_sink(_absorb_usage)

                from alpi.tools import _mutations
                from alpi.runs import persisted_tool_arguments
                _mut_token = _mutations.begin_batch()
                batch_reasoning = content
                dispatch_delivered = False
                parallel_outcomes = {}
                from alpi.core.tool_executor import ToolCall, current as current_executor

                batch_executor = None if relay_peer or len(tool_calls) < 2 else current_executor()

                def _overlaps(index: int) -> bool:
                    call_args, call_error = decoded_args[index]
                    call_name = tool_calls[index]["name"]
                    return (
                        call_error is None and call_name not in exhausted_tools and call_name not in exhausted_calls
                        and batch_executor.is_parallel_safe(call_name, call_args or {})
                    )

                for i, tc in enumerate(tool_calls):
                    reasoning_for_this_tool = batch_reasoning if i == 0 else ""
                    # A run of read-only calls overlaps only when the loop reaches it: whatever came before it in the reply has already run.
                    if batch_executor is not None and not self.interrupt_requested and i not in parallel_outcomes and _overlaps(i):
                        end = i + 1
                        while end < len(tool_calls) and _overlaps(end):
                            end += 1
                        if end - i > 1:
                            run = [ToolCall(tool_calls[n]["id"], tool_calls[n]["name"], decoded_args[n][0] or {}) for n in range(i, end)]
                            for call in run:
                                emit(AgentEvent(kind="tool_start", name=call.name, args=call.arguments, tool_id=call.call_id))
                            if not self.interrupt_requested:
                                # By position, not by call id: a provider may send the same id, or none, for every call of a reply.
                                for offset, outcome in enumerate(batch_executor.execute_parallel(run, deny=deny_tools)):
                                    parallel_outcomes[i + offset] = outcome
                    if self.interrupt_requested and i not in parallel_outcomes:
                        skip_msg = "[engine] skipped — user interrupted"
                        self.session.messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": tc["name"],
                            "content": skip_msg,
                        })
                        args_skipped = decoded_args[i][0] or {}
                        turn_tools.append(ToolLog(
                            at=time.time(), name=tc["name"],
                            args=persisted_tool_arguments(tc["name"], args_skipped),
                            result=skip_msg,
                            ok=False, duration_s=0.0,
                            reasoning=reasoning_for_this_tool,
                        ))
                        emit(AgentEvent(
                            kind="tool_end", name=tc["name"], args={},
                            output=skip_msg, ok=False, tool_id=tc["id"],
                        ))
                        continue

                    name = tc["name"]
                    tid = tc["id"]
                    args, args_error = decoded_args[i]
                    args = args or {}
                    outcome = parallel_outcomes.get(i)
                    if outcome is None:
                        emit(AgentEvent(kind="tool_start", name=name, args=args, tool_id=tid))

                    def _relay(label: str, is_error: bool = False,
                               _name=name, _tid=tid) -> None:
                        emit(AgentEvent(
                            kind="tool_state", name=_name, tool_id=_tid,
                            text=label, ok=not is_error,
                        ))
                    if outcome is not None:
                        for label, is_error in outcome.states:
                            _relay(label, is_error)
                        tool_started = outcome.started_at
                        duration = outcome.duration_s
                        result = outcome.result
                    else:
                        tool_state_mod.set_emit(_relay)
                        tool_started = time.time()
                        try:
                            if args_error is not None:
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error=tool_args.refusal(name, args_error, cut=i == cut_index),
                                )
                            elif name in exhausted_tools:
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error=(
                                        f"{name} is exhausted for this turn: it kept failing after a "
                                        "repeated call was refused. Do not call it again this turn; take "
                                        "another route or report the blocker."
                                    ),
                                )
                            elif _args_key(args) in exhausted_calls.get(name, ()):
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error=(
                                        f"{name} is exhausted for this turn with these arguments: "
                                        f"{_REPEAT_EXHAUST_AFTER} identical calls failed the same way. Call it "
                                        "with different arguments, take another route or report the blocker."
                                    ),
                                )
                            elif relay_peer and relay_declined:
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error="relay mode: the request was declined; no further tool calls run this turn",
                                )
                            elif relay_peer and name == "decline":
                                if relay_forwarded:
                                    result = ToolResult(
                                        ok=False, output="", source="engine",
                                        error=(
                                            f"relay mode: decline is not allowed after consulting "
                                            f"'{relay_peer}' in this turn"
                                        ),
                                    )
                                else:
                                    result = tools.execute(name, args, deny=deny_tools)
                                    if result.ok and result.output.strip():
                                        relay_declined = result.output.strip()
                            elif name == "decline":
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error="decline is only available in relay mode",
                                )
                            elif relay_peer and (
                                name != "peer"
                                or str(args.get("peer_id") or "").strip() != relay_peer
                            ):
                                result = ToolResult(
                                    ok=False, output="", source="engine",
                                    error=f"relay mode: only peer '{relay_peer}' may be consulted",
                                )
                            else:
                                if relay_peer:
                                    relay_forwarded = True
                                tool_state_mod.set_turn_tools_run(len(turn_tools))
                                result = tools.execute(name, args, deny=deny_tools)
                        finally:
                            tool_state_mod.set_emit(None)
                        duration = time.time() - tool_started

                    if (relay_peer and result.ok
                            and _peer_reply_from_payload(result.output).strip()):
                        relay_consulted = True

                    payload = result.output if result.ok else _failure_payload(result)
                    payload = _budget_apply(name, payload)
                    self.session.messages.append({
                        "role": "tool",
                        "tool_call_id": tid,
                        "name": name,
                        "content": sanitize_tool_payload(
                            name, payload, is_error=not result.ok, source=getattr(result, "source", ""),
                        ),
                    })
                    turn_tools.append(ToolLog(
                        at=tool_started, name=name,
                        args=persisted_tool_arguments(name, args),
                        result=_result_for_log(name, payload),
                        ok=result.ok, duration_s=duration,
                        reasoning=reasoning_for_this_tool,
                    ))
                    consecutive_tool_failures = (
                        0 if result.ok else consecutive_tool_failures + 1
                    )
                    if result.ok:
                        failure_streak = []
                        failures_past_exhaustion.pop(name, None)
                    elif name not in exhausted_tools:
                        if name in exhausted_calls:
                            failures_past_exhaustion[name] = failures_past_exhaustion.get(name, 0) + 1
                            if failures_past_exhaustion[name] >= _REPEAT_EXHAUST_AFTER:
                                exhausted_tools.add(name)
                    # A refusal of an exhausted call counts toward the whole tool but is no new evidence for a hint or an escalation.
                    if not result.ok and name not in exhausted_tools and _args_key(args) not in exhausted_calls.get(name, ()):
                        failure_streak.append((
                            name, _failure_key(name, args, result.error or ""),
                            " ".join((result.error or "").split())[:_FAILURE_KEY_CHARS],
                        ))
                    if (
                        result.ok
                        and dispatch_wg_id
                        and name == "workgroup_post"
                        and str(args.get("wg_id") or "") == dispatch_wg_id
                    ):
                        from alpi.alp import tasks as _wg_tasks
                        dispatch_delivered = (
                            dispatch_delivered
                            or not _wg_tasks.is_working_only(str(args.get("text") or ""))
                        )
                    if result.ok and name in ("skill", "attach_file", "pdf"):
                        from alpi import attachments as _att
                        _ws = self.cfg.workspace_path
                        produced = _att.produced_attachment(
                            (args.get("name") if name == "skill" else None) or name, result.output,
                            roots=_att.servable_roots(self.home, _ws, image=True),
                            doc_roots=_att.servable_roots(self.home, _ws, image=False),
                        )
                        if produced and not any(a["path"] == produced["path"] for a in turn_produced):
                            turn_produced.append(produced)
                    emit(AgentEvent(
                        kind="tool_end", name=name, args=args,
                        output=payload, ok=result.ok, tool_id=tid,
                        transient=getattr(result, "transient", False),
                    ))

                tool_state_mod.set_interrupt_getter(None)
                tool_state_mod.set_usage_sink(None)

                _muts = _mutations.end_batch(_mut_token)
                if _muts:
                    try:
                        from alpi.host import events as _host_events
                        from alpi.home import profile_name as _profile_name
                        _host_events.emit(
                            "file_mutations",
                            {
                                "profile": _profile_name(self.home),
                                "session_id": self.session.id,
                                "connection_id": self.session.connection_id,
                                "device_id": self.session.device_id,
                                "mutations": [m.to_dict() for m in _muts],
                            },
                        )
                    except Exception:  # noqa: BLE001
                        pass
                    footer = _mutations.format_footer(_muts)
                    if footer:
                        self.session.messages.append({"role": "system", "content": footer})

                if self.interrupt_requested:
                    self._finalize_interrupt(emit)
                    return

                if relay_declined:
                    if dispatch_wg_id:
                        turn_error = f"relay: declined: {relay_declined}"
                        emit(AgentEvent(kind="error", text=turn_error))
                        return
                    final_assistant = relay_declined
                    turn_completed = True
                    emit(AgentEvent(kind="assistant_done", text=relay_declined, final=True))
                    emit(AgentEvent(kind="done"))
                    return

                if dispatch_delivered:
                    turn_completed = True
                    emit(AgentEvent(kind="done"))
                    return

                peer_reply = _last_peer_reply(turn_tools)
                if peer_reply and not dispatch_wg_id and relay_peer and relay_consulted:
                    final_assistant = peer_reply
                    turn_completed = True
                    emit(AgentEvent(kind="assistant_done", text=peer_reply, final=True))
                    emit(AgentEvent(kind="done"))
                    return

                if fanout_note:
                    self._engine_note(emit, fanout_note)
                identical = _identical_run(failure_streak)
                same_error = _same_error_run(failure_streak)
                error_key = f"{failure_streak[-1][0]}|*|{failure_streak[-1][2]}" if failure_streak else ""
                if identical >= _REPEAT_HINT_AFTER:
                    last_name, key, last_error = failure_streak[-1]
                    if identical >= _REPEAT_EXHAUST_AFTER:
                        # The key is name|arguments|error and the arguments may hold a bar themselves.
                        exhausted_calls.setdefault(last_name, set()).add(key[len(last_name) + 1:len(key) - len(last_error) - 1])
                    if key not in hinted_failures:
                        hinted_failures.add(key)
                        self._engine_note(emit, (
                            f"[engine] The last {identical} calls to {last_name} with the same "
                            f"arguments failed with the same error: {last_error}. Repeating the "
                            "call changes nothing: fix what the error names, take another route, "
                            f"or report the blocker. After {_REPEAT_EXHAUST_AFTER} identical "
                            "failures that call is refused for the rest of this turn."
                        ))
                elif (
                    same_error >= _REPEAT_HINT_AFTER
                    # A parallel batch can jump past the escalation mark in one step; the note still goes first.
                    and (same_error < _SAME_ERROR_ESCALATE_AFTER or error_key not in hinted_failures)
                    and failure_streak[-1][2]
                    and failure_streak[-1][0] not in _GENERIC_ERROR_TOOLS
                ):
                    last_name, _key, last_error = failure_streak[-1]
                    if error_key not in hinted_failures:
                        hinted_failures.add(error_key)
                        self._engine_note(emit, (
                            f"[engine] The last {same_error} calls to {last_name} failed with the "
                            f"same error although the arguments changed: {last_error}. Read what "
                            "the error names before trying another variation: if it is not about "
                            "the arguments you are changing, fix that, take another route, or "
                            "report the blocker."
                        ))
                elif (
                    not escalated and consecutive_tool_failures >= _ESCALATE_AFTER_FAILURES
                    and _distinct_failures(failure_streak, _ESCALATE_AFTER_FAILURES)
                ):
                    routed = self._escalated_route(
                        turn_model, turn_effort,
                        f"{consecutive_tool_failures} consecutive tool failures",
                    )
                    if routed is not None:
                        call_kwargs, turn_model, turn_effort, note = routed
                        escalated = True
                        turn_routing.append(note)
                        emit(AgentEvent(kind="routing", model=turn_model, text=note))

            if relay_peer and not relay_consulted and not self.interrupt_requested:
                content = _relay_fallback(relay_peer)
                if dispatch_wg_id:
                    turn_error = f"relay: no valid reply from '{relay_peer}'"
                    emit(AgentEvent(kind="error", text=turn_error))
                    return
                emit(AgentEvent(kind="assistant_done", text=content, final=True))
                final_assistant = content
                turn_error = f"relay: no valid reply from '{relay_peer}'"
                emit(AgentEvent(kind="done"))
                return

            if dispatch_wg_id and dispatch_handoff_text:
                from alpi.alp import tasks as _wg_tasks
                member_turn = os.environ.get("ALPI_WORKGROUP_MEMBER_TURN") == "1"

                def _continue_after_refused_handoff(text: str) -> bool:
                    # A refused automatic handoff must not end a member turn in silence: the bounded continuation re-arms the daemon's resume, and the SDK still refuses it once the task has moved on.
                    if not member_turn or self.interrupt_requested:
                        return False
                    if _wg_tasks.CONTINUATION_MARK not in text:
                        text = f"{text} {_wg_tasks.CONTINUATION_MARK}"
                    return bool(_post_workgroup_handoff(
                        text, tool_id="workgroup-direct-handoff-continuation",
                    ).ok)

                if _wg_tasks.is_working_only(dispatch_handoff_text):
                    if _continue_after_refused_handoff(dispatch_handoff_text.rstrip()):
                        turn_completed = True
                        emit(AgentEvent(kind="done"))
                        return
                    turn_error = (
                        "Workgroup final handoff cannot be another #working post."
                    )
                    emit(AgentEvent(kind="error", text=turn_error))
                    return
                try:
                    result = _post_workgroup_handoff(
                        dispatch_handoff_text,
                        tool_id="workgroup-direct-handoff",
                    )
                except Exception as e:  # noqa: BLE001
                    turn_error = str(e)
                    emit(AgentEvent(
                        kind="error", text=turn_error,
                        transient=llm.is_transient(e),
                    ))
                    return
                if not result.ok:
                    refusal = result.error or "Workgroup final handoff failed."
                    if _continue_after_refused_handoff(
                        _fallback_continuation(f"direct handoff refused: {refusal[:120]}"),
                    ):
                        turn_completed = True
                        emit(AgentEvent(kind="done"))
                        return
                    turn_error = refusal
                    emit(AgentEvent(
                        kind="error", text=turn_error,
                        transient=getattr(result, "transient", False),
                    ))
                    return
                turn_completed = True
                emit(AgentEvent(kind="done"))
                return

            if not turn_error and not self.interrupt_requested:
                if dispatch_finalize_reason:
                    _wrap_reason = dispatch_finalize_reason
                    _wrap_cause = "no handoff was posted"
                elif deadline_hit:
                    _wrap_reason = "You are out of time for this turn"
                    _wrap_cause = "out of time"
                else:
                    _wrap_reason = (
                        f"You have reached the {max_steps}-step tool limit "
                        "for this turn"
                    )
                    _wrap_cause = f"{max_steps}-step tool limit"
                wrap_tools: list[dict] = []
                wrap_call_kwargs = dict(call_kwargs)
                wrap_deadline = None
                if dispatch_wg_id:
                    wrap_tools = [
                        schema for schema in schemas
                        if _schema_name(schema) == "workgroup_post"
                    ]
                    if len(wrap_tools) != 1:
                        turn_error = "Workgroup final handoff is unavailable."
                        emit(AgentEvent(kind="error", text=turn_error))
                        return
                    from alpi.providers.capabilities import forced_tool_choice

                    if forced_tool_choice(str(wrap_call_kwargs.get("model") or ""), wrap_call_kwargs):
                        wrap_call_kwargs["tool_choice"] = "required"
                    wrap_call_kwargs["parallel_tool_calls"] = False
                    wrap_deadline = time.monotonic() + _WORKGROUP_FINALIZE_SECONDS
                    wrap_instruction = (
                        f"{_wrap_reason}. This detached workgroup turn cannot "
                        "deliver partial artifacts. Call `workgroup_post` exactly "
                        f"once now with wg_id={dispatch_wg_id!r}. Its text must be "
                        "a single `#working <completed work; next action>` status. "
                        "Do not claim delivery, do not start new work, do not call "
                        "another tool, and do not write prose outside the call."
                    )
                else:
                    wrap_instruction = (
                        f"{_wrap_reason}. Do NOT call any more tools — give your "
                        "best final answer now using what you have already gathered."
                    )
                wrap_msgs = self.session.messages + [{
                    "role": "user",
                    "content": wrap_instruction,
                }]
                emit(AgentEvent(kind="engine_note", text=wrap_instruction))
                wrap_text: list[str] = []
                wrap_final: dict = {}
                wrap_guard = runaway.LoopGuard(self.cfg.runtime.max_reply_chars)
                self._turn_prefix_reasons.add("wrap_up")
                try:
                    for chunk in llm.stream(
                        messages=wrap_msgs, tools=wrap_tools, rt=self.cfg.runtime,
                        replay_visible=bool(dispatch_wg_id) or _unattended(),
                        absolute_deadline=wrap_deadline,
                        stop_when=lambda: wrap_guard.tripped, **wrap_call_kwargs,
                    ):
                        if self.interrupt_requested:
                            break
                        if chunk.get("retry_reset"):
                            wrap_text = []
                            wrap_guard = runaway.LoopGuard(self.cfg.runtime.max_reply_chars)
                            continue
                        if chunk.get("final"):
                            wrap_final = chunk
                            continue
                        td = chunk.get("text_delta") or ""
                        if td and not wrap_guard.tripped:
                            if wrap_guard.feed(td):
                                wrap_text = _cut_reply(wrap_guard, emit, note_alone=not dispatch_wg_id)
                            else:
                                wrap_text.append(td)
                                emit(AgentEvent(kind="assistant_delta", text=td))
                    if self.interrupt_requested:
                        self._finalize_interrupt(emit)
                        return
                    if wrap_final.get("finish_reason") == "length" and not wrap_final.get("tool_calls") and not wrap_guard.tripped:
                        wrap_text = _length_cut(wrap_text, emit)
                    wrap_content = _strip_cache_noise("".join(wrap_text))
                    # Accounting is unconditional (mirrors the main path at the stream end): an empty wrap reply still consumed a full context of input.
                    if wrap_final:
                        self.session.record(
                            input_tokens=wrap_final.get("input_tokens", 0),
                            output_tokens=wrap_final.get("output_tokens", 0),
                            cost=wrap_final.get("cost_usd", 0.0),
                            cached_input_tokens=wrap_final.get("cached_tokens"),
                        )
                        from alpi.tools import _state as _wg_state
                        _wg_state.bump_turn_usage(
                            int(wrap_final.get("input_tokens", 0)),
                            int(wrap_final.get("output_tokens", 0)),
                            float(wrap_final.get("cost_usd", 0.0)),
                            wrap_final.get("cached_tokens"),
                        )
                        from alpi import ledger as _ledger
                        _ledger.record(
                            self.home, usd=float(wrap_final.get("cost_usd", 0.0)),
                            tokens=int(wrap_final.get("input_tokens", 0)) + int(wrap_final.get("output_tokens", 0)),
                            tokens_in=int(wrap_final.get("input_tokens", 0)),
                            tokens_out=int(wrap_final.get("output_tokens", 0)),
                            tokens_cached=wrap_final.get("cached_tokens"),
                            cache_discount_usd=wrap_final.get("cache_discount"),
                            cost_source=wrap_final.get("cost_source"),
                            cfg_budget=self.cfg.budget,
                        )
                        self._note_cost_trail(
                            cost_source=wrap_final.get("cost_source"),
                            provider=wrap_final.get("provider"),
                            generation_id=wrap_final.get("generation_id"),
                        )
                        self.session.last_ctx_tokens = int(wrap_final.get("input_tokens", 0))
                        emit(AgentEvent(
                            kind="usage",
                            tokens_in=wrap_final.get("input_tokens", 0),
                            tokens_out=wrap_final.get("output_tokens", 0),
                            cached_in=int(wrap_final.get("cached_tokens") or 0),
                            context_tokens=int(wrap_final.get("input_tokens", 0)),
                            cost=wrap_final.get("cost_usd", 0.0),
                            model=turn_model,
                        ))
                    if dispatch_wg_id:
                        from alpi.alp import tasks as _wg_tasks
                        final_calls = list(wrap_final.get("tool_calls") or [])
                        final_call = final_calls[0] if len(final_calls) == 1 else {}
                        final_tid = str(final_call.get("id") or "workgroup-final-handoff")
                        from alpi.tools import _args as tool_args
                        final_args, _ = tool_args.decode(final_call.get("arguments"))
                        model_text = ""
                        if (
                            final_call.get("name") == "workgroup_post"
                            and isinstance(final_args, dict)
                            and str(final_args.get("wg_id") or "") == dispatch_wg_id
                            and _wg_tasks.is_working_only(str(final_args.get("text") or ""))
                        ):
                            model_text = str(final_args["text"]).rstrip()
                        continuation_text = model_text or _fallback_continuation(_wrap_cause)
                        if _wg_tasks.CONTINUATION_MARK not in continuation_text:
                            continuation_text = f"{continuation_text} {_wg_tasks.CONTINUATION_MARK}"
                        result = _post_workgroup_handoff(
                            continuation_text, tool_id=final_tid,
                            reasoning=wrap_content,
                        )
                        if not result.ok:
                            turn_error = result.error or "Workgroup final handoff failed."
                            emit(AgentEvent(
                                kind="error", text=turn_error,
                                transient=getattr(result, "transient", False),
                            ))
                            return
                        turn_completed = True
                        emit(AgentEvent(kind="done"))
                        return
                    if wrap_content:
                        self.session.messages.append({"role": "assistant", "content": wrap_content})
                        final_assistant = wrap_content
                        turn_completed = True
                        emit(AgentEvent(kind="assistant_done", text=wrap_content, final=True))
                        emit(AgentEvent(kind="done"))
                        return
                except Exception as e:  # noqa: BLE001
                    if dispatch_wg_id:
                        from alpi.alp import tasks as _wg_tasks
                        result = _post_workgroup_handoff(
                            f"{_fallback_continuation(f'{_wrap_cause}, handoff call failed: {type(e).__name__}')} {_wg_tasks.CONTINUATION_MARK}",
                            tool_id="workgroup-final-handoff",
                            reasoning=_strip_cache_noise("".join(wrap_text)),
                        )
                        if result.ok:
                            turn_completed = True
                            emit(AgentEvent(kind="done"))
                            return
                    explained = llm_errors.explain(e)
                    turn_error = explained.detail
                    logging.getLogger("alpi.engine").warning(
                        "wrap-up failed (%s): %s", explained.code, explained.detail,
                    )
                    emit(AgentEvent(
                        kind="error", text=explained.message,
                        code=explained.code, detail=explained.detail,
                        transient=llm.is_transient(e),
                    ))
                    return

            if not turn_error:
                turn_error = (
                    "Reached the time limit; stopping." if deadline_hit
                    else "Reached max tool steps; stopping."
                )
                emit(AgentEvent(kind="error", text=turn_error))
        finally:
            todo_mod.reset_store(todo_token)
            try:
                reasoning_spans.close()
            except Exception:  # noqa: BLE001
                pass
            # Replace the in-flight stub from turn-start, or append if an early exception aborted before it was logged.
            reasoned_until = (
                first_tool_at if first_tool_at is not None
                else first_text_delta_at if first_text_delta_at is not None
                else time.time()
            )
            final_turn = session.Turn(
                at=turn_started, ended_at=time.time(), user=user_text,
                tools=turn_tools, assistant=final_assistant,
                reasoning="\n\n".join(p for p in turn_reasoning_parts if p),
                reasoned_s=max(0.0, reasoned_until - turn_started),
                reasoning_spans=list(reasoning_spans.spans),
                attachments=att_meta, output_attachments=turn_produced,
                interrupted=self._interrupted_this_turn,
                model=turn_model,
                host_context=host_context,
            )
            if self.session.turns and self.session.turns[-1].at == turn_started:
                self.session.turns[-1] = final_turn
            else:
                self.session.turns.append(final_turn)
            elapsed = time.time() - turn_started
            self._log_agent_turn(
                user_text, final_assistant, turn_tools,
                elapsed=elapsed,
            )
            self._record_run(
                elapsed=elapsed,
                turn_completed=turn_completed, turn_tools=turn_tools,
                assistant=final_assistant or turn_error,
                model=turn_model, routing="; ".join(turn_routing),
            )
            if turn_completed:
                self._maybe_emit_chat_turn_done(
                    source=source, elapsed=elapsed,
                    tools_count=len(turn_tools),
                    assistant=final_assistant,
                )
                self._maybe_spawn_review()
            try:
                from alpi import memory as _memory_mod
                _memory_mod.run_maintenance(self.home)
            except Exception:  # noqa: BLE001
                pass

    def _maybe_emit_chat_turn_done(
        self, *, source: str, elapsed: float, tools_count: int, assistant: str,
    ) -> None:
        """Emit ``chat.turn_done`` for ALN — user-initiated turns only, and only when there's something worth notifying about (any tool call or ≥5s of work). Skips trivial fast turns like ``hola → hola`` so mobile doesn't get a notif for every exchange."""
        if source != "user":
            return
        if tools_count < 1 and elapsed < 5.0:
            return
        try:
            from alpi.home import profile_name
            from alpi.host import events as host_events
            summary = (assistant or "").strip().replace("\n", " ")
            if len(summary) > 200:
                summary = summary[:199] + "…"
            host_events.emit("chat.turn_done", {
                "profile": profile_name(self.home),
                "session_id": self.session.id,
                "connection_id": self.session.connection_id,
                "device_id": self.session.device_id,
                "source": source,
                "duration_s": round(elapsed, 2),
                "tool_count": tools_count,
                "summary": summary,
            })
        except Exception:  # noqa: BLE001
            pass

    def _maybe_spawn_review(self) -> None:
        """Fire the post-turn memory reviewer if the cadence threshold is hit.

        Snapshots the live messages list so the daemon thread is decoupled
        from any subsequent mutation by the parent loop."""
        from alpi import variables
        if os.environ.get("ALPI_WORKGROUP_PIPELINE") or variables.isolated():
            return
        interval = int(getattr(self.cfg.memory, "review_interval", 0) or 0)
        if interval <= 0:
            return
        self._turns_since_review += 1
        if self._turns_since_review < interval:
            return
        self._turns_since_review = 0
        try:
            from alpi.review import spawn_review
            spawn_review(self.home, self.cfg, self.session.messages, session_id=self.session.id)
        except Exception:  # noqa: BLE001
            pass

    def _log_agent_turn(
        self, user_text: str, assistant: str,
        turn_tools: list, elapsed: float,
    ) -> None:
        """Append a one-liner per turn to the cross-session agent log.

        Complements ``session/*.json`` — those carry the full detail; this
        is the grep-able index ("what did I ask yesterday across sessions").
        """
        try:
            from alpi._log import get_subsystem_logger
            logger = get_subsystem_logger(self.home, "agent")
            user_preview = (user_text or "").replace("\n", " ")
            if len(user_preview) > 120:
                user_preview = user_preview[:117] + "..."
            tool_names = ",".join(t.name for t in turn_tools) if turn_tools else "-"
            logger.info(
                "session=%s elapsed=%.2fs tools=%s reply_chars=%d cost=$%.4f user=%r",
                self.session.id, elapsed, tool_names,
                len(assistant or ""), float(self.session.cost_usd or 0.0),
                user_preview,
            )
        except Exception:  # noqa: BLE001
            pass

    def _engine_note(self, emit: EventSink, text: str) -> None:
        self.session.messages.append({"role": "user", "content": text})
        emit(AgentEvent(kind="engine_note", text=text))

    def _escalated_route(
        self, current_model: str, current_effort: str, reason: str,
    ) -> tuple[dict, str, str, str] | None:
        """One-way, once-per-turn escalation: effort below high goes to high on the same model first, else jump to the deep tier. None when nothing stronger is available or the daily budget is ≥80% spent."""
        from alpi import ledger as _ledger
        from alpi import prompt_cache as _pc
        from alpi.providers.reasoning import (
            EFFORT_RANK, merge_into_kwargs, reasoning_kwargs, supports_reasoning,
        )
        try:
            frac = _ledger.spend_fraction(self.home, self.cfg.budget)
        except Exception:  # noqa: BLE001
            frac = None
        if frac is not None and frac >= _BUDGET_ESCALATION_GUARD:
            return None
        if EFFORT_RANK.get(current_effort, 0) < EFFORT_RANK["high"] and supports_reasoning(current_model, self.cfg.providers):
            kwargs = cfg_mod.resolve_model(
                self.cfg, model=current_model, include_reasoning=False,
            )
            kwargs = merge_into_kwargs(kwargs, reasoning_kwargs(current_model, "high", self.cfg.providers))
            kwargs.update(_pc.cache_kwargs_for_model(kwargs.get("model", ""), kwargs.get("api_base")))
            return self._with_affinity(kwargs), current_model, "high", f"escalated effort to high ({reason})"
        deep = self.cfg.tiers.deep
        if deep.model and deep.model != current_model:
            kwargs = cfg_mod.resolve_model(self.cfg, tier="deep")
            kwargs.update(_pc.cache_kwargs_for_model(kwargs.get("model", ""), kwargs.get("api_base")))
            return self._with_affinity(kwargs), deep.model, deep.effort, f"escalated to {deep.model} ({reason})"
        return None

    def _record_run(
        self, *, elapsed: float,
        turn_completed: bool, turn_tools: list, assistant: str,
        model: str = "", routing: str = "",
    ) -> None:
        # kind comes from dispatch env: workgroup poller sets ALPI_WORKGROUP_DISPATCH, scheduler sets ALPI_SCHEDULE_CHILD.
        try:
            import os
            from alpi import run_ledger
            from alpi.home import profile_name
            if turn_completed:
                outcome = "ok"
            elif getattr(self, "_interrupted_this_turn", False) or self.interrupt_requested:
                outcome = "interrupted"
            else:
                outcome = "error"
            wg_id = os.environ.get("ALPI_WORKGROUP_DISPATCH") or None
            if wg_id:
                kind, backend = "workgroup", None
            elif os.environ.get("ALPI_SCHEDULE_CHILD"):
                kind, backend = "agent", "scheduled-child"
            else:
                kind, backend = "agent", None
            from alpi.tools import _state as _tally_mod
            tally = _tally_mod.get_turn_usage() or {}
            measured = int(tally.get("measured_in", 0) or 0)
            trail = getattr(self, "_turn_cost_trail", None) or {}
            run_ledger.record(
                self.home,
                kind=kind,
                outcome=outcome,
                elapsed_s=elapsed,
                profile=profile_name(self.home),
                session_id=self.session.id,
                run_id=(getattr(self, "last_run_id", "") or None),
                workgroup_id=wg_id,
                backend=backend,
                last_tool=(turn_tools[-1].name if turn_tools else None),
                tool_count=len(turn_tools),
                output_tail=assistant,
                model=model, routing=routing,
                tokens_in=int(tally.get("tokens_in", 0) or 0),
                tokens_out=int(tally.get("tokens_out", 0) or 0),
                tokens_cached=(int(tally.get("cached_in", 0) or 0) if measured > 0 else None),
                tokens_measured=(measured if measured > 0 else None),
                cache_diag=(
                    ",".join(sorted(getattr(self, "_turn_prefix_reasons", None) or ()))
                    if measured > 0 else None
                ) or None,
                usd=float(tally.get("usd", 0.0) or 0.0),
                cost_source=",".join(trail.get("cost_source") or ()) or None,
                provider=",".join(trail.get("provider") or ()) or None,
                generation_id=",".join((trail.get("generation_id") or ())[-8:]) or None,
            )
        except Exception:  # noqa: BLE001
            pass

    def _finalize_interrupt(self, emit: EventSink) -> None:
        emit(AgentEvent(kind="interrupted",
                        text="Turn interrupted by new user input."))
        self.interrupt_requested = False
        self._interrupted_this_turn = True

    def compact_now(self, emit: EventSink) -> None:
        """Manually drive the same auto-compact pipeline (used by ``/compact``).

        Forces summarization even when below ``trigger_ratio``, but
        otherwise behaves identically to the automatic path: same
        preservation rules, same proportional budget, same safety guard
        against destroying history on a summarizer failure.
        """
        self._run_compaction(emit, force=True)

    def _maybe_auto_compact(self, emit: EventSink) -> None:
        """Compact ``session.messages`` if the next prompt would overflow."""
        self._run_compaction(emit, force=False)

    def _run_compaction(self, emit: EventSink, *, force: bool) -> None:
        from alpi import compaction, ctx_window as ctx_window_mod

        call_kwargs = cfg_mod.resolve_model(self.cfg, tier="fast")
        summarizer_model = (
            cfg_mod.tier_model(self.cfg, "fast")
            or self.session.model or self.cfg.model
        )
        summarizer_ctx = ctx_window_mod.resolve(self.home, self.cfg, summarizer_model)

        # Trigger/target stay sized to the TURN model's window; only the summarize prompt is fitted to the summarizer's.
        ctx_window = ctx_window_mod.resolve(
            self.home, self.cfg, self.session.model or self.cfg.model,
        )
        policy = compaction.CompactionPolicy()

        if not force and not compaction.should_compact(
            self.session.messages, "", ctx_window, policy,
        ):
            pruned = compaction.prune_past_watermark(
                self.session.messages, self.cfg.compaction.prune_after_tokens, policy,
            )
            if pruned is not None:
                self._apply_compaction(emit, *pruned, trigger="prune", ctx_window=ctx_window)
            return

        from alpi import ledger as _ledger

        def _side_budget_ok() -> bool:
            try:
                _ledger.check(self.home, self.cfg.budget)
            except _ledger.BudgetExceeded:
                return False
            return True

        def _record_side_usage(out) -> None:  # noqa: ANN001
            self._turn_prefix_reasons.add("side_call")
            tokens_in = int(getattr(out, "input_tokens", 0) or 0)
            tokens_out = int(getattr(out, "output_tokens", 0) or 0)
            cost = float(getattr(out, "cost_usd", 0.0) or 0.0)
            cached = getattr(out, "cached_tokens", None)
            self.session.record(
                input_tokens=tokens_in, output_tokens=tokens_out, cost=cost,
                cached_input_tokens=cached,
            )
            from alpi.tools import _state as _wg_state
            _wg_state.bump_turn_usage(tokens_in, tokens_out, cost, cached)
            self._note_cost_trail(
                cost_source=getattr(out, "cost_source", None),
                provider=getattr(out, "provider", None),
                generation_id=getattr(out, "generation_id", None),
            )
            _ledger.record_completion(self.home, out, cfg_budget=self.cfg.budget)
            emit(AgentEvent(
                kind="usage", tokens_in=tokens_in, tokens_out=tokens_out,
                cached_in=int(cached or 0),
                cost=cost, model=call_kwargs.get("model", ""),
            ))

        backoff = None if force else self._summary_backoff
        if backoff is not None and backoff["session"] != self.session.id:
            backoff = self._summary_backoff = None
        if backoff is not None:
            backoff["steps"] += 1
            now = compaction.estimate_messages_tokens(self.session.messages)
            # Near the window there is nothing left to wait with: a skipped summary there ends in a context-length error.
            if (
                backoff["steps"] >= compaction.SUMMARY_RETRY_STEPS
                or now - backoff["tokens"] >= compaction.SUMMARY_RETRY_GROWTH * backoff["middle"]
                or now > compaction.SUMMARY_RETRY_CEILING * ctx_window
            ):
                backoff = None
        asked = {"summary": False}

        def _summarize(transcript: str, max_tokens: int) -> str:
            if backoff is not None or not _side_budget_ok():
                return ""
            asked["summary"] = True
            max_tokens = int(max_tokens)
            if summarizer_ctx > 0:
                max_tokens = min(
                    max_tokens,
                    max(compaction.MIN_SUMMARY_OUTPUT_TOKENS, summarizer_ctx // 4),
                )
                transcript = compaction.clip_transcript(
                    transcript,
                    summarizer_ctx - max_tokens
                    - compaction.SUMMARY_PROMPT_OVERHEAD_TOKENS,
                )
            # We pass a flat transcript (not raw OpenAI messages) so the
            # summarizer never sees orphan tool replies or partial tool_calls.
            prompt_messages = [
                {"role": "system", "content": compaction.COMPACT_PROMPT},
                {
                    "role": "user",
                    "content": (
                        "Summarize the conversation transcript below into a "
                        "single dense briefing that will replace it in the "
                        "running context. Stay within the policy above.\n\n"
                        "--- transcript ---\n"
                        f"{transcript}"
                    ),
                },
            ]
            summarize_kwargs = self._with_affinity(dict(call_kwargs), purpose="side")
            summarize_kwargs["max_tokens"] = max_tokens
            try:
                out = llm.complete(messages=prompt_messages, **summarize_kwargs)
            except Exception:  # noqa: BLE001
                return ""
            _record_side_usage(out)
            return (out.content or "").strip()

        new_messages, result = compaction.compact(
            messages=self.session.messages,
            user_text="",
            ctx_window=ctx_window,
            summarize=_summarize,
            policy=policy,
            force=force,
            open_todos=_open_todos_text(self.session.todos),
        )
        if result.fired:
            self._summary_backoff = None
        elif getattr(result, "summary_failed", False) and asked["summary"]:
            self._summary_backoff = {
                "steps": 0, "middle": int(getattr(result, "middle_tokens", 0)), "session": self.session.id,
                "tokens": compaction.estimate_messages_tokens(new_messages),
            }
            compaction.record_event(
                self.home, result=result, trigger="summary_failed", session_id=self.session.id,
                model=self.session.model or self.cfg.model, ctx_window=ctx_window,
            )
        if not result.fired and result.tool_truncated == 0:
            return

        self._apply_compaction(
            emit, new_messages, result, trigger="manual" if force else "auto", ctx_window=ctx_window,
        )

        from alpi import variables
        # By hand, compaction runs outside a turn: the session is what says it has variables.
        if result.fired and not self.session.variables and not variables.isolated():
            summary_text = compaction.summary_text_of(new_messages)

            def _candidate_call(messages: list[dict], max_tokens: int) -> str:
                if not _side_budget_ok():
                    return ""
                kwargs = self._with_affinity(dict(call_kwargs), purpose="side")
                kwargs["max_tokens"] = int(max_tokens)
                try:
                    out = llm.complete(messages=messages, **kwargs)
                except Exception:  # noqa: BLE001
                    return ""
                _record_side_usage(out)
                return (out.content or "").strip()

            compaction.emit_candidates_from_summary(
                self.home,
                summary_text,
                call_llm=_candidate_call,
                session_id=self.session.id,
                model=self.session.model or self.cfg.model,
            )

    def _apply_compaction(self, emit: EventSink, new_messages, result, *, trigger: str, ctx_window: int) -> None:  # noqa: ANN001
        from alpi import compaction

        self.session.messages = new_messages
        self._expected_rewrite = "compaction"
        self.session.last_ctx_tokens = result.tokens_after
        text = (
            f"old tool output trimmed: {result.tokens_before} → {result.tokens_after} tokens "
            f"({result.tool_truncated} tool outputs)"
            if trigger == "prune" else
            f"context compacted: {result.tokens_before} → "
            f"{result.tokens_after} tokens "
            f"({result.summarized_messages} messages summarized, "
            f"{result.tool_truncated} tool outputs truncated)"
        )
        emit(AgentEvent(
            kind="auto_compact",
            text=text,
            tokens_in=result.tokens_before,
            tokens_out=result.tokens_after,
        ))
        compaction.record_event(
            self.home,
            result=result,
            trigger=trigger,
            session_id=self.session.id,
            model=self.session.model or self.cfg.model,
            ctx_window=ctx_window,
        )

    def save_session(self) -> Path:
        path = self.session.save()
        if path is not None:
            try:
                from alpi.host import device_state
                from alpi.host import events as data_events
                profile = _profile_name(self.home)
                device_state.invalidate_summary(profile)
                data_events.emit(
                    "session_changed",
                    {
                        "profile": profile,
                        "id": self.session.id,
                        "subdir": self.session.subdir,
                        "connection_id": self.session.connection_id,
                        "device_id": self.session.device_id,
                        "in_flight": bool(getattr(self, "turn_in_flight", False)),
                    },
                )
            except Exception:  # noqa: BLE001
                pass
        return path

    def _build_system_prompt(self) -> str:
        from alpi import prompt_cache
        ctx = self.connection_context
        scope = () if ctx.role == "admin" else ctx.profile_scope
        return prompt_cache.render_cacheable(prompt_cache.build_parts(self.home, self.cfg, scope))
