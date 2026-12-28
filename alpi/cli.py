"""alpi — CLI entry point."""

from __future__ import annotations

import asyncio
import os
import re
import sys
import time
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any

import click

from alpi import __version__, config, home, memory, runtime
from alpi.alp import client as alp_client

if TYPE_CHECKING:
    from alpi.engine import AgentEvent, Engine


def _is_local_chat_session_payload(data: dict[str, Any]) -> bool:
    turns = data.get("turns") or []
    first = ""
    if turns:
        first = str((turns[0] or {}).get("user") or "").lstrip()
    if not first:
        return True
    if first.startswith("[workgroup-") or first.startswith("[workgroup "):
        return False
    if first.startswith("[SCHEDULED:") or first.startswith("[CRON"):
        return False
    if first.startswith("[INBOUND "):
        return False
    if first.startswith("["):
        return False
    return True


def _suggest(name: str, candidates: list[str]) -> str:
    import difflib

    hit = difflib.get_close_matches(name, candidates, n=1, cutoff=0.6)
    return f". Did you mean {hit[0]!r}?" if hit else ""


def _bootstrap(h: Path) -> None:
    home.ensure_home(h)
    config.seed_defaults(h)
    memory.MemoryStore(h).seed_defaults()
    agent = home.agent_path(h)
    if not agent.exists():
        default = resources.files("alpi.prompts").joinpath("default_agent.md").read_text()
        agent.write_text(default)




def _run_chat(h: Path, continue_last: bool = False) -> None:
    _bootstrap(h)
    from alpi.tui import AlpiApp

    try:
        AlpiApp(home_dir=h, continue_last=continue_last).run()
    finally:
        _restore_terminal()
        from alpi.mcp.registry import shutdown_all

        try:
            shutdown_all()
        except Exception:  # noqa: BLE001
            pass
        # os._exit, not return: atexit would .join() a worker still blocked on the LLM HTTP call.
        import os

        os._exit(0)


def _restore_terminal() -> None:
    try:
        seqs = (
            "\033[?1000l"  # disable X10 mouse reporting
            "\033[?1002l"  # disable button-event mouse tracking
            "\033[?1003l"  # disable any-event mouse tracking
            "\033[?1006l"  # disable SGR mouse extension
            "\033[?2004l"  # disable bracketed paste
            "\033[?25h"  # show cursor
            "\033[?1049l"  # leave alternate screen
        )
        sys.stdout.write(seqs)
        sys.stdout.flush()
    except Exception:
        pass


