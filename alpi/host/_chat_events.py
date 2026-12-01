from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path
from typing import Any

from alpi._redact import redact
from alpi.secrets_io import open_private

# Per-turn replay sidecar so a desktop client whose stream socket dies mid-stream can backfill on reconnect. session.json is only written after the turn completes — until then, every delta lived only on the dropped socket.

_EVENTS_PREFIX = "_events_"
_EVENTS_SUFFIX = ".jsonl"
_HEARTBEAT_KIND = "heartbeat"
_MAX_FRAME_BYTES = 32 * 1024
_MAX_TEXT_FIELD_BYTES = 8 * 1024

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_seq_state: dict[str, int] = {}
_watchers: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}


def watch(home: Path, session_id: str, loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
    with _locks_guard:
        _watchers.setdefault(_key(home, session_id), set()).add((loop, event))


def unwatch(home: Path, session_id: str, loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
    key = _key(home, session_id)
    with _locks_guard:
        group = _watchers.get(key)
        if group is None:
            return
        group.discard((loop, event))
        if not group:
            del _watchers[key]


def _wake(key: str) -> None:
    with _locks_guard:
        group = list(_watchers.get(key, ()))
    for loop, event in group:
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:
            pass


def _file_for(home: Path, session_id: str) -> Path:
    return home / "sessions" / f"{_EVENTS_PREFIX}{session_id}{_EVENTS_SUFFIX}"


def _key(home: Path, session_id: str) -> str:
    return f"{home}|{session_id}"


def _lock_for(home: Path, session_id: str) -> threading.Lock:
    k = _key(home, session_id)
    with _locks_guard:
        lk = _locks.get(k)
        if lk is None:
            lk = threading.Lock()
            _locks[k] = lk
        return lk


def reset_for_turn(
    home: Path, session_id: str, request_id: str, connection_id: str = "host",
    device_id: str = "",
) -> None:
    """Truncate sidecar so a new turn starts fresh.

    Each turn is its own replay window — older turns are already in session.json.
    """
    path = _file_for(home, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock_for(home, session_id):
        key = _key(home, session_id)
        _seq_state[key] = 0
        try:
            with open_private(path, truncate=True) as fh:
                fh.write(json.dumps({
                    "kind": "turn_start",
                    "seq": 0,
                    "ts": time.time(),
                    "request_id": request_id,
                    "connection_id": connection_id,
                    "device_id": device_id,
                }) + "\n")
        except OSError:
            pass
    _wake(_key(home, session_id))


def append(
    home: Path,
    session_id: str,
    request_id: str,
    frame: dict[str, Any],
) -> int:
    """Persist a single chat frame to the sidecar. Returns the assigned seq."""
    path = _file_for(home, session_id)
    key = _key(home, session_id)
    with _lock_for(home, session_id):
        frame = redact(json.loads(json.dumps(frame, default=str)))
        payload = json.dumps(frame)
        if len(payload) > _MAX_FRAME_BYTES:
            # Truncate text-bearing fields to keep replay log bounded.
            clipped = dict(frame)
            for k in ("text", "output"):
                if isinstance(clipped.get(k), str):
                    clipped[k] = _clip_text(clipped[k], _MAX_TEXT_FIELD_BYTES)
            payload = json.dumps(clipped)
        seq = _seq_state.get(key, 0) + 1
        _seq_state[key] = seq
        record = json.dumps({
            "seq": seq,
            "ts": time.time(),
            "request_id": request_id,
            "frame": json.loads(payload),
        })
        try:
            with open_private(path) as fh:
                fh.write(record + "\n")
        except OSError:
            pass
    _wake(key)
    return seq


def _clip_text(text: str, max_bytes: int) -> str:
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= max_bytes:
        return text
    suffix = "…".encode("utf-8")
    head = raw[: max(0, max_bytes - len(suffix))]
    return head.decode("utf-8", errors="ignore") + "…"


def heartbeat(home: Path, session_id: str, request_id: str) -> int:
    """Write a heartbeat record so a stalled client can tell the daemon is alive."""
    return append(
        home,
        session_id,
        request_id,
        {"event": _HEARTBEAT_KIND, "ts_ms": int(time.time() * 1000)},
    )


def read_since(
    home: Path,
    session_id: str,
    after_seq: int = 0,
    limit: int = 1000,
) -> dict[str, Any]:
    """Return frames with seq > after_seq from the sidecar, oldest first."""
    path = _file_for(home, session_id)
    if not path.exists():
        return {"events": [], "next_seq": after_seq, "exists": False}
    events: list[dict[str, Any]] = []
    last_seq = after_seq
    try:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                seq = int(rec.get("seq") or 0)
                if seq <= after_seq:
                    last_seq = max(last_seq, seq)
                    continue
                events.append(rec)
                last_seq = seq
                if len(events) >= limit:
                    break
    except OSError:
        return {"events": [], "next_seq": after_seq, "exists": False}
    return {"events": events, "next_seq": last_seq, "exists": True}


def read_tail(home: Path, session_id: str, offset: int = 0) -> dict[str, Any]:
    path = _file_for(home, session_id)
    try:
        with path.open("rb") as fh:
            size = fh.seek(0, 2)
            if size < offset:
                return {"records": [], "offset": offset, "truncated": True}
            fh.seek(offset)
            chunk = fh.read()
    except OSError:
        return {"records": [], "offset": offset, "truncated": offset > 0}
    end = chunk.rfind(b"\n")
    if end < 0:
        return {"records": [], "offset": offset, "truncated": False}
    records: list[dict[str, Any]] = []
    for line in chunk[: end + 1].splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            records.append(rec)
    return {"records": records, "offset": offset + end + 1, "truncated": False}


def owner(home: Path, session_id: str) -> tuple[str, str] | None:
    path = _file_for(home, session_id)
    try:
        with path.open("r", encoding="utf-8") as fh:
            first = json.loads(fh.readline())
    except (OSError, ValueError):
        return None
    value = first.get("connection_id") if isinstance(first, dict) else None
    if not value:
        return None
    return str(value), str(first.get("device_id") or "")


def connection_id(home: Path, session_id: str) -> str | None:
    found = owner(home, session_id)
    return found[0] if found else None


def purge(home: Path, session_id: str) -> None:
    path = _file_for(home, session_id)
    with _lock_for(home, session_id):
        _seq_state.pop(_key(home, session_id), None)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass


__all__ = ["append", "connection_id", "heartbeat", "owner", "read_since", "read_tail", "reset_for_turn", "purge", "unwatch", "watch"]
