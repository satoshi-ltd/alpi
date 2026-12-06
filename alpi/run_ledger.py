from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from alpi._redact import scrub_surrogates

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

# The newest MAX_RUNS rows always stay; beyond them a row lives KEEP_DAYS, and MAX_ROWS bounds a profile that runs all day.
MAX_RUNS = 1000
KEEP_DAYS = 14
MAX_ROWS = 10_000
# Hysteresis: a record appends one line and the trimming rewrite runs once per this many rows or this much age, not per record.
TRIM_SLACK_ROWS = 250
_TRIM_SLACK_S = 86400.0
# Below this size the file cannot hold MAX_RUNS rows, so the row count is not even taken.
COUNT_MIN_BYTES = 256 * 1024
# Holds the eight generation ids the engine keeps per turn without cutting one in half.
MAX_ID_FIELD_CHARS = 400
TAIL_CAP = 280

KINDS = frozenset({"agent", "schedule", "workgroup", "terminal"})
OUTCOMES = frozenset({"ok", "error", "timeout", "interrupted"})

SLOW_THRESHOLDS = {"agent": 120.0, "workgroup": 120.0, "schedule": 120.0, "terminal": 30.0}

_lock = threading.Lock()

_SECRET_RE = re.compile(
    r"(?i)\b(authorization|bearer|basic|tokens?|api[-_]?keys?|access[-_]?keys?"
    r"|secrets?|passwords?|passwd|pwd)\b(\s*[:=]\s*|\s+)(?:(bearer|basic)\s+)?(\S+)"
)
_BLOB_RE = re.compile(r"\b(?=[A-Za-z0-9_\-]*[0-9])[A-Za-z0-9_\-]{32,}\b")


def _mask_secret(m: re.Match) -> str:
    scheme = f"{m.group(3)} " if m.group(3) else ""
    return f"{m.group(1)}{m.group(2)}{scheme}***"


@dataclass
class RunRecord:
    at: float
    kind: str
    outcome: str
    elapsed_s: float
    profile: str = "default"
    session_id: str | None = None
    run_id: str | None = None
    job_id: str | None = None
    workgroup_id: str | None = None
    peer_id: str | None = None
    pid: int | None = None
    backend: str | None = None
    exit_code: int | None = None
    timeout_reason: str | None = None
    last_tool: str | None = None
    tool_count: int | None = None
    output_tail: str | None = None
    model: str | None = None
    routing: str | None = None
    connection_id: str = "host"
    device_id: str | None = None
    source: str = "host"
    tokens_in: int | None = None
    tokens_out: int | None = None
    # Raw counts, tri-state: None = no completion in the run reported cache info. Derive pct at render time; never store percentages.
    tokens_cached: int | None = None
    tokens_measured: int | None = None
    # Comma-joined prefix_diag reasons for measured turns; "none" = bytes were stable locally, look at TTL/routing instead.
    cache_diag: str | None = None
    usd: float | None = None
    # Comma-joined per-turn values: cost_source says whether usd was charged or estimated; provider and generation_id identify the endpoint that served the run.
    cost_source: str | None = None
    provider: str | None = None
    generation_id: str | None = None


# A partial generation id cannot be looked up, so drop whole ids rather than cutting one.
def _clamp_ids(value: str | None, limit: int = MAX_ID_FIELD_CHARS) -> str | None:
    if not value:
        return None
    kept: list[str] = []
    total = 0
    for part in str(value).split(","):
        part = part.strip()
        if not part:
            continue
        extra = len(part) + (1 if kept else 0)
        if total + extra > limit:
            break
        kept.append(part)
        total += extra
    return ",".join(kept) or None


def store_path(home: Path) -> Path:
    return home / "logs" / "runs.jsonl"


def _redact(text: str) -> str:
    from alpi._redact import redact

    text = _SECRET_RE.sub(_mask_secret, redact(text))
    return _BLOB_RE.sub("***", text)


def _clamp_tail(text: str | None) -> str | None:
    if not text:
        return None
    flat = _redact(" ".join(str(text).split()))
    if len(flat) > TAIL_CAP:
        return "…" + flat[-(TAIL_CAP - 1):]
    return flat