def _continue_last_session(engine: Engine, h: Path, console=None) -> bool:
    sessions_dir = h / "sessions"
    if not sessions_dir.exists():
        return False
    candidates = sorted(
        (
            p for p in sessions_dir.glob("*.json")
            if not p.name.startswith("_") and _is_local_chat_session_path(p)
        ),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return False
    return _hydrate_from_path(engine, candidates[0], console=console)


def _is_local_chat_session_path(path: Path) -> bool:
    import json
    try:
        data = json.loads(path.read_text())
    except Exception:
        return False
    return _is_local_chat_session_payload(data)


_SAFE_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _continue_specific_session(
    engine: Engine, h: Path, session_id: str, subdir: str = "sessions",
) -> bool:
    """Resume a session by id."""
    if not _SAFE_SESSION_ID.match(session_id or ""):
        return False
    path = h / subdir / f"{session_id}.json"
    if not path.exists():
        return False
    return _hydrate_from_path(engine, path)


def _hydrate_from_path(engine: Engine, path: Path, console=None, last_turns: int | None = None) -> bool:
    import json
    from alpi.session import clarification_messages, load_turns, turn_replayable

    try:
        data = json.loads(path.read_text())
    except Exception as e:  # noqa: BLE001
        if console is not None:
            console.print(f"could not load session {path.name}: {e}")
        return False

    turns = load_turns(data)
    if last_turns is not None:
        turns = turns[-last_turns:]
    if not turns:
        return False

    engine.session.messages.append(
        {
            "role": "system",
            "content": (
                "NOTE: the conversation below is a previous session that was "
                "resumed. You already have this context — do not call "
                "`session_search` to recover it. Refer to the messages directly."
            ),
        }
    )
    from alpi import attachments as _att
    from alpi.session import with_host_context as _with_hc
    for t in turns:
        if not turn_replayable(t):
            continue
        if t.user or t.attachments:
            marker = _att.describe_meta(t.attachments)
            text = f"{t.user}\n{marker}".strip() if marker else t.user
            # Byte-stable replay: the persisted host-context suffix re-enters exactly as the provider saw it live.
            text = _with_hc(text, getattr(t, "host_context", "") or "")
            engine.session.messages.append({"role": "user", "content": text})
        engine.session.messages.extend(clarification_messages(t))
        if t.assistant or t.output_attachments:
            produced = _att.describe_produced(t.output_attachments)
            atext = f"{t.assistant}\n{produced}".strip() if produced else t.assistant
            if atext:
                engine.session.messages.append({"role": "assistant", "content": atext})
    engine.session.turns = list(turns)

    if data.get("id"):
        engine.session.id = data["id"]
    if hasattr(engine, "_expected_rewrite"):
        engine._expected_rewrite = "resume"
        engine._prefix_shape_loaded = False
    if turns and hasattr(engine, "_last_relay_peer"):
        from alpi.session import relay_peer_from_host_context
        engine._last_relay_peer = relay_peer_from_host_context(
            getattr(turns[-1], "host_context", "") or "",
        )
    engine.session.connection_id = str(data.get("connection_id") or "host")
    engine.session.device_id = str(data.get("device_id") or "")
    engine.session.variables = dict(data.get("variables") or {})
    engine.session.input_tokens = int(data.get("input_tokens", 0))
    engine.session.cached_input_tokens = int(data.get("cached_input_tokens", 0))
    engine.session.cache_measured_input_tokens = int(
        data.get("cache_measured_input_tokens", 0),
    )
    engine.session.output_tokens = int(data.get("output_tokens", 0))
    engine.session.cost_usd = float(data.get("cost_usd", 0.0))
    saved_ctx = int(data.get("last_ctx_tokens", 0))
    if saved_ctx:
        engine.session.last_ctx_tokens = saved_ctx
    else:
        total_chars = sum(len(m.get("content", "") or "") for m in engine.session.messages)
        engine.session.last_ctx_tokens = max(1, total_chars // 4)
    return True


THREAD_TURNS = 20


def _resume_once(
    engine: Engine, h: Path, *,
    session_id: str | None = None,
    continue_last: bool = False,
    thread: str | None = None,
) -> None:
    if thread:
        if not _SAFE_SESSION_ID.match(thread) or not thread.startswith("job-"):
            raise click.ClickException(f"invalid thread id: {thread}")
        path = h / "sessions" / f"{thread}.json"
        if path.exists():
            _hydrate_from_path(engine, path, last_turns=THREAD_TURNS)
        engine.session.id = thread
    elif session_id:
        if not _continue_specific_session(engine, h, session_id):
            raise click.ClickException(f"session not found: {session_id}")
    elif continue_last:
        _continue_last_session(engine, h, None)


def _run_once(
    h: Path,
    user_text: str,
    emit_events: bool = False,
    persist: bool = True,
    attach: tuple[str, ...] = (),
    session_id: str | None = None,
    continue_last: bool = False,
    thread: str | None = None,
    variables: dict[str, Any] | None = None,
) -> None:
    from alpi import authority
    with authority.apply(authority.from_environ()):
        _run_once_with_authority(
            h, user_text, emit_events, persist, attach, session_id, continue_last, thread, variables,
        )


def _run_once_with_authority(
    h: Path,
    user_text: str,
    emit_events: bool,
    persist: bool,
    attach: tuple[str, ...],
    session_id: str | None,
    continue_last: bool,
    thread: str | None = None,
    variables: dict[str, Any] | None = None,
) -> None:
    import json

    from alpi.engine import Engine

    _bootstrap(h)
    cfg = config.load(h)
    engine = Engine(home=h, cfg=cfg)

    attachments = (
        [{"path": str(Path(p).expanduser().resolve()), "name": Path(p).name} for p in attach]
        or None
    )

    _resume_once(
        engine, h, session_id=session_id, continue_last=continue_last, thread=thread,
    )
    from alpi import variables as variables_mod
    try:
        variables_mod.bind(engine.session, variables, inherit=True)
    except variables_mod.VariablesError as exc:
        raise click.ClickException(str(exc)) from None

    from alpi.alp import mention as alp_mention
    parsed = (
        None
        if os.environ.get("ALPI_WORKGROUP_DISPATCH")
        else alp_mention.parse(user_text, home=h)
    )
    if parsed is not None:
        import asyncio as _aio
        import time as _t
        from alpi.tool_hints import arg_hint as _arg_hint
        from alpi.session import ToolLog as _ToolLog
        started = _t.time()
        if emit_events:
            sys.stdout.write(json.dumps({
                "kind": "tool_start",
                "name": "peer",
                "preview": _arg_hint("peer", {
                    "peer_id": parsed.peer_id, "prompt": parsed.prompt,
                }),
            }) + "\n")
            sys.stdout.flush()
        result = _aio.run(alp_mention.execute(
            h, parsed.peer_id, parsed.prompt, source_session=engine.session.id,
        ))
        reply = (
            alp_mention.annotate_reply(
                result.reply, parsed.peer_id, history_shared=result.history_shared,
            )
            if result.ok else f"[error] {result.error}"
        )
        if emit_events:
            payload = {
                "kind": "tool_end", "name": "peer", "ok": result.ok,
            }
            if getattr(result, "transient", False):
                payload["transient"] = True
            sys.stdout.write(json.dumps(payload) + "\n")
            sys.stdout.flush()
        engine.session.messages.append({"role": "user", "content": user_text})
        engine.session.messages.append({"role": "assistant", "content": reply})
        engine.session.log_turn(
            user=user_text, assistant=reply,
            tools=[_ToolLog(
                at=started, name="peer",
                args={"peer_id": parsed.peer_id, "prompt": parsed.prompt},
                result=reply, ok=result.ok, duration_s=_t.time() - started,
            )],
            started_at=started,
        )
        if persist:
            try:
                engine.save_session()
            except Exception:  # noqa: BLE001
                pass
        if emit_events:
            sys.stdout.write(json.dumps({"kind": "reply", "text": reply}) + "\n")
        else:
            sys.stdout.write(reply + "\n")
        sys.stdout.flush()
        if not result.ok and not emit_events:
            sys.exit(ONCE_FAILED_EXIT)
        return

    parts: list[str] = []
    failures: list[str] = []
    produced: list[dict] = []

    from alpi.tool_hints import arg_hint

    last_model_state_at = [0.0]

    def _emit_event_line(ev: AgentEvent) -> None:
        if ev.kind == "tool_start":
            payload = {
                "kind": "tool_start",
                "name": ev.name,
                "preview": arg_hint(ev.name, ev.args or {}),
            }
            if ev.name == "notify":
                args = ev.args or {}
                payload["args"] = {
                    k: args[k] for k in (
                        "text", "title", "type", "channel",
                    ) if k in args
                }
        elif ev.kind == "tool_end":
            payload = {"kind": "tool_end", "name": ev.name, "ok": ev.ok}
            if ev.transient:
                payload["transient"] = True
            if ev.name == "workgroup_post":
                payload["wg_id"] = str((ev.args or {}).get("wg_id") or "")
        elif ev.kind == "tool_state":
            # Mid-tool progress = sign-of-life for the daemon idle-turn timeout (a long tool ≠ a hung one).
            payload = {"kind": "tool_state", "name": ev.name}
        elif ev.kind in ("reasoning_delta", "assistant_delta", "model_state"):
            now = time.monotonic()
            if now - last_model_state_at[0] < 10.0:
                return
            last_model_state_at[0] = now
            payload = {"kind": "model_state"}
        elif ev.kind == "error":
            payload = {
                "kind": "error", "text": ev.text,
                "transient": ev.transient,
                **({"code": ev.code, "detail": ev.detail} if ev.code else {}),
            }
        elif ev.kind == "interrupted":
            payload = {"kind": "interrupted"}
        else:
            return
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def sink(ev: AgentEvent) -> None:
        if emit_events:
            _emit_event_line(ev)
        if ev.kind == "assistant_done" and ev.final:
            if ev.attachments:
                produced.extend(ev.attachments)
            if ev.text.strip():
                parts.append(ev.text)
        elif ev.kind == "error" and not emit_events:
            failures.append(f"[error] {ev.text}" + (f" ({ev.detail})" if ev.detail else ""))
            parts.append(failures[-1])

    import signal as _signal

    def _on_sigint(_signum, _frame):
        engine.request_interrupt("cli-sigint")

    prev_handler = _signal.signal(_signal.SIGINT, _on_sigint)
    from alpi.tools import _clarification as _clar
    from alpi.tui.clarification_inline import inline_handler as _inline_clarify
    prev_clarify = _clar.get_handler()
    _clar.set_handler(_inline_clarify)
    from alpi import parked as _parked
    if _parked.scheduled_context() is not None:
        from alpi.tools import _approval as _appr
        _appr.set_prompt_callback(_parked.approval_callback)
    try:
        extra = {"attachments": attachments} if attachments else {}
        engine.run_turn(user_text, emit=sink, persist_inflight=persist, **extra)
    finally:
        _signal.signal(_signal.SIGINT, prev_handler)
        _clar.set_handler(prev_clarify)
    park_session = (os.environ.get("ALPI_PARK_SESSION") or "").strip()
    if not persist and park_session and _parked.filed_here() and _SAFE_SESSION_ID.match(park_session):
        engine.session.id = park_session
        persist = True
    if persist:
        try:
            engine.save_session()
        except Exception:  # noqa: BLE001
            pass

    final = "\n\n".join(parts).strip()
    if emit_events:
        import json as _json

        payload = {"kind": "reply", "text": final}
        if produced:
            payload["attachments"] = produced
        sys.stdout.write(_json.dumps(payload, ensure_ascii=False) + "\n")
    else:
        from alpi.attachments import render_output_attachments
        listing = render_output_attachments(produced)
        out = "\n\n".join(x for x in (final, listing) if x)
        sys.stdout.write(out + "\n")
    sys.stdout.flush()
    if failures and len(failures) == len(parts):
        sys.exit(ONCE_FAILED_EXIT)


# Only without --emit-events: the scheduler and the workgroup dispatcher read the error event and expect status 0.
ONCE_FAILED_EXIT = 1


async def _open_host_socket() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    from alpi.tui import host_client

    return await asyncio.open_unix_connection(str(host_client.socket_path()), limit=host_client.READ_LIMIT)


async def _host_chat_delegate(
    profile: str,
    connection_id: str,
    text: str,
    *,
    attachments: list[dict[str, str]] | None = None,
    session_id: str | None = None,
    emit_events: bool = False,
    variables: dict[str, Any] | None = None,
) -> tuple[str, list[dict]]:
    import json
    import uuid

    reader, writer = await _open_host_socket()
    request_id = f"cli-chat-{uuid.uuid4().hex}"
    params: dict[str, Any] = {
        "profile": profile,
        "connection_id": connection_id,
        "text": text,
        "request_id": request_id,
    }
    if attachments:
        params["attachments"] = attachments
    if session_id:
        params["session_id"] = session_id
    if variables:
        params["variables"] = variables
    writer.write((json.dumps({
        "id": request_id,
        "method": "host.chat.delegate",
        "params": params,
    }) + "\n").encode())
    await writer.drain()

    final = ""
    produced: list[dict] = []
    errors: list[str] = []
    last_model_state_at = 0.0
    finished = False
    started = False
    try:
        while True:
            raw = await reader.readline()
            if not raw:
                break
            frame = json.loads(raw.decode())
            rpc_error = frame.get("error")
            if isinstance(rpc_error, dict):
                detail = (rpc_error.get("data") or {}).get("detail")
                raise RuntimeError(str(detail or rpc_error.get("message") or "delegated chat failed"))
            event = str(frame.get("event") or "")
            if event == "reply":
                final = str(frame.get("text") or "")
                produced = list(frame.get("attachments") or [])
            elif event == "error":
                errors.append(str(frame.get("text") or "delegated chat failed"))
                if frame.get("code") == "save_failed" and not emit_events:
                    click.echo(errors[-1], err=True)
            elif event not in ("done", "preparing", "heartbeat"):
                started = True
            if emit_events:
                payload: dict[str, Any] | None = None
                if event == "tool_start":
                    payload = {
                        "kind": "tool_start",
                        "name": frame.get("name"),
                        "preview": frame.get("preview"),
                    }
                elif event == "tool_end":
                    payload = {"kind": "tool_end", "name": frame.get("name"), "ok": frame.get("ok")}
                elif event == "tool_state":
                    payload = {"kind": "tool_state", "name": frame.get("name")}
                elif event in ("reasoning_delta", "assistant_delta", "routing"):
                    now = time.monotonic()
                    if now - last_model_state_at >= 10.0:
                        last_model_state_at = now
                        payload = {"kind": "model_state"}
                elif event in ("interrupted", "error"):
                    payload = {"kind": event, **({"text": frame.get("text")} if event == "error" else {})}
                if payload is not None:
                    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
            if event == "done":
                finished = True
                break
    finally:
        writer.close()
        await writer.wait_closed()
    if not finished:
        cut = "the daemon closed the connection before the turn finished; its outcome is unknown"
        # A refusal (busy or unknown session) is one error frame and no `done`; an error after turn frames is a turn that was cut.
        if errors:
            raise RuntimeError("; ".join(errors) if not started else "; ".join([*errors, cut]))
        raise RuntimeError(cut)
    failed = not final and bool(errors)
    if failed:
        final = "\n\n".join(f"[error] {error}" for error in errors)
    return final, produced, failed


def _run_once_delegated(
    profile: str,
    connection_id: str,
    user_text: str,
    *,
    emit_events: bool = False,
    attach: tuple[str, ...] = (),
    session_id: str | None = None,
    variables: dict[str, Any] | None = None,
) -> None:
    attachments = (
        [{"path": str(Path(p).expanduser().resolve()), "name": Path(p).name} for p in attach]
        or None
    )
    try:
        final, produced, failed = asyncio.run(_host_chat_delegate(
            profile,
            connection_id,
            user_text,
            attachments=attachments,
            session_id=session_id,
            emit_events=emit_events,
            variables=variables,
        ))
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(f"delegated chat failed: {exc}") from None
    if emit_events:
        import json as json_mod

        payload = {"kind": "reply", "text": final}
        if produced:
            payload["attachments"] = produced
        click.echo(json_mod.dumps(payload, ensure_ascii=False))
        return
    from alpi.attachments import render_output_attachments
    listing = render_output_attachments(produced)
    click.echo("\n\n".join(x for x in (final, listing) if x))
    if failed:
        sys.exit(ONCE_FAILED_EXIT)


class _OrderedGroup(click.Group):
    """List subcommands in _ORDER (user-frequency) instead of Click's default alphabetical."""

    _ORDER = [
        "chat",
        "setup",
        "doctor",
        "audit",
        "audit-log",
        "update",
        "diff",
        "logs",
        "runs",
        "profile",
        "peers",
        "alp",
        "email",
        "schedule",
        "release",
    ]

    def list_commands(self, ctx: click.Context) -> list[str]:
        known = [c for c in self._ORDER if c in self.commands]
        extra = sorted(c for c in self.commands if c not in self._ORDER)
        return known + extra


@click.group(
    cls=_OrderedGroup,
    invoke_without_command=True,
    context_settings={"max_content_width": 100, "help_option_names": ["-h", "--help"]},
)
@click.option("-p", "--profile", default=None, help="Profile to use (default: default).")
@click.option(
    "-c", "--continue", "continue_last", is_flag=True, help="Resume from the last session."
)
@click.version_option(__version__, prog_name="alpi")
@click.pass_context
def main(ctx: click.Context, profile: str | None, continue_last: bool) -> None:
    """alpi — a slim personal AI agent."""
    ctx.ensure_object(dict)
    try:
        h = home.get_home(profile)
    except home.InvalidProfileName as e:
        raise click.BadParameter(str(e), param_hint="-p / --profile")
    ctx.obj["home"] = h
    ctx.obj["profile"] = profile or "default"
    ctx.obj["continue_last"] = continue_last
    # ALPI_PROFILE env var is the source of truth for downstream get_home() calls; without it tools silently write to the default profile.
    if profile:
        os.environ["ALPI_PROFILE"] = profile
    # No thread may start before `daemon start`: PID 1 forks it, and serve_all must import litellm with no other thread alive.
    if ctx.invoked_subcommand not in ("update", "daemon"):
        from alpi import updater
        updater.trigger_background_check_if_enabled()
    _bootstrap(h)
    if ctx.invoked_subcommand is None:
        resume = continue_last
        if not resume:
            try:
                cfg = config.load(h)
                resume = bool((cfg.tui or {}).get("auto_resume"))
            except Exception:  # noqa: BLE001
                pass
        _run_chat(h, continue_last=resume)


@main.command("ctx")
@click.argument("model")
@click.pass_context
def cmd_ctx(ctx: click.Context, model: str) -> None:
    """Print the context window (tokens) for model under this profile."""
    from alpi import ctx_window

    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    click.echo(ctx_window.resolve(h, cfg, model))


@main.command("transcribe")
@click.argument("audio", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--language", default="", help="ISO code to force a language (default: detect).")
@click.pass_context
def transcribe_cmd(ctx: click.Context, audio: Path, language: str) -> None:
    """Transcribe AUDIO with this profile's speech model, as the apps' composer mic does."""
    from alpi.host import transcribe as transcribe_mod

    ok, reason = transcribe_mod.available()
    if not ok:
        raise click.ClickException(f"transcription unavailable: {reason}")
    if audio.stat().st_size > transcribe_mod.MAX_AUDIO_BYTES:
        raise click.ClickException(f"audio exceeds the {transcribe_mod.MAX_AUDIO_BYTES}-byte cap")
    try:
        out = transcribe_mod.transcribe_file(ctx.obj["home"], audio, language)
    except RuntimeError as e:
        raise click.ClickException(f"transcription failed: {e}") from e
    click.echo(out["text"])


@main.group("runs")
def runs_group() -> None:
    """Inspect and cancel durable agent runs."""


@runs_group.command("list")
@click.option("-n", "limit", default=20, show_default=True, type=click.IntRange(1, 200))
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_context
def runs_list(ctx: click.Context, limit: int, as_json: bool) -> None:
    """List recent runs."""
    import json as json_mod
    from datetime import datetime
    from alpi import runs as runs_mod

    rows = runs_mod.list_runs(ctx.obj["home"], limit=limit)
    if as_json:
        click.echo(json_mod.dumps(rows, indent=2))
        return
    if not rows:
        click.echo("no runs")
        return
    for row in rows:
        ts = datetime.fromtimestamp(float(row.get("started_at") or 0)).strftime("%m-%d %H:%M")
        click.echo(
            f"{ts}  {row.get('status', 'running'):<11} {row['id']}  "
            f"{row.get('source', 'user')} · {row.get('model') or '-'}"
        )


@runs_group.command("show")
@click.argument("run_id")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_context
def runs_show(ctx: click.Context, run_id: str, as_json: bool) -> None:
    """Show one run journal."""
    import json as json_mod
    from alpi import runs as runs_mod

    try:
        payload = {"run": runs_mod.summary(ctx.obj["home"], run_id), **runs_mod.read(ctx.obj["home"], run_id)}
    except (FileNotFoundError, ValueError):
        raise click.ClickException(f"run not found: {run_id}") from None
    if as_json:
        click.echo(json_mod.dumps(payload, indent=2))
        return
    row = payload["run"]
    click.echo(f"{row['id']} · {row['status']} · {row.get('model') or '-'}")
    for event in payload["events"]:
        click.echo(f"{event['seq']:>4}  {event['kind']}  {json_mod.dumps(event.get('data') or {}, ensure_ascii=False)}")


async def _host_run_cancel(profile: str, run_id: str) -> bool:
    import json as json_mod

    reader, writer = await _open_host_socket()
    try:
        request = {
            "id": "cli-runs-cancel", "method": "host.run.cancel",
            "params": {"profile": profile, "id": run_id},
        }
        writer.write((json_mod.dumps(request) + "\n").encode())
        await writer.drain()
        response = json_mod.loads((await reader.readline()).decode())
        return bool((response.get("result") or {}).get("cancelled"))
    finally:
        writer.close()
        await writer.wait_closed()


@runs_group.command("cancel")
@click.argument("run_id")
@click.pass_context
def runs_cancel(ctx: click.Context, run_id: str) -> None:
    """Request cancellation of an active run."""
    try:
        cancelled = asyncio.run(_host_run_cancel(ctx.obj["profile"], run_id))
    except (OSError, ValueError) as exc:
        raise click.ClickException(f"host unavailable: {exc}") from None
    if not cancelled:
        raise click.ClickException("run is not active or not owned by this connection")
    click.echo(f"cancellation requested for {run_id}")


def follow_line(frame: dict[str, Any]) -> str | None:
    event = str(frame.get("event") or "")
    if event == "tool_start":
        preview = str(frame.get("preview") or "").strip()
        return f"→ {frame.get('name')}" + (f" {preview}" if preview else "")
    if event == "tool_end":
        took = frame.get("duration_s")
        mark = "✓" if frame.get("ok") else "✗"
        return f"{mark} {frame.get('name')}" + (f" · {took}s" if isinstance(took, (int, float)) else "")
    if event == "reply":
        return str(frame.get("text") or "") or None
    if event == "error":
        return f"error: {frame.get('text') or 'turn failed'}"
    if event == "interrupted":
        return "interrupted"
    return None


async def _host_chat_follow(profile: str, session_id: str, write) -> bool:  # noqa: ANN001
    import json as json_mod

    reader, writer = await _open_host_socket()
    started = False
    answer = ""
    try:
        writer.write((json_mod.dumps({
            "id": "cli-follow", "method": "host.chat.follow",
            "params": {"profile": profile, "session_id": session_id},
        }) + "\n").encode())
        await writer.drain()
        while True:
            raw = await reader.readline()
            if not raw:
                return started
            frame = json_mod.loads(raw.decode())
            rpc_error = frame.get("error")
            if isinstance(rpc_error, dict):
                if rpc_error.get("code") == -32601:
                    raise RuntimeError("the running daemon is older than this command; restart it")
                detail = (rpc_error.get("data") or {}).get("detail")
                raise RuntimeError(str(detail or rpc_error.get("message") or "follow failed"))
            event = frame.get("event")
            if event == "follow_start":
                started = True
            elif event == "assistant_delta":
                answer += str(frame.get("text") or "")
            elif event in ("tool_start", "tool_calls_pending"):
                answer = ""
            elif event == "reply":
                stored = str(frame.get("text") or "")
                if stored.endswith("…") and answer.strip().startswith(stored[:-1]):
                    frame = {**frame, "text": answer.strip()}
            line = follow_line(frame)
            if line is not None:
                write(line)
            if event in ("done", "follow_end"):
                return started
    finally:
        writer.close()
        await writer.wait_closed()


@runs_group.command("follow")
@click.argument("session_id")
@click.pass_context
def runs_follow(ctx: click.Context, session_id: str) -> None:
    """Follow the turn a session is running: its steps as they happen, then the reply."""
    try:
        started = asyncio.run(_host_chat_follow(ctx.obj["profile"], session_id, click.echo))
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from None
    except (OSError, ValueError) as exc:
        raise click.ClickException(f"host unavailable: {exc}") from None
    if not started:
        click.echo("no turn is running in that session")


async def _host_activity() -> dict[str, Any]:
    import json as json_mod

    reader, writer = await _open_host_socket()
    try:
        request = {"id": "cli-activity", "method": "host.activity.list", "params": {}}
        writer.write((json_mod.dumps(request) + "\n").encode())
        await writer.drain()
        response = json_mod.loads((await reader.readline()).decode())
    finally:
        writer.close()
        await writer.wait_closed()
    error = response.get("error")
    if isinstance(error, dict):
        raise click.ClickException(str(error.get("message") or "host.activity.list failed"))
    return response.get("result") or {}


def _ago(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def _epoch(value: Any) -> float | None:
    from datetime import datetime

    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _activity_lines(data: dict[str, Any], now: float) -> list[str]:
    needs = data.get("needs_you") or []
    running = data.get("running") or []
    scheduled = data.get("scheduled") or []
    lines = [f"Needs you · {len(needs)}"]
    for row in needs:
        age = _epoch(row.get("ts"))
        when = _ago(now - age) + " ago" if age else "-"
        if row.get("parked") and age and isinstance(row.get("timeout_s"), (int, float)):
            from alpi import parked
            when = f"{row.get('job_title') or 'a scheduled job'} waits until {parked.waits_until(age + float(row['timeout_s']), now)}"
        lines.append(f"  {row.get('kind', '?'):<13} {row.get('profile') or '-':<12} {row.get('title') or ''}  ({when})")
    from alpi import attention

    failed = attention.failed_jobs(data)
    lines.append(f"To fix · {len(failed)}")
    for row in failed:
        at, nxt = _epoch(row.get("last_run_at")), _epoch(row.get("next_fire"))
        lines.append(f"  {row.get('profile') or '-':<12} {row.get('title') or row.get('job_id')}  failed" + (f" {_ago(now - at)} ago" if at else "") + (f"  next in {_ago(nxt - now)}" if nxt and nxt > now else ""))
    lines.append(f"Running · {len(running)}")
    for row in running:
        if row.get("kind") == "workgroup":
            detail = (
                f"{row.get('pipeline') or '-'} · {row.get('phase') or '-'} "
                f"{row.get('phases_done', 0)}/{row.get('phases_total', 0)}"
            )
            lines.append(f"  {'workgroup':<13} {row.get('profile') or '-':<12} {row.get('name') or row.get('workgroup_id')}  {detail}")
            continue
        started = _epoch(row.get("started_at"))
        lines.append(
            f"  {row.get('source') or 'turn':<13} {row.get('profile') or '-':<12} "
            f"{row.get('title') or row.get('session_id') or '-'}  ({_ago(now - started) if started else '-'})"
        )
    scheduled = [row for row in scheduled if row not in failed and row.get("status") not in ("failed", "done")]
    lines.append(f"Scheduled · {len(scheduled)}")
    for row in scheduled:
        nxt = _epoch(row.get("next_fire"))
        when = "not scheduled" if nxt is None else "now" if nxt <= now else f"in {_ago(nxt - now)}"
        last = row.get("last_run_status")
        lines.append(
            f"  {row.get('profile') or '-':<12} {row.get('title') or row.get('job_id')}  {when}"
            + (f"  last run: {last}" if last else "")
        )
    return lines


@main.command("activity")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def activity_cmd(as_json: bool) -> None:
    """Show what needs you, what to fix, what is running and what is scheduled, across profiles."""
    import json as json_mod

    try:
        data = asyncio.run(_host_activity())
    except OSError as exc:
        raise click.ClickException(f"daemon not running (host.sock unreachable: {exc})") from None
    except ValueError as exc:
        raise click.ClickException(f"invalid response from the daemon: {exc}") from None
    if as_json:
        click.echo(json_mod.dumps(data, indent=2, ensure_ascii=False))
        return
    for line in _activity_lines(data, time.time()):
        click.echo(line)


@main.command()
@click.option(
    "--once", "input_text", default=None, help="Run one turn and print the reply to stdout."
)
@click.option("--emit-events", is_flag=True, default=False, hidden=True)
@click.option("--no-save", is_flag=True, default=False, hidden=True)
@click.option("--thread", "thread", default=None, hidden=True)
@click.option(
    "-c", "--continue", "continue_last", is_flag=True, help="Resume from the last session."
)
@click.option(
    "--attach", "attach", multiple=True, type=click.Path(exists=True, dir_okay=False),
    help="Attach a file to the --once turn (repeatable). Images/PDFs/text the model can read.",
)
@click.option(
    "--session", "session", default=None,
    help="With --once, resume a specific session id (robust under concurrency; --continue resumes the last).",
)
@click.option(
    "--connection-id", default=None,
    help="Run through the local daemon and assign the new chat to this paired connection.",
)
@click.option(
    "--var", "var", multiple=True, metavar="NAME=VALUE",
    help="With --once, a variable the skills of this chat can read (repeatable; a repeated name makes a list).",
)
@click.pass_context
def chat(
    ctx: click.Context,
    input_text: str | None,
    emit_events: bool,
    no_save: bool,
    thread: str | None,
    continue_last: bool,
    session: str | None,
    attach: tuple[str, ...],
    connection_id: str | None,
    var: tuple[str, ...],
) -> None:
    """Launch the TUI, or run one turn with --once "text"."""
    h: Path = ctx.obj["home"]
    resume_last = continue_last or bool(ctx.obj.get("continue_last"))
    from alpi import variables as variables_mod
    try:
        variables = variables_mod.from_pairs(var) if var else None
    except variables_mod.VariablesError as exc:
        raise click.UsageError(str(exc)) from None
    if variables and input_text is None and not attach:
        raise click.UsageError("--var requires --once")
    if input_text is not None or attach:
        if connection_id:
            if resume_last:
                raise click.UsageError("--connection-id requires --session instead of --continue")
            if no_save:
                raise click.UsageError("--connection-id cannot be combined with --no-save")
            _run_once_delegated(
                ctx.obj["profile"],
                connection_id,
                input_text or "",
                emit_events=emit_events,
                attach=attach,
                session_id=session,
                variables=variables,
            )
            return
        _run_once(
            h,
            input_text or "",
            emit_events=emit_events,
            persist=not no_save,
            attach=attach,
            session_id=session,
            continue_last=resume_last,
            thread=thread,
            variables=variables,
        )
    else:
        _run_chat(h, continue_last=resume_last)


@main.command("diff")
@click.option(
    "--since",
    default="24h",
    show_default=True,
    help="Cutoff: ``Nh``/``Nd``/``Nm``/``Nw`` or an ISO-8601 timestamp.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the raw report dict as JSON.")
@click.pass_context
def cmd_diff(ctx: click.Context, since: str, as_json: bool) -> None:
    """List what changed in this profile since the cutoff (mtime-driven, side-effect free)."""
    from alpi import diff as diff_mod

    h: Path = ctx.obj["home"]
    profile: str = ctx.obj["profile"]
    try:
        cutoff = diff_mod.parse_since(since)
    except ValueError as e:
        raise click.UsageError(str(e)) from None
    report = diff_mod.compute(h, cutoff)
    if as_json:
        import json as _json
        click.echo(_json.dumps(report, indent=2, sort_keys=True))
        return
    click.echo(diff_mod.render(report, profile=profile))


@main.command("backup")
@click.option(
    "--out", "out_path", type=click.Path(dir_okay=False, path_type=Path), default=None,
    help="Output file. Defaults to ``./alpi.<YYYY-MM-DD>.alpi-backup``.",
)
@click.option(
    "--passphrase-stdin", is_flag=True, default=False,
    help="Read the passphrase from stdin instead of prompting (one line, no echo).",
)
@click.option(
    "--force", is_flag=True, default=False,
    help="Overwrite ``--out`` if it already exists.",
)
@click.pass_context
def cmd_backup(
    ctx: click.Context, out_path: Path | None, passphrase_stdin: bool, force: bool,
) -> None:
    """Encrypt the whole alpi home into a single passphrase-protected file (Scrypt-derived key, whole-home)."""
    from alpi import backup as backup_mod

    root: Path = home.alpi_root()
    if out_path is None:
        out_path = Path.cwd() / backup_mod.default_filename()
    if out_path.exists():
        if not force:
            raise click.UsageError(
                f"{out_path} already exists; pass --force to overwrite."
            )
        out_path.unlink()

    try:
        pv = backup_mod.preview(root)
    except backup_mod.BackupError as e:
        raise click.ClickException(str(e)) from None
    click.echo(f"preview:  {pv.home}")
    click.echo(f"  files:    {pv.total_files}")
    click.echo(f"  size:     {home.format_bytes(pv.total_size)}")
    all_entries = pv.default_entries + pv.profile_entries
    name_width = max((len(e.name) for e in all_entries), default=0)
    if pv.default_entries:
        click.echo("  default:")
        for e in pv.default_entries:
            click.echo(
                f"    {e.name:<{name_width}}  "
                f"{home.format_bytes(e.size):>9}  "
                f"({e.file_count} files)"
            )
    if pv.profile_entries:
        click.echo(f"  profiles ({len(pv.profile_entries)}):")
        for e in pv.profile_entries:
            click.echo(
                f"    {e.name:<{name_width}}  "
                f"{home.format_bytes(e.size):>9}  "
                f"({e.file_count} files)"
            )
    if pv.largest_files:
        click.echo("  largest files:")
        fwidth = max(len(f.path) for f in pv.largest_files)
        for f in pv.largest_files:
            click.echo(
                f"    {f.path:<{fwidth}}  {home.format_bytes(f.size):>9}"
            )

    if passphrase_stdin:
        passphrase = sys.stdin.readline().rstrip("\n")
    else:
        passphrase = click.prompt(
            "Passphrase", hide_input=True, confirmation_prompt=True,
        )
    if not passphrase:
        raise click.UsageError("passphrase must not be empty")

    try:
        info = backup_mod.create_backup(root, out_path, passphrase)
    except backup_mod.BackupError as e:
        raise click.ClickException(str(e)) from None

    click.echo(
        f"backup: {info.path}\n"
        f"  files:      {info.file_count}\n"
        f"  plaintext:  {home.format_bytes(info.plaintext_bytes)}\n"
        f"  archive:    {home.format_bytes(info.archive_bytes)}"
    )


@main.command("restore")
@click.argument("archive", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--passphrase-stdin", is_flag=True, default=False,
    help="Read the passphrase from stdin instead of prompting.",
)
@click.option(
    "--force", is_flag=True, default=False,
    help="Wipe the target alpi home before extracting (only after the archive's AEAD tag verifies).",
)
@click.pass_context
def cmd_restore(
    ctx: click.Context, archive: Path, passphrase_stdin: bool, force: bool,
) -> None:
    """Decrypt an alpi backup into ~/.alpi/; refuses to overwrite a non-empty home without --force."""
    from alpi import backup as backup_mod

    root: Path = home.alpi_root()
    try:
        header = backup_mod.inspect(archive)
    except backup_mod.BackupError as e:
        raise click.ClickException(str(e)) from None

    click.echo(
        f"archive:  {archive}\n"
        f"  created:  {header.get('created_at', '?')}\n"
        f"  files:    {header.get('file_count', '?')}\n"
        f"target:   {root}"
    )

    if passphrase_stdin:
        passphrase = sys.stdin.readline().rstrip("\n")
    else:
        passphrase = click.prompt("Passphrase", hide_input=True)
    if not passphrase:
        raise click.UsageError("passphrase must not be empty")

    try:
        info = backup_mod.restore_backup(archive, root, passphrase, force=force)
    except backup_mod.BackupError as e:
        raise click.ClickException(str(e)) from None

    click.echo(
        f"restored: {info.target}\n"
        f"  files:    {info.file_count}\n"
        f"  created:  {info.created_at}"
    )


def _require_workspace(h: Path) -> None:
    cfg = config.load(h)
    wp = cfg.workspace_path
    if wp is None:
        raise click.UsageError(
            "No workspace configured for this profile. "
            "Run `alpi setup` and pick a workspace, or set "
            f"`workspace:` in {cfg.config_path} before starting the daemon."
        )
    if not wp.exists():
        raise click.UsageError(
            f"Workspace {wp} does not exist. "
            "Create the directory or edit `workspace:` in "
            f"{cfg.config_path}."
        )


@main.group("chatgpt")
def chatgpt_group() -> None:
    """Use a ChatGPT plan for this profile's model requests (Sign in with ChatGPT)."""


@chatgpt_group.command("login")
@click.option("--no-browser", is_flag=True, help="Print the sign-in address instead of opening a browser.")
@click.option("--paste", is_flag=True, help="For a machine without a browser: open the address anywhere, then paste the address it ends on.")
@click.pass_context
def chatgpt_login(ctx: click.Context, no_browser: bool, paste: bool) -> None:
    """Continue with ChatGPT: sign in from this machine's browser and save the credential for this profile."""
    from alpi import model_selector
    from alpi.providers import chatgpt

    if paste:
        attempt = chatgpt.begin(ctx.obj["home"], chatgpt.CALLBACK_PORT)
        click.echo("Open this address in a browser on any device and sign in:")
        click.echo(attempt.shown_url)
        click.echo("The browser ends on a page that does not load (http://127.0.0.1:…/auth/callback?…). That is expected.")
        answer = click.prompt("Paste the whole address it ended on", hide_input=False)
        try:
            chatgpt.finish(ctx.obj["home"], attempt, chatgpt.pasted_callback(answer))
        except chatgpt.PlanError as exc:
            raise click.ClickException(str(exc)) from exc
    elif not model_selector.sign_in_with_chatgpt(ctx.obj["home"], open_browser=not no_browser):
        raise SystemExit(1)
    model = chatgpt.give_a_model(ctx.obj["home"])
    if model:
        click.echo(f"model set to {model}")
    _chatgpt_status(ctx.obj["home"])


@chatgpt_group.command("status")
@click.option("--refresh", is_flag=True, help="Ask ChatGPT for the account's current model list.")
@click.pass_context
def chatgpt_status(ctx: click.Context, refresh: bool) -> None:
    """Show the saved ChatGPT sign-in and the models its plan offers."""
    from alpi.providers import chatgpt

    if refresh:
        try:
            rows = chatgpt.refresh_models(ctx.obj["home"])
        except chatgpt.PlanError as exc:
            raise click.ClickException(str(exc)) from exc
        if not rows:
            click.echo("ChatGPT did not return a model list; showing the last one saved.")
    _chatgpt_status(ctx.obj["home"])


@chatgpt_group.command("logout")
@click.option("--forget", is_flag=True, help="Also delete the registration, so the next sign-in registers alpi again.")
@click.pass_context
def chatgpt_logout(ctx: click.Context, forget: bool) -> None:
    """End the ChatGPT session of this profile and delete its tokens."""
    from alpi.providers import chatgpt

    if not chatgpt.load(ctx.obj["home"]):
        click.echo("not signed in")
        return
    had_session = bool(chatgpt.load(ctx.obj["home"]).get("refresh_token"))
    revoked = chatgpt.logout(ctx.obj["home"], forget=forget)
    click.echo("signed out; the tokens are deleted from this machine" if had_session else "no session was open; the registration is " + ("deleted" if forget else "kept"))
    from alpi import config as cfg_mod

    cfg = cfg_mod.load(ctx.obj["home"])
    if cfg.model.startswith(chatgpt.PREFIX + "/"):
        cfg.model = ""
        cfg_mod.save(cfg)
        click.echo("this profile's model ran on the plan and is now unset; pick one with `alpi setup`")
    if not revoked:
        click.echo(f"OpenAI did not confirm the revocation. Disconnect alpi in ChatGPT settings: {chatgpt.USAGE_URL}")


def _chatgpt_status(profile_home: Path) -> None:
    from alpi.providers import chatgpt

    record = chatgpt.load(profile_home)
    if not chatgpt.signed_in(profile_home):
        saved = f" (last account: {record['email']})" if record.get("email") else ""
        click.echo(f"not signed in{saved}. Run `alpi chatgpt login`.")
        return
    click.echo(f"Using ChatGPT plan · {record.get('email') or 'account without an email'}")
    click.echo(f"Manage usage: {chatgpt.USAGE_URL}")
    rows = chatgpt.models(profile_home)
    for row in rows:
        click.echo(f"  {chatgpt.PREFIX}/{row['slug']}  {row['display_name']}")
    if not rows:
        click.echo("  no models listed; run `alpi chatgpt status --refresh`")


@main.group()
def daemon() -> None:
    """The alpi daemon — one supervisor for every profile under ``~/.alpi``."""


def _root() -> Path:
    """Daemon commands always operate on the machine root."""
    return home._ROOT


@daemon.command("start")
def daemon_start() -> None:
    """Run the daemon in the foreground."""
    from alpi import pid1

    root = _root()
    if pid1.is_pid1():
        pid1.run(lambda: _serve_daemon(root))
    else:
        _serve_daemon(root)


def _serve_daemon(root: Path) -> None:
    from alpi import service as svc

    _bootstrap(root)
    if svc.daemon_running_pid(root) is not None:
        raise click.ClickException(
            f"daemon already running (pid {svc.daemon_running_pid(root)}). "
            "Use `alpi daemon stop` first.",
        )
    svc.serve_all(root)


@daemon.command("stop")
def daemon_stop() -> None:
    """SIGTERM the daemon."""
    from alpi import service as svc

    if not svc.stop_daemon(_root()):
        click.echo("daemon is not running")
        return
    click.echo("daemon stopped")


@daemon.command("restart")
def daemon_restart() -> None:
    """Stop the daemon and let the supervisor respawn it."""
    from alpi import service as svc
    import subprocess
    import shutil

    root = _root()
    if svc.daemon_running_pid(root) is None:
        click.echo("daemon is not running")
        return
    respawning = svc.restart_daemon(root)
    if svc.daemon_installed():
        if respawning:
            click.echo("daemon stopped — supervisor will respawn it shortly")
        else:
            raise click.ClickException(
                "daemon stopped — systemd did not start it again; run `systemctl --user start alpi-daemon.service`"
            )
        return
    alpi_bin = shutil.which("alpi") or "alpi"
    subprocess.Popen(
        [alpi_bin, "daemon", "start"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    click.echo("daemon restarting (on-demand)")


@daemon.command("status")
@click.option("--json", "as_json", is_flag=True, help="Print the status, each daemon task's state included, as JSON.")
def daemon_status_cmd(as_json: bool) -> None:
    """Print PID, uptime, managed profiles and daemon tasks that are not running."""
    from alpi import service as svc

    info = svc.daemon_status(_root())
    if as_json:
        import json
        click.echo(json.dumps(info))
        return
    if info["running"]:
        up = info.get("uptime_seconds")
        up_s = f"  · uptime {up}s" if up is not None else ""
        click.echo(f"running  · pid {info['pid']}{up_s}")
    else:
        click.echo("not running")
    backend = info["installed_via"]
    click.echo(f"installed via {backend}" if backend else "not installed")
    profiles = info["profiles"]
    pauses = _provider_pauses() if info["running"] else {}
    click.echo(f"profiles: {len(profiles)}")
    for name in profiles:
        pause = pauses.get(name)
        if pause:
            import time as _time
            until = _time.strftime("%H:%M", _time.localtime(float(pause.get("until") or 0)))
            click.echo(f"  {name}  · provider paused until {until} ({pause.get('code')})")
        else:
            click.echo(f"  {name}")
    tasks = info.get("tasks")
    if tasks is not None:
        troubled = [t for t in tasks if t.get("state") != "running"]
        click.echo(f"tasks: {len(tasks) - len(troubled)} running")
        for row in troubled:
            line = f"  {row.get('task')}  · {row.get('state')}"
            if row.get("state") == "restarting":
                line += f" after {row.get('failures')} failure(s): {row.get('last_error')}"
            click.echo(line)


def _provider_pauses() -> dict:
    import asyncio

    from alpi.tui import host_client
    try:
        result = asyncio.run(host_client.acall("host.profile.summaries", {}))
    except Exception:  # noqa: BLE001
        return {}
    rows = result.get("profiles") if isinstance(result, dict) else None
    out: dict = {}
    for row in rows or []:
        if isinstance(row, dict) and row.get("provider_pause"):
            out[str(row.get("name"))] = row["provider_pause"]
    return out


@daemon.command("install")
def daemon_install() -> None:
    """Register the daemon with launchd / systemd."""
    from alpi import service as svc

    kind = svc.install_daemon(_root())
    click.echo(f"daemon installed via {kind}")


@daemon.command("uninstall")
def daemon_uninstall() -> None:
    """Unregister the daemon from launchd / systemd."""
    from alpi import service as svc

    if not svc.daemon_installed():
        click.echo("daemon not installed")
        return
    kind = svc.uninstall_daemon()
    click.echo(f"daemon uninstalled ({kind})")


@main.group()
def schedule() -> None:
    """Schedule operations."""


@schedule.command("list")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_context
def schedule_list(ctx: click.Context, as_json: bool) -> None:
    """List this profile's scheduled jobs with status and next fire time."""
    import json as json_mod

    from alpi.scheduler import run as scheduler_run
    from alpi.scheduler import jobs_store

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    try:
        jobs = jobs_store.read(h)
    except jobs_store.CorruptJobsFile as e:
        click.echo(f"jobs.json corrupt: {e}", err=True)
        ctx.exit(1)

    def _fire_state(job: dict) -> tuple[str, "object"]:
        return scheduler_run.job_state(job, home=h)

    def _next_fire(job: dict) -> str:
        status, nxt = _fire_state(job)
        if status in ("paused", "failed", "done"):
            return status
        if status == "due":
            return "due now"
        if status == "idle-gated":
            return f"after {job.get('after_hours')}h idle"
        if nxt is None:
            return "—"
        return nxt.astimezone().strftime("%Y-%m-%d %H:%M")

    if as_json:
        rows = []
        for j in jobs:
            status, nxt = _fire_state(j)
            rows.append({
                **j,
                **scheduler_run.describe_run_timeout(j),
                **scheduler_run.describe_tz(j),
                "status": status,
                "next_fire": nxt.isoformat() if nxt is not None else None,
            })
        click.echo(json_mod.dumps(rows, indent=2))
        return
    if not jobs:
        click.echo("no scheduled jobs — add one via chat (`schedule` tool) or the apps")
        return
    for j in jobs:
        jid = j.get("id", "?")
        kind = j.get("kind", "cron")
        when = j.get("expression") or j.get("run_at") or f"{j.get('after_hours')}h idle"
        title = j.get("title") or (j.get("prompt") or "")[:60].replace("\n", " ")
        description = j.get("description")
        flags = []
        if j.get("paused"):
            flags.append("paused")
        if j.get("notify"):
            flags.append("notify")
        if j.get("tier"):
            flags.append(f"tier:{j['tier']}")
        if j.get("no_agent"):
            flags.append("no_agent")
        if j.get("no_agent") and j.get("then"):
            flags.append("then")
        if j.get("thread"):
            flags.append("thread")
        run_timeout = scheduler_run.describe_run_timeout(j)["run_timeout"]
        if run_timeout is None:
            flags.append("timeout:invalid")
        elif j.get("timeout") is not None:
            flags.append(f"timeout:{run_timeout}s")
        if j.get("tz") is not None:
            flags.append("tz:invalid" if scheduler_run.describe_tz(j) else f"tz:{j['tz']}")
        if j.get("fire_from"):
            flags.append(f"fire_from:{j['fire_from']}")
        last = j.get("last_run_status") or "never ran"
        nxt_text = _next_fire(j)
        click.echo(f"{jid}  [{kind}] {when}  → {nxt_text if nxt_text in ('failed', 'done') else 'next ' + nxt_text}")
        click.echo(f"        {title}")
        if description:
            click.echo(f"        {description}")
        failure = f" ({j['last_run_message']})" if j.get("last_run_status") == "error" and j.get("last_run_message") else ""
        click.echo(f"        last: {last}{failure}{' · ' + ', '.join(flags) if flags else ''}")


@schedule.command("run-once")
@click.pass_context
def schedule_run_once(ctx: click.Context) -> None:
    """Run one tick in-process (manual fire, no daemon needed)."""
    from alpi.scheduler.run import tick

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    results = tick(h)
    if not results:
        click.echo("schedule: nothing due")
        return
    for jid, ok, msg in results:
        click.echo(f"  {jid}  {'OK' if ok else 'FAIL'}  {msg}")


@schedule.command("waiting")
@click.pass_context
def schedule_waiting(ctx: click.Context) -> None:
    """List what scheduled jobs asked the owner and are waiting on."""
    from alpi import parked

    h: Path = ctx.obj["home"]
    rows = parked.waiting(h)
    if not rows:
        click.echo("schedule: nothing is waiting for an answer")
        return
    for r in rows:
        left = max(0, int(float(r.get("expires_at") or 0) - time.time()))
        what = r.get("question") or r.get("command") or ""
        click.echo(f"{r['request_id']}  [{r.get('kind')}] job {r.get('job_id')}  ·  expires in {left // 3600}h{(left % 3600) // 60:02d}m")
        click.echo(f"        {what}")
        if r.get("kind") == parked.QUESTION:
            labels = " | ".join(str(c.get("label")) for c in r.get("choices") or [])
            click.echo(f"        choices: {labels}" + ("  (or your own words)" if r.get("allow_other") else ""))
        else:
            click.echo("        choices: once | always | deny")


@schedule.command("answer")
@click.argument("request_id")
@click.argument("choice")
@click.pass_context
def schedule_answer(ctx: click.Context, request_id: str, choice: str) -> None:
    """Answer what a scheduled job asked; its follow-up run starts with the answer."""
    import asyncio

    from alpi import parked
    from alpi.host import parked_rpc
    from alpi.tui import host_client

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    request = parked.load(h, request_id)
    if request is None:
        raise click.ClickException(f"no waiting request {request_id!r}; see `alpi schedule waiting`")
    kind = str(request.get("kind"))
    reply = None
    if host_client.daemon_present():
        try:
            reply = asyncio.run(host_client.acall(f"host.{kind}.respond", {"request_id": request_id, "choice": choice}))
        except (host_client.HostNotConnected, host_client.HostUnavailable):
            reply = None
    if reply is None:
        from alpi.scheduler import run as scheduler_run
        reply = parked_rpc.answer(kind, request_id, choice, follow_up=scheduler_run.run_follow_up, home=h)
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        reason = (reply or {}).get("reason") if isinstance(reply, dict) else "no reply"
        click.echo(f"FAIL  {reason}")
        ctx.exit(1)
    if reply.get("queued"):
        click.echo("OK  answer recorded; the job is busy or paused, so its follow-up run starts on a later scheduler tick")
    else:
        click.echo("OK  answer recorded; the follow-up run of the job carries it")


def _agent_shell() -> bool:
    # Advisory outside the OS sandbox: a command can unset the mark, and there the sandbox is what holds.
    return any(
        os.environ.get(name)
        for name in ("ALPI_AGENT_SHELL", "ALPI_RUN_ID", "ALPI_SCHEDULE_CHILD", "ALPI_WORKGROUP_DISPATCH")
    )


@schedule.command("tz")
@click.argument("job_id")
@click.argument("zone", required=False)
@click.pass_context
def schedule_tz(ctx: click.Context, job_id: str, zone: str | None) -> None:
    """Set the IANA time zone a job's cron or run_at follows; without ZONE (or with `local`) it goes back to the machine's."""
    from alpi.scheduler import jobs_store
    from alpi.scheduler.run import InvalidZone, set_job_tz

    if _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot change a job from the console; use the `schedule` tool, or the owner does it from a console", err=True)
        ctx.exit(1)

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    try:
        tz = set_job_tz(h, job_id, zone)
    except InvalidZone as e:
        click.echo(f"FAIL  {e}", err=True)
        ctx.exit(1)
    except KeyError:
        click.echo(f"FAIL  no job with id {job_id!r}", err=True)
        ctx.exit(1)
    except jobs_store.CorruptJobsFile as e:
        click.echo(f"jobs.json corrupt: {e}", err=True)
        ctx.exit(1)
    click.echo(f"OK  job {job_id} follows {tz or 'the time zone of this machine'}")


@schedule.command("fire-from")
@click.argument("job_id")
@click.argument("connection", required=False)
@click.pass_context
def schedule_fire_from(ctx: click.Context, job_id: str, connection: str | None) -> None:
    """Name the one connection that may fire a job with input (`host` is this machine's console); without CONNECTION the job takes no input."""
    from alpi.scheduler import jobs_store
    from alpi.scheduler.run import FireRefused, set_job_fire_from

    h: Path = ctx.obj["home"]
    if _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot open a job to outside input; the owner does it from a console", err=True)
        ctx.exit(1)
    _bootstrap(h)
    try:
        name = set_job_fire_from(h, job_id, connection)
    except FireRefused as e:
        click.echo(f"FAIL  {e}", err=True)
        ctx.exit(1)
    except KeyError:
        click.echo(f"FAIL  no job with id {job_id!r}", err=True)
        ctx.exit(1)
    except jobs_store.CorruptJobsFile as e:
        click.echo(f"jobs.json corrupt: {e}", err=True)
        ctx.exit(1)
    click.echo(f"OK  job {job_id} takes input from {name}" if name else f"OK  job {job_id} takes no input")


@schedule.command("fire")
@click.argument("job_id")
@click.option("--input", "fire_input", default=None, help="Text handed to the job as data; the job must name this console with `fire-from`.")
@click.option("--input-file", type=click.File("r"), default=None, help="Read the input from a file (`-` is stdin).")
@click.pass_context
def schedule_fire(ctx: click.Context, job_id: str, fire_input: str | None, input_file) -> None:
    """Fire one specific job ad-hoc; bypasses schedule checks but does not delete ``once`` jobs."""
    from alpi.scheduler.run import fire_from_console

    h: Path = ctx.obj["home"]
    if (fire_input is not None or input_file is not None) and _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot hand a job input from the console", err=True)
        ctx.exit(1)
    _bootstrap(h)
    if fire_input is not None and input_file is not None:
        click.echo("FAIL  give --input or --input-file, not both", err=True)
        ctx.exit(1)
    text = input_file.read() if input_file is not None else fire_input
    if text is not None and not text.strip():
        click.echo("FAIL  the input is empty", err=True)
        ctx.exit(1)
    ok, msg = fire_from_console(h, job_id, text) if text is not None else fire_from_console(h, job_id)
    click.echo(f"{'OK' if ok else 'FAIL'}  {msg}")
    if not ok:
        ctx.exit(1)


@main.group("outputs")
def outputs_group() -> None:
    """Browse the outputs inbox (notifications, cron replies, produced files)."""


@outputs_group.command("list")
@click.option("-n", "limit", default=20, show_default=True, help="Max rows.")
@click.option("--unread", is_flag=True, help="Only unread outputs.")
@click.option("--all-profiles", "all_profiles", is_flag=True, help="Merge every profile's inbox, newest first, tagged by profile.")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_context
def outputs_list(ctx: click.Context, limit: int, unread: bool, all_profiles: bool, as_json: bool) -> None:
    """List recent outputs, newest first."""
    import json as json_mod
    from datetime import datetime

    from alpi import outputs as outputs_mod

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    status = "unread" if unread else None
    if all_profiles:
        from alpi import home as home_mod

        root = home_mod.alpi_root()
        rows = []
        for name in home_mod.list_profiles(root):
            profile_home = root if name == "default" else root / "profiles" / name
            for it in outputs_mod.list_outputs(profile_home, status=status, limit=limit):
                if not it.get("profile"):
                    it["profile"] = name
                rows.append(it)
        rows.sort(key=lambda it: float(it.get("created_at") or 0.0), reverse=True)
        rows = rows[:limit]
    else:
        rows = outputs_mod.list_outputs(h, status=status, limit=limit)
    if as_json:
        click.echo(json_mod.dumps(rows, indent=2))
        return
    if not rows:
        click.echo("no outputs" + (" unread" if unread else ""))
        return
    for it in rows:
        dot = "●" if it.get("status") == "unread" else "○"
        ts = datetime.fromtimestamp(float(it.get("created_at") or 0)).strftime("%m-%d %H:%M")
        prof = f" @{it.get('profile')}" if all_profiles else ""
        title = it.get("title") or outputs_mod.message_summary(it) or (it.get("body") or "")[:60].replace("\n", " ")
        click.echo(f"{dot} {ts}  [{it.get('type', 'info')}] {it.get('id')}{prof}  {title}")


@outputs_group.command("show")
@click.argument("output_id")
@click.pass_context
def outputs_show(ctx: click.Context, output_id: str) -> None:
    """Print one output in full and mark it read."""
    from datetime import datetime

    from alpi import charts, outputs as outputs_mod

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    it = outputs_mod.read(h, output_id)
    if it is None:
        click.echo(f"no output with id {output_id!r}", err=True)
        ctx.exit(1)
    outputs_mod.mark_read(h, output_id)
    ts = datetime.fromtimestamp(float(it.get("created_at") or 0)).strftime("%Y-%m-%d %H:%M")
    click.echo(f"{it.get('title') or '(untitled)'}")
    source = " · ".join(f"{key} {it[key]}" for key in ("job_id", "run_id", "session_id") if it.get(key))
    click.echo(f"{ts} · {it.get('type', 'info')} · {it.get('id')}" + (f" · {source}" if source else ""))
    summary = outputs_mod.given_summary(it)
    if summary:
        click.echo("")
        click.echo(summary)
    click.echo("")
    click.echo(charts.textify(it.get("body") or ""))


@outputs_group.command("unread")
@click.argument("output_id")
@click.pass_context
def outputs_unread(ctx: click.Context, output_id: str) -> None:
    """Mark one output unread again."""
    import asyncio

    from alpi import outputs as outputs_mod
    from alpi.home import profile_name
    from alpi.tui import host_client

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    try:
        asyncio.run(host_client.acall("host.outputs.mark_unread", {"profile": profile_name(h), "id": output_id}))
    except host_client.HostError as e:
        if not e.missing_verb:
            click.echo(f"no output with id {output_id!r}" if e.code == -32004 else e.message, err=True)
            ctx.exit(1)
        if outputs_mod.mark_unread(h, output_id) is None:
            click.echo(f"no output with id {output_id!r}", err=True)
            ctx.exit(1)
    except host_client.HostUnavailable:
        if outputs_mod.mark_unread(h, output_id) is None:
            click.echo(f"no output with id {output_id!r}", err=True)
            ctx.exit(1)
    click.echo(f"marked {output_id} unread")


@outputs_group.command("read-all")
@click.pass_context
def outputs_read_all(ctx: click.Context) -> None:
    """Mark every unread output as read."""
    from alpi import outputs as outputs_mod

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    touched = outputs_mod.mark_all_read(h)
    click.echo(f"marked {touched} output(s) read")


@main.group("email")
def email_group() -> None:
    """Inspect the profile's email accounts (by id; any mix of IMAP / Gmail)."""


@email_group.command("probe")
@click.argument("account_id")
@click.pass_context
def email_probe(ctx: click.Context, account_id: str) -> None:
    """Probe an email account by id and print JSON ``{status, reason?}``."""
    import json

    from alpi.mail import accounts as accounts_mod

    h: Path = ctx.obj["home"]
    account = accounts_mod.get_account(h, account_id)
    if account is None:
        click.echo(json.dumps({"status": "error", "reason": f"unknown account {account_id!r}"}))
        ctx.exit(1)
    from alpi.host.probes import _email_probe_blocking
    click.echo(json.dumps(_email_probe_blocking(h, account_id, account)))


@email_group.command("remove")
@click.argument("account_id")
@click.option("--yes", is_flag=True, default=False,
              help="Skip the confirmation prompt.")
@click.pass_context
def email_remove(ctx: click.Context, account_id: str, yes: bool) -> None:
    """Drop config + secret (and Gmail token file) for one email account."""
    from alpi.mail import accounts as accounts_mod

    h: Path = ctx.obj["home"]
    if not yes:
        if not click.confirm(
            f"Remove {account_id} email account? You can re-add later.",
            default=False,
        ):
            click.echo("aborted")
            return
    existed = accounts_mod.remove_account(h, account_id)
    if not existed:
        click.echo(f"no email account {account_id!r}")
        return
    click.echo(f"removed {account_id} email account · restart daemon to apply")


@main.group()
def mcp() -> None:
    """Manage MCP (Model Context Protocol) servers for this profile."""


@mcp.command("add")
@click.argument("name")
@click.option("--command", "command", required=True,
              help="Executable that spawns the MCP server (e.g. npx, uvx).")
@click.option("--args", "args_str", default="",
              help="Space-separated arguments. Use shell-style quoting.")
@click.option("--env", "env_pairs", multiple=True,
              help="KEY=VALUE env var, or KEY=env:NAME to reference the profile's .env. A literal value is stored in .env, not in config.yaml. Repeat for multiple.")
@click.pass_context
def mcp_add(
    ctx: click.Context, name: str, command: str,
    args_str: str, env_pairs: tuple[str, ...],
) -> None:
    """Add (or replace) an MCP server entry."""
    import shlex

    name = name.strip()
    if ":" in name or "/" in name or name.startswith("."):
        raise click.ClickException(f"invalid name: {name!r}")
    if not command.strip():
        raise click.ClickException("--command required")
    args = shlex.split(args_str) if args_str else []
    env: dict[str, str] = {}
    for pair in env_pairs:
        if "=" not in pair:
            raise click.ClickException(
                f"invalid --env entry {pair!r} (expected KEY=VALUE)"
            )
        k, v = pair.split("=", 1)
        env[k.strip()] = v.strip()

    from alpi.mcp import admission

    h: Path = ctx.obj["home"]
    try:
        warnings = admission.check_packages(command.strip(), args)
        admission.save_server(h, name, command.strip(), args, env)
    except ValueError as e:
        raise click.ClickException(str(e))
    for warning in warnings:
        click.echo(warning, err=True)
    click.echo(f"added MCP {name!r}")


@mcp.command("remove")
@click.argument("name")
@click.pass_context
def mcp_remove(ctx: click.Context, name: str) -> None:
    """Drop an MCP server entry."""
    h: Path = ctx.obj["home"]
    from alpi.mcp import admission

    if not admission.remove_server(h, name):
        raise click.ClickException(f"no MCP named {name!r}")
    click.echo(f"removed MCP {name!r}")


@main.group()
def voice() -> None:
    """Configure TTS voice for this profile."""


@voice.command("set-voice")
@click.argument("voice_id")
@click.pass_context
def voice_set_voice(ctx: click.Context, voice_id: str) -> None:
    """Set the TTS voice id (e.g. ``en-US-AriaNeural``)."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    cfg.tools.tts.voice = voice_id.strip()
    config.save(cfg)
    click.echo(f"voice set to {cfg.tools.tts.voice}")


_VOICE_TEST_PHRASES = {
    "en": "Hello, I'm Alpi.",
    "es": "Hola, soy Alpi.",
    "fr": "Bonjour, je suis Alpi.",
    "de": "Hallo, ich bin Alpi.",
    "it": "Ciao, sono Alpi.",
    "pt": "Olá, sou Alpi.",
}


def _voice_player_cmd() -> list[str] | None:
    import platform
    import shutil
    system = platform.system()
    if system == "Darwin" and shutil.which("afplay"):
        return ["afplay"]
    if system == "Linux":
        for name in ("paplay", "aplay", "ffplay"):
            if shutil.which(name):
                if name == "ffplay":
                    return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]
                return [name]
    if system == "Windows":
        return [
            "powershell", "-NoProfile", "-Command",
            "(New-Object Media.SoundPlayer $args[0]).PlaySync()",
        ]
    return None


@voice.command("test")
@click.option("--voice", "voice_override", default=None,
              help="Override the configured voice id for this preview.")
@click.pass_context
def voice_test(ctx: click.Context, voice_override: str | None) -> None:
    """Synthesize a short greeting in the voice's locale; play it if a local player is available, otherwise print the saved file path."""
    import asyncio
    import subprocess as _sp
    import tempfile
    from alpi.tools.tts import _synthesize

    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    voice_id = (voice_override or cfg.tools.tts.voice or "en-US-AriaNeural").strip()
    lang = voice_id.split("-", 1)[0].lower() if "-" in voice_id else "en"
    phrase = _VOICE_TEST_PHRASES.get(lang, _VOICE_TEST_PHRASES["en"])

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        out = Path(tmp.name)
    asyncio.run(_synthesize(phrase, voice_id, out))

    cmd = _voice_player_cmd()
    if cmd is None:
        click.echo(f"saved: {out}")
        return
    reason = ""
    try:
        proc = _sp.run([*cmd, str(out)], capture_output=True, timeout=30)
        if proc.returncode != 0:
            reason = f"exit {proc.returncode}"
    except _sp.TimeoutExpired:
        reason = "timed out"
    except FileNotFoundError as e:
        reason = f"player missing: {e}"
    if not reason:
        try:
            out.unlink()
        except OSError:
            pass
        click.echo(f"played: {phrase}")
        return
    click.echo(f"saved: {out} (player failed: {reason})")


@main.group()
def sandbox() -> None:
    """Configure the terminal sandbox for this profile."""


@sandbox.command("set")
@click.argument("state", type=click.Choice(["on", "off"]))
@click.pass_context
def sandbox_set(ctx: click.Context, state: str) -> None:
    """Toggle the terminal sandbox. Disabling also resets allow-network."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    if state == "on":
        cfg.tools.terminal.sandbox = True
    else:
        cfg.tools.terminal.sandbox = False
        cfg.tools.terminal.allow_network = False
    config.save(cfg)
    click.echo(f"sandbox {state}")


@sandbox.command("network")
@click.argument("state", type=click.Choice(["on", "off"]))
@click.pass_context
def sandbox_network(ctx: click.Context, state: str) -> None:
    """Allow / deny network for sandboxed shell commands."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    if not cfg.tools.terminal.sandbox:
        raise click.ClickException(
            "sandbox is off — enable it first with `alpi sandbox set on`"
        )
    cfg.tools.terminal.allow_network = state == "on"
    config.save(cfg)
    click.echo(f"sandbox network {state}")


@main.group("tools")
def tools_group() -> None:
    """List this profile's tools and turn them on or off."""


@tools_group.command("list")
@click.pass_context
def tools_list(ctx: click.Context) -> None:
    """Show each tool with its state: on, off, denied by a pattern, or unusable here."""
    from alpi import tool_switches, tools as tools_mod
    from alpi.home import reset_active_home, set_active_home
    from alpi.tools._availability import is_available

    h: Path = ctx.obj["home"]
    from alpi.tools import _policy

    cfg = config.load(h)
    entries = [str(entry) for entry in cfg.tools.deny]
    limited = _policy.folder_limited(cfg)
    token = set_active_home(h)
    try:
        for cls in sorted(tools_mod.all_tools(), key=lambda c: c.name):
            if ":" in cls.name or "__" in cls.name:
                continue
            covering = tool_switches.denied_by(cls.name, entries)
            if covering == [cls.name]:
                state = "off"
            elif covering:
                state = "denied by " + ", ".join(covering)
            else:
                ok, reason = is_available(cls)
                state = "on" if ok else f"on, unusable here: {reason}"
                actions = tool_switches.denied_actions(cls.name, entries, folder_limited=limited)
                if actions:
                    state += " (actions denied: " + ", ".join(actions) + ")"
            click.echo(f"{cls.name:<20} {state}")
    finally:
        reset_active_home(token)


@tools_group.command("set")
@click.argument("name")
@click.argument("state", type=click.Choice(["on", "off"]))
@click.option("--yes", is_flag=True, help="Skip the confirmation for a risky change.")
@click.pass_context
def tools_set(ctx: click.Context, name: str, state: str, yes: bool) -> None:
    """Turn one tool on or off for this profile (edits tools.deny; applies from the next turn)."""
    from alpi import tool_switches

    if _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot turn a tool on or off; the owner does it from a console or an app", err=True)
        ctx.exit(1)
    h: Path = ctx.obj["home"]
    risky = (state == "off" and name in tool_switches.RISKY_OFF) or (state == "on" and name in tool_switches.RISKY_ON)
    if risky and not yes:
        click.confirm(f"Turn {name} {state} for this profile?", abort=True)
    try:
        tool_switches.set_tool_denied(h, name, state == "off")
    except tool_switches.SwitchRefused as exc:
        raise click.ClickException(str(exc)) from None
    click.echo(f"{name} {state} — applies from the next turn")


@main.group("approvals")
def approvals_group() -> None:
    """List the commands this profile runs without asking, and make alpi ask again."""


def _approvals_from_daemon(h: Path, method: str, **params: Any) -> dict[str, Any] | None:
    from alpi.tui import host_client

    if not host_client.daemon_present():
        return None
    try:
        reply = asyncio.run(host_client.acall(method, {"profile": home.profile_name(h), **params}))
    except host_client.HostUnavailable:
        reply = None
    except host_client.HostError as exc:
        if not exc.missing_verb:
            raise click.ClickException(exc.message) from None
        reply = None
    if isinstance(reply, dict):
        return reply
    click.echo("(the running daemon did not answer: only what config.yaml holds is covered, not an approval given until alpi restarts)", err=True)
    return None


@approvals_group.command("list")
@click.pass_context
def approvals_list(ctx: click.Context) -> None:
    """Show each kind or command alpi runs without asking, and which ones last only until alpi restarts."""
    from alpi.tools import _approval

    h: Path = ctx.obj["home"]
    reply = _approvals_from_daemon(h, "host.approval.allowlist")
    rows = _approval.runs_without_asking(h) if reply is None else reply.get("entries") or []
    if not rows:
        click.echo("approvals: alpi asks before every risky command")
    for row in rows:
        scope = "any command of this kind" if row.get("covers") == "kind" else "commands that match"
        until = "until alpi restarts" if row.get("until_restart") else "from now on"
        click.echo(f"{row.get('entry'):<32} {scope} · {until}")


@approvals_group.command("remove")
@click.argument("entry")
@click.pass_context
def approvals_remove(ctx: click.Context, entry: str) -> None:
    """Make alpi ask again before ENTRY, written as `alpi approvals list` shows it."""
    from alpi.tools import _approval

    if _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot change what runs without asking; the owner does it from a console or an app", err=True)
        ctx.exit(1)
    h: Path = ctx.obj["home"]
    reply = _approvals_from_daemon(h, "host.approval.ask_again", entry=entry)
    try:
        removed = _approval.ask_again(h, entry) if reply is None else reply.get("removed") is True
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from None
    if not removed:
        raise click.ClickException(f"{entry!r} is not in the list; see `alpi approvals list`")
    click.echo(f"{entry} — alpi asks again")


@main.group("skills")
def skills_group() -> None:
    """List this profile's skills and turn them on or off."""


@skills_group.command("list")
@click.pass_context
def skills_list(ctx: click.Context) -> None:
    """Show each skill with its state: active, off, inactive (missing requirements) or invalid."""
    from alpi.home import effective_profile_env
    from alpi.tools import skill as skill_mod

    h: Path = ctx.obj["home"]
    env = effective_profile_env(h)
    cfg_raw = skill_mod._load_cfg_raw(h)
    for path in sorted(skill_mod.all_skills(h), key=lambda p: p.name):
        status, reason = skill_mod.skill_status(skill_mod._frontmatter(path / "SKILL.md"), env=env, cfg_raw=cfg_raw, folder=path.name)
        state = "off" if reason == skill_mod.SKILL_OFF else status + (f" ({reason})" if reason else "")
        click.echo(f"{path.name:<28} {state}")


@skills_group.command("set")
@click.argument("name")
@click.argument("state", type=click.Choice(["on", "off"]))
@click.option("--yes", is_flag=True, help="Skip the confirmation when scheduled jobs use the skill.")
@click.pass_context
def skills_set(ctx: click.Context, name: str, state: str, yes: bool) -> None:
    """Turn one skill on or off for this profile (edits skills.disabled; applies from the next turn)."""
    from alpi import tool_switches

    if _agent_shell():
        click.echo("FAIL  an agent's shell or an unattended run cannot turn a skill on or off; the owner does it from a console or an app", err=True)
        ctx.exit(1)
    h: Path = ctx.obj["home"]
    jobs = tool_switches.jobs_using_skill(h, name) if state == "off" else 0
    if jobs and not yes:
        click.confirm(f"{jobs} scheduled job(s) use {name}; their runs that call it fail while it is off. Turn it off?", abort=True)
    try:
        tool_switches.set_skill_disabled(h, name, state == "off")
    except tool_switches.SwitchRefused as exc:
        raise click.ClickException(str(exc)) from None
    click.echo(f"{name} {state} — applies from the next turn")


@main.group()
def providers() -> None:
    """Manage provider credentials (.env) and Ollama connections."""


@providers.command("set-key")
@click.argument("key")
@click.argument("value")
@click.pass_context
def providers_set_key(ctx: click.Context, key: str, value: str) -> None:
    """Write or replace ``KEY=VALUE`` in this profile's .env (mode 0600)."""
    from alpi.model_selector import _append_env

    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    _append_env(cfg.env_path, key.strip(), value)
    click.echo(f"set {key} in {cfg.env_path}")


@providers.command("unset-key")
@click.argument("key")
@click.pass_context
def providers_unset_key(ctx: click.Context, key: str) -> None:
    """Remove ``KEY`` from this profile's .env."""
    from alpi.model_selector import unset_provider_key

    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    if unset_provider_key(cfg, key.strip()):
        click.echo(f"unset {key}; cleared active model (pointed at this provider)")
    else:
        click.echo(f"unset {key}")


@providers.command("add-ollama")
@click.argument("name")
@click.argument("url")
@click.pass_context
def providers_add_ollama(ctx: click.Context, name: str, url: str) -> None:
    """Pin a new Ollama server under ``NAME`` at ``URL``."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    name = name.strip()
    url = url.strip().rstrip("/")
    if not name:
        raise click.ClickException("name required")
    if not url:
        raise click.ClickException("url required")
    taken = {e.get("name") for e in cfg.providers.get("ollama", []) or []}
    if name in taken:
        raise click.ClickException(f"name {name!r} already exists")
    cfg.providers.setdefault("ollama", []).append({"name": name, "url": url})
    config.save(cfg)
    click.echo(f"added ollama {name!r} -> {url}")


@providers.command("remove-ollama")
@click.argument("name")
@click.pass_context
def providers_remove_ollama(ctx: click.Context, name: str) -> None:
    """Remove the Ollama server registered under ``NAME``."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    name = name.strip()
    items = cfg.providers.get("ollama", []) or []
    remaining = [e for e in items if e.get("name") != name]
    if len(remaining) == len(items):
        raise click.ClickException(f"no ollama server named {name!r}")
    cfg.providers["ollama"] = remaining
    if cfg.model.startswith(f"{name}/"):
        cfg.model = ""
    config.save(cfg)
    click.echo(f"removed ollama {name!r}")


@providers.command("add-openrouter-model")
@click.argument("model")
@click.pass_context
def providers_add_openrouter_model(ctx: click.Context, model: str) -> None:
    """Add MODEL (suffix only) to providers.openrouter.models, most-recent-first."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    suffix = model.strip()
    if suffix.startswith("openrouter/"):
        suffix = suffix.split("/", 1)[1]
    if not suffix:
        raise click.ClickException("model required")
    or_cfg = cfg.providers.setdefault("openrouter", {})
    models = or_cfg.setdefault("models", [])
    if suffix in models:
        models.remove(suffix)
    models.insert(0, suffix)
    config.save(cfg)
    click.echo(f"added openrouter model {suffix!r}")


@providers.command("remove-openrouter-model")
@click.argument("model")
@click.pass_context
def providers_remove_openrouter_model(ctx: click.Context, model: str) -> None:
    """Drop ``MODEL`` from ``providers.openrouter.models``."""
    h: Path = ctx.obj["home"]
    cfg = config.load(h)
    suffix = model.strip()
    if suffix.startswith("openrouter/"):
        suffix = suffix.split("/", 1)[1]
    or_cfg = cfg.providers.get("openrouter") or {}
    models = list(or_cfg.get("models") or [])
    if suffix not in models:
        raise click.ClickException(f"no openrouter model {suffix!r}")
    models.remove(suffix)
    or_cfg["models"] = models
    cfg.providers["openrouter"] = or_cfg
    config.save(cfg)
    click.echo(f"removed openrouter model {suffix!r}")


@main.group()
def release() -> None:
    """Release-cycle helpers (changelog, tagging)."""


@release.command("notes")
@click.option("--since", default=None, help="Git rev to start from (default: entire history).")
@click.option(
    "-o",
    "--output",
    "output",
    type=click.Path(dir_okay=False, writable=True),
    default=None,
    help="Write to this file instead of stdout (overwrites).",
)
def release_notes(since: str | None, output: str | None) -> None:
    """Render a Markdown changelog from commits, grouped by version bump."""
    from alpi import changelog

    releases = changelog.collect(since=since)
    rendered = changelog.render_markdown(releases)
    if output:
        Path(output).write_text(rendered)
        click.echo(f"wrote {output} ({len(releases)} release{'s' if len(releases) != 1 else ''})")
    else:
        click.echo(rendered, nl=False)


@main.group()
def curator() -> None:
    """Review and apply skill-library cleanup. See ``alpi curator review|apply --help``."""


@curator.command("review")
@click.option(
    "--window-days",
    type=float,
    default=None,
    help="Treat a skill as stale when its last_seen is older than this many days (defaults to skills_usage.STALE_DAYS = 30).",
)
@click.option(
    "--profile",
    "profile_name",
    default=None,
    help="Profile to inspect (defaults to the active alpi home).",
)
@click.pass_context
def curator_review(
    ctx: click.Context,
    window_days: float | None,
    profile_name: str | None,
) -> None:
    """Inspect the skills library and write a markdown + json report under ``<home>/logs/curator/<UTC-timestamp>/``. The curator never mutates skills."""
    from alpi import curator as _curator
    if profile_name:
        h = home.home_for(profile_name)
    else:
        h = ctx.obj["home"]
    findings = _curator.review(h, window_days=window_days)
    out_dir = _curator.write_report(h, findings)
    s = findings["summary"]
    click.echo(f"report: {out_dir / 'report.md'}")
    click.echo(
        f"stale={s['stale']} cold={s['cold']} clusters={s['prefix_clusters']} "
        f"(of {s['skills_on_disk']} skills, {s['skills_with_usage']} with telemetry)"
    )


@curator.command("list")
@click.option("--profile", "profile_name", default=None,
              help="Profile to inspect (defaults to the active alpi home).")
@click.pass_context
def curator_list(ctx: click.Context, profile_name: str | None) -> None:
    """List past curator reports, newest first."""
    from alpi import curator as _curator
    if profile_name:
        h = home.home_for(profile_name)
    else:
        h = ctx.obj["home"]
    reports = _curator.list_reports(h)
    if not reports:
        click.echo("(no curator reports yet)")
        return
    for p in reports:
        click.echo(str(p / "report.md"))


@curator.command("apply")
@click.option("--report", "report_id", default=None,
              help="Report dir name to apply (defaults to the latest).")
@click.option("--yes", "-y", is_flag=True, help="Apply without the confirmation prompt.")
@click.option("--dry-run", is_flag=True, help="Show what would be archived without moving anything.")
@click.option("--profile", "profile_name", default=None,
              help="Profile to inspect (defaults to the active alpi home).")
@click.pass_context
def curator_apply(
    ctx: click.Context,
    report_id: str | None,
    yes: bool,
    dry_run: bool,
    profile_name: str | None,
) -> None:
    """Archive the stale/cold skills a curator report flagged, after preview + confirm."""
    from alpi import curator_apply as _apply
    h = home.home_for(profile_name) if profile_name else ctx.obj["home"]
    try:
        report_dir, report = _apply.load_report(h, report_id)
    except FileNotFoundError as e:
        raise click.ClickException(str(e))
    actions = _apply.archive_actions(report)
    if not actions:
        click.echo("nothing to apply (no archive actions in report)")
        return
    click.echo(f"report: {report_dir.name}")
    for a in actions:
        click.echo(f"  archive {a['skill']} ({a.get('category', '?')}) — {a.get('reason', '')}")
    if dry_run:
        result = _apply.apply_report(h, report, dry_run=True)
        c = result["counts"]
        click.echo(f"dry-run: would archive {c.get('would-archive', 0)}, skip {c.get('skipped', 0)}")
        return
    if not yes:
        click.confirm(f"Archive {len(actions)} skill(s) to skills/.archive/?", abort=True)
    result = _apply.apply_report(h, report, dry_run=False)
    out_path = _apply.write_apply_report(report_dir, result)
    c = result["counts"]
    click.echo(f"archived={c.get('archived', 0)} skipped={c.get('skipped', 0)} → {out_path}")


@main.command("doctor")
@click.pass_context
def doctor_cmd(ctx: click.Context) -> None:
    """Read-only health check of the current profile."""
    from alpi import doctor, ui

    h: Path = ctx.obj["home"]
    profile: str = ctx.obj.get("profile") or "default"
    checks = doctor.run_and_render(ui._console, h, profile, __version__)
    ctx.exit(doctor.exit_code(checks))


@main.command("audit")
@click.option("--offline", is_flag=True, help="Skip network checks (OSV CVE lookup).")
@click.pass_context
def audit_cmd(ctx: click.Context, offline: bool) -> None:
    """Read-only security posture scan of the whole install (every profile)."""
    from alpi import audit, home, ui

    root = home.alpi_root()
    checks = audit.run_all(root, offline=offline)
    audit.render(ui._console, checks, __version__)
    ctx.exit(audit.exit_code(checks))


@main.command("audit-log")
@click.option("--connection", default="", help="Show actions by or affecting one connection id.")
@click.option("--device", default="", help="Show actions by or affecting one device id.")
@click.option(
    "--result",
    type=click.Choice(["success", "error", "denied"]),
    default=None,
    help="Restrict by outcome.",
)
@click.option("-n", "--limit", default=100, type=click.IntRange(1, 500), show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON.")
def audit_log_cmd(
    connection: str, device: str, result: str | None, limit: int, as_json: bool,
) -> None:
    """Show the bounded administrative security trail."""
    import json

    from rich.table import Table

    from alpi import ui
    from alpi.host import admin_audit

    data = admin_audit.list_entries(
        home.alpi_root(),
        limit=limit,
        connection_id=connection.strip(),
        device_id=device.strip(),
        result=result or "",
    )
    entries = data["entries"]
    if as_json:
        click.echo(json.dumps(entries, ensure_ascii=False))
        return
    if not entries:
        ui._console.print("[dim]no administrative activity yet.[/dim]")
        return
    table = Table(show_header=True, header_style="dim", box=None, pad_edge=False)
    table.add_column("When", no_wrap=True)
    table.add_column("Actor")
    table.add_column("Trust", no_wrap=True)
    table.add_column("Action")
    table.add_column("Target")
    table.add_column("Result", no_wrap=True)
    for entry in entries:
        connection_id = str(entry.get("connection_id") or "")
        if connection_id == "host":
            actor = "Local host"
        else:
            actor = entry.get("device_name") or entry.get("connection_label") or entry.get("device_id") or connection_id or "unauthenticated"
            if str(actor).strip().casefold() == "local host":
                actor = entry.get("device_id") or connection_id or "remote device"
        trust = f"{entry.get('source') or 'unknown'}/{entry.get('role') or 'unauthenticated'}"
        target = entry.get("target") if isinstance(entry.get("target"), dict) else {}
        target_parts = [
            entry.get("target_device_name") or entry.get("target_connection_label") or target.get("device_id") or target.get("connection_id"),
            f"@{target['profile']}" if target.get("profile") else "",
            target.get("key"),
        ]
        table.add_row(
            str(entry.get("timestamp") or "").replace("T", " ").replace("Z", ""),
            str(actor),
            trust,
            str(entry.get("method") or ""),
            " · ".join(str(part) for part in target_parts if part) or "—",
            str(entry.get("result") or ""),
        )
    ui._console.print(table)


@main.command("logs")
@click.option(
    "--source",
    type=click.Choice(["service", "schedule", "agent", "approval"]),
    default=None,
    help="Restrict to one subsystem.",
)
@click.option(
    "-n",
    "--tail",
    "tail_n",
    default=100,
    help="Number of most recent lines to show (default: 100).",
)
@click.option(
    "-f", "--follow", is_flag=True, default=False, help="Follow the logs as new lines arrive."
)
@click.pass_context
def logs_cmd(ctx: click.Context, source: str | None, tail_n: int, follow: bool) -> None:
    """Show the tail of every log this profile writes, merged by timestamp.

    `--source service` always reads the daemon-wide root log
    `~/.alpi/logs/service.log` regardless of the active profile —
    it is one file per installation, not one per profile.
    """
    from alpi import home as home_mod, logs as logs_mod, ui

    h: Path = ctx.obj["home"] if source != "service" else home_mod.alpi_root()
    lines = logs_mod.tail(h, source, tail_n)
    if not lines and not follow:
        ui._console.print("[dim]no logs yet — run `alpi setup` to get started.[/dim]")
        return
    logs_mod.print_tail(ui._console, lines)
    if follow:
        logs_mod.follow(h, source, ui._console)


@main.command("update")
@click.option(
    "--check", "check_only", is_flag=True,
    help="Check for a new version; don't install.",
)
@click.option(
    "--yes", "-y", "assume_yes", is_flag=True,
    help="Skip the confirmation prompt before installing.",
)
@click.pass_context
def update_cmd(ctx: click.Context, check_only: bool, assume_yes: bool) -> None:
    """Check PyPI for a newer alpi-agent and install it."""
    from alpi import updater
    rc = updater.do_update(check_only=check_only, yes=assume_yes)
    ctx.exit(rc)




@main.command("setup")
@click.pass_context
def setup_cmd(ctx: click.Context) -> None:
    """Interactive setup — model, email, MCPs."""
    from alpi import ui

    h: Path = ctx.obj["home"]
    _bootstrap(h)
    _ensure_daemon_installed(home._ROOT)

    profile_name = ctx.obj.get("profile") or "default"
    while True:
        cfg = config.load(h)
        items: list = [
            ui.Heading("Agent"),
            ("Model / Provider", "model", cfg.model or "(not set)"),
            ("Routing models", "tiers", _tiers_status(cfg)),
            ("Voice", "voice", _voice_status(cfg)),
            ("Appearance", "appearance", _appearance_status(cfg)),
            ("MCPs", "mcps", _mcp_status(h)),
            ("Emails", "email", _email_accounts_status(h)),

            ui.Heading("Boundaries"),
            ("Workspace", "workspace", _workspace_status(cfg)),
            ("Sandbox", "sandbox", _sandbox_status(cfg)),
            ("Budget", "budget", _budget_status(cfg)),

            ui.Heading("ALP (Alpi Link Protocol)"),
            ("Identity", "identity", _identity_status(cfg)),
            ("Peers", "peers", _peers_status(h)),
            ("Workgroups", "workgroups", _workgroups_status(h)),
            ("Peer TCP listener", "alp-tcp", _alp_tcp_label(h)),

            ui.Heading("Services"),
        ]
        if profile_name == "default" and not runtime.is_docker():
            items.append(("Daemon", "daemon", _daemon_lifecycle_status()))
        items += [
            ("Schedules", "schedules", _schedules_status(h)),
        ]
        if profile_name == "default":
            items.append(("Connections", "connections", _devices_status(h)))
        items += [
            ui.Heading("Maintenance"),
            ("Health check", "doctor", _doctor_status(h, profile_name)),
            ("Cleanup", "cleanup", _cleanup_status(h)),
        ]
        if profile_name != "default":
            items.append(
                ("Delete profile", "delete-profile", _delete_profile_status(h, profile_name))
            )
        choice = ui.menu(
            ui.crumb("setup"),
            items,
            subtitle=f"profile: {profile_name}",
            home=h,
            close="Exit",
            art=True,
        )
        if choice is None:
            _setup_farewell(profile_name, h)
            return
        if choice == "model":
            from alpi import model_selector

            model_selector.run(config.load(h))
        elif choice == "tiers":
            from alpi import model_selector

            model_selector.run_tiers(config.load(h))
        elif choice == "workspace":
            _workspace_setup(h)
        elif choice == "email":
            _email_accounts_setup(h)
        elif choice == "mcps":
            from alpi.mcp.setup import run as mcp_setup_run

            mcp_setup_run(h)
        elif choice == "budget":
            _budget_setup(h)
        elif choice == "sandbox":
            _sandbox_setup(h)
        elif choice == "voice":
            _voice_setup(h)
        elif choice == "appearance":
            _appearance_setup(h)
        elif choice == "cleanup":
            _cleanup_setup(h)
        elif choice == "alp-tcp":
            _alp_tcp_port_setup(h)
        elif choice == "schedules":
            _schedules_setup(h)
        elif choice == "daemon":
            _daemon_lifecycle_wizard(h)
        elif choice == "identity":
            _identity_setup(h)
        elif choice == "peers":
            from alpi.alp.setup import run as alp_setup_run

            alp_setup_run(h)
        elif choice == "workgroups":
            from alpi.alp.workgroup_setup import run as wg_setup_run

            wg_setup_run(h)
        elif choice == "connections":
            _devices_setup(h)
        elif choice == "doctor":
            _doctor_wizard(h, profile_name)
        elif choice == "delete-profile":
            if _delete_profile_wizard(h, profile_name):
                return  # profile gone — nothing left to edit


def _setup_farewell(profile: str, h: Path) -> None:
    from alpi import ui as ui_mod

    prefix = f"alpi -p {profile}" if profile != "default" else "alpi"
    ui_mod._console.print(f"\n[dim]next:[/dim] {prefix}\n")


def _email_accounts_setup(h: Path) -> None:
    from alpi import ui
    from alpi.mail import accounts as accounts_mod

    while True:
        rows = accounts_mod.list_accounts(h)
        items: list = []
        for row in rows:
            items.append((
                f"{row['address'] or row['id']} ({row['type']})",
                row["id"],
                "configured" if row["configured"] else "not authorized",
            ))
        if rows:
            items.append(None)
        items.append(("Add account", "__add__", "connect a new IMAP or Gmail mailbox"))
        choice = ui.menu(
            ui.crumb("setup", "email"),
            items,
            subtitle="email accounts the agent can read and send from",
            home=h,
            close="Back",
        )
        if choice is None:
            return
        if choice == "__add__":
            _add_email_account_flow(h)
        else:
            _email_account_actions(h, choice)


def _add_email_account_flow(h: Path) -> None:
    from alpi import ui

    kind = ui.menu(
        ui.crumb("setup", "email", "add"),
        [("IMAP + SMTP", "imap", ""), ("Gmail (OAuth)", "gmail", "")],
        subtitle="pick the mailbox type",
        home=h,
        close="Back",
    )
    if kind is None:
        return
    if kind == "imap":
        from alpi.mail.setup import run as email_setup
        email_setup(h)
    elif kind == "gmail":
        from alpi.mail.gmail_setup import run as gmail_setup
        gmail_setup(h)


def _email_account_actions(h: Path, account_id: str) -> None:
    from alpi import ui
    from alpi.mail import accounts as accounts_mod

    if not ui.confirm(
        f"Remove {account_id} email account? You can re-add later.",
        default=False,
    ):
        return ui.cancelled()
    accounts_mod.remove_account(h, account_id)
    ui.ok_and_wait(
        f"removed {account_id} — restart the service for the change to take effect",
    )


def _daemon_lifecycle_status() -> str:
    """One-line label for the daemon row on default's setup menu."""
    from alpi import service as svc

    pid = svc.daemon_running_pid(home._ROOT)
    installed = svc.daemon_installed()
    if pid is not None:
        base = f"running · pid {pid}"
    elif installed:
        base = "installed · stopped"
    else:
        base = "not installed"
    return base


_DAEMON_LIFECYCLE_COPY = (
    "The alpi daemon: one supervisor for every profile under ~/.alpi.\n"
    "Install once → autostarts on boot → hosts default plus every\n"
    "profile you create. Per-profile services are configured from\n"
    "each profile's `Services` row."
)


def _daemon_lifecycle_wizard(h: Path) -> None:
    """Daemon lifecycle UI for the machine."""
    from alpi import service as svc
    from alpi import ui

    if runtime.is_docker():
        label = "Docker"
        ui.banner(
            ui.crumb("setup", "daemon"), subtitle=f"managed by {label}", home=h,
        )
        ui.dim(
            f"On {label} the container entrypoint starts and supervises the "
            "daemon. Use the container restart or update flow instead of "
            "systemd or launchd controls here.",
        )
        ui.ok_and_wait(f"daemon lifecycle is managed by {label}")
        return

    root = home._ROOT
    while True:
        installed = svc.daemon_installed()
        running_pid = svc.daemon_running_pid(root)
        if running_pid is not None:
            head = f"running · pid {running_pid}"
        elif installed:
            head = "installed · stopped"
        else:
            head = "not installed"

        ui.banner(ui.crumb("setup", "daemon"), subtitle=head, home=h)
        ui.dim(_DAEMON_LIFECYCLE_COPY)
        ui._console.print("")

        items: list = [ui.Heading("Lifecycle")]
        if installed:
            if running_pid is not None:
                items.append(("Restart", "restart",
                              "stop + supervisor respawns"))
                items.append(("Stop", "stop",
                              "SIGTERM (supervisor will respawn)"))
            else:
                items.append(("Start", "start",
                              "ask the supervisor to launch it now"))
            items.append(("Uninstall", "uninstall",
                          "unregister + stop the daemon"))
        else:
            items.append(("Install", "install",
                          "register the daemon + start now"))

        choice = ui.menu("", items, home=h, close="Back")
        if choice is None:
            return
        try:
            if choice == "install":
                kind = svc.install_daemon(root)
                _wait_for_daemon(root, up=True)
                ui.ok_and_wait(f"daemon installed via {kind} · running")
            elif choice == "uninstall":
                svc.stop_daemon(root)
                kind = svc.uninstall_daemon()
                ui.ok_and_wait(f"daemon uninstalled ({kind})")
            elif choice == "start":
                _kickstart_daemon()
                if _wait_for_daemon(root, up=True):
                    ui.ok_and_wait("daemon running")
                else:
                    ui.fail_and_wait("did not come up within 10s — check log")
            elif choice == "restart":
                svc.restart_daemon(root)
                if _wait_for_daemon(root, up=True):
                    ui.ok_and_wait("daemon restarted")
                else:
                    ui.fail_and_wait(
                        "supervisor did not respawn within 10s — check log",
                    )
            elif choice == "stop":
                svc.stop_daemon(root)
                if svc.daemon_running_pid(root) is None:
                    ui.ok_and_wait("stopped")
                else:
                    ui.ok_and_wait(
                        "SIGTERM sent — supervisor respawned it (KeepAlive)",
                    )
        except Exception as e:  # noqa: BLE001
            ui.fail_and_wait(str(e))


def _wait_for_daemon(root: Path, *, up: bool, timeout: float = 10.0) -> bool:
    """Poll the central PID file until it matches ``up``."""
    from alpi import service as svc
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        running = svc.daemon_running_pid(root) is not None
        if running == up:
            return True
        time.sleep(0.2)
    return False


def _kickstart_daemon() -> None:
    """Ask the OS supervisor to start the central unit."""
    import subprocess

    if sys.platform == "darwin":
        uid = os.getuid()
        subprocess.run(
            ["launchctl", "kickstart", "-k", f"gui/{uid}/com.alpi.daemon"],
            capture_output=True, text=True, check=False,
        )
    elif sys.platform.startswith("linux"):
        subprocess.run(
            ["systemctl", "--user", "start", "alpi-daemon.service"],
            capture_output=True, text=True, check=False,
        )


def _restart_daemon_for_apply(root: Path) -> str:
    """SIGTERM the running daemon so supervisor respawns it with fresh config; returns suffix for the success line."""
    from alpi import service as svc

    if svc.daemon_running_pid(root) is None:
        return ""
    if svc.restart_daemon(root, timeout=2.0):
        return " · daemon restarting"
    return " · daemon stopped, systemd did not start it again: `systemctl --user start alpi-daemon.service`"


def _ensure_daemon_installed(root: Path) -> None:
    """First-run hook: install the daemon if it is missing."""
    from alpi import service as svc

    if runtime.is_docker():
        return

    try:
        if svc.daemon_installed():
            return
        kind = svc.install_daemon(root)
        click.echo(f"alpi: daemon installed via {kind}")
    except svc.ServiceError as e:
        click.echo(f"alpi: service install skipped — {e}", err=True)


def _alp_tcp_label(h: Path) -> str:
    from alpi import config as cfg_mod
    from alpi.service import DEFAULT_ALP_TCP_PORT
    cfg = cfg_mod.load(h)
    port = (cfg.alp or {}).get("tcp_port") or DEFAULT_ALP_TCP_PORT
    host = str((cfg.network or {}).get("host") or "").strip() or "auto"
    return f"{host}:{port} (Noise_XK)"


def _alp_tcp_port_setup(h: Path) -> None:
    """Set the ALP peer TCP port."""
    from alpi import config as cfg_mod
    from alpi import ui
    from alpi.service import DEFAULT_ALP_TCP_PORT

    cfg = cfg_mod.load(h)
    current_port = (cfg.alp or {}).get("tcp_port") or DEFAULT_ALP_TCP_PORT
    net_host = str((cfg.network or {}).get("host") or "").strip() or "auto-detect"

    ui.banner(
        ui.crumb("setup", "alp-tcp", "tcp"),
        subtitle="Noise_XK over TCP — remote Alpi peers",
        home=h,
    )
    ui.dim(
        "Remote Alpi peers reach this profile over Noise_XK TCP\n"
        "(peers.yaml-pinned only). The address is the shared accessible\n"
        f"address (Network · {net_host}); here you set only the port.\n"
        f"Empty = default {DEFAULT_ALP_TCP_PORT}. The listener is available when\n"
        "a safe address resolves."
    )
    ui._console.print("")

    port_hint = f"[empty = {DEFAULT_ALP_TCP_PORT}]"
    port_s = ui.text(f"Port number (1-65535) {port_hint}:", default=str(current_port))
    if port_s is None:
        return ui.cancelled()
    port_s = (port_s or "").strip()

    alp_cfg = dict(cfg.alp or {})
    alp_cfg.pop("tcp_host", None)  # legacy — address is network.host now

    if not port_s or port_s == str(DEFAULT_ALP_TCP_PORT):
        # Default → drop the key (config stays minimal); still binds the default.
        alp_cfg.pop("tcp_port", None)
        cfg.alp = alp_cfg
        cfg_mod.save(cfg)
        msg = _restart_daemon_for_apply(home._ROOT)
        ui.ok_and_wait(f"ALP TCP on {net_host}:{DEFAULT_ALP_TCP_PORT} (default){msg}")
        return

    try:
        port = int(port_s)
    except ValueError:
        ui.fail_and_wait(f"not a valid port: {port_s!r}")
        return
    if not (1 <= port <= 65535):
        ui.fail_and_wait(f"port out of range: {port} (expected 1-65535)")
        return

    alp_cfg["tcp_port"] = port
    cfg.alp = alp_cfg
    cfg_mod.save(cfg)
    msg = _restart_daemon_for_apply(home._ROOT)
    ui.ok_and_wait(f"ALP TCP on {net_host}:{port}{msg}")


def _devices_status(h: Path) -> str:
    from alpi.host import connections as connections_mod
    from alpi.host.network import resolve_host_endpoints

    if not resolve_host_endpoints(h):
        return "no network"
    n = len(connections_mod.list_connections())
    return f"{n} paired" if n else "ready"


def _devices_setup(h: Path) -> None:
    from alpi import ui
    from alpi.host import connections as connections_mod
    from alpi.host.network import resolve_host_endpoints
    from alpi.host.usage import connections_summary

    query = ""
    while True:
        endpoints = resolve_host_endpoints(h)
        items: list = [
            ui.Heading("Connections"),
        ]
        rows = connections_mod.list_connections()
        summary_by_id = {
            row["id"]: row for row in connections_summary()["connections"]
        }
        if not rows:
            items.append(("(no connections yet)", "noop", ""))
        else:
            ranked = []
            for connection in rows:
                public = connections_mod.public_connection(connection)
                summary = summary_by_id.get(public["id"], {})
                last_seen = summary.get("last_seen") or public.get("last_seen")
                search_text = " ".join([
                    public["label"],
                    public["role"],
                    public["status"],
                    *[
                        str(value)
                        for device in public["devices"]
                        for value in (
                            device.get("name"), device.get("client"),
                            device.get("app_version"), device.get("token_id"),
                        )
                        if value
                    ],
                ]).casefold()
                if query and query.casefold() not in search_text:
                    continue
                ranked.append((int(last_seen or 0), public, summary))
            ranked.sort(key=lambda item: (-item[0], item[1]["label"].casefold()))
            shown = ranked[:20]
            search_hint = (
                f"{len(ranked)} matches · {query}"
                if query else f"{len(rows)} total · showing {len(shown)} recent"
            )
            items.append(("Search connections…", "search", search_hint))
            items.append(None)
            for last_seen, public, summary in shown:
                state = " · disabled" if public["status"] == "disabled" else ""
                if public.get("expires_at"):
                    state += f" · {_format_connection_end(public['expires_at']).split(' · ')[0]}"
                hint = (
                    f"{public['role']}{state} · {len(public['devices'])} devices · "
                    f"{int(summary.get('sessions') or 0)} sessions · "
                    f"${float(summary.get('cost_14d') or 0):.2f} / 14d · "
                    f"{_format_last_seen(last_seen)}"
                )
                items.append((public["label"], ("device", public["id"]), hint))
            if not shown:
                items.append(("(no matching connections)", "noop", ""))

        items.append(None)
        items.append(("+ New connection", "add", "label, access and first device"))
        items.append(("Network", "network",
                      _network_row_status(h, endpoints)))

        choice = ui.menu(
            ui.crumb("setup", "connections"),
            items,
            subtitle=_devices_subtitle(h, endpoints),
            home=h,
            close="Done",
        )
        if choice is None:
            return
        if choice == "noop":
            continue
        if choice == "search":
            value = ui.text("Search by connection or device:", default=query)
            if value is not None:
                query = value.strip()
            continue
        if choice == "add":
            _device_add(h, endpoints)
            continue
        if choice == "network":
            _devices_network_setup(h)
            continue
        if isinstance(choice, tuple) and choice[0] == "device":
            _device_detail(h, choice[1])
            continue


def _devices_subtitle(h: Path, endpoints: list[dict[str, str]]) -> str:
    if not endpoints:
        if runtime.is_docker():
            return "remote access not configured — set ALPI_NETWORK_HOST"
        return "no private network address detected"
    primary = endpoints[0]
    extra = f" · +{len(endpoints) - 1} more" if len(endpoints) > 1 else ""
    return f"{primary['url']}{extra}"


def _network_row_status(h: Path, endpoints: list[dict[str, str]]) -> str:
    if not endpoints:
        if runtime.is_docker():
            return "set ALPI_NETWORK_HOST"
        return "auto-detect private address"
    return f"{endpoints[0]['url']} · {len(endpoints)} route{'s' if len(endpoints) != 1 else ''}"


def _format_last_seen(epoch) -> str:
    if not epoch:
        return "never"
    import time as _time
    delta = int(_time.time()) - int(epoch)
    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"


def _format_connection_end(expires_at) -> str:
    if not expires_at:
        return "never"
    import datetime as _dt
    import time as _time

    end = _dt.datetime.fromtimestamp(int(expires_at)).astimezone()
    date = f"{end.day} {end.strftime('%b')}"
    if int(expires_at) <= int(_time.time()):
        return f"ended {date}"
    days = (end.date() - _dt.datetime.now().astimezone().date()).days
    if days <= 0:
        return f"ends today · {date}"
    if days == 1:
        return f"ends tomorrow · {date}"
    return f"ends in {days} days · {date}"


_END_UNCHANGED = object()


def _choose_connection_end(h: Path | None, label: str, current=None, role: str = "member"):
    """Return a timestamp, None for no end, or _END_UNCHANGED when cancelled."""
    from alpi import ui
    from alpi.host import connections as connections_mod

    entries: list = [("Never", "never", "until you disable or delete it")]
    for days in connections_mod.END_PRESET_DAYS:
        end = connections_mod.end_after_days(days)
        entries.append((f"In {days} day{'s' if days > 1 else ''}", days, _format_connection_end(end).split(" · ")[-1]))
    choice = ui.menu(
        ui.crumb("setup", "connections", label, "access ends"),
        entries,
        subtitle=" · ".join(filter(None, (
            f"now: {_format_connection_end(current)}" if current else "every device of the connection stops then",
            "admin: the local console still reaches the daemon after it ends" if role == "admin" else "",
        ))),
        home=h,
        close="Cancel",
    )
    if choice is None:
        return _END_UNCHANGED
    if choice == "never":
        return None
    return connections_mod.end_after_days(int(choice))


def _connection_profile_scope(h: Path, current: list[str] | None = None) -> list[str] | None:
    from alpi import home as home_mod
    from alpi import ui

    available = home_mod.list_profiles(h)
    available_set = set(available)
    while True:
        ui.dim(
            "Restrict this connection to a subset of profiles, or leave blank for\n"
            f"all (available: {', '.join(available)})."
        )
        raw = ui.text(
            "Profiles (comma-separated, blank = all):",
            default=", ".join(current or []),
        )
        if raw is None:
            return None
        candidates = [name.strip() for name in raw.split(",") if name.strip()]
        unknown = [name for name in candidates if name not in available_set]
        if unknown:
            ui.fail(f"unknown profile(s): {', '.join(unknown)}")
            continue
        return list(dict.fromkeys(candidates))


def _choose_pairing_endpoint(h: Path, endpoints: list[dict[str, str]]) -> dict[str, str] | None:
    from alpi import ui

    if len(endpoints) == 1:
        return endpoints[0]
    choice = ui.menu(
        ui.crumb("setup", "connections", "route"),
        [(row["url"], row["url"], "default" if index == 0 else "")
         for index, row in enumerate(endpoints)],
        subtitle="choose the route encoded in this pairing code",
        home=h,
        close="Cancel",
    )
    return next((row for row in endpoints if row["url"] == choice), None)


def _pairing_code_data(
    endpoint_url: str, pairing_name: str, pairing_token: str, connection_id: str,
) -> tuple[dict[str, str], str]:
    from urllib.parse import urlencode

    payload = {
        "u": endpoint_url,
        "n": pairing_name,
        "g": pairing_token,
        "c": connection_id,
    }
    link = "alpi://device?" + urlencode({
        "url": endpoint_url,
        "name": pairing_name,
        "pairing_token": pairing_token,
        "connection_id": connection_id,
    })
    return payload, link


def _device_add(h: Path, endpoints: list[dict[str, str]]) -> None:
    from alpi import ui
    from alpi.host import connections as connections_mod
    from alpi.host.network import resolve_host_pairing_name

    if not endpoints:
        ui.banner(
            ui.crumb("setup", "connections", "new"),
            subtitle="cannot pair — no network",
            home=h,
        )
        if runtime.is_docker():
            ui.fail(
                "Set the advertised host first.\n"
                "Set ALPI_NETWORK_HOST to a reachable private IP for direct WS,\n"
                "or configure a certificate-validated WSS route for a hostname."
            )
        else:
            ui.fail(
                "No private network address was detected.\n"
                "Connect the machine to a reachable private network or configure one."
            )
        ui.press_enter()
        return

    endpoint = _choose_pairing_endpoint(h, endpoints)
    if endpoint is None:
        return ui.cancelled()
    endpoint_url = endpoint["url"]

    ui.banner(
        ui.crumb("setup", "connections", "new"),
        subtitle=f"create connection · {endpoint_url}",
        home=h,
    )
    ui._console.print("")
    label = ui.text("Label (e.g. Javi, Support):", default="")
    if label is None:
        return ui.cancelled()

    grant_admin = ui.confirm(
        "Grant admin access? — full control of this machine: can add MCP servers and approve commands",
        default=False,
    )
    role = "admin" if grant_admin else "member"

    profile_scope: list[str] = []
    session_scope = "connection"
    if role == "member":
        selected = _connection_profile_scope(h)
        if selected is None:
            return ui.cancelled()
        profile_scope = selected
        if ui.confirm(
            "Keep each device's sessions private? — for one connection shared by several people",
            default=False,
        ):
            session_scope = "device"

    expires_at = _choose_connection_end(h, label or "connection", role=role)
    if expires_at is _END_UNCHANGED:
        return ui.cancelled()

    connection, pairing = connections_mod.create_pairing_connection(
        label=label or "connection", role=role, profile_scope=profile_scope,
        session_scope=session_scope, expires_at=expires_at,
    )

    import io
    import json

    import qrcode

    pairing_name = resolve_host_pairing_name(h)
    payload, link = _pairing_code_data(
        endpoint_url, pairing_name, pairing["token"], connection["id"],
    )

    ui.banner(
        ui.crumb("setup", "connections", "new", connection["label"]),
        subtitle=f"scan once · {endpoint['label']} · {endpoint_url}",
        home=h,
    )
    ui._console.print("")
    with ui.activity("generating pairing QR…"):
        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            border=1,
        )
        qr.add_data(json.dumps(payload, separators=(",", ":")))
        qr.make(fit=True)
        buf = io.StringIO()
        qr.print_ascii(out=buf, invert=True)
    ui._console.print(buf.getvalue())
    ui._console.print(f"[dim]label:    [/dim] {connection['label']}")
    ui._console.print(f"[dim]role:     [/dim] {connection['role']}")
    ui._console.print(f"[dim]access:   [/dim] {_format_connection_end(connection.get('expires_at'))}")
    ui._console.print("[dim]status:   [/dim] pending · expires in 10 minutes")
    _print_pairing_link(link, "desktop:  ")
    ui._console.print("")
    ui.dim(
        "Scan the QR from mobile or paste the desktop link into the desktop app.\n"
        "This one-time link adds the first device to the connection.\n"
        "It becomes invalid after the first successful exchange or after 10 minutes."
    )
    ui.press_enter()
    status = connections_mod.pairing_status(connection["id"], pairing["id"])
    if status and status["status"] == "consumed":
        ui.ok("pairing code used — generate a new code if the client did not save it")
    elif status and status["status"] == "expired":
        ui.warn("pairing expired")
    elif status and status["status"] == "pending":
        connections_mod.cancel_pairing(connection["id"], pairing["id"])
        ui.dim("pairing cancelled")


def _print_pairing_link(link: str, label: str) -> None:
    from alpi import ui

    # soft_wrap keeps the link one logical line: a hard wrap puts a newline inside pairing_token when copied from the terminal.
    ui._console.print(f"[dim]{label}[/dim] {link}", soft_wrap=True)


def _devices_network_setup(h: Path) -> None:
    from alpi import config as cfg_mod
    from alpi import ui
    from alpi.host.network import (
        normalize_host_endpoints,
        resolve_host_endpoint,
        resolve_host_tcp_port,
    )

    cfg = cfg_mod.load(h)
    host_cfg = dict(cfg.host or {})
    current_name = str(host_cfg.get("device_name") or "").strip()
    current_endpoints = host_cfg.get("endpoints") or []
    endpoint = resolve_host_endpoint(h)
    address = endpoint[0] if endpoint else ""
    current_port = resolve_host_tcp_port(h)
    environment_port = str(os.environ.get("ALPI_HOST_TCP_PORT") or "").strip()
    try:
        parsed_environment_port = int(environment_port)
    except ValueError:
        parsed_environment_port = 0
    port_managed_by_environment = 1 <= parsed_environment_port <= 65535

    subtitle = (
        "how mobile and desktop clients reach this container"
        if runtime.is_docker()
        else "how mobile and desktop clients reach this machine"
    )
    ui.banner(
        ui.crumb("setup", "connections", "network"),
        subtitle=subtitle,
        home=h,
    )
    ui.dim(f"Address: {address or 'unavailable'}")
    if not address and runtime.is_docker():
        ui.dim(
            "Set ALPI_NETWORK_HOST in the container environment so clients can\n"
            "reach this instance."
        )
    elif not address:
        ui.dim(
            "Connect this machine to a reachable private network before pairing."
        )
    ui._console.print("")

    port_changed = False
    if port_managed_by_environment:
        ui.dim(
            f"Port: {current_port}\n"
            "Source: ALPI_HOST_TCP_PORT. Change the environment variable and\n"
            "the matching Docker port mapping, then recreate the container."
        )
        ui._console.print("")
    else:
        port_raw = ui.text("Port:", default=str(current_port))
        if port_raw is None:
            return ui.cancelled()
        try:
            listen_port = int(port_raw)
        except ValueError:
            listen_port = 0
        if not 1 <= listen_port <= 65535:
            ui.fail("Listen port must be between 1 and 65535.")
            ui.press_enter()
            return
        port_changed = listen_port != current_port
        if listen_port == 49200:
            host_cfg.pop("tcp_port", None)
        else:
            host_cfg["tcp_port"] = listen_port

    effective_port = current_port if port_managed_by_environment else listen_port

    instance_name = ui.text(
        "Instance name [blank = machine hostname]:",
        default=current_name,
    )
    if instance_name is None:
        return ui.cancelled()
    instance_name = instance_name.strip()

    if instance_name:
        host_cfg["device_name"] = instance_name
    else:
        host_cfg.pop("device_name", None)

    private_route = "unavailable"
    if address:
        host_text = f"[{address}]" if ":" in address else address
        try:
            private_rows = normalize_host_endpoints([{
                "label": "Private",
                "url": f"ws://{host_text}:{effective_port}",
            }])
        except ValueError:
            private_rows = []
        if private_rows:
            private_route = private_rows[0]["url"]
    ui.dim(f"Private route: {private_route}")
    ui._console.print("")

    current_public = next(
        (
            str(row.get("url") or "")
            for row in current_endpoints
            if str(row.get("url") or "").startswith("wss://")
        ),
        "",
    )
    public_raw = ui.text(
        "Public WSS route [blank = off]:",
        default=current_public,
    )
    if public_raw is None:
        return ui.cancelled()
    public_raw = public_raw.strip()
    if public_raw and not public_raw.startswith("wss://"):
        ui.fail("Public route must use wss://.")
        ui.press_enter()
        return
    try:
        public_rows = normalize_host_endpoints(
            [{"label": "Public", "url": public_raw}] if public_raw else []
        )
    except ValueError as exc:
        ui.fail(str(exc))
        ui.press_enter()
        return
    if public_rows:
        host_cfg["endpoints"] = public_rows
    else:
        host_cfg.pop("endpoints", None)

    cfg.host = host_cfg
    cfg_mod.save(cfg)
    restart_message = _restart_daemon_for_apply(home._ROOT) if port_changed else ""
    name_target = instance_name or "machine hostname"
    public_target = public_rows[0]["url"] if public_rows else "off"
    address_target = f"{address}:{effective_port}" if address else "unavailable"
    ui.ok_and_wait(
        f"address: {address_target}, "
        f"name: {name_target}, private route: {private_route}, "
        f"public route: {public_target}{restart_message}"
    )


def _device_detail(h: Path, connection_id: str) -> None:
    from alpi import ui
    from alpi import variables as variables_mod
    from alpi.host import connections as connections_mod
    from alpi.host.network import resolve_host_endpoints
    from alpi.host.usage import connections_summary

    while True:
        target = next(
            (row for row in connections_mod.list_connections() if row["id"] == connection_id),
            None,
        )
        if target is None:
            return
        public = connections_mod.public_connection(target)
        summary = next(
            (
                row for row in connections_summary()["connections"]
                if row["id"] == connection_id
            ),
            {},
        )
        scope = public.get("profile_scope") or []
        profiles_display = "all" if public["role"] == "admin" or not scope else ", ".join(scope)
        session_scope = public.get("session_scope") or "connection"
        entries: list = [
            ("Role", "noop", public["role"]),
            ("Profiles", "noop", profiles_display),
            ("Session scope", "session_scope", "per device" if session_scope == "device" else "per connection"),
            ("Variables", "variables", variables_mod.policy_text(public["variables"]) or "none"),
            ("Status", "noop", public["status"]),
            ("Access ends", "expires", _format_connection_end(public.get("expires_at"))),
            ("Last seen", "noop", _format_last_seen(public.get("last_seen"))),
            ("Sessions", "noop", str(int(summary.get("sessions") or 0))),
            (
                "Usage (14 days)",
                "noop",
                f"${float(summary.get('cost_14d') or 0):.2f} · "
                f"{int(summary.get('tokens_14d') or 0):,} tokens",
            ),
            None,
            ui.Heading("Devices"),
            *[
                (
                    device.get("name") or f"{device.get('client', 'unknown')} device",
                    ("revoke_device", device["id"]),
                    " · ".join(filter(None, (
                        device.get("client", "unknown"),
                        device.get("app_version"),
                        _format_last_seen(device.get("last_seen")),
                        "provisioner" if device.get("provisioner") else "",
                    ))),
                )
                for device in public["devices"]
                if device.get("status") != "deleted"
            ],
            ("+ Add device", "add_device", "generate another pairing link"),
            None,
            ("Rename", "rename", ""),
        ]
        if public["role"] != "admin":
            entries.append(("Edit profiles", "scope", "blank = all"))
        entries.extend([
            ("Toggle role", "role", "admin / member"),
            ("Enable" if public["status"] == "disabled" else "Disable", "status", "keeps sessions and usage"),
            ("Delete", "delete", "revokes every linked device"),
        ])
        choice = ui.menu(
            ui.crumb("setup", "connections", public["label"]),
            entries,
            subtitle="connection detail",
            home=None,
            close="Back",
        )
        if choice is None:
            return
        if choice == "rename":
            label = ui.text("New label:", default=public["label"])
            if label:
                connections_mod.update_connection(connection_id, label=label)
        elif choice == "add_device":
            endpoints = resolve_host_endpoints(h)
            if not endpoints:
                ui.fail("No advertised host is available.")
                ui.press_enter()
                continue
            endpoint = _choose_pairing_endpoint(h, endpoints)
            if endpoint is None:
                continue
            provisioner = ui.confirm(
                "Grant provisioning? — this device can add and revoke sibling devices",
                default=False,
            )
            connection, pairing = connections_mod.create_device_pairing(
                connection_id, provisioner=provisioner,
            )
            _show_connection_pairing(h, endpoint, connection, pairing)
        elif choice == "expires":
            expires_at = _choose_connection_end(
                None, public["label"], public.get("expires_at"), public["role"],
            )
            if expires_at is not _END_UNCHANGED:
                connections_mod.update_connection(connection_id, expires_at=expires_at)
        elif choice == "session_scope":
            target_scope = "connection" if session_scope == "device" else "device"
            prompt = (
                "Keep each device's sessions private? Devices stop seeing each other's "
                "conversations, earlier ones included; only sessions from before alpi 0.15.20 stay shared."
                if target_scope == "device"
                else "Share sessions across devices? Every device of this connection "
                "sees every conversation, including ones created while private."
            )
            if ui.confirm(prompt, default=False):
                connections_mod.update_connection(connection_id, session_scope=target_scope)
        elif choice == "variables":
            typed = ui.text(
                "Variables its messages may carry (level=public,client; domains=*; blank = none):",
                default=variables_mod.policy_text(public["variables"]),
            )
            if typed is not None:
                try:
                    connections_mod.update_connection(
                        connection_id, variables=variables_mod.policy_from_text(typed),
                    )
                except variables_mod.VariablesError as exc:
                    ui.fail(str(exc))
                    ui.press_enter()
        elif isinstance(choice, tuple) and choice[0] == "revoke_device":
            device = next(
                (row for row in public["devices"] if row["id"] == choice[1]),
                None,
            )
            if device and ui.confirm(
                f"Revoke {device.get('name') or device.get('client') or 'device'}? "
                "This device loses access immediately; other devices keep working.",
                default=False,
            ):
                connections_mod.revoke_device(connection_id, choice[1])
        elif choice == "scope" and public["role"] != "admin":
            selected = _connection_profile_scope(h, scope)
            if selected is not None:
                connections_mod.update_connection(
                    connection_id,
                    profile_scope=selected,
                )
        elif choice == "role":
            role = "member" if public["role"] == "admin" else "admin"
            warning = " — full control of this machine: can add MCP servers and approve commands" if role == "admin" else ""
            if ui.confirm(f"Change {public['label']} to {role}?{warning}", default=False):
                connections_mod.update_connection(connection_id, role=role)
        elif choice == "status":
            status = "active" if public["status"] == "disabled" else "disabled"
            if status == "active" or ui.confirm(
                f"Disable {public['label']}? Its {len(public['devices'])} linked devices "
                "will go offline. Sessions and usage remain.",
                default=False,
            ):
                connections_mod.update_connection(connection_id, status=status)
        elif choice == "delete":
            if ui.confirm(f"Delete {public['label']} and revoke all devices?", default=False):
                typed = ui.text(f"Type '{public['label']}' to confirm")
                if (typed or "").strip() == public["label"]:
                    connections_mod.delete_connection(connection_id)
                    ui.ok_and_wait("connection deleted")
                    return
                ui.cancelled()


def _show_connection_pairing(h: Path, endpoint, connection, pairing) -> None:
    from alpi import ui
    from alpi.host.network import resolve_host_pairing_name
    import io
    import json
    import qrcode

    endpoint_url = endpoint["url"]
    name = resolve_host_pairing_name(h)
    payload, link = _pairing_code_data(
        endpoint_url, name, pairing["token"], connection["id"],
    )
    ui.banner(
        ui.crumb("setup", "connections", connection["label"], "add device"),
        subtitle=f"scan once · {endpoint['label']} · {endpoint_url}",
        home=h,
    )
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=1)
    qr.add_data(json.dumps(payload, separators=(",", ":")))
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    ui._console.print(buf.getvalue())
    _print_pairing_link(link, "desktop:")
    ui._console.print("[dim]status: [/dim] pending · expires in 10 minutes")
    ui.press_enter()
    from alpi.host import connections as connections_mod
    status = connections_mod.pairing_status(connection["id"], pairing["id"])
    if status and status["status"] == "consumed":
        ui.ok("pairing code used — generate a new code if the client did not save it")
    elif status and status["status"] == "expired":
        ui.warn("pairing expired")
    elif status and status["status"] == "pending":
        connections_mod.cancel_pairing(connection["id"], pairing["id"])
        ui.dim("pairing cancelled")


def _workgroups_status(h: Path) -> str:
    from alpi.alp import subscription as sub_mod
    from alpi.alp import workgroup as wg_mod

    hub_n = len(wg_mod.list_workgroups(h))
    sub_n = len(sub_mod.load(h))
    if hub_n == 0 and sub_n == 0:
        return "none"
    parts = []
    if hub_n:
        parts.append(f"{hub_n} hosting")
    if sub_n:
        parts.append(f"{sub_n} joined")
    return " · ".join(parts)


def _peers_status(h: Path) -> str:
    from alpi.alp import peers as peers_mod
    from alpi.alp import pending as pending_mod

    count = len(peers_mod.load(h))
    pending = len(pending_mod.load(h))
    base = "none pinned" if count == 0 else f"{count} pinned"
    if pending:
        word = "invite" if pending == 1 else "invites"
        return f"{base} · {pending} {word} pending"
    return base


def _doctor_status(h: Path, profile: str) -> str:
    return "open to run checks"


def _doctor_wizard(h: Path, profile: str) -> None:
    from alpi import doctor, ui

    ui.banner(ui.crumb("setup", "doctor"), subtitle="health check", home=h)
    ui._console.print("")
    doctor.run_and_render(ui._console, h, profile, __version__)
    ui._console.print("")
    ui.press_enter()


def _profile_from_home(h: Path) -> str:
    from alpi.home import _ROOT

    if h == _ROOT:
        return "default"
    try:
        return h.relative_to(_ROOT / "profiles").parts[0]
    except Exception:  # noqa: BLE001
        return h.name


def _read_profile_env(h: Path) -> dict[str, str]:
    env_path = h / ".env"
    if not env_path.exists():
        return {}
    out: dict[str, str] = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip()
    return out


def _email_accounts_status(h: Path) -> str:
    from alpi.mail import accounts as accounts_mod

    rows = accounts_mod.list_accounts(h)
    configured = [r["address"] or r["id"] for r in rows if r["configured"]]
    return ", ".join(configured) if configured else "none"


def _mcp_status(h: Path) -> str:
    try:
        cfg = config.load(h)
    except Exception:  # noqa: BLE001
        return "?"
    servers = (cfg.raw.get("mcp") or {}).get("servers") or {}
    if not servers:
        return "none"
    return ", ".join(sorted(servers.keys()))


def _sandbox_status(cfg: config.Config) -> str:
    term = cfg.tools.terminal
    if not term.sandbox:
        return "off"
    net = "network on" if term.allow_network else "network off"
    return f"on · {net}"


def _budget_status(cfg: config.Config) -> str:
    usd = (cfg.budget or {}).get("daily_usd")
    if isinstance(usd, (int, float)) and usd > 0:
        return f"${float(usd):.2f}/day"
    return "unlimited"


def _budget_setup(h: Path) -> None:
    from alpi import ui

    cfg = config.load(h)
    current_usd = (cfg.budget or {}).get("daily_usd")
    current_kind = "usd" if current_usd is not None else "unlimited"

    items = [
        (
            ("● " if current_kind == "unlimited" else "  ") + "Unlimited",
            "unlimited",
            "no daily ceiling",
        ),
        (
            ("● " if current_kind == "usd" else "  ") + "Daily USD cap",
            "usd",
            "measured in dollars — the only spend cap",
        ),
    ]
    kind = ui.menu(
        ui.crumb("setup", "budget"),
        items,
        subtitle="daily spend cap for this profile · USD or unlimited",
        home=h,
        close="Back",
    )
    if kind is None:
        return
    if kind == "unlimited":
        cfg.budget = {}
        config.save(cfg)
        ui.ok_and_wait("budget cleared — unlimited")
        return

    default_s = str(current_usd) if current_usd is not None else ""
    raw = ui.text(
        "Daily USD cap (must be > 0):",
        default=default_s,
    )
    if raw is None:
        return ui.cancelled()
    raw = (raw or "").strip()
    if not raw:
        ui.fail_and_wait("USD cap required (or pick Unlimited)")
        return
    try:
        v = float(raw)
    except ValueError:
        ui.fail_and_wait(f"not a number: {raw!r}")
        return
    if v <= 0:
        ui.fail_and_wait("USD cap must be > 0")
        return
    cfg.budget = {"daily_usd": v}
    config.save(cfg)
    ui.ok_and_wait(f"cap: ${v:.2f}/day")


def _appearance_status(cfg: config.Config) -> str:
    from alpi import appearance

    return appearance.pair_name(cfg.tui, cfg.home)


def _appearance_setup(h: Path) -> None:
    from alpi import appearance, palette, ui

    if appearance.is_default(h):
        ui.ok_and_wait(appearance.LOCKED_MESSAGE)
        return
    cfg = config.load(h)
    shape, _accent = appearance.current(cfg.tui)
    picked = ui.menu(
        ui.crumb("setup", "appearance"),
        [(name, name, "current" if name == shape else "") for name in palette.SHAPES],
        subtitle=f"shape · {appearance.pair_name(cfg.tui)}",
        home=h,
        close="Back",
    )
    if picked is None:
        return
    colour = ui.menu(
        ui.crumb("setup", "appearance"),
        [("keep the current colour", "", ""), *[(name, hex_, hex_) for name, hex_ in appearance.ACCENTS]],
        subtitle=f"colour for the {picked}",
        home=h,
        close="Back",
    )
    if colour is None:
        return
    name = appearance.apply(h, picked, colour or None)
    ui.ok_and_wait(f"appearance set: {name}")


def _identity_status(cfg: config.Config) -> str:
    bio = (cfg.public_bio or "").strip()
    if not bio:
        return "not set · peers see handle only"
    if len(bio) <= 60:
        return bio
    return bio[:59] + "…"


def _identity_setup(h: Path) -> None:
    """Edit the public_bio; next workgroup.join carries the new value."""
    from alpi import ui

    cfg = config.load(h)

    ui.banner(
        ui.crumb("setup", "identity"),
        subtitle=_identity_status(cfg),
        home=h,
    )
    ui.dim(
        "Public bio is your one-line tag-line ('product engineer —\n"
        "velocity, ships fast'). It is sent on every workgroup.join\n"
        "and rendered in other members' agent prompts so they know\n"
        "what you do without having to ask.\n\n"
        "AGENT.md stays private — this is the deliberate cross-agent\n"
        "introduction. Visible to anyone who joins a workgroup with\n"
        "you (so think 'business card', not personal notes).\n\n"
        "Empty = keep current · `clear` = unset · `draft` = synthesize\n"
        "a draft from your AGENT.md (one LLM call, you can edit it)."
    )
    ui._console.print("")

    current = cfg.public_bio or ""
    raw = ui.text("Public bio", default=current)
    if raw is None:
        return ui.cancelled()
    raw = raw.strip()
    if not raw:
        ui.ok_and_wait("bio unchanged")
        return
    if raw.lower() == "clear":
        cfg.public_bio = ""
        config.save(cfg)
        ui.ok_and_wait("bio cleared — peers will see handle only")
        return
    if raw.lower() == "draft":
        drafted = _draft_bio_from_agent(h, cfg)
        if drafted is None:
            return
        edited = ui.text("Edit the draft (Enter to accept):", default=drafted)
        if edited is None:
            return ui.cancelled()
        raw = (edited or "").strip()
        if not raw:
            ui.ok_and_wait("bio unchanged")
            return
    if len(raw) > 200:
        raw = raw[:200]
        ui.dim("(truncated to 200 chars)")
    cfg.public_bio = raw
    config.save(cfg)
    ui.ok_and_wait(f"bio set: {raw}")


def _draft_bio_from_agent(h: Path, cfg: config.Config) -> str | None:
    """TUI wrapper around ``alpi.identity.draft_bio_from_agent``."""
    from alpi import identity, ui

    if not cfg.model:
        ui.fail_and_wait("no model configured — set one in setup → Model")
        return None
    ui.dim("synthesizing one-line bio from AGENT.md…")
    try:
        return identity.draft_bio_from_agent(h, cfg)
    except ValueError as e:
        ui.fail_and_wait(str(e))
        return None
    except Exception as e:  # noqa: BLE001
        ui.fail_and_wait(f"draft failed: {e}")
        return None


def _workspace_status(cfg: config.Config) -> str:
    if cfg.workspace_path is not None:
        return str(cfg.workspace_path)
    return "not set · falls back to cwd"


def _workspace_setup(h: Path) -> None:
    """Pick the workspace directory; default root for relative paths in file tools and the shell sandbox."""
    from alpi import ui

    cfg = config.load(h)

    ui.banner(
        ui.crumb("setup", "workspace"),
        subtitle=_workspace_status(cfg),
        home=h,
    )
    ui.dim(
        "Default root for relative paths in file tools and terminal.\n"
        "Unset → falls back to the cwd at launch. Not a wall: real\n"
        "isolation is the opt-in Sandbox.\n\n"
        "Empty = keep current; type `clear` to unset."
    )
    ui._console.print("")

    current = cfg.workspace or ""
    raw = ui.text("Workspace directory", default=current)
    if raw is None:
        return ui.cancelled()
    raw = raw.strip()
    if not raw:
        ui.ok_and_wait("workspace unchanged")
        return
    if raw.lower() == "clear":
        cfg.workspace = ""
        config.save(cfg)
        ui.ok_and_wait("workspace cleared — will use cwd at launch")
        return
    try:
        p = Path(raw).expanduser().resolve()
    except Exception as e:  # noqa: BLE001
        ui.fail_and_wait(f"bad path: {e}")
        return
    if not p.is_dir():
        ui.fail_and_wait(f"not a directory (or doesn't exist): {p}")
        return
    cfg.workspace = str(p)
    config.save(cfg)
    ui.ok_and_wait(f"workspace set to {p}")


def _sandbox_setup(h: Path) -> None:
    """Pick the desired sandbox posture for the current profile."""
    from alpi import ui

    while True:
        cfg = config.load(h)

        ui.banner(
            ui.crumb("setup", "sandbox"),
            subtitle=_sandbox_status(cfg),
            home=h,
        )
        ui.dim(
            "Wraps shell commands in sandbox-exec (macOS) or bubblewrap (Linux):\n"
            "kernel blocks writes outside workspace + ~/.alpi, network denied\n"
            "unless opted in.\n\n"
            "Recommended for unattended profiles (scheduler, sub-agents).\n"
            "Trade-offs: SSH push, Homebrew on Apple Silicon, and docker may break\n"
            "— keep off in your main dev profile."
        )
        ui._console.print("")

        choice = ui.menu(
            "",
            [
                ("Enable sandbox", "enable"),
                ("Disable sandbox", "disable"),
            ],
            home=h,
            close="Back",
        )
        if choice is None:
            return
        if choice == "disable":
            cfg.tools.terminal.sandbox = False
            cfg.tools.terminal.allow_network = False
            config.save(cfg)
            ui.ok_and_wait("sandbox disabled")
            return

        cfg.tools.terminal.sandbox = True
        config.save(cfg)

        ui.banner(
            ui.crumb("setup", "sandbox", "network"),
            subtitle="allow network inside the sandbox?",
            home=h,
        )
        ui.dim(
            "Denied → sub-processes can't open sockets. Safest default; blocks any\n"
            "exfil attempt by a compromised command.\n\n"
            "Allowed → sub-processes can reach the internet. Needed for git push,\n"
            "npm / pip install, curl, docker pull, etc. Most unattended profiles\n"
            "still need this because they fetch external data."
        )
        ui._console.print("")

        net = ui.menu(
            "",
            [
                ("Deny network (isolated)", "deny"),
                ("Allow network (git push, npm, curl…)", "allow"),
            ],
            home=h,
            close="Back",
        )
        if net is None:
            return
        cfg.tools.terminal.allow_network = net == "allow"
        config.save(cfg)
        ui.ok_and_wait(
            f"sandbox enabled · network {'on' if cfg.tools.terminal.allow_network else 'off'}"
        )
        return


_VOICE_SHORTLIST: list[tuple[str, str, str]] = [
    ("en-US-AriaNeural", "Aria", "English (US) · female"),
    ("en-US-GuyNeural", "Guy", "English (US) · male"),
    ("en-US-JennyNeural", "Jenny", "English (US) · female"),
    ("en-GB-SoniaNeural", "Sonia", "English (UK) · female"),
    ("en-GB-RyanNeural", "Ryan", "English (UK) · male"),
    ("en-AU-NatashaNeural", "Natasha", "English (AU) · female"),
    ("en-AU-WilliamNeural", "William", "English (AU) · male"),
    ("es-ES-ElviraNeural", "Elvira", "Spanish (Spain) · female"),
    ("es-ES-AlvaroNeural", "Alvaro", "Spanish (Spain) · male"),
    ("es-MX-DaliaNeural", "Dalia", "Spanish (Mexico) · female"),
    ("fr-FR-DeniseNeural", "Denise", "French (France) · female"),
    ("fr-FR-HenriNeural", "Henri", "French (France) · male"),
    ("de-DE-KatjaNeural", "Katja", "German · female"),
    ("it-IT-ElsaNeural", "Elsa", "Italian · female"),
    ("pt-BR-FranciscaNeural", "Francisca", "Portuguese (Brazil) · female"),
]


def _voice_display(voice_id: str) -> str:
    for vid, name, _ in _VOICE_SHORTLIST:
        if vid == voice_id:
            locale = "-".join(voice_id.split("-", 2)[:2])
            return f"{name} ({locale})"
    return voice_id


def _voice_status(cfg: config.Config) -> str:
    return _voice_display(cfg.tools.tts.voice)


def _tiers_status(cfg: config.Config) -> str:
    from alpi.model_selector import tiers_status
    return tiers_status(cfg)


def _voice_setup(h: Path) -> None:
    """Pick the Edge TTS voice for the `tts` tool."""
    from alpi import ui

    while True:
        cfg = config.load(h)

        ui.banner(
            ui.crumb("setup", "voice"),
            subtitle=_voice_status(cfg),
            home=h,
        )
        ui.dim(
            "Default voice for audio output. Any pick is permanent until "
            "you change it here."
        )
        ui._console.print("")

        accent = (cfg.tui or {}).get("accent", "") or ""
        collected: list[tuple[str, str, str, bool]] = []
        for vid, name, desc in _VOICE_SHORTLIST:
            collected.append((name, desc, vid, vid == cfg.tools.tts.voice))
        width = max(len(lab) for lab, _s, _v, _a in collected)

        items: list = []
        for label, status, value, active in collected:
            if active:
                items.append(
                    (
                        ui.row_accent(label, status, accent, width=width),
                        value,
                    )
                )
            else:
                items.append(
                    (
                        ui.row(label, status, width=width),
                        value,
                    )
                )

        choice = ui.menu("", items, home=h, close="Back")
        if choice is None:
            return

        cfg.tools.tts.voice = choice
        config.save(cfg)
        ui.ok_and_wait(f"voice set to {_voice_display(cfg.tools.tts.voice)}")
        return


def _cleanup_categories(h: Path) -> list[dict]:
    from alpi.cleanup import categories
    return categories(h)


def _schedules_status(h: Path) -> str:
    from alpi.scheduler import jobs_store

    try:
        jobs = jobs_store.read(h)
    except Exception:  # noqa: BLE001
        return "jobs.json unreadable"
    if not jobs:
        return "no jobs"
    paused = sum(1 for j in jobs if j.get("paused"))
    label = f"{len(jobs)} job{'s' if len(jobs) != 1 else ''}"
    return f"{label} · {paused} paused" if paused else label


def _schedules_setup(h: Path) -> None:
    from alpi import ui
    from alpi.scheduler import jobs_store

    while True:
        try:
            jobs = jobs_store.read(h)
        except jobs_store.CorruptJobsFile as e:
            ui.fail(f"jobs.json corrupt: {e}")
            return
        if not jobs:
            ui.ok_and_wait("no scheduled jobs — add one via chat (`schedule` tool)")
            return
        items: list = []
        for j in jobs:
            when = j.get("expression") or j.get("run_at") or f"{j.get('after_hours')}h idle"
            title = j.get("title") or (j.get("prompt") or "")[:50].replace("\n", " ")
            flags = " · paused" if j.get("paused") else ""
            items.append((title, j.get("id"), f"[{j.get('kind', 'cron')}] {when}{flags}"))
        choice = ui.menu(
            ui.crumb("setup", "schedules"), items, home=h, close="Back",
        )
        if choice is None:
            return
        job = next((j for j in jobs if j.get("id") == choice), None)
        if job is None:
            continue
        actions = [
            ("Fire now", "fire", "run this job immediately"),
            ("Resume" if job.get("paused") else "Pause", "toggle",
             "auto-fire stays off while paused"),
            ("Delete", "delete", "remove the job permanently"),
        ]
        action = ui.menu(
            job.get("title") or str(job.get("id")), actions, home=h, close="Back",
        )
        if action == "fire":
            from alpi.scheduler.run import fire_from_console
            ok, msg = fire_from_console(h, str(job.get("id")))
            ui.ok_and_wait(f"{'OK' if ok else 'FAIL'} — {msg}")
        elif action == "toggle":
            # Mirrors host.schedule.set_paused exactly: flip the flag, never touch last_run_at.
            def _toggle(current: list[dict]) -> list[dict] | None:
                for row in current:
                    if row.get("id") == job.get("id"):
                        row["paused"] = not job.get("paused")
                        return current
                return None
            jobs_store.update(h, _toggle)
            ui.ok_and_wait("job updated")
        elif action == "delete":
            if not ui.confirm(f"  Delete job {job.get('id')}?", default=False):
                continue
            def _drop(current: list[dict]) -> list[dict] | None:
                kept = [row for row in current if row.get("id") != job.get("id")]
                return kept if len(kept) != len(current) else None
            jobs_store.update(h, _drop)
            ui.ok_and_wait("job deleted")


def _cleanup_status(h: Path) -> str:
    from alpi import home as home_mod

    from alpi.cleanup import item_count

    cats = _cleanup_categories(h)
    total = sum(c["size"] for c in cats)
    items = sum(item_count(c) for c in cats)
    if not total and not items:
        return "nothing to clean"
    if not total:
        return f"{_items(items)} reclaimable"
    return f"{home_mod.format_bytes(total)} · {_items(items)} reclaimable"


def _items(n: int) -> str:
    return f"{n} item{'s' if n != 1 else ''}"


def _cleanup_setup(h: Path) -> None:
    from alpi import home as home_mod, ui

    from alpi.cleanup import apply as cleanup_apply, item_count

    while True:
        cats = [c for c in _cleanup_categories(h) if item_count(c) > 0]
        safe_cats = [c for c in cats if not c.get("destructive")]
        destructive_cats = [c for c in cats if c.get("destructive")]
        safe_size = sum(c["size"] for c in safe_cats)
        safe_items = sum(item_count(c) for c in safe_cats)

        items: list = []
        if safe_cats:
            items.append((
                "Clean all safe", "__safe__",
                f"{home_mod.format_bytes(safe_size)} · {_items(safe_items)} · caches, logs, knowledge",
            ))
        for c in destructive_cats:
            items.append((
                f"{c['label']} ⚠", c["key"],
                f"{home_mod.format_bytes(c['size'])} · {_items(item_count(c))}",
            ))

        choice = ui.menu(
            ui.crumb("setup", "cleanup"),
            items,
            subtitle=f"profile: {home_mod.shorten_home(h)}" if items else "nothing to reclaim",
            home=h,
            close="Back",
        )
        if choice is None:
            return

        if choice == "__safe__":
            targets = safe_cats
            verb = (
                f"Reclaim {home_mod.format_bytes(safe_size)} · {_items(safe_items)} "
                "of safe storage?"
            )
        else:
            target = next((c for c in destructive_cats if c["key"] == choice), None)
            if target is None:
                continue
            targets = [target]
            verb = (
                f"Delete {_items(item_count(target))} · {home_mod.format_bytes(target['size'])} "
                f"from {target['label']}? This cannot be undone."
            )

        ui._console.print("")
        if not ui.confirm(f"  {verb}", default=False):
            continue

        removed = freed = 0
        errors: list = []
        for c in targets:
            result = cleanup_apply(h, c["key"])
            errors += result.get("errors", [])
            removed += result.get("removed", 0)
            freed += result.get("freed_bytes", 0)
        for err in errors:
            ui.fail(f"could not delete {err}")
        ui.ok_and_wait(f"reclaimed {home_mod.format_bytes(freed)} · {_items(removed)}")


@main.group()
def profile() -> None:
    """Manage profiles (list, show, create, remove)."""


@profile.command("list")
@click.pass_context
def profile_list(ctx: click.Context) -> None:
    """List available profiles with their model, size, and path."""
    from alpi import config as cfg_mod, fold_art, home as home_mod, palette, ui

    active = ctx.obj.get("profile") or "default"

    named: list[str] = []
    root = Path.home() / ".alpi" / "profiles"
    if root.exists():
        named = sorted(p.name for p in root.iterdir() if p.is_dir())

    rows: list[list[str]] = []
    for name in ["default", *named]:
        home_path = (
            Path.home() / ".alpi"
            if name == "default"
            else Path.home() / ".alpi" / "profiles" / name
        )
        try:
            cfg = cfg_mod.load(home_path)
            accent = fold_art.identity(home_path, cfg.tui)[1]
            model = cfg.model or "(no model)"
            active_glyph, _ = fold_art.marker(home_path, cfg.tui)
        except Exception:  # noqa: BLE001
            accent = palette.DEFAULT_ACCENT
            model = "(unreadable)"
            active_glyph = fold_art.FALLBACK_GLYPH
        glyph = active_glyph if name == active else fold_art.FALLBACK_INACTIVE
        name_cell = f"[b]{name}[/b]" if name == active else name
        rows.append(
            [
                f"[{accent}]{glyph}[/{accent}]",
                name_cell,
                model,
                home_mod.profile_size_label(home_path),
                home_mod.shorten_home(home_path),
            ]
        )

    ui.columns(rows)

    if not named:
        click.echo("")
        click.echo("Only the default profile exists. Profiles are optional —")
        click.echo("useful if you want separate memories, bots, or schedules")
        click.echo("for different contexts (work vs. personal, e.g.).")
        click.echo("")
        click.echo("Create one with:")
        click.echo("  alpi profile create work")
        click.echo("  alpi profile create personal")
        click.echo("")
        click.echo("Then use it per-invocation:")
        click.echo("  alpi -p work                  # open TUI in the work profile")
        click.echo("  alias alpiw='alpi -p work'     # shell alias if you live there")


@profile.command("show")
@click.argument("name", required=False)
@click.pass_context
def profile_show(ctx: click.Context, name: str | None) -> None:
    """Show a profile's shape, colour, model and location."""
    from rich.text import Text

    from alpi import appearance, fold_art, palette, ui

    name = name or ctx.obj.get("profile") or "default"
    try:
        h = home.home_for(name)
    except home.InvalidProfileName as e:
        raise click.ClickException(str(e))
    if not h.is_dir():
        raise click.ClickException(f"profile {name!r} does not exist")
    try:
        cfg = config.load(h)
    except Exception as e:  # noqa: BLE001
        raise click.ClickException(f"profile {name!r} has an unreadable config.yaml: {e}")
    shape, accent = fold_art.identity(h, cfg.tui)
    details = [
        ("shape", appearance.pair_name(cfg.tui, h)),
        ("model", cfg.model or "(no model)"),
        ("size", home.profile_size_label(h)),
        ("path", home.shorten_home(h)),
    ]
    from alpi import attention

    lines = [Text(name, style=f"bold {fold_art.name_colour(accent, cfg.tui)}")]
    lines += [Text.assemble((f"{label:<7}", "dim"), value) for label, value in details]
    try:
        fixes = attention.lines(attention.collect(h))
    except Exception:  # noqa: BLE001
        fixes = []
    lines += [Text.assemble((f"{'to fix':<7}", "dim"), line) for line in fixes]
    if fold_art.supports_fold_art(stream=ui._console.file):
        picture = fold_art.art(shape, fold_art.body_colour(accent, cfg.tui), eye=palette.eye_ink(cfg.tui))
        ui._console.print(fold_art.beside(picture, lines))
        return
    lines[0] = Text.assemble((f"{fold_art.FALLBACK_GLYPH} ", accent), lines[0])
    for line in lines:
        ui._console.print(line)


@profile.command("create")
@click.argument("name")
def profile_create(name: str) -> None:
    """Bootstrap a new profile directory with default config."""
    if not name:
        raise click.ClickException("name required")
    try:
        home.validate_profile_name(name)
    except home.InvalidProfileName as e:
        raise click.ClickException(str(e))

    h = home.home_for(name)
    if h.exists() and any(h.iterdir()):
        raise click.ClickException(f"profile {name!r} already exists at {h}")

    _bootstrap(h)
    from alpi import appearance

    click.echo(f"created profile {name!r} at {h}")
    click.echo(f"it wears the {appearance.pair_name(config.load(h).tui)} · change it with /shape or alpi -p {name} setup")
    click.echo(f"use it with: alpi -p {name}")
    click.echo("")
    click.echo("Configure it:")
    click.echo(
        f"  alpi -p {name} setup                          # interactive (API keys + email)"
    )
    default_env = Path.home() / ".alpi" / ".env"
    if default_env.exists():
        click.echo("  # — or, to reuse the default profile's setup:")
        click.echo(f"  cp {default_env} {h / '.env'}")


@profile.command("remove")
@click.argument("name")
@click.option("--yes", is_flag=True, default=False,
              help="Skip the interactive confirmation prompt.")
@click.option("--force", is_flag=True, default=False,
              help="Uninstall an installed service first instead of refusing.")
def profile_remove(name: str, yes: bool, force: bool) -> None:
    """Permanently remove a profile directory after safety checks."""

    from alpi import ui

    if name in {"default", ""}:
        raise click.ClickException("the default profile cannot be removed")
    if "/" in name or name.startswith("."):
        raise click.ClickException(f"invalid profile name: {name!r}")

    h = home.home_for(name)
    if not h.exists():
        profiles_root = home._ROOT / "profiles"
        available = (
            [p.name for p in profiles_root.iterdir() if p.is_dir()]
            if profiles_root.exists()
            else []
        )
        raise click.ClickException(
            f"profile {name!r} does not exist{_suggest(name, available)}",
        )

    if not yes:
        summary = _profile_summary(h)
        ui.banner(f"Remove profile · {name}", subtitle=str(h))
        for line in summary:
            click.echo(f"  {line}")
        click.echo("")
        if not ui.confirm(
            f"Remove profile {name!r}? This cannot be undone.", default=False,
        ):
            ui.cancelled()
            return

    _ = force
    import time as _time
    trash_root = home._ROOT / ".trash"
    trash_root.mkdir(parents=True, exist_ok=True)
    archived = trash_root / f"{name}-{_time.strftime('%Y%m%d-%H%M%S')}"
    h.rename(archived)
    click.echo(f"archived profile {name!r} to {archived}")
    click.echo("(restore with `mv` if needed; auto-swept after 30 days from setup → Cleanup)")


def _profile_summary(home_dir: Path) -> list[str]:
    lines: list[str] = []
    sessions = home_dir / "sessions"
    if sessions.exists():
        files = list(sessions.glob("*.json"))
        lines.append(f"sessions: {len(files)} file(s)")
    memories = home_dir / "memories"
    if memories.exists():
        files = list(memories.glob("*.md"))
        lines.append(f"memories: {len(files)} file(s)")
    skills = home_dir / "skills"
    if skills.exists():
        count = sum(1 for p in skills.rglob("SKILL.md"))
        if count:
            lines.append(f"skills:   {count} user-created")
    env = home_dir / ".env"
    if env.exists():
        lines.append(".env:     present (credentials will be deleted)")
    if not lines:
        lines.append("empty profile — nothing to lose.")
    return lines


def _delete_profile_status(h: Path, profile_name: str) -> str:
    return "Remove all data"


def _delete_profile_wizard(h: Path, profile_name: str) -> bool:
    """Return True if deleted; caller must exit the setup loop."""
    from alpi import ui

    ui.banner(ui.crumb("setup", "danger", f"delete {profile_name}"), subtitle=str(h), home=h)
    ui._console.print("")

    summary = _profile_summary(h)
    for line in summary:
        ui._console.print(f"  {line}")
    ui._console.print("")

    if not ui.confirm(
        f"Delete profile '{profile_name}' — this cannot be undone. Continue?",
        default=False,
    ):
        ui.cancelled()
        return False

    typed = ui.text(f"Type '{profile_name}' to confirm")
    if (typed or "").strip() != profile_name:
        ui.cancelled()
        return False

    try:
        import time as _time
        trash_root = home._ROOT / ".trash"
        trash_root.mkdir(parents=True, exist_ok=True)
        archived = trash_root / f"{profile_name}-{_time.strftime('%Y%m%d-%H%M%S')}"
        h.rename(archived)
    except Exception as e:  # noqa: BLE001
        ui.fail_and_wait(f"rmtree failed: {e}")
        return False

    ui.ok_and_wait(f"profile '{profile_name}' deleted.")
    return True


@main.group()
def peers() -> None:
    """Manage ALP peer identities (spec: docs/ALP.md)."""


@peers.command("key")
@click.pass_context
def peers_key(ctx: click.Context) -> None:
    """Print this profile's ALP public key."""
    from alpi.alp.keys import load_or_generate

    h: Path = ctx.obj["home"]
    kp = load_or_generate(h)
    click.echo(kp.pubkey_b64())


@peers.command("list")
@click.pass_context
def peers_list(ctx: click.Context) -> None:
    """Show pinned peers for this profile."""
    from alpi import ui
    from alpi.alp import peers as peers_mod

    h: Path = ctx.obj["home"]
    entries = peers_mod.load(h)
    if not entries:
        click.echo("no peers pinned. `alpi peers add <id> <pubkey>` to add one.")
        return
    rows: list[list[str]] = []
    for p in entries:
        addr = p.address or "local"
        allow = ", ".join(p.allow) or "—"
        try:
            allowed = p.allowed_tools()
            tools_col = "—" if allowed is None else (", ".join(sorted(allowed)) or "no tools")
        except peers_mod.PolicyError as e:
            tools_col = f"INVALID — {e}"
        rows.append([p.id, p.pubkey[:12] + "…", addr, allow, tools_col])
    click.echo(f"{len(entries)} peer(s):")
    ui.columns(rows)


@peers.command("add")
@click.argument("peer_id")
@click.argument("pubkey_b64")
@click.option(
    "--allow",
    default="link.ping,link.ask",
    help="Comma-separated method allowlist (default: link.ping,link.ask).",
)
@click.option(
    "--address", default=None, help="host:port for inter-machine peers; omit for intra-machine."
)
@click.option("--alias", default="", help="Optional display label.")
@click.option(
    "--allow-tools", default=None,
    help="Comma-separated tool names, `*` patterns or `tool:action` entries an inbound link.ask from this peer may run; everything else is refused. An empty value allows no tool; omit it for no policy.",
)
@click.pass_context
def peers_add(
    ctx: click.Context,
    peer_id: str,
    pubkey_b64: str,
    allow: str,
    address: str | None,
    alias: str,
    allow_tools: str | None,
) -> None:
    """Pin a peer's pubkey + capabilities."""
    import base64

    from alpi.alp import peers as peers_mod

    original_id = peer_id
    peer_id = peer_id.strip().lower()
    if not peer_id:
        raise click.ClickException("peer id cannot be empty")
    if peer_id != original_id.strip():
        click.echo(f"id normalized to {peer_id!r}", err=True)
    pk = pubkey_b64.strip()
    try:
        raw = base64.b64decode(pk, validate=True)
    except Exception:
        raise click.ClickException(
            "invalid pubkey: expected base64-encoded Ed25519 public key"
        )
    if len(raw) != 32:
        raise click.ClickException(
            f"invalid pubkey: Ed25519 keys decode to 32 bytes (got {len(raw)})"
        )

    h: Path = ctx.obj["home"]
    try:
        allowed = peers_mod.parse_allow_arg(allow_tools, peer_id=peer_id)
    except peers_mod.PolicyError as e:
        raise click.ClickException(str(e))
    peer = peers_mod.Peer(
        id=peer_id,
        pubkey=pk,
        alias=alias,
        address=address,
        allow=[m.strip() for m in allow.split(",") if m.strip()],
        tools={} if allowed is None else {"allow": allowed},
    )
    try:
        peers_mod.add(h, peer)
    except ValueError as e:
        raise click.ClickException(str(e))
    if allowed is None:
        policy = ""
    else:
        policy = f", may run only {len(allowed)} tool(s)" if allowed else ", may run no tool"
    click.echo(f"added peer {peer_id!r} ({len(peer.allow)} method(s) allowed{policy})")


@peers.command("tools")
@click.argument("peer_id")
@click.option(
    "--allow", default=None,
    help="Comma-separated tool names, `*` patterns or `tool:action` entries this peer may run; everything else is refused. An empty value allows no tool.",
)
@click.option("--clear", is_flag=True, help="Remove the policy: the peer gets this profile's own tools except session history.")
@click.pass_context
def peers_tools(ctx: click.Context, peer_id: str, allow: str | None, clear: bool) -> None:
    """Show or set the only tools an inbound link.ask from PEER_ID may run."""
    from alpi.alp import peers as peers_mod

    h: Path = ctx.obj["home"]
    peer = peers_mod.get_by_id(h, peer_id)
    if peer is None:
        raise click.ClickException(f"unknown peer {peer_id!r}")
    if clear and allow is not None:
        raise click.ClickException("use either --allow or --clear")
    if clear:
        peers_mod.set_allowed_tools(h, peer_id, None)
        click.echo(f"cleared the tool policy for {peer_id!r}")
        return
    if allow is None:
        try:
            allowed = peer.allowed_tools()
        except peers_mod.PolicyError as e:
            raise click.ClickException(
                f"invalid tool policy — link.ask from {peer_id!r} is refused until fixed: {e}",
            )
        if allowed is None:
            click.echo(f"no tool policy — {peer_id!r} gets this profile's own tools except session history")
        else:
            click.echo(", ".join(sorted(allowed)) or f"{peer_id!r} may run no tool")
        return
    try:
        names = peers_mod.parse_allow_arg(allow, peer_id=peer_id) or []
        peers_mod.set_allowed_tools(h, peer_id, names)
    except peers_mod.PolicyError as e:
        raise click.ClickException(str(e))
    click.echo(
        f"peer {peer_id!r} may run only {len(names)} tool(s): {', '.join(names)}" if names
        else f"peer {peer_id!r} may run no tool",
    )


@peers.command("remove")
@click.argument("peer_id")
@click.pass_context
def peers_remove(ctx: click.Context, peer_id: str) -> None:
    """Remove a peer; one-sided — the remote profile retains its pin until they drop you too."""
    from alpi.alp import peers as peers_mod

    h: Path = ctx.obj["home"]
    if peers_mod.remove(h, peer_id):
        click.echo(f"removed peer {peer_id!r}")
    else:
        available = [p.id for p in peers_mod.load(h)]
        raise click.ClickException(f"no peer {peer_id!r}{_suggest(peer_id, available)}")


@peers.command("ping")
@click.argument("peer_id")
@click.pass_context
def peers_ping(ctx: click.Context, peer_id: str) -> None:
    """Send a link.ping to a pinned peer and print the response."""
    import asyncio
    from alpi.alp import client as alp_client
    from alpi.alp import peers as peers_mod
    from alpi.alp.keys import load_or_generate

    h: Path = ctx.obj["home"]
    peer = peers_mod.get_by_id(h, peer_id)
    if peer is None:
        available = [p.id for p in peers_mod.load(h)]
        raise click.ClickException(
            f"no peer {peer_id!r}{_suggest(peer_id, available)} (see `alpi peers list`)",
        )

    sender = load_or_generate(h)
    try:
        if peer.address:
            host, _, port_s = peer.address.rpartition(":")
            if not host or not port_s.isdigit():
                raise click.ClickException(
                    f"peer {peer_id!r} has an invalid address {peer.address!r}; expected host:port",
                )
            transport = f"tcp://{host}:{port_s}"
            result = asyncio.run(
                alp_client.call_tcp(
                    host=host,
                    port=int(port_s),
                    sender=sender,
                    recipient_pubkey_b64=peer.pubkey,
                    method="link.ping",
                    params={"nonce": "cli"},
                )
            )
        else:
            socket_path = peers_mod.local_socket_path(peer)
            if not socket_path.exists():
                raise click.ClickException(
                    f"target socket not found: {socket_path}\n"
                    f"Start the peer's listener first: "
                    f"`alpi -p {peer_id} alp start`",
                )
            transport = str(socket_path)
            result = asyncio.run(
                alp_client.call(
                    socket_path=socket_path,
                    sender=sender,
                    recipient_pubkey_b64=peer.pubkey,
                    method="link.ping",
                    params={"nonce": "cli"},
                )
            )
    except alp_client.TargetOffline as e:
        raise click.ClickException(f"target-offline: {e}")
    except alp_client.ClientError as e:
        raise click.ClickException(f"transport-error: {e}")
    except alp_client.RemoteError as e:
        raise click.ClickException(f"remote-error: {e}")
    click.echo(
        f"pong from {result.get('agent_name', '?')} "
        f"· version={result.get('version', '?')} "
        f"· nonce={result.get('nonce', '?')} "
        f"· via {transport}"
    )


@peers.command("blob-put")
@click.argument("peer_id")
@click.argument("source", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.pass_context
def peers_blob_put(ctx: click.Context, peer_id: str, source: Path) -> None:
    """Send a file to a peer and print its content hash."""
    import asyncio

    from alpi.alp import blobs
    from alpi.alp import client as alp_client

    h: Path = ctx.obj["home"]
    try:
        result = asyncio.run(blobs.put(h, peer_id, source))
    except (blobs.BlobError, alp_client.ClientError) as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"{result['hash']}  {result['size']} bytes")


@peers.command("blob-get")
@click.argument("peer_id")
@click.argument("blob_hash")
@click.option("--output", "destination", required=True, type=click.Path(path_type=Path))
@click.pass_context
def peers_blob_get(
    ctx: click.Context,
    peer_id: str,
    blob_hash: str,
    destination: Path,
) -> None:
    """Retrieve a content-addressed file from a peer."""
    import asyncio

    from alpi.alp import blobs
    from alpi.alp import client as alp_client

    h: Path = ctx.obj["home"]
    try:
        result = asyncio.run(blobs.get(h, peer_id, blob_hash, destination))
    except (blobs.BlobError, alp_client.ClientError) as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"{result['hash']}  {result['size']} bytes  {result['path']}")


@main.group()
def workgroup() -> None:
    """Manage ALP workgroups; hub verbs (create/kick) vs member verbs (join/post/pull/pause/resume/leave)."""


def _pipelines_summary(pipelines: dict, launch_pipeline: str | None) -> str:
    if not pipelines:
        return ""
    return f"  pipelines: {len(pipelines)} · launch: {launch_pipeline or 'none'}"


def _echo_pipelines(pipelines: dict, launch_pipeline: str | None, phase_map: dict | None = None) -> None:
    if not pipelines:
        return
    click.echo("Pipelines")
    width = max(len(k) for k in pipelines)

    def phase(slug: str) -> str:
        owner = "".join(ch for ch in str(((phase_map or {}).get(slug) or {}).get("owner") or "") if ch.isprintable())
        return f"{slug} @{owner}" if owner else slug

    for key, chain in pipelines.items():
        mark = "   launch" if key == launch_pipeline else ""
        click.echo(f"  {key.ljust(width)}  {' → '.join(phase(slug) for slug in chain)}{mark}")
    if launch_pipeline is None:
        click.echo("  no launch pipeline — trigger a declared pipeline when needed")


def _echo_active_pipeline(home: Path, wg_id: str) -> None:
    # Never inferred from the launch selector: the transcript picks the visible run.
    from alpi.host import workgroup as host_wg

    from alpi.alp import pipeline_queue

    queued = pipeline_queue.positions(home).get(wg_id)
    if queued:
        click.echo(
            f"Queued pipeline: {queued['pipeline']} [position {queued['position']}]"
        )
    try:
        state = host_wg.fold_task_state(home, wg_id) or {}
    except Exception:  # noqa: BLE001
        return
    run = state.get("pipeline_run")
    if not run:
        return
    detail = " · ".join(
        f"{p['slug']} {p['state']}" for p in run["phases"] if p["state"] != "pending"
    )
    line = f"Active pipeline: {run['pipeline']} [{run['status']}]"
    for part in (detail, host_wg.run_cost_label(run)):
        if part:
            line += f" · {part}"
    click.echo(line)
    active = state.get("active") or {}
    assignees = active.get("assignees") or []
    if active.get("slug") and assignees:
        click.echo(f"Active task: #{active['slug']} → " + " ".join(f"@{h}" for h in assignees))


@workgroup.command("list")
@click.pass_context
def workgroup_list(ctx: click.Context) -> None:
    """Show workgroups this profile is hub of and member of."""
    from alpi.alp import subscription as sub_mod
    from alpi.alp import workgroup as wg_mod

    h: Path = ctx.obj["home"]
    hub = wg_mod.list_workgroups(h)
    sub = sub_mod.load(h)
    if not hub and not sub:
        click.echo("no workgroups. `alpi workgroup create` or `alpi workgroup join`.")
        return
    if hub:
        click.echo("hub of:")
        from alpi.alp import pipeline_queue
        from alpi.host import workgroup as host_workgroup
        queued = pipeline_queue.positions(h)
        maximum, origin = pipeline_queue.limit_origin(h)
        click.echo(
            f"  admission: {maximum if maximum else 'unlimited'} active workgroups ({origin})"
            f" · {len(queued)} queued  (alpi workgroup limit N)"
        )
        for w in hub:
            paused = " [paused]" if w.meta.paused else ""
            queue_item = queued.get(w.meta.id)
            queue_note = (
                f" [queued {queue_item['pipeline']} #{queue_item['position']}]"
                if queue_item else ""
            )
            progress = host_workgroup.pipeline_note(
                h, w.meta.id, queue_item["pipeline"] if queue_item else None,
            )
            click.echo(
                f"  {w.meta.id}  {w.meta.name}  ({len(w.members)} members)"
                f"{_pipelines_summary(w.meta.pipelines, w.meta.launch_pipeline)}"
                f"{paused}{queue_note}{f'  — {progress}' if progress else ''}"
            )
    if sub:
        from alpi.service import _WG_STALE_POLL_SECONDS, subscription_cadence

        click.echo("member of:")
        for s in sub:
            cadence = subscription_cadence(s)
            note = f"  [stale · probed every {int(_WG_STALE_POLL_SECONDS // 60)} min]" if cadence == "stale" else ("  [paused]" if cadence == "off" else "")
            click.echo(
                f"  {s.wg_id}  {s.name}  via @{s.hub_id}  (seq {s.last_seq})"
                f"{_pipelines_summary(s.pipelines, s.launch_pipeline)}{note}"
            )


@workgroup.command("limit")
@click.argument("maximum", required=False, type=int)
@click.option("--inherit", is_flag=True, help="Remove this hub's override and follow the default profile.")
@click.pass_context
def workgroup_limit(ctx: click.Context, maximum: int | None, inherit: bool) -> None:
    """Show or set how many workgroups run at once (0 = unlimited)."""
    from alpi.alp import pipeline_queue
    from alpi.host import device_state

    h: Path = ctx.obj["home"]
    if inherit and maximum is not None:
        raise click.UsageError("MAXIMUM and --inherit are mutually exclusive")
    if inherit and h.parent.name != "profiles":
        raise click.UsageError("the default profile cannot inherit a workgroup limit")
    if inherit:
        device_state._mutate_user_yaml(h, lambda data: device_state._unset_dotted(data, "alp.max_active_workgroups"))
    if maximum is not None:
        if maximum < 0:
            raise click.BadParameter("must be 0 or a positive integer", param_hint="MAXIMUM")
        device_state._mutate_user_yaml(h, lambda data: device_state._set_dotted(data, "alp.max_active_workgroups", maximum))
    current, origin = pipeline_queue.limit_origin(h)
    click.echo(
        f"active workgroups: {current if current else 'unlimited'} ({origin})"
        f" · {len(pipeline_queue.entries(h))} queued"
    )


@workgroup.command("recipes")
@click.pass_context
def workgroup_recipes(ctx: click.Context) -> None:
    """List recipes saved by this hub profile."""
    from alpi import recipes as recipes_mod

    h: Path = ctx.obj["home"]
    try:
        saved, invalid = recipes_mod.scan_saved_recipes(h)
    except (OSError, UnicodeError, recipes_mod.RecipeError) as e:
        raise click.ClickException(str(e))
    for item in invalid:
        click.echo(
            f"warning: saved recipe {item['id']!r} ignored: {item['detail']}",
            err=True,
        )
    if not saved:
        click.echo("no saved recipes")
        return
    for recipe in saved:
        pipelines = f" · {len(recipe.pipelines)} pipelines" if recipe.pipelines else ""
        click.echo(f"{recipe.recipe_id}  {recipe.name}{pipelines}")


@workgroup.command("show")
@click.argument("wg_id")
@click.pass_context
def workgroup_show(ctx: click.Context, wg_id: str) -> None:
    """Print workgroup detail + decrypted transcript."""
    from alpi.alp import subscription as sub_mod
    from alpi.alp import workgroup as wg_mod
    from alpi.alp.keys import load_or_generate

    h: Path = ctx.obj["home"]
    wg = wg_mod.load(h, wg_id)
    if wg is not None:
        kp = load_or_generate(h)
        click.echo(f"{wg.meta.name}  ({wg.meta.id})")
        click.echo("  role     hub")
        click.echo(f"  members  {len(wg.members)}")
        click.echo(f"  paused   {wg.meta.paused}")
        click.echo(f"  key v    {wg.meta.current_key_version}")
        if wg.meta.budget:
            click.echo(f"  budget   {wg.meta.budget}")
        _echo_pipelines(wg.meta.pipelines, wg.meta.launch_pipeline, wg_mod.safe_phase_map(wg.meta))
        _echo_active_pipeline(h, wg_id)
        member = wg.member(kp.pubkey_b64())
        if member is None:
            return
        try:
            from alpi.alp.workgroup import open_sealed_group_key, decrypt_post
            gk = open_sealed_group_key(member.sealed_key, kp)
        except Exception:  # noqa: BLE001
            gk = None
        click.echo("transcript:")
        for p in _read_local_transcript(h, wg_id):
            text = "[v" + str(p.get("key_version", 1)) + " key gone]"
            if gk is not None and int(p.get("key_version", 1)) == member.key_version:
                try:
                    text = decrypt_post(gk, p["nonce"], p["ciphertext"]).decode()
                except Exception as e:  # noqa: BLE001
                    text = f"[decrypt failed: {e}]"
            click.echo(f"  #{p['seq']}  {p['from'][:12]}…  {text}")
        return

    s = sub_mod.get(h, wg_id)
    if s is None:
        raise click.ClickException(f"workgroup {wg_id!r} not found")
    click.echo(f"{s.name}  ({s.wg_id})")
    click.echo("  role     member")
    click.echo(f"  hub      @{s.hub_id}")
    click.echo(f"  cursor   seq {s.last_seq}")
    click.echo(f"  keys     v{s.latest_version()} cached")
    _echo_pipelines(s.pipelines, s.launch_pipeline, s.phase_map)
    click.echo("(use `alpi workgroup pull` to fetch + decrypt the transcript)")


def _read_local_transcript(h: Path, wg_id: str) -> list[dict]:
    p = h / "alp" / "workgroups" / wg_id / "transcript.jsonl"
    if not p.exists():
        return []
    out = []
    import json as _json
    for line in p.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(_json.loads(line))
            except _json.JSONDecodeError:
                continue
    return out


@workgroup.command("create")
@click.argument("name")
@click.option("--member", "members", multiple=True,
              help="Member pubkey or pinned peer id. Repeat for multiple.")
@click.option("--budget-usd", type=float, default=None,
              help="Lifetime USD cap.")
@click.option("--briefing", default="",
              help="Initial briefing text. Hub can edit later via set-briefing.")
@click.option("--quorum-timeout", type=int, default=0,
              help="Closure-quorum grace in seconds (0 = default 600). "
                   "Pipelines come from `workgroup launch`, not here.")
@click.pass_context
def workgroup_create(
    ctx: click.Context, name: str,
    members: tuple[str, ...], budget_usd: float | None,
    briefing: str, quorum_timeout: int,
) -> None:
    """Create a workgroup as hub; members are pubkeys or pinned peer ids."""
    from alpi.alp import peers as peers_mod
    from alpi.alp import workgroup as wg_mod
    from alpi.alp.keys import load_or_generate

    h: Path = ctx.obj["home"]
    pubkeys: list[str] = []
    for m in members:
        m = m.strip()
        if not m:
            continue
        peer = peers_mod.get_by_id(h, m)
        pubkeys.append(peer.pubkey if peer else m)

    budget: dict = {}
    if budget_usd is not None:
        budget["max_usd"] = budget_usd

    hub_cfg = config.load(h)
    hub_bio = (hub_cfg.public_bio or "").strip()
    hub_voice = (hub_cfg.tools.tts.voice or "").strip()
    try:
        wg = wg_mod.create(
            h, name=name, hub_kp=load_or_generate(h),
            member_pubkeys=pubkeys, budget=budget,
            briefing=(briefing or "").strip(),
            quorum_timeout_seconds=quorum_timeout,
            hub_bio=hub_bio, hub_voice=hub_voice,
        )
    except ValueError as e:
        raise click.ClickException(str(e))
    click.echo(
        f"created {wg.meta.id} · {len(wg.members)} members · deliberation "
        "(pipelines come from `workgroup launch --recipe`)"
    )


@workgroup.command("launch")
@click.option("--recipe", "recipe_ref", required=True, metavar="PATH|ID",
              help="Recipe YAML path, or an id saved under this profile's recipes/ directory.")
@click.option("--param", "param_pairs", multiple=True, metavar="KEY=VALUE",
              help="Recipe parameter. Repeat for each declared param, e.g. --param slug=casa-bahia.")
@click.option("--briefing", default=None, help="Override the recipe's briefing draft (the workgroup's meta briefing).")
@click.option("--input", "input_pairs", multiple=True, metavar="NAME=FILE",
              help="Recipe input; FILE's contents seed the declared input (e.g. --input brief=./brief.md). Repeat per input.")
@click.pass_context
def workgroup_launch(
    ctx: click.Context, recipe_ref: str,
    param_pairs: tuple[str, ...], briefing: str | None,
    input_pairs: tuple[str, ...],
) -> None:
    """Launch a workgroup from a saved recipe id or YAML file."""
    import asyncio

    from alpi import recipes as recipes_mod
    from alpi.host import recipes as host_recipes
    from alpi.tui import host_client

    h: Path = ctx.obj["home"]
    recipe_path = Path(recipe_ref).expanduser()
    if recipe_path.is_file():
        recipe_id = recipe_path.stem
        try:
            recipe_yaml = recipe_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as e:
            raise click.ClickException(f"recipe is not readable as UTF-8 text: {e}")
    else:
        try:
            _recipe, recipe_yaml = recipes_mod.load_saved_recipe(h, recipe_ref)
        except (OSError, UnicodeError, recipes_mod.RecipeError) as e:
            raise click.ClickException(str(e))
        recipe_id = recipe_ref
    params: dict[str, str] = {}
    for pair in param_pairs:
        if "=" not in pair:
            raise click.ClickException(f"--param must be KEY=VALUE, got {pair!r}")
        k, v = pair.split("=", 1)
        params[k.strip()] = v
    inputs: dict[str, str] = {}
    for pair in input_pairs:
        name, sep, path = pair.partition("=")
        if not sep or not name.strip():
            raise click.ClickException(f"--input must be NAME=FILE, got {pair!r}")
        f = Path(path)
        if not f.is_file():
            raise click.ClickException(f"--input {name.strip()}: file not found: {path}")
        try:
            inputs[name.strip()] = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as e:
            raise click.ClickException(
                f"--input {name.strip()}: {path} is not readable as UTF-8 text "
                f"({e.__class__.__name__}). Launch inputs are text-only; add "
                "binary media to the project's git after launch."
            )
    try:
        if host_client.daemon_present():
            asyncio.run(host_client.ensure_responsive())
            result = asyncio.run(host_client.acall("host.workgroup.launch_recipe", {
                "profile": home.profile_name(h), "yaml": recipe_yaml,
                "params": params, "briefing": briefing,
                "recipe_id": recipe_id, "inputs": inputs,
            }, timeout=3600.0))
        else:
            result = asyncio.run(host_recipes.launch(
                h, recipe_yaml, params,
                briefing_override=briefing, recipe_id=recipe_id,
                inputs=inputs,
            ))
    except (ValueError, host_client.HostError, host_client.HostUnavailable) as e:
        raise click.ClickException(str(e))
    proj = f" · project {result['project_path']}" if result.get("project_path") else ""
    queued = (
        f" · queued #{result['queue_position']}"
        if result.get("queued") else ""
    )
    click.echo(f"launched {result['workgroup_id']}{proj}{queued}")


@workgroup.command("join")
@click.argument("hub_peer_id")
@click.argument("wg_id")
@click.pass_context
def workgroup_join(ctx: click.Context, hub_peer_id: str, wg_id: str) -> None:
    """Subscribe to a remote workgroup; hub_peer_id must be a pinned peer."""
    from alpi.alp import workgroup_client as wc

    h: Path = ctx.obj["home"]
    try:
        sub = asyncio.run(wc.join(h, hub_peer_id, wg_id))
    except alp_client.RemoteError as e:
        raise click.ClickException(f"hub rejected: {e.code} {e.message}")
    except (ValueError, alp_client.ClientError) as e:
        raise click.ClickException(str(e))
    click.echo(f"joined {sub.name or sub.wg_id} via @{sub.hub_id}")


@workgroup.command("post")
@click.argument("wg_id")
@click.argument("text")
@click.pass_context
def workgroup_post_cmd(ctx: click.Context, wg_id: str, text: str) -> None:
    """Encrypt and post a message to a workgroup we are subscribed to."""
    from alpi.alp import workgroup_client as wc

    h: Path = ctx.obj["home"]
    try:
        result = asyncio.run(wc.post(h, wg_id, text.encode("utf-8")))
    except alp_client.RemoteError as e:
        raise click.ClickException(f"hub rejected: {e.code} {e.message}")
    except (ValueError, alp_client.ClientError) as e:
        raise click.ClickException(str(e))
    click.echo(f"posted seq {result.get('seq')}")


@workgroup.command("pull")
@click.argument("wg_id")
@click.option("--since", type=int, default=None,
              help="Override the local cursor (default: pick up where we left off).")
@click.pass_context
def workgroup_pull(ctx: click.Context, wg_id: str, since: int | None) -> None:
    """Fetch new posts and decrypt them. Advances the cursor."""
    from alpi.alp import workgroup_client as wc

    h: Path = ctx.obj["home"]
    try:
        posts, head = asyncio.run(wc.pull(h, wg_id, since=since))
    except alp_client.RemoteError as e:
        raise click.ClickException(f"hub rejected: {e.code} {e.message}")
    except (ValueError, alp_client.ClientError) as e:
        raise click.ClickException(str(e))
    if not posts:
        click.echo(f"(no new posts; head={head})")
        return
    for p in posts:
        click.echo(f"  #{p['seq']}  {p['from'][:12]}…  {p['text']}")
    click.echo(f"head={head}")


@workgroup.command("pause")
@click.argument("wg_id")
@click.pass_context
def workgroup_pause(ctx: click.Context, wg_id: str) -> None:
    """Pause a workgroup (hub-only; idempotent)."""
    _wg_simple(ctx, wg_id, "pause", "paused")


@workgroup.command("resume")
@click.argument("wg_id")
@click.pass_context
def workgroup_resume(ctx: click.Context, wg_id: str) -> None:
    """Resume a paused workgroup."""
    _wg_simple(ctx, wg_id, "resume", "resumed")


@workgroup.command("leave")
@click.argument("wg_id")
@click.pass_context
def workgroup_leave(ctx: click.Context, wg_id: str) -> None:
    """Leave a workgroup; hub rotates the group key on remaining members."""
    _wg_simple(ctx, wg_id, "leave", "left")


def _wg_simple(ctx, wg_id: str, verb: str, ok_msg: str) -> None:
    from alpi.alp import workgroup_client as wc

    h: Path = ctx.obj["home"]
    fn = getattr(wc, verb)
    try:
        asyncio.run(fn(h, wg_id))
    except alp_client.RemoteError as e:
        raise click.ClickException(f"hub rejected: {e.code} {e.message}")
    except (ValueError, alp_client.ClientError) as e:
        raise click.ClickException(str(e))
    click.echo(f"{ok_msg} {wg_id}")


@workgroup.command("kick")
@click.argument("wg_id")
@click.argument("member_pubkey")
@click.pass_context
def workgroup_kick(ctx: click.Context, wg_id: str, member_pubkey: str) -> None:
    """Hub-side: drop a member and rotate the group key."""
    from alpi.alp import peers as peers_mod
    from alpi.alp import workgroup as wg_mod

    h: Path = ctx.obj["home"]
    peer = peers_mod.get_by_id(h, member_pubkey)
    target = peer.pubkey if peer else member_pubkey
    try:
        updated = wg_mod.kick(h, wg_id, target)
    except ValueError as e:
        raise click.ClickException(str(e))
    click.echo(f"kicked + rekeyed · v{updated.meta.current_key_version} "
               f"({len(updated.members)} members remaining)")


@workgroup.command("add-member")
@click.argument("wg_id")
@click.argument("member")
@click.pass_context
def workgroup_add_member(ctx: click.Context, wg_id: str, member: str) -> None:
    """Hub-side: invite a new member (pubkey or pinned peer id) and rotate the group key."""
    from alpi.alp import peers as peers_mod
    from alpi.alp import workgroup as wg_mod
    from alpi.alp import workgroup_setup as wg_setup

    h: Path = ctx.obj["home"]
    peer = peers_mod.get_by_id(h, member)
    target = peer.pubkey if peer else member
    try:
        updated = wg_mod.add_member(h, wg_id, target)
    except ValueError as e:
        raise click.ClickException(str(e))
    wg_setup._grant_workgroup_verbs(h, [target])
    click.echo(f"added + rekeyed · v{updated.meta.current_key_version} "
               f"({len(updated.members)} members)")


@workgroup.command("remove")
@click.argument("wg_id")
@click.option("--yes", is_flag=True, default=False,
              help="Skip the confirmation prompt.")
@click.pass_context
def workgroup_remove(ctx: click.Context, wg_id: str, yes: bool) -> None:
    """Hub-only: delete a workgroup permanently and purge local subscriptions."""
    from alpi.alp import workgroup as wg_mod
    from alpi.alp.keys import load_or_generate
    from alpi.tui import host_client

    h: Path = ctx.obj["home"]
    wg = wg_mod.load(h, wg_id)
    if wg is None:
        raise click.ClickException(f"workgroup {wg_id!r} not found")
    own_pubkey = load_or_generate(h).pubkey_b64()
    if wg.meta.hub_pubkey != own_pubkey:
        raise click.ClickException("only the hub can remove this workgroup")
    if not yes and not click.confirm(
        f"Delete workgroup {wg.meta.name} permanently? "
        f"This wipes the transcript and all member entries.",
        default=False,
    ):
        raise click.ClickException("aborted")
    try:
        if host_client.daemon_present():
            asyncio.run(host_client.ensure_responsive())
            result = asyncio.run(host_client.acall("host.workgroup.remove", {
                "profile": home.profile_name(h), "wg_id": wg_id,
            }, timeout=60.0))
            purged = result.get("purged", [])
        else:
            purged = wg_mod.remove(h, wg_id)
    except (OSError, host_client.HostError, host_client.HostUnavailable) as e:
        raise click.ClickException(str(e))

    click.echo(f"removed {wg_id}")
    if purged:
        click.echo(
            f"  also purged subscriptions on: {', '.join(sorted(set(purged)))}"
        )


@workgroup.command("update")
@click.argument("wg_id")
@click.option("--briefing", default=None,
              help="Replace the briefing text.")
@click.option("--budget-usd", type=float, default=None,
              help="Set the lifetime USD cap.")
@click.option("--clear-budget", is_flag=True, default=False,
              help="Remove any lifetime budget.")
@click.pass_context
def workgroup_update(
    ctx: click.Context, wg_id: str, briefing: str | None,
    budget_usd: float | None, clear_budget: bool,
) -> None:
    """Hub-only: edit a workgroup's mutable metadata."""
    from alpi.alp import workgroup as wg_mod
    from alpi.alp.keys import load_or_generate

    h: Path = ctx.obj["home"]
    wg = wg_mod.load(h, wg_id)
    if wg is None:
        raise click.ClickException(f"workgroup {wg_id!r} not found")
    own_pubkey = load_or_generate(h).pubkey_b64()
    if wg.meta.hub_pubkey != own_pubkey:
        raise click.ClickException("only the hub can edit this workgroup")
    if budget_usd is not None and clear_budget:
        raise click.ClickException(
            "--budget-usd and --clear-budget are mutually exclusive"
        )
    changes: list[str] = []
    if briefing is not None:
        wg.meta.briefing = (briefing or "").strip()
        changes.append(f"briefing={len(wg.meta.briefing)} chars")
    if clear_budget:
        wg.meta.budget = {}
        changes.append("budget cleared")
    elif budget_usd is not None:
        if budget_usd <= 0:
            raise click.ClickException("--budget-usd must be > 0")
        wg.meta.budget = wg_mod._validate_budget({"max_usd": budget_usd})
        changes.append(f"budget=${budget_usd:.2f}")
    if not changes:
        raise click.ClickException(
            "nothing to update — pass --briefing, --budget-usd or --clear-budget"
        )
    wg_mod._save_meta(wg_mod._wg_dir(h, wg_id), wg.meta)
    click.echo(f"updated {wg_id} · {' · '.join(changes)}")


@workgroup.command("trigger")
@click.argument("wg_id")
@click.argument("pipeline")
@click.pass_context
def workgroup_trigger(ctx: click.Context, wg_id: str, pipeline: str) -> None:
    """Hub-only: start a declared pipeline by key.

    The opener is authored from the recipe — its first phase's declared owner and
    task, verbatim, with no free-text suffix. Pipelines run one at a time: starting
    one stops whatever was mid-flight, preempting an open task if there is one. A
    paused workgroup, or a pipeline with no declared first-phase contract, is
    rejected rather than guessed at.
    """
    import asyncio

    from alpi.alp import workgroup_client as wc

    h: Path = ctx.obj["home"]
    try:
        result = asyncio.run(wc.trigger_pipeline(h, wg_id, pipeline))
    except ValueError as e:
        raise click.ClickException(str(e))
    stopped = result.get("stopped")
    if stopped:
        click.echo(
            f"stopped {stopped['pipeline']} ({stopped['status']} at "
            f"#{stopped['phase']})"
            + (f" · preempted open #{stopped['open_task']}" if stopped["open_task"] else "")
        )
    if result.get("queued"):
        click.echo(
            f"queued {result['pipeline']} · position {result['position']}"
        )
    else:
        click.echo(
            f"triggered {result['pipeline']} · opened #{result['phase']} "
            f"at seq {result['seq']}"
        )


@workgroup.command("turns")
@click.argument("wg_id", required=False)
@click.option("-n", "--limit", type=int, default=20,
              help="Show only the last N events.")
@click.option("-f", "--follow", is_flag=True,
              help="Stream new events as they're appended (like tail -f).")
@click.pass_context
def workgroup_turns(
    ctx: click.Context, wg_id: str | None, limit: int, follow: bool,
) -> None:
    """Show the workgroup turn telemetry log for this profile."""
    import json
    import time as _time
    from alpi import service as svc

    h: Path = ctx.obj["home"]
    p = svc.turn_log_path(h)
    if not p.exists():
        click.echo("no turn log yet (no workgroup turn has been dispatched).")
        return

    def _read_all() -> list[dict]:
        out = []
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if wg_id and e.get("wg_id") != wg_id:
                continue
            out.append(e)
        return out

    def _fmt(e: dict) -> str:
        ts = e.get("ts", "")
        ev = e.get("event", "?")
        wg = e.get("wg_name") or e.get("wg_id", "?")
        col = {"start": "\033[36m", "end": "\033[32m",
               "timeout": "\033[31m", "spawn-failed": "\033[31m"}.get(ev, "")
        rst = "\033[0m" if col else ""
        bits = [f"{ts}  {col}{ev:<7}{rst}  {wg}"]
        if "reason" in e:
            bits.append(f"reason={e['reason']}")
        if "pid" in e:
            bits.append(f"pid={e['pid']}")
        if "duration_s" in e:
            bits.append(f"{e['duration_s']}s")
        if "posts_added" in e:
            bits.append(f"+{e['posts_added']} posts")
        if "rc" in e and e["rc"] != 0:
            bits.append(f"rc={e['rc']}")
        if e.get("killed"):
            bits.append("KILLED")
        if "error" in e and e["error"]:
            bits.append(f"err={e['error'][:80]}")
        return " · ".join(bits)

    events = _read_all()
    for e in events[-limit:]:
        click.echo(_fmt(e))

    if not follow:
        return

    seen = len(events)
    try:
        while True:
            _time.sleep(1)
            cur = _read_all()
            if len(cur) > seen:
                for e in cur[seen:]:
                    click.echo(_fmt(e))
                seen = len(cur)
    except KeyboardInterrupt:
        click.echo("")


@main.group("memory")
def memory_group() -> None:
    """Operator-facing memory tooling — review and promote durable facts."""


@memory_group.command("promote")
@click.option(
    "--apply-all", is_flag=True, default=False,
    help="Apply every pending candidate without prompting (CI use; risky).",
)
@click.option(
    "--discard-all", is_flag=True, default=False,
    help="Drop every pending candidate without prompting.",
)
@click.pass_context
def cmd_memory_promote(ctx: click.Context, apply_all: bool, discard_all: bool) -> None:
    """Interactively review the memory promotion queue."""
    from alpi import promotion as _promotion
    from alpi.tools.memory import Memory, refused_as_similar

    h: Path = ctx.obj["home"]
    pending = _promotion.list_pending(h)
    if not pending:
        click.echo("(no pending promotion candidates)")
        return

    if apply_all and discard_all:
        raise click.ClickException("pass --apply-all OR --discard-all, not both")

    click.echo(
        f"{len(pending)} pending candidate(s) "
        f"(cap={_promotion.MAX_PENDING}, expire after {_promotion.MAX_AGE_DAYS}d)"
    )
    applied = discarded = skipped = 0

    for cand in pending:
        click.echo("")
        click.echo(f"  [{cand.id}] {cand.target}  conf={cand.confidence}  "
                   f"source={cand.source}  session={cand.session_id[:8]}")
        click.echo(f"    text: {cand.text}")
        if cand.warnings:
            click.echo(f"    warnings: {'; '.join(cand.warnings)}")

        if apply_all:
            choice = "a"
        elif discard_all:
            choice = "d"
        else:
            choice = click.prompt(
                "  [a]pply / [d]iscard / [s]kip / [q]uit",
                type=click.Choice(["a", "d", "s", "q"], case_sensitive=False),
                default="s",
                show_default=False,
            ).lower()

        if choice == "q":
            click.echo("quit")
            break
        if choice == "s":
            skipped += 1
            continue
        if choice == "d":
            _promotion.discard(h, cand.id)
            discarded += 1
            click.echo(f"  discarded {cand.id}")
            continue
        if choice == "a":
            r = Memory().run(
                action="add", target=cand.target, content=cand.text, confidence=cand.confidence,
            )
            if not apply_all and refused_as_similar(cand.target, cand.text):
                r = Memory().run(
                    action="add", target=cand.target, content=cand.text, confidence=cand.confidence,
                    distinct=True,
                )
            if r.ok:
                _promotion.remove_and_return(h, cand.id)
                applied += 1
                click.echo(f"  applied {cand.id} → {cand.target}")
            else:
                click.echo(f"  ERROR not applied: {r.error}")

    click.echo("")
    click.echo(f"applied={applied}  discarded={discarded}  skipped={skipped}")


@memory_group.command("audit")
@click.option(
    "--json", "as_json", is_flag=True, default=False,
    help="Emit the full report as JSON (machine-readable for memory audit tooling).",
)
@click.pass_context
def cmd_memory_audit(ctx: click.Context, as_json: bool) -> None:
    """Read-only memory quality report: usage pressure, low-confidence
    stale entries, near-duplicate clusters at multiple thresholds,
    operational-state leaks, promotion-queue backlog, compaction stats."""
    from alpi import memory_audit, ui

    h: Path = ctx.obj["home"]
    report = memory_audit.run_audit(h)

    if as_json:
        click.echo(_audit_to_json(report))
        return

    _render_audit(report, ui._console)


def _audit_to_json(report) -> str:
    """Serialise an ``AuditReport`` to JSON. Frozen schema for OPS.1."""
    import json
    from dataclasses import asdict
    return json.dumps(asdict(report), indent=2, default=str)


def _render_audit(report, console) -> None:
    """Rich-formatted audit. Keep concise so the operator can scan it whole."""
    from rich.table import Table

    console.print("[b]memory audit[/b]")
    console.print("")

    # Usage
    console.print("[dim]Usage[/dim]")
    t = Table(show_header=True, header_style="dim", box=None, padding=(0, 1))
    t.add_column("file")
    t.add_column("used", justify="right")
    t.add_column("limit", justify="right")
    t.add_column("%", justify="right")
    for u in report.usage:
        pct = "—" if u.percent is None else f"{u.percent * 100:.0f}%"
        limit = "—" if u.limit is None else str(u.limit)
        style = "yellow" if u.percent is not None and u.percent >= 0.80 else ""
        t.add_row(u.name, str(u.used), limit, pct, style=style)
    console.print(t)
    console.print("")

    # Stale / low-confidence
    console.print(f"[dim]Low-confidence stale ({len(report.stale)})[/dim]")
    if report.stale:
        for s in report.stale[:10]:
            console.print(f"  [yellow]·[/yellow] {s.file}#{s.index} "
                          f"captured={s.captured} — {s.text}")
        if len(report.stale) > 10:
            console.print(f"  [dim]… {len(report.stale) - 10} more[/dim]")
    else:
        console.print("  [green]none[/green]")
    console.print("")

    # Duplicate clusters per threshold
    console.print("[dim]Duplicate clusters (token-overlap threshold sweep)[/dim]")
    for d in report.duplicates:
        n = len(d.clusters)
        affected = sum(len(c.members) for c in d.clusters)
        ending = "y" if affected == 1 else "ies"
        summary = f"{n} cluster(s), {affected} entr{ending}"
        line = f"  threshold={d.threshold:.1f} → "
        if n == 0:
            line += f"[green]{summary}[/green]"
        else:
            line += summary
        console.print(line)
        for c in d.clusters[:3]:
            ids = ", ".join("#" + str(i) for i, _ in c.members)
            console.print(f"      [dim]{c.file}: {ids}[/dim]")
        if len(d.clusters) > 3:
            console.print(f"      [dim]… {len(d.clusters) - 3} more clusters[/dim]")
    console.print("")

    # Operational state
    console.print(f"[dim]Operational-state leaks ({len(report.operational)})[/dim]")
    if report.operational:
        for op in report.operational[:10]:
            console.print(f"  [yellow]·[/yellow] {op.file}#{op.index} "
                          f"({op.warning}) — {op.text}")
        if len(report.operational) > 10:
            console.print(f"  [dim]… {len(report.operational) - 10} more[/dim]")
    else:
        console.print("  [green]none[/green]")
    console.print("")

    # Promotion queue
    p = report.promotion
    console.print("[dim]Promotion queue[/dim]")
    if p.pending == 0:
        console.print("  [green]empty[/green]")
    else:
        age = f"oldest {p.oldest_age_days:.1f}d" if p.oldest_age_days is not None else "unknown age"
        by = ", ".join(f"{k}={v}" for k, v in sorted(p.by_target.items()))
        console.print(f"  {p.pending} pending · {age} · {by}")
    console.print("")

    # Compaction
    c = report.compaction
    console.print("[dim]Compaction[/dim]")
    if c.events_30d == 0:
        console.print("  [dim]no compactions in last 30d[/dim]")
    else:
        ratio = "—" if c.avg_ratio is None else f"{c.avg_ratio * 100:.0f}%"
        fired = "—" if c.fired_pct is None else f"{c.fired_pct * 100:.0f}%"
        console.print(
            f"  {c.events_7d} in 7d / {c.events_30d} in 30d · "
            f"avg ratio after/before={ratio} · fired={fired}"
        )
    if c.prunes_30d:
        console.print(f"  {c.prunes_30d} tool-output prune(s) in 30d")
    console.print("")

    # Warnings footer
    if report.pressure_warnings:
        console.print("[yellow]pressure[/yellow]")
        for w in report.pressure_warnings:
            console.print(f"  · {w}")
    else:
        console.print("[green]no pressure warnings[/green]")


@main.command("digest")
@click.option(
    "--since", "window", default="7d",
    help="time window for stats: e.g. 7d, 24h, 30m (default 7d).",
)
@click.option(
    "--json", "as_json", is_flag=True, default=False,
    help="emit the full report as JSON for automation / chaining.",
)
@click.pass_context
def cmd_digest(ctx: click.Context, window: str, as_json: bool) -> None:
    """Read-only evidence digest aggregating existing on-disk signals:
    broken tools, skill usage, memory backlog, compaction
    rate. Sibling to ``alpi doctor`` — doctor is "is this healthy now?",
    digest is "what happened in the last N days?". No LLM, no dashboard,
    no recommendations."""
    from alpi import ops_digest, ui

    try:
        window_days = ops_digest.parse_window(window)
    except ValueError as e:
        raise click.ClickException(str(e))

    h: Path = ctx.obj["home"]
    report = ops_digest.run_digest(h, window_days=window_days)

    if as_json:
        click.echo(_digest_to_json(report))
        return

    _render_digest(report, ui._console)


def _digest_to_json(report) -> str:
    """Stable schema for downstream consumers — future OPS automation or external dashboards parsing the JSON output."""
    import json
    from dataclasses import asdict
    return json.dumps(asdict(report), indent=2, default=str)


def _render_digest(report, console) -> None:
    """Rich-formatted digest, organised so the operator can decide what to act on in a single scan."""

    console.print(f"[b]digest[/b] · window: {report.window_days:.1f}d")
    console.print("")

    # Tools
    t = report.tools
    console.print("[dim]Tools[/dim]")
    if t.unavailable:
        for name, reason in t.unavailable:
            console.print(f"  [yellow]·[/yellow] {name} — {reason}")
        console.print(f"  [dim]{t.total - len(t.unavailable)} other tools available[/dim]")
    else:
        console.print(f"  [green]{t.total} tools available[/green]")
    console.print("")

    tc = report.tool_calls
    console.print("[dim]Tool calls[/dim]")
    if tc.calls == 0:
        console.print(f"  [dim]no tool calls in the run journals of the last {report.window_days:.1f}d[/dim]")
    else:
        from rich.markup import escape
        runs_word = "run" if tc.journals == 1 else "runs"
        known = tc.calls - tc.unknown
        share = f" ({100.0 * tc.failed / known:.1f}%)" if known else ""
        unknown = f" · {tc.unknown:,} too large to tell" if tc.unknown else ""
        console.print(f"  {tc.calls:,} calls in {tc.journals:,} {runs_word} · {tc.failed:,} failed{share}{unknown}")
        failing = [row for row in tc.by_tool if row["failed"]]
        for row in failing[:10]:
            console.print(
                f"  [yellow]·[/yellow] {escape(row['name'])} — {row['failed']:,} of {row['calls'] - row['unknown']:,} failed ({row['failed_pct']:.1f}%)"
                f" · most common ({row['top_error_count']:,}): {escape(row['top_error'])}"
            )
        if len(failing) > 10:
            console.print(f"  [dim]… and {len(failing) - 10} more tools with failures (`--json` lists every tool)[/dim]")
        if tc.journals_skipped:
            console.print(f"  [dim]{tc.journals_skipped:,} older runs of the window were not read[/dim]")
    console.print("")

    # Skills
    s = report.skills
    console.print("[dim]Skills[/dim]")
    if s.total == 0:
        console.print("  [dim]no usage recorded[/dim]")
    else:
        bs = s.by_state
        console.print(
            f"  {s.total} tracked · "
            f"{bs.get('active', 0)} active / "
            f"{bs.get('stale', 0)} stale / "
            f"{bs.get('archived', 0)} archived"
        )
        if s.top_used:
            top = ", ".join(f"{n} ({c})" for n, c in s.top_used)
            console.print(f"  [dim]top used: {top}[/dim]")
        for name, state in s.pinned_cold:
            console.print(
                f"  [yellow]·[/yellow] {name} — pinned but {state}"
            )
    console.print("")

    # Memory
    m = report.memory
    console.print("[dim]Memory[/dim]")
    if m.promotion_pending == 0:
        console.print("  [dim]no pending promotions[/dim]")
    else:
        age = (
            f"oldest {m.promotion_oldest_age_days:.1f}d"
            if m.promotion_oldest_age_days is not None else "unknown age"
        )
        by = ", ".join(
            f"{k}={v}" for k, v in sorted(m.promotion_by_target.items())
        )
        console.print(f"  {m.promotion_pending} pending · {age} · {by}")
    for w in m.pressure_warnings:
        console.print(f"  [yellow]·[/yellow] {w}")
    console.print("")

    # Compaction
    c = report.compaction
    console.print("[dim]Compaction[/dim]")
    if c.events_in_window == 0:
        console.print(f"  [dim]no compactions in last {report.window_days:.1f}d[/dim]")
    else:
        ratio = "—" if c.avg_ratio is None else f"{c.avg_ratio * 100:.0f}%"
        fired = "—" if c.fired_pct is None else f"{c.fired_pct * 100:.0f}%"
        console.print(
            f"  {c.events_in_window} event(s) · "
            f"avg ratio after/before={ratio} · fired={fired}"
        )
    if c.prunes_in_window:
        console.print(f"  {c.prunes_in_window} tool-output prune(s)")

    # Runs
    r = report.runs
    console.print("")
    console.print("[dim]Runs[/dim]")
    if r.total == 0:
        console.print("  [dim]no run records yet[/dim]")
    else:
        by_kind = ", ".join(f"{k}={v}" for k, v in sorted(r.by_kind.items()))
        not_ok = sum(v for o, v in r.by_outcome.items() if o != "ok")
        console.print(f"  {r.total} recorded · {by_kind} · {not_ok} not-ok")
        for f in r.recent_failures:
            reason = f.get("timeout_reason") or f.get("last_tool") or f.get("output_tail") or ""
            console.print(
                f"  [red]·[/red] {f.get('kind')} {f.get('outcome')}"
                f"{(' — ' + reason) if reason else ''}"
            )
        for sl in r.slowest:
            tail = sl.get("last_tool") or sl.get("timeout_reason") or ""
            console.print(
                f"  [yellow]·[/yellow] slow {sl.get('kind')} "
                f"{float(sl.get('elapsed_s') or 0.0):.0f}s"
                f"{(' — ' + tail) if tail else ''}"
            )

    ch = report.cache
    console.print("")
    console.print("[dim]Prompt cache[/dim]")
    if ch.tokens_measured > 0:
        console.print(
            f"  hit {ch.hit_pct:.1f}% · "
            f"{ch.tokens_cached:,} of {ch.tokens_measured:,} measured input tokens · "
            f"{ch.days_with_data} day(s)"
        )
    else:
        console.print("  [dim]no provider cache data in window[/dim]")
    if ch.cache_discount_usd:
        console.print(f"  provider-reported discount: ${ch.cache_discount_usd:.4f}")
    if ch.cost_sources:
        srcs = ", ".join(f"{k}={v}" for k, v in sorted(ch.cost_sources.items()))
        console.print(f"  [dim]cost source of recorded spend: {srcs}[/dim]")


if __name__ == "__main__":
    main(obj={})
    sys.exit(0)
