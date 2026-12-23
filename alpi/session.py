"""Session state — turns-based storage."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

_SWEEP_LOCK = ".sweep.lock"


@contextlib.contextmanager
def sessions_lock(sessions_dir: Path, *, exclusive: bool) -> Iterator[None]:
    """Shared for a writer (a save, a run start), exclusive for a delete: the one primitive every
    process touching this directory agrees on, so a sweep cannot undercut a write in flight."""
    if sys.platform == "win32":
        yield
        return
    import fcntl

    sessions_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(sessions_dir / _SWEEP_LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


# Per-tool log stored under each Turn. Short, human-friendly, JSON-safe.
# We deliberately keep ``result`` capped so search snippets stay tight.
TOOL_RESULT_CAP = 400
CLARIFICATION_CAP = 4096
CLARIFICATION_REPLAY_CAP = 8192
SESSION_SCHEMA_VERSION = 3
USER_CAP = 64 * 1024
ASSISTANT_CAP = 64 * 1024
TURN_REASONING_CAP = 16 * 1024
TOOL_REASONING_CAP = 8 * 1024
TOOL_ARGS_CAP = 16 * 1024


# A stored row is reused only under the same rules and caps; bump the leading number when the row format or redact() changes otherwise.
def _row_revision() -> str:
    from alpi._redact import REVISION

    return f"1:{REVISION}:{USER_CAP}:{ASSISTANT_CAP}:{TURN_REASONING_CAP}:{TOOL_REASONING_CAP}:{TOOL_ARGS_CAP}:{TOOL_RESULT_CAP}"


@dataclass
class ToolLog:
    at: float
    name: str
    args: dict[str, Any]
    result: str           # short hint — not the full raw output
    ok: bool
    duration_s: float
    reasoning: str = ""   # inter-tool prose; non-empty only on the first tool of a batch


@dataclass
class Turn:
    at: float
    user: str
    tools: list[ToolLog]
    assistant: str        # alpi's final text reply (last no-tool-calls message)
    ended_at: float = 0.0  # `at` is turn START; a long turn's reply is minutes younger. 0 = pre-0.12.5 session.
    reasoning: str = ""
    reasoned_s: float = 0.0
    reasoning_spans: list[dict[str, Any]] = field(default_factory=list)  # [{seconds, before_tool, text?}]; before_tool indexes `tools`
    attachments: list[dict[str, Any]] = field(default_factory=list)  # bytes-free; carries a best-effort local path (may be unfetchable cross-client / post-TTL)
    output_attachments: list[dict[str, Any]] = field(default_factory=list)  # bytes-free; carries a best-effort local path (may be unfetchable cross-client / post-TTL)
    interrupted: bool = False
    model: str = ""  # may differ from Session.model after escalation routing
    # CL.4 — volatile per-turn context (# NOW, workgroup, skill hint, relay) rides the user turn instead of strippable system messages, so history stays append-only for the provider cache. UIs render `user`; only rehydration reads this.
    host_context: str = ""


HOST_CONTEXT_CAP = 24_000
_HOST_CONTEXT_HEADER = (
    "# HOST CONTEXT (state when this message was sent — "
    "the newest turn's block supersedes older ones)"
)


def with_host_context(text: str, host_context: str) -> str:
    """Single composition point for live engine AND every rehydrator — same inputs must produce the same provider-visible bytes."""
    if not host_context:
        return text
    block = f"{_HOST_CONTEXT_HEADER}\n\n{host_context}"
    return f"{text}\n\n{block}" if text else block


_RELAY_DIRECTIVE_RE = re.compile(r"\[relay\] You are a read-only relay for peer '([^']+)'")


def relay_peer_from_host_context(host_context: str) -> str:
    """Recover the persisted relay state so a fresh Engine (host builds one per message) can emit the revocation when relay was just disabled — the in-memory ``_last_relay_peer`` never survives that boundary."""
    m = _RELAY_DIRECTIVE_RE.search(host_context or "")
    return m.group(1) if m else ""


@dataclass
class Session:
    home: Path
    model: str
    connection_id: str = "host"
    device_id: str = ""
    variables: dict[str, Any] = field(default_factory=dict)
    # Subdirectory under ``home`` where ``save()`` lands.
    subdir: str = "sessions"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: float = field(default_factory=time.time)
    # Runtime-only: the OpenAI message thread the engine feeds to the LLM.
    # Contains system + user/assistant/tool messages. NOT saved to disk.
    messages: list[dict[str, Any]] = field(default_factory=list)
    # Runtime-only: per-session todo store; engine binds it for the `todo` tool. Not persisted.
    todos: list[dict[str, Any]] = field(default_factory=list)
    # Persisted log of completed user turns.
    turns: list[Turn] = field(default_factory=list)
    input_tokens: int = 0       # cumulative across all turns in this session
    cached_input_tokens: int = 0  # of cache_measured_input_tokens, the share served from the provider's prefix cache
    cache_measured_input_tokens: int = 0  # input from completions that reported cache info at all; the honest hit-rate denominator
    output_tokens: int = 0      # cumulative across all turns in this session
    last_ctx_tokens: int = 0    # size of the last LLM prompt (current context window usage)
    cost_usd: float = 0.0

    @property
    def elapsed(self) -> float:
        return time.time() - self.started_at

    def record(
        self, *, input_tokens: int, output_tokens: int, cost: float,
        cached_input_tokens: int | None = None,
    ) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        if cached_input_tokens is not None:
            self.cached_input_tokens += cached_input_tokens
            self.cache_measured_input_tokens += input_tokens
        self.cost_usd += cost

    def log_turn(
        self,
        *,
        user: str,
        assistant: str,
        tools: list[ToolLog],
        started_at: float | None = None,
        attachments: list[dict[str, Any]] | None = None,
        interrupted: bool = False,
        ended_at: float | None = None,
        host_context: str = "",
    ) -> None:
        """Append a completed user turn to the persistent log."""
        self.turns.append(Turn(
            at=started_at if started_at is not None else time.time(),
            ended_at=time.time() if ended_at is None else ended_at,
            user=user,
            tools=tools,
            assistant=assistant,
            attachments=list(attachments or []),
            interrupted=interrupted,
            host_context=host_context[:HOST_CONTEXT_CAP],
        ))

    def status_line(self) -> str:
        mins, secs = divmod(int(self.elapsed), 60)
        total = self.input_tokens + self.output_tokens
        return (
            f"model: {self.model}  │  "
            f"tokens: {total:,}  │  "
            f"session: {mins:02d}:{secs:02d}  │  "
            f"cost: ${self.cost_usd:.3f}"
        )

    def save(self) -> Path | None:
        """Persist this session as JSON if at least one turn completed."""
        if not self.turns:
            return None
        path = self.home / self.subdir / f"{self.id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        from alpi._redact import redact
        payload = {
            "schema_version": SESSION_SCHEMA_VERSION,
            "redaction": _row_revision(),
            "id": self.id,
            "model": self.model,
            "connection_id": self.connection_id,
            "device_id": self.device_id,
            "started_at": self.started_at,
            "elapsed": self.elapsed,
            "input_tokens": self.input_tokens,
            "cached_input_tokens": self.cached_input_tokens,
            "cache_measured_input_tokens": self.cache_measured_input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": self.cost_usd,
            "last_ctx_tokens": self.last_ctx_tokens,
            "turns": [
                _saved_row(t, redact, settled=i < len(self.turns) - 1) for i, t in enumerate(self.turns)
            ],
            # Last on purpose: the list view reads fields by name from the head of the file, and a variable may be called `user`.
            "variables": self.variables,
        }
        with sessions_lock(path.parent, exclusive=False):
            fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{self.id}.", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(json.dumps(payload, indent=2, default=str))
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_name, path)
            except Exception:
                try:
                    Path(tmp_name).unlink()
                except OSError:
                    pass
                raise
        return path


def _turn_mark(t: Turn) -> tuple:
    return (
        t.at, t.ended_at, len(t.user), len(t.assistant), len(t.reasoning), t.reasoned_s, len(t.reasoning_spans),
        len(t.attachments), len(t.output_attachments), t.interrupted, t.model, len(t.host_context),
        tuple((tl.at, tl.name, tl.ok, tl.duration_s, len(tl.args or ()), len(str(tl.result)), len(tl.reasoning or "")) for tl in t.tools),
    )


# Redaction is pure and a finished turn before the last is never edited in place: its row is reused until its mark changes.
def _saved_row(t: Turn, redact, *, settled: bool) -> dict[str, Any]:  # noqa: ANN001
    if not settled or not t.ended_at:
        return _serialize_turn_v2(t, redact=redact)
    mark = _turn_mark(t)
    cached = getattr(t, "_saved", None)
    if cached is not None and cached[0] == mark:
        return cached[1]
    row = _serialize_turn_v2(t, redact=redact)
    t._saved = (mark, row)
    return row


def _serialize_turn_v2(t: Turn, *, redact) -> dict[str, Any]:  # noqa: ANN001
    row: dict[str, Any] = {"at": t.at}
    if t.ended_at:
        row["ended_at"] = t.ended_at
    _put(row, "user", redact(t.user), USER_CAP)
    _put(row, "assistant", redact(t.assistant), ASSISTANT_CAP)
    row["tools"] = [_serialize_tool_v2(tl, redact=redact) for tl in t.tools]
    if t.reasoning:
        _put(row, "reasoning", redact(t.reasoning), TURN_REASONING_CAP)
    if t.reasoned_s:
        row["reasoned_s"] = round(t.reasoned_s, 1)
    if t.reasoning_spans:
        budget = [TURN_REASONING_CAP]
        row["reasoning_spans"] = [_span_row(sp, redact, budget) for sp in t.reasoning_spans]
    if t.attachments:
        row["attachments"] = redact(t.attachments)
    if t.output_attachments:
        row["output_attachments"] = redact(t.output_attachments)
    if t.interrupted:
        row["interrupted"] = True
    if t.model:
        row["model"] = t.model
    if t.host_context:
        # Verbatim (already char-capped at compose): _put's byte-clip would alter multibyte suffixes and break byte-stable replay.
        row["host_context"] = redact(t.host_context)
    return row


def _serialize_tool_v2(tl: ToolLog, *, redact) -> dict[str, Any]:  # noqa: ANN001
    row: dict[str, Any] = {
        "at": tl.at,
        "name": tl.name,
        "status": "ok" if tl.ok else "failed",
        "ok": tl.ok,
        "duration_s": round(tl.duration_s, 3),
    }
    _put_json(row, "args", redact(tl.args), TOOL_ARGS_CAP)
    row["result"] = redact(tl.result)  # already capped via truncate_result upstream
    if tl.reasoning:
        _put(row, "reasoning", redact(tl.reasoning), TOOL_REASONING_CAP)
    return row


def _put(row: dict[str, Any], key: str, value: Any, cap: int) -> None:
    preview, meta = _clip(value, cap)
    row[key] = preview
    if meta:
        row[f"{key}_meta"] = meta


def _put_json(row: dict[str, Any], key: str, value: Any, cap: int) -> None:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:  # noqa: BLE001
        text = str(value)
        _put(row, key, text, cap)
        return
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= cap:
        row[key] = text
        return
    shrunk = _shrink_strings(value, cap)
    if shrunk is None:
        _put(row, key, text, cap)
        return
    row[key] = shrunk
    row[f"{key}_meta"] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "truncated": True}


def _clip_strings(value: Any, limit: int) -> Any:
    if isinstance(value, str):
        raw = value.encode("utf-8", errors="replace")
        if len(raw) <= limit:
            return value
        return raw[: limit - 3].decode("utf-8", errors="ignore") + "…"
    if isinstance(value, dict):
        return {k: _clip_strings(v, limit) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clip_strings(v, limit) for v in value]
    return value


def _shrink_strings(value: Any, cap: int) -> str | None:
    def dumped(limit: int) -> str:
        return json.dumps(_clip_strings(value, limit), ensure_ascii=False, sort_keys=True, default=str)

    floor = dumped(4)
    if len(floor.encode("utf-8", errors="replace")) > cap:
        return None
    lo, hi, best = 5, cap, floor
    while lo <= hi:
        mid = (lo + hi) // 2
        text = dumped(mid)
        if len(text.encode("utf-8", errors="replace")) <= cap:
            best, lo = text, mid + 1
        else:
            hi = mid - 1
    return best


def _clip(value: Any, cap: int) -> tuple[str, dict[str, Any] | None]:
    text = "" if value is None else str(value)
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= cap:
        return text, None
    suffix = "…".encode("utf-8")
    preview = raw[: max(0, cap - len(suffix))].decode("utf-8", errors="ignore") + "…"
    return preview, {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "truncated": True}


def _meta_without_preview(obj: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in obj.items() if k != "preview"}


def _preview(value: Any) -> str:
    if _is_compact_field(value):
        return str(value.get("preview") or "")
    return str(value or "")


def _meta_of(container: dict[str, Any], key: str) -> dict[str, Any] | None:
    sibling = container.get(f"{key}_meta")
    if isinstance(sibling, dict):
        return sibling
    return _field_meta(container.get(key))


def _field_meta(value: Any) -> dict[str, Any] | None:
    if _is_compact_field(value):
        return _meta_without_preview(value)
    return None


def _args_from_serialized(value: Any) -> dict[str, Any]:
    if _is_compact_field(value):
        value = value.get("preview") or ""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except Exception:  # noqa: BLE001
            pass
        return {"preview": value} if value else {}
    if isinstance(value, dict):
        return value
    return {}


def _is_compact_field(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("preview"), str)
        and isinstance(value.get("bytes"), int)
        and isinstance(value.get("sha256"), str)
        and isinstance(value.get("truncated"), bool)
    )


def normalize_payload(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    turns: list[dict[str, Any]] = []
    for t in data.get("turns") or []:
        if not isinstance(t, dict):
            continue
        row = dict(t)
        row["reasoning"] = _preview(t.get("reasoning"))
        meta = _meta_of(t, "reasoning")
        if meta:
            row["reasoning_meta"] = meta
        row["tools"] = [_normalize_tool_payload(tl) for tl in (t.get("tools") or []) if isinstance(tl, dict)]
        turns.append(row)
    out["turns"] = turns
    return out


def _normalize_tool_payload(tl: dict[str, Any]) -> dict[str, Any]:
    row = dict(tl)
    row["args"] = _args_from_serialized(tl.get("args"))
    row["result"] = _preview(tl.get("result"))
    row["output"] = row.get("output") or row["result"]
    row["reasoning"] = _preview(tl.get("reasoning"))
    for key in ("args", "result", "reasoning"):
        meta = _meta_of(tl, key)
        if meta:
            row[f"{key}_meta"] = meta
    row.setdefault("status", "ok" if row.get("ok", True) else "failed")
    return row


def load_turns(data: dict[str, Any]) -> list[Turn]:
    """Parse the turns list from a serialized session payload."""
    reusable = data.get("schema_version") == SESSION_SCHEMA_VERSION and data.get("redaction") == _row_revision()
    out: list[Turn] = []
    for t in data.get("turns", []):
        tools = [
            ToolLog(
                at=float(tl.get("at", 0)),
                name=str(tl.get("name", "")),
                args=_args_from_serialized(tl.get("args")),
                result=_preview(tl.get("result")),
                ok=bool(tl.get("ok", True)),
                duration_s=float(tl.get("duration_s", 0)),
                reasoning=_preview(tl.get("reasoning")),
            )
            for tl in (t.get("tools") or [])
        ]
        out.append(Turn(
            at=float(t.get("at", 0)),
            user=str(t.get("user", "")),
            tools=tools,
            assistant=str(t.get("assistant", "")),
            ended_at=float(t.get("ended_at", 0) or 0),
            reasoning=_preview(t.get("reasoning")),
            reasoned_s=float(t.get("reasoned_s", 0)),
            reasoning_spans=_spans_from_serialized(t.get("reasoning_spans")),
            attachments=list(t.get("attachments") or []),
            output_attachments=list(t.get("output_attachments") or []),
            interrupted=bool(t.get("interrupted")),
            model=str(t.get("model", "") or ""),
            host_context=str(t.get("host_context", "") or ""),
        ))
        if reusable and out[-1].ended_at:
            out[-1]._saved = (_turn_mark(out[-1]), t)
    return out


def _span_row(sp: dict[str, Any], redact, budget: list[int]) -> dict[str, Any]:  # noqa: ANN001
    row: dict[str, Any] = {"seconds": round(float(sp["seconds"]), 1), "before_tool": int(sp["before_tool"])}
    cap = min(TOOL_REASONING_CAP, budget[0])
    if sp.get("text") and cap > 0:
        text = _clip(redact(str(sp["text"])), cap)[0]
        budget[0] -= len(text.encode("utf-8"))
        row["text"] = text
    return row


def _spans_from_serialized(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for sp in raw:
        try:
            span: dict[str, Any] = {"seconds": float(sp["seconds"]), "before_tool": int(sp["before_tool"])}
        except (TypeError, KeyError, ValueError):
            continue
        if isinstance(sp.get("text"), str) and sp["text"]:
            span["text"] = sp["text"]
        out.append(span)
    return out


def clarification_messages(turn: Turn | dict[str, Any]) -> list[dict[str, str]]:
    tools = turn.get("tools", []) if isinstance(turn, dict) else getattr(turn, "tools", [])
    messages = []
    remaining = CLARIFICATION_REPLAY_CAP
    for tool in tools or []:
        name = tool.get("name") if isinstance(tool, dict) else tool.name
        ok = tool.get("ok", tool.get("status") != "failed") if isinstance(tool, dict) else tool.ok
        if name != "ask_user" or not ok:
            continue
        args = _args_from_serialized(tool.get("args")) if isinstance(tool, dict) else tool.args
        answer = _preview(tool.get("result")) if isinstance(tool, dict) else tool.result
        answer = (answer or "").strip()
        question = str(args.get("question") or "").strip()
        if (
            not question or len(question.encode("utf-8")) > 1024
            or not answer or answer.endswith("…")
            or len(answer.encode("utf-8")) > CLARIFICATION_CAP
        ):
            continue
        if answer.startswith((
            "No response received", "No user-facing surface accepted",
            "Clarification handler failed:", "This run has no live user;",
        )):
            continue
        text = f"User clarification provided during this turn:\nQuestion: {question}\nAnswer: {answer}"
        size = len(text.encode("utf-8"))
        if size > remaining:
            break
        messages.append({"role": "user", "content": text})
        remaining -= size
    return messages


def turn_replayable(t: Turn | dict[str, Any]) -> bool:
    if isinstance(t, dict):
        return bool(t.get("assistant") or t.get("output_attachments") or clarification_messages(t))
    return bool(getattr(t, "assistant", "") or getattr(t, "output_attachments", None) or clarification_messages(t))


def truncate_result(raw: str) -> str:
    """Apply the standard cap to a tool output before storing it."""
    text = (raw or "").strip()
    if len(text) <= TOOL_RESULT_CAP:
        return text
    return text[:TOOL_RESULT_CAP - 1] + "…"
