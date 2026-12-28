from __future__ import annotations

import json
import mmap
import os
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple


_FIRST_USER_MAX = 140
_LARGE_SESSION_BYTES = 2 * 1024 * 1024
_HEAD_READ_BYTES = 512 * 1024
_STRING_FIELD_RE = re.compile(r'"(?P<key>model|user|connection_id|device_id)"\s*:\s*(?P<value>"(?:\\.|[^"\\])*")')
_NUMBER_FIELD_RE = re.compile(
    r'"(?P<key>started_at|input_tokens|output_tokens|cost_usd|last_ctx_tokens)"\s*:\s*(?P<value>-?\d+(?:\.\d+)?)',
)


def _as_ts(v: Any) -> float:
    """Coerce a session timestamp to float, tolerating garbage.

    Old/corrupt session JSONs occasionally land on disk with non-numeric
    ``started_at`` (a stray string, ``None``, the literal "bad"). One bad
    file would otherwise nuke the whole ``host.sessions.list`` response —
    so we treat anything non-coercible as 0.0 and fall back to file mtime.
    """
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v) if v else 0.0
    except (TypeError, ValueError):
        return 0.0


def list_sessions(home: Path, limit: int | None = None) -> list[dict[str, Any]]:
    d = home / "sessions"
    if not d.exists():
        return []
    files = _scan_sessions(d)
    disk = _DiskIndex(d)
    # mtime is unreliable post-checkout/rsync; derive updated_at from content (max turn.at vs started_at).
    rows = [_session_row(p, disk=disk, stats=stats) for p, stats in files]
    disk.flush({p.name for p, _ in files})
    rows.sort(key=lambda r: r["updated_at"], reverse=True)
    if limit is not None and limit > 0:
        rows = rows[:limit]
    return rows


def count_sessions(
    home: Path, *, can_read: Callable[[dict[str, Any]], bool] | None = None,
) -> int:
    return session_overview(home, can_read=can_read)[1]


def latest_chat_summary(
    home: Path,
    *,
    can_read: Callable[[dict[str, Any]], bool] | None = None,
) -> dict[str, Any] | None:
    return session_overview(home, can_read=can_read)[0]


def session_overview(
    home: Path,
    *,
    can_read: Callable[[dict[str, Any]], bool] | None = None,
) -> tuple[dict[str, Any] | None, int]:
    d = home / "sessions"
    if not d.exists():
        return None, 0
    files = _scan_sessions(d)
    disk = _DiskIndex(d)
    best: dict[str, Any] | None = None
    count = 0
    for p, stats in files:
        row = _session_row(p, disk=disk, stats=stats)
        if can_read is not None and not can_read(row):
            continue
        count += 1
        if row.get("kind") != "chat":
            continue
        if best is None or float(row.get("updated_at") or 0) > float(best.get("updated_at") or 0):
            best = row
    disk.flush({p.name for p, _ in files})
    return best, count


def _scan_sessions(d: Path) -> list[tuple[Path, "_Stats"]]:
    mains: list[os.DirEntry] = []
    sidecars: dict[str, os.DirEntry] = {}
    try:
        with os.scandir(d) as it:
            for entry in it:
                name = entry.name
                if name.startswith("_events_") and name.endswith(".jsonl"):
                    sidecars[name[len("_events_"):-len(".jsonl")]] = entry
                elif name.endswith(".json") and not name.startswith((".", "_")):
                    mains.append(entry)
    except OSError:
        return []
    out = []
    for entry in mains:
        try:
            if not entry.is_file():
                continue
        except OSError:
            continue
        out.append((Path(entry.path), _entry_stats(entry, sidecars.get(entry.name[:-len(".json")]))))
    return out


def _entry_stats(entry: os.DirEntry, sidecar: os.DirEntry | None) -> "_Stats":
    try:
        st = entry.stat()
        mtime, main_size, main_ns, statable = int(st.st_mtime), int(st.st_size), int(st.st_mtime_ns), True
    except OSError:
        mtime, main_size, main_ns, statable = 0, 0, 0, False
    sidecar_mtime = sidecar_size = 0
    if sidecar is not None:
        try:
            st = sidecar.stat()
            sidecar_mtime, sidecar_size = int(st.st_mtime), int(st.st_size)
        except OSError:
            pass
    return _Stats(mtime, sidecar_mtime, main_size + sidecar_size, main_size, (main_ns, main_size, 0, 0) if statable else None)


class _Stats(NamedTuple):
    mtime: int
    sidecar_mtime: int
    size_bytes: int
    main_size: int
    sig: tuple[int, int, int, int] | None


