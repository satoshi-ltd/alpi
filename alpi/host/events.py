"""Daemon-pushed event bus + bounded replay window.

Contract: this is transport, not durable history. ``host/events.jsonl``
is a rolling buffer (``HISTORY_MAX``) sized for reconnect backfill
within a single session of activity — it can drop old rows under load
and is never the source of truth for anything user-visible.

Source-of-truth state for things a user can browse lives elsewhere:

- agent notifications → ``outputs/outputs.jsonl`` (per-profile,
  capped, surveyable via ``host.outputs.*``)
- chat threads → ``sessions/<id>.json``
- workgroup posts → ``alp/workgroups/<id>/transcript.jsonl``

Clients consume this bus for *live* state changes and reconnect
catch-up; if a UI needs to render history older than the replay
window, it must query the durable store, not ``host.events.history``.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from alpi import home as home_mod
from alpi._redact import redact
from alpi.secrets_io import open_private
from alpi.host import server as host_server


_lock = threading.Lock()
_subscribers: set[tuple[asyncio.Queue, frozenset[str] | None]] = set()
_loop_ref: asyncio.AbstractEventLoop | None = None
_listeners: list[Callable[[str, dict[str, Any]], None]] = []

# Per-process monotone seq; clients pivot on it via `after_seq`.
_seq_lock = threading.Lock()
_seq_counter = 0


def _next_seq() -> int:
    global _seq_counter
    with _seq_lock:
        _seq_counter += 1
        return _seq_counter

# Rolling history so clients that were offline when an event fired can backfill on
# connect via host.events.history. Bounded in memory by HISTORY_MAX; the JSONL
# sidecar is compacted every COMPACT_EVERY writes so it can't grow unboundedly
# even under hot emitters (session_changed, schedule fires, etc.).
HISTORY_MAX = 500
COMPACT_EVERY = 50
PING_PERIOD_S = 25.0
# Below HISTORY_MAX: what an overflowing subscriber misses is still in the history it backfills from.
SUBSCRIBER_QUEUE_MAX = 256
SUBSCRIBER_OVERFLOW = -32030

_history: deque[dict[str, Any]] = deque(maxlen=HISTORY_MAX)
_history_lock = threading.Lock()
_history_path: Path | None = None
_writes_since_compact = 0
_load_lock = threading.Lock()
_history_loaded = False


def _history_file() -> Path:
    if _history_path is not None:
        return _history_path
    # alpi_root honors ALPI_HOME so unregistered emits in tests don't write to the developer's real ~/.alpi.
    return home_mod.alpi_root() / "host" / "events.jsonl"


def _load_history() -> None:
    global _seq_counter
    path = _history_file()
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    items: list[dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "event" in obj:
            items.append(obj)
    items = items[-HISTORY_MAX:]
    # JSONL append order is canonical — resorting by `at` would scramble replay under NTP/suspend skew.
    max_seq = 0
    for it in items:
        s = it.get("seq")
        if isinstance(s, int) and s > max_seq:
            max_seq = s
    next_seq = max_seq
    for it in items:
        if not isinstance(it.get("seq"), int):
            next_seq += 1
            it["seq"] = next_seq
    with _history_lock:
        _history.clear()
        for it in items:
            _history.append(it)
    with _seq_lock:
        _seq_counter = next_seq


def _compact_jsonl(path: Path, snapshot: list[dict[str, Any]]) -> None:
    """Atomic rewrite of the JSONL with the in-memory deque.

    Bounds the on-disk size at ~HISTORY_MAX + COMPACT_EVERY lines even under
    hot emitters. Writes via tmp+rename so a crash mid-compact never leaves
    a half-written history file.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with open_private(tmp, truncate=True) as f:
            for it in snapshot:
                f.write(json.dumps(it) + "\n")
        tmp.replace(path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def _append_history(payload: dict[str, Any]) -> None:
    global _writes_since_compact
    payload = redact(payload)
    with _history_lock:
        _history.append(payload)
        _writes_since_compact += 1
        compact_now = _writes_since_compact >= COMPACT_EVERY
        snapshot = list(_history) if compact_now else None
        if compact_now:
            _writes_since_compact = 0
    path = _history_file()
    try:
        if compact_now and snapshot is not None:
            _compact_jsonl(path, snapshot)
            return
        with open_private(path) as f:
            f.write(json.dumps(payload) + "\n")
    except OSError:
        # Persistence is opportunistic; never propagate from the emit path.
        pass


def ensure_history_loaded() -> None:
    """Restore the persisted seq before anything emits.

    ``register`` does this too, but the daemon alerts on dead runs while it is
    still starting profiles — before the host task exists. Emitting then would
    take seq=1 while a reconnecting client holds a real cursor, and
    ``host.events.history`` would filter the alert out of its own backfill.
    """
    global _history_loaded
    with _load_lock:
        if _history_loaded:
            return
        _load_history()
        _history_loaded = True


def register(server: host_server.Server) -> None:
    global _history_path, _history_loaded
    _history_path = server.home / "host" / "events.jsonl"
    # Re-read from the authoritative path: an earlier ensure_history_loaded() used the ALPI_HOME fallback.
    _load_history()
    _history_loaded = True
    server.register_stream("host.events.subscribe", _subscribe_handler)
    server.register("host.events.history", _history_handler)


def add_listener(fn: Callable[[str, dict[str, Any]], None]) -> None:
    with _lock:
        if fn not in _listeners:
            _listeners.append(fn)


def remove_listener(fn: Callable[[str, dict[str, Any]], None]) -> None:
    with _lock:
        if fn in _listeners:
            _listeners.remove(fn)


def _notify_listeners(kind: str, data: dict[str, Any]) -> None:
    with _lock:
        listeners = list(_listeners)
    for fn in listeners:
        try:
            fn(kind, data)
        except Exception:  # noqa: BLE001
            pass


def emit(kind: str, data: dict[str, Any] | None = None, *, history: bool = True) -> None:
    payload = {
        "event": kind,
        "data": data or {},
        "at": time.time(),
        "seq": _next_seq(),
    }
    if history:
        _append_history(payload)
    with _lock:
        loop = _loop_ref
        targets = [
            q for (q, kinds) in _subscribers if kinds is None or kind in kinds
        ] if loop is not None else []
    for q in targets:
        loop.call_soon_threadsafe(_safe_put, q, payload)
    _notify_listeners(kind, payload["data"])


class _Feed(asyncio.Queue):
    overflowed = False


def _safe_put(queue: asyncio.Queue, payload: dict[str, Any]) -> None:
    try:
        queue.put_nowait(payload)
    except asyncio.QueueFull:
        # Never block an emitter; the subscriber is told to reconnect instead of being left with a gap it cannot see.
        queue.overflowed = True


async def _subscribe_handler(
    params: dict[str, Any], _server: host_server.Server, send_frame,
) -> None:
    global _loop_ref
    loop = asyncio.get_running_loop()
    with _lock:
        _loop_ref = loop

    kinds_param = params.get("kinds")
    kinds: frozenset[str] | None
    if isinstance(kinds_param, list) and kinds_param:
        kinds = frozenset(str(k) for k in kinds_param)
    else:
        kinds = None

    queue: asyncio.Queue = _Feed(maxsize=SUBSCRIBER_QUEUE_MAX)
    entry = (queue, kinds)
    with _lock:
        _subscribers.add(entry)
    try:
        with _seq_lock:
            anchor = _seq_counter
        await send_frame({"event": "subscribed", "next_seq": anchor})
        while True:
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=PING_PERIOD_S)
            except asyncio.TimeoutError:
                # Keepalive so clients can run a finite stream read timeout and detect a dead daemon instead of hanging.
                try:
                    await send_frame({"event": "ping"})
                except (ConnectionResetError, BrokenPipeError):
                    return
                continue
            if queue.overflowed:
                # An error frame is what both clients already read as "this stream is over, subscribe again".
                raise host_server.HandlerError(
                    SUBSCRIBER_OVERFLOW, "subscriber-overflow",
                    data={"detail": "this subscriber fell behind; subscribe again and backfill from host.events.history"},
                )
            try:
                await send_frame(payload)
            except (ConnectionResetError, BrokenPipeError):
                return
    finally:
        with _lock:
            _subscribers.discard(entry)