def record(
    home: Path,
    *,
    kind: str,
    outcome: str,
    elapsed_s: float,
    at: float | None = None,
    profile: str = "default",
    session_id: str | None = None,
    run_id: str | None = None,
    job_id: str | None = None,
    workgroup_id: str | None = None,
    peer_id: str | None = None,
    pid: int | None = None,
    backend: str | None = None,
    exit_code: int | None = None,
    timeout_reason: str | None = None,
    last_tool: str | None = None,
    tool_count: int | None = None,
    output_tail: str | None = None,
    model: str | None = None,
    routing: str | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    tokens_cached: int | None = None,
    tokens_measured: int | None = None,
    cache_diag: str | None = None,
    usd: float | None = None,
    cost_source: str | None = None,
    provider: str | None = None,
    generation_id: str | None = None,
) -> None:
    # Best-effort: coercions are inside the try so a malformed caller value can't escape.
    try:
        from alpi.host.connection_context import current
        connection = current()
        rec = RunRecord(
            at=float(at if at is not None else time.time()),
            kind=kind if kind in KINDS else "agent",
            outcome=outcome if outcome in OUTCOMES else "error",
            elapsed_s=round(float(elapsed_s), 3),
            profile=profile or "default",
            session_id=session_id or None,
            run_id=run_id or None,
            job_id=job_id or None,
            workgroup_id=workgroup_id or None,
            peer_id=peer_id or None,
            pid=int(pid) if pid is not None else None,
            backend=backend or None,
            exit_code=int(exit_code) if exit_code is not None else None,
            timeout_reason=timeout_reason or None,
            last_tool=last_tool or None,
            tool_count=int(tool_count) if tool_count is not None else None,
            output_tail=_clamp_tail(output_tail),
            model=model or None,
            routing=routing or None,
            connection_id=connection.connection_id,
            device_id=connection.device_id,
            source=connection.source,
            tokens_in=int(tokens_in) if tokens_in is not None else None,
            tokens_out=int(tokens_out) if tokens_out is not None else None,
            tokens_cached=int(tokens_cached) if tokens_cached is not None else None,
            tokens_measured=int(tokens_measured) if tokens_measured is not None else None,
            cache_diag=(str(cache_diag)[:200] or None) if cache_diag else None,
            usd=round(float(usd), 10) if usd is not None else None,
            cost_source=(str(cost_source)[:80] or None) if cost_source else None,
            provider=(str(provider)[:120] or None) if provider else None,
            # Never route through _clamp_tail: _BLOB_RE masks any 32+ char token and would destroy a gen- id.
            generation_id=_clamp_ids(generation_id),
        )
        path = store_path(home)
        with _lock, _interproc_lock(path):
            _append_row(path, asdict(rec))
            now = time.time()
            if _needs_trim(path, now):
                _atomic_rewrite(path, _trimmed(_read_all(path), now))
    except Exception:  # noqa: BLE001
        pass


def read(home: Path, *, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    rows = _read_all(store_path(home))
    if kind is not None:
        rows = [r for r in rows if r.get("kind") == kind]
    rows.reverse()
    if limit and limit > 0:
        rows = rows[:limit]
    return rows


def _is_slow(row: dict[str, Any]) -> bool:
    threshold = SLOW_THRESHOLDS.get(row.get("kind"), 120.0)
    try:
        return float(row.get("elapsed_s") or 0.0) > threshold
    except (TypeError, ValueError):
        return False


def summarize(home: Path, *, limit: int = 50) -> dict[str, Any]:
    rows = read(home, limit=0)  # limit=0 = no cap (all rows), most-recent-first
    by_kind: dict[str, int] = {}
    by_outcome: dict[str, int] = {}
    for r in rows:
        k, o = r.get("kind", "?"), r.get("outcome", "?")
        by_kind[k] = by_kind.get(k, 0) + 1
        by_outcome[o] = by_outcome.get(o, 0) + 1
    problematic = [r for r in rows if r.get("outcome") != "ok"][:limit]
    slow = [r for r in rows if _is_slow(r)][:limit]
    return {
        "total": len(rows),
        "counts": {"by_kind": by_kind, "by_outcome": by_outcome},
        "recent": rows[:limit],
        "problematic": problematic,
        "slow": slow,
    }


@contextlib.contextmanager
def _interproc_lock(path: Path):
    # Serializes the read+rewrite across scheduler / chat-child / terminal processes.
    if fcntl is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / (path.name + ".lock")
    f = open(lock_path, "w")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        finally:
            f.close()


def _read_all(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("kind"):
            out.append(obj)
    return out


def _append_row(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = scrub_surrogates(json.dumps(row, ensure_ascii=False)) + "\n"
    # A crash can leave a line without its newline; closing it keeps the new row parseable.
    try:
        with path.open("rb") as existing:
            existing.seek(-1, os.SEEK_END)
            if existing.read(1) != b"\n":
                line = "\n" + line
    except OSError:
        pass
    fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(line)


def _row_count(path: Path) -> int:
    count = 0
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            count += chunk.count(b"\n")
    return count


def _first_at(path: Path) -> float | None:
    try:
        with path.open("r", encoding="utf-8") as f:
            return float(json.loads(f.readline()).get("at"))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _needs_trim(path: Path, now: float) -> bool:
    try:
        if path.stat().st_size <= COUNT_MIN_BYTES:
            return False
        rows = _row_count(path)
    except OSError:
        return False
    if rows > MAX_ROWS + TRIM_SLACK_ROWS:
        return True
    if rows <= MAX_RUNS + TRIM_SLACK_ROWS:
        return False
    first = _first_at(path)
    return first is None or first < now - KEEP_DAYS * 86400.0 - _TRIM_SLACK_S


def _trimmed(rows: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    cutoff = now - KEEP_DAYS * 86400.0
    keep = len(rows)
    for index, row in enumerate(rows):
        try:
            fresh = float(row.get("at") or 0.0) >= cutoff
        except (TypeError, ValueError):
            fresh = False
        if fresh:
            keep = len(rows) - index
            break
    else:
        keep = 0
    keep = min(MAX_ROWS, max(MAX_RUNS, keep))
    return rows[-keep:]


def _atomic_rewrite(path: Path, items: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for it in items:
                f.write(scrub_surrogates(json.dumps(it, ensure_ascii=False)) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    os.replace(str(tmp), str(path))


__all__ = [
    "KEEP_DAYS", "MAX_ROWS", "MAX_RUNS", "OUTCOMES", "KINDS", "SLOW_THRESHOLDS",
    "RunRecord", "record", "read", "summarize", "store_path",
]