_ROW_CACHE_MAX = 32768
_row_cache: OrderedDict[str, tuple[tuple[int, int, int, int], dict[str, Any]]] = OrderedDict()
_row_cache_lock = threading.Lock()

_INDEX_VERSION = 4


def _clear_row_cache() -> None:
    with _row_cache_lock:
        _row_cache.clear()


class _DiskIndex:
    def __init__(self, d: Path):
        self._path = d / "_index.json"
        self._rows: dict[str, list[Any]] | None = None
        self._dirty = False

    def _load(self) -> dict[str, list[Any]]:
        if self._rows is None:
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                rows = raw.get("rows") if raw.get("v") == _INDEX_VERSION else None
                self._rows = dict(rows) if isinstance(rows, dict) else {}
            except Exception:  # noqa: BLE001
                self._rows = {}
        return self._rows

    def lookup(self, name: str, sig: tuple[int, int, int, int]) -> dict[str, Any] | None:
        hit = self._load().get(name)
        if (
            isinstance(hit, list)
            and len(hit) == 2
            and isinstance(hit[0], list)
            and tuple(hit[0]) == sig
            and isinstance(hit[1], dict)
        ):
            return dict(hit[1])
        return None

    def store(self, name: str, sig: tuple[int, int, int, int], row: dict[str, Any]) -> None:
        self._load()[name] = [list(sig), dict(row)]
        self._dirty = True

    def flush(self, names: set[str]) -> None:
        if self._rows is None and names:
            return
        rows = self._load()
        stale = set(rows) - names
        for n in stale:
            rows.pop(n, None)
        if stale:
            self._dirty = True
        if not self._dirty:
            return
        tmp = self._path.with_name(f".index-{os.getpid()}-{threading.get_ident()}.tmp")
        try:
            tmp.write_text(
                json.dumps({"v": _INDEX_VERSION, "rows": self._rows}),
                encoding="utf-8",
            )
            tmp.replace(self._path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
        self._dirty = False


def _session_row(
    p: Path,
    *,
    stats: "_Stats",
    disk: "_DiskIndex | None" = None,
) -> dict[str, Any]:
    row = _cached_row(p, stats, disk=disk)
    # The cached row describes the transcript alone; the replay sidecar, which grows with every streamed frame, is applied here.
    row["size_bytes"] = stats.size_bytes
    if stats.main_size > _LARGE_SESSION_BYTES and stats.sidecar_mtime > float(row.get("updated_at") or 0):
        row["updated_at"] = float(stats.sidecar_mtime)
    return row


def _cached_row(p: Path, stats: _Stats, disk: "_DiskIndex | None" = None) -> dict[str, Any]:
    key = str(p)
    if stats.sig is not None:
        with _row_cache_lock:
            hit = _row_cache.get(key)
            if hit is not None and hit[0] == stats.sig:
                _row_cache.move_to_end(key)
                return dict(hit[1])
        if disk is not None:
            row = disk.lookup(p.name, stats.sig)
            if row is not None:
                with _row_cache_lock:
                    _row_cache[key] = (stats.sig, dict(row))
                    _row_cache.move_to_end(key)
                    while len(_row_cache) > _ROW_CACHE_MAX:
                        _row_cache.popitem(last=False)
                return row
    row = _compute_row(p, stats)
    if stats.sig is not None:
        with _row_cache_lock:
            _row_cache[key] = (stats.sig, dict(row))
            _row_cache.move_to_end(key)
            while len(_row_cache) > _ROW_CACHE_MAX:
                _row_cache.popitem(last=False)
        if disk is not None:
            disk.store(p.name, stats.sig, row)
    return row


def _compute_row(p: Path, stats: _Stats) -> dict[str, Any]:
    if stats.main_size > _LARGE_SESSION_BYTES:
        return _large_session_row(p, mtime=stats.mtime, sidecar_mtime=0, size_bytes=stats.main_size)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        data = {}
    if not isinstance(data, dict):
        # A non-object payload is as unreadable as bad JSON: one such file must not fail the listing.
        data = {}
    return _row_from_data(p.stem, data, mtime=stats.mtime, size_bytes=stats.main_size)


def _row_from_data(sid: str, data: dict[str, Any], *, mtime: int, size_bytes: int) -> dict[str, Any]:
    turns = data.get("turns") or []
    first_user = _truncate(first_message(turns), _FIRST_USER_MAX)
    last_user = ""
    last_assistant = ""
    if turns:
        tail = turns[-1] if isinstance(turns[-1], dict) else {}
        last_user = _truncate(str(tail.get("user") or ""), _FIRST_USER_MAX)
        last_assistant = _truncate(str(tail.get("assistant") or ""), _FIRST_USER_MAX)
    started_at = data.get("started_at")
    last_turn_at = 0.0
    if turns:
        for t in reversed(turns):
            v = (t.get("ended_at") or t.get("at")) if isinstance(t, dict) else None
            if isinstance(v, (int, float)) and v > last_turn_at:
                last_turn_at = float(v)
                break
    updated_at = max(_as_ts(last_turn_at), _as_ts(started_at))
    if updated_at <= 0.0:
        updated_at = float(mtime)
    return {
        "id": sid,
        "mtime": mtime,
        "started_at": started_at,
        "updated_at": updated_at,
        "size_bytes": size_bytes,
        "first_user": first_user,
        "last_user": last_user,
        "last_assistant": last_assistant,
        "model": data.get("model"),
        "connection_id": str(data.get("connection_id") or "host"),
        "device_id": str(data.get("device_id") or ""),
        "turn_count": len(turns),
        "kind": classify_first_user(first_user, sid),
        "input_tokens": int(data.get("input_tokens") or 0),
        "output_tokens": int(data.get("output_tokens") or 0),
        "cost_usd": float(data.get("cost_usd") or 0.0),
        "last_ctx_tokens": int(data.get("last_ctx_tokens") or 0),
    }


def _large_session_row(
    p: Path,
    *,
    mtime: int,
    sidecar_mtime: int,
    size_bytes: int,
) -> dict[str, Any]:
    fields = _large_session_head_fields(p)
    first_user = _truncate(str(fields.get("user") or ""), _FIRST_USER_MAX)
    started_at = fields.get("started_at")
    updated_at = max(_as_ts(started_at), float(mtime), float(sidecar_mtime))
    kind = classify_first_user(first_user, p.stem)
    return {
        "id": p.stem,
        "mtime": mtime,
        "started_at": started_at,
        "updated_at": updated_at,
        "size_bytes": size_bytes,
        "first_user": first_user,
        "last_user": "",
        "last_assistant": "",
        "model": fields.get("model"),
        "connection_id": str(fields.get("connection_id") or "host"),
        "device_id": str(fields.get("device_id") or ""),
        "turn_count": 0,
        "kind": kind,
        "input_tokens": int(fields.get("input_tokens") or 0),
        "output_tokens": int(fields.get("output_tokens") or 0),
        "cost_usd": float(fields.get("cost_usd") or 0.0),
        "last_ctx_tokens": int(fields.get("last_ctx_tokens") or 0),
    }


_TURN_TOKEN = re.compile(rb'(?P<attachment>"attachments"\s*:\s*\[\s*\{)|"(?:[^"\\]++|\\.)*+"|[{}]')


def _first_turn_has_attachment(path: Path) -> bool:
    # Tools can precede attachments by megabytes. Skip strings and nested objects without loading the transcript.
    try:
        with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            start = re.search(rb'"turns"\s*:\s*\[\s*\{', data[:_HEAD_READ_BYTES])
            if not start:
                return False
            depth = 1
            for token in _TURN_TOKEN.finditer(data, start.end()):
                if token.lastgroup == "attachment" and depth == 1:
                    return True
                if data[token.end() - 1] == ord("{"):
                    depth += 1
                elif data[token.end() - 1] == ord("}"):
                    depth -= 1
                    if not depth:
                        break
    except (OSError, ValueError):
        pass
    return False


def _large_session_head_fields(p: Path, *, strict: bool = False) -> dict[str, Any]:
    try:
        with p.open("rb") as fh:
            text = fh.read(_HEAD_READ_BYTES).decode("utf-8", errors="replace")
    except OSError:
        if strict:
            raise
        return {}
    out: dict[str, Any] = {}
    for m in _STRING_FIELD_RE.finditer(text):
        key = m.group("key")
        if key in out:
            continue
        try:
            out[key] = json.loads(m.group("value"))
        except json.JSONDecodeError:
            pass
    if not strict and not str(out.get("user") or "").strip() and _first_turn_has_attachment(p):
        out["user"] = "Attachment"
    for m in _NUMBER_FIELD_RE.finditer(text):
        key = m.group("key")
        if key in out:
            continue
        raw = m.group("value")
        out[key] = float(raw) if "." in raw else int(raw)
    return out


_PAYLOAD_CACHE_MAX = 8
_payload_cache: OrderedDict[str, tuple[tuple[int, int], dict[str, Any]]] = OrderedDict()
_payload_cache_lock = threading.Lock()


def _clear_payload_cache() -> None:
    with _payload_cache_lock:
        _payload_cache.clear()


def _payload_sig(p: Path) -> tuple[int, int] | None:
    try:
        st = p.stat()
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return None


def _copy_jsonish(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _copy_jsonish(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_copy_jsonish(x) for x in v]
    return v


def _cached_payload(home: Path, session_id: str) -> dict[str, Any]:
    # returns the SHARED cached object — callers must deep-copy anything they hand out or mutate
    p = home / "sessions" / f"{session_id}.json"
    if not p.exists():
        raise FileNotFoundError(f"no session {session_id!r}")
    key = str(p)
    sig = _payload_sig(p)
    if sig is not None:
        with _payload_cache_lock:
            hit = _payload_cache.get(key)
            if hit is not None and hit[0] == sig:
                _payload_cache.move_to_end(key)
                return hit[1]
    from alpi.session import normalize_payload
    data = normalize_payload(json.loads(p.read_text(encoding="utf-8")))
    # cache only when the file did not change under the read
    if sig is not None and _payload_sig(p) == sig:
        with _payload_cache_lock:
            _payload_cache[key] = (sig, data)
            _payload_cache.move_to_end(key)
            while len(_payload_cache) > _PAYLOAD_CACHE_MAX:
                _payload_cache.popitem(last=False)
    return data


def read_session(home: Path, session_id: str) -> dict[str, Any]:
    return _copy_jsonish(_cached_payload(home, session_id))


def session_owner(home: Path, session_id: str) -> tuple[str, str]:
    data = _cached_payload(home, session_id)
    return str(data.get("connection_id") or "host"), str(data.get("device_id") or "")


def session_connection_id(home: Path, session_id: str) -> str:
    return session_owner(home, session_id)[0]


def read_session_slice(
    home: Path,
    session_id: str,
    *,
    after_turn: int | None = None,
    tail_turns: int | None = None,
    before_turn: int | None = None,
    max_turns: int | None = None,
) -> tuple[dict[str, Any], int, int, str]:
    data = _cached_payload(home, session_id)
    turns = data.get("turns") or []
    total = len(turns)
    offset = 0
    end = total
    if after_turn is not None:
        offset = min(after_turn, total)
    elif tail_turns is not None and tail_turns > 0:
        offset = max(0, total - tail_turns)
    elif before_turn is not None:
        end = min(before_turn, total)
        if max_turns is not None and max_turns > 0:
            offset = max(0, end - max_turns)
    first_user = first_message(turns)
    out = {k: _copy_jsonish(v) for k, v in data.items() if k not in ("turns", "variables")}
    out["turns"] = [_copy_jsonish(t) for t in turns[offset:end]]
    return out, total, offset, first_user


def session_paths(home: Path, session_id: str) -> tuple[Path, Path]:
    d = home / "sessions"
    return d / f"{session_id}.json", d / f"_events_{session_id}.jsonl"


def delete_session(home: Path, session_id: str) -> bool:
    """Remove ``<id>.json`` + ``_events_<id>.jsonl``. Returns True iff the session file existed."""
    main, sidecar = session_paths(home, session_id)
    existed = main.exists()
    if existed:
        try:
            fields = _large_session_head_fields(main, strict=True)
            from alpi import ledger
            ledger.archive_entity(
                home, "session", session_id,
                cost_usd=float(fields.get("cost_usd") or 0.0),
                tokens_in=int(fields.get("input_tokens") or 0),
                tokens_out=int(fields.get("output_tokens") or 0),
                connection_id=str(fields.get("connection_id") or "host"),
                source_at=fields.get("started_at"),
            )
        except (OSError, ValueError, TypeError):
            return False
    try:
        main.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    try:
        sidecar.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass
    try:
        from alpi.tools.recall import forget_session
        forget_session(home, session_id)
    except Exception:  # noqa: BLE001
        pass
    return existed


def first_message(turns: list) -> str:
    if not turns or not isinstance(turns[0], dict):
        return ""
    text = str(turns[0].get("user") or "")
    return "Attachment" if not text.strip() and turns[0].get("attachments") else text


def classify_first_user(first_user: str, session_id: str = "") -> str:
    s = first_user.lstrip()
    if s.startswith(("[workgroup-", "[workgroup ", "[workgroup]")):
        return "workgroup"
    if session_id.startswith("job-") or s.startswith(("[SCHEDULED:", "[SCHEDULED FOLLOW-UP:", "[CRON")):
        return "scheduled"
    if s.startswith("[INBOUND IMAP") or s.startswith("[INBOUND GMAIL"):
        return "email"
    if s.startswith(("[INBOUND ", "[SYSTEM]", "[system]")):
        return "system"
    if not s:
        return "empty"
    return "chat"


def _truncate(s: str, max_chars: int) -> str:
    out: list[str] = []
    for i, ch in enumerate(s):
        if i >= max_chars:
            out.append("…")
            break
        out.append(" " if ch in ("\n", "\r") else ch)
    return "".join(out).strip()