async def _history_handler(
    params: dict[str, Any], _server: host_server.Server,
) -> dict[str, Any]:
    """``host.events.history`` — seq-only contract; ``since`` was dropped (clock-drift fragile)."""
    after_seq_raw = params.get("after_seq")
    after_seq = int(after_seq_raw) if isinstance(after_seq_raw, (int, float)) else None
    limit_raw = params.get("limit")
    limit = int(limit_raw) if isinstance(limit_raw, (int, float)) else HISTORY_MAX
    limit = max(1, min(limit, HISTORY_MAX))

    kinds_param = params.get("kinds")
    kinds: frozenset[str] | None
    if isinstance(kinds_param, list) and kinds_param:
        kinds = frozenset(str(k) for k in kinds_param)
    else:
        kinds = None

    with _history_lock:
        items = list(_history)
    # The ring is full and its oldest entry is past the cursor: older events may have been dropped from it.
    oldest = items[0].get("seq") if items else None
    gap = after_seq is not None and len(items) >= HISTORY_MAX and isinstance(oldest, int) and oldest > after_seq + 1
    if after_seq is not None:
        items = [it for it in items if isinstance(it.get("seq"), int) and it["seq"] > after_seq]
    if kinds is not None:
        items = [it for it in items if it.get("event") in kinds]
    if len(items) > limit:
        items = items[-limit:]
        gap = True
    with _seq_lock:
        next_seq = _seq_counter
    return {"events": items, "next_seq": next_seq, "gap": gap}


__all__ = ["add_listener", "emit", "register", "remove_listener"]
