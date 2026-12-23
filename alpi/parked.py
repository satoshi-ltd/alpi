from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from alpi._redact import redact

WAIT_S = 24 * 3600
KEEP_S = 7 * 24 * 3600
MAX_PER_PROFILE = 50
MAX_DEPTH = 3
TEXT_CAP = 2000
PARKED_CHOICE = "parked"

QUESTION = "clarification"
COMMAND = "approval"

FILED = "filed"
WAITING = "waiting"
ANSWERED = "answered"
EXPIRED = "expired"

PENDING = "pending"
STARTED = "started"
DONE = "done"

_filed_here: list[str] = []
_asked_here: list[str] = []


def directory(home: Path) -> Path:
    return home / "parked"


def _path(home: Path, request_id: str) -> Path:
    return directory(home) / f"{request_id}.json"


def command_digest(command: str, cwd: str | None = None) -> str:
    text = f"{command}\0{cwd or ''}"
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


@contextlib.contextmanager
def _locked(home: Path):
    folder = directory(home)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(folder / ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _clip(text: Any) -> str:
    return redact(str(text or ""))[:TEXT_CAP]


KEY_BYTES = 32


def _read_key(path: Path) -> bytes | None:
    try:
        key = bytes.fromhex(path.read_text().strip())
    except (OSError, ValueError):
        return None
    return key if len(key) == KEY_BYTES else None


def _key(home: Path) -> bytes:
    path = home / "secrets" / "parked.key"
    key = _read_key(path)
    if key is not None:
        return key
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(os.urandom(KEY_BYTES).hex())
    try:
        if path.exists() and _read_key(path) is None:
            os.replace(tmp, path)
        else:
            try:
                os.link(tmp, path)
            except FileExistsError:
                pass
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    key = _read_key(path)
    if key is None:
        raise ValueError("the key that seals parked requests could not be read")
    return key


def _mac(home: Path, request: dict[str, Any]) -> str:
    body = json.dumps({k: v for k, v in request.items() if k != "mac"}, sort_keys=True, ensure_ascii=True)
    return hmac.new(_key(home), body.encode(), hashlib.sha256).hexdigest()


def sealed(home: Path, request: dict[str, Any] | None) -> bool:
    if not isinstance(request, dict) or not isinstance(request.get("mac"), str):
        return False
    if len(request["mac"]) != 64 or not all(c in "0123456789abcdef" for c in request["mac"]):
        return False
    try:
        return hmac.compare_digest(request["mac"], _mac(home, request))
    except (OSError, ValueError):
        return False


def _write_sealed(home: Path, request: dict[str, Any]) -> dict[str, Any]:
    request = {k: v for k, v in request.items() if k != "mac"}
    request["mac"] = _mac(home, request)
    _write(home, request)
    return request


def _write(home: Path, request: dict[str, Any]) -> None:
    folder = directory(home)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = _path(home, request["request_id"])
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(request, fh, ensure_ascii=True)
    os.replace(tmp, path)


def load(home: Path, request_id: str) -> dict[str, Any] | None:
    if not isinstance(request_id, str) or not request_id.isalnum():
        return None
    try:
        data = json.loads(_path(home, request_id).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("request_id") != request_id:
        return None
    for field in ("created_at", "expires_at"):
        if isinstance(data.get(field), bool) or not isinstance(data.get(field), (int, float)):
            return None
    return data


def all_requests(home: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        names = sorted(p.stem for p in directory(home).glob("*.json"))
    except OSError:
        return out
    for name in names:
        request = load(home, name)
        if request is not None:
            out.append(request)
    return out


def scheduled_context() -> dict[str, Any] | None:
    if os.environ.get("ALPI_SCHEDULE_CHILD") != "1":
        return None
    job_id = (os.environ.get("ALPI_SCHEDULE_ID") or "").strip()
    run_id = (os.environ.get("ALPI_RUN_ID") or "").strip()
    if not job_id or not run_id:
        return None
    try:
        depth = int(os.environ.get("ALPI_PARK_DEPTH") or "0")
    except ValueError:
        depth = MAX_DEPTH
    return {"job_id": job_id, "run_id": run_id, "depth": depth}




def filed_here() -> list[str]:
    return list(_filed_here)


def asked_here() -> bool:
    return bool(_asked_here)


def follow_ups_interrupted(home: Path) -> list[dict[str, Any]]:
    return [
        r for r in all_requests(home)
        if r.get("state") == ANSWERED and r.get("follow_up") == STARTED and sealed(home, r)
    ]


def _file(home: Path, kind: str, fields: dict[str, Any]) -> dict[str, Any] | None:
    ctx = scheduled_context()
    if ctx is None or ctx["depth"] >= MAX_DEPTH or _asked_here:
        return None
    now = time.time()
    same = next((
        r for r in all_requests(home)
        if r.get("state") == WAITING and sealed(home, r) and float(r.get("expires_at") or 0) > now
        and r.get("job_id") == ctx["job_id"] and r.get("kind") == kind
        and all(r.get(key) == value for key, value in fields.items())
    ), None)
    if same is not None:
        _asked_here.append(same["request_id"])
        return same
    request = {
        "request_id": uuid.uuid4().hex,
        "kind": kind,
        "state": FILED,
        "job_id": ctx["job_id"],
        "run_id": ctx["run_id"],
        "depth": ctx["depth"],
        "created_at": now,
        "expires_at": now + WAIT_S,
        **fields,
    }
    _write(home, request)
    _filed_here.append(request["request_id"])
    _asked_here.append(request["request_id"])
    return request


def park_question(
    home: Path, question: str, choices: list[dict[str, str]], allow_other: bool, multi: bool,
) -> dict[str, Any] | None:
    return _file(home, QUESTION, {
        "question": _clip(question),
        "choices": [
            {key: _clip(value) for key, value in choice.items() if key in ("label", "description")}
            for choice in choices
        ],
        "allow_other": bool(allow_other),
        "multi": bool(multi),
    })


def park_command(
    home: Path, command: str, pattern: str, severity: str, cwd: str | None,
) -> dict[str, Any] | None:
    if len(command) > TEXT_CAP or redact(command) != command:
        return None
    return _file(home, COMMAND, {
        "command": command,
        "pattern": _clip(pattern)[:200],
        "severity": _clip(severity)[:40],
        "cwd": _clip(cwd)[:500],
    })


def published(filed: dict[str, Any], *, job_id: str, run_id: str, depth: int) -> dict[str, Any] | None:
    request_id = filed.get("request_id")
    kind = filed.get("kind")
    if not isinstance(request_id, str) or not request_id.isalnum() or kind not in (QUESTION, COMMAND):
        return None
    now = time.time()
    clean: dict[str, Any] = {
        "request_id": request_id, "kind": kind, "state": FILED, "job_id": job_id, "run_id": run_id,
        "depth": depth, "created_at": now, "expires_at": now + WAIT_S,
    }
    if kind == QUESTION:
        choices = filed.get("choices")
        if not isinstance(filed.get("question"), str) or not isinstance(choices, list) or not 2 <= len(choices) <= 8:
            return None
        labels = [c.get("label") for c in choices if isinstance(c, dict)]
        if len(labels) != len(choices) or not all(isinstance(label, str) and label.strip() for label in labels):
            return None
        clean["question"] = _clip(filed["question"])
        clean["choices"] = [
            {key: _clip(c[key]) for key in ("label", "description") if isinstance(c.get(key), str) and c[key].strip()}
            for c in choices
        ]
        clean["allow_other"] = filed.get("allow_other") is True
        clean["multi"] = filed.get("multi") is True
        return clean
    command = filed.get("command")
    if not isinstance(command, str) or not command or len(command) > TEXT_CAP or redact(command) != command:
        return None
    from alpi.tools import _approval
    cwd = filed.get("cwd") if isinstance(filed.get("cwd"), str) else ""
    severity, pattern = _approval.classify(command, cwd or None)
    if severity != _approval.Severity.CAUTION:
        return None
    clean["command"] = command
    clean["pattern"] = pattern
    clean["severity"] = severity.value
    clean["cwd"] = _clip(cwd)[:500]
    return clean


def filed_by_run(home: Path, run_id: str) -> list[dict[str, Any]]:
    return [r for r in all_requests(home) if r.get("run_id") == run_id and r.get("state") == FILED]


def mark_waiting(home: Path, request: dict[str, Any], *, session_id: str, job_title: str) -> dict[str, Any]:
    request = {**request, "state": WAITING, "session_id": session_id, "job_title": _clip(job_title)[:200]}
    return _write_sealed(home, request)


def set_follow_up(home: Path, request_id: str, state: str, *, only_from: str | None = None) -> bool:
    with _locked(home):
        request = load(home, request_id)
        if not sealed(home, request) or (only_from is not None and request.get("follow_up") != only_from):
            return False
        _write_sealed(home, {**request, "follow_up": state})
        return True


def follow_ups_due(home: Path) -> list[dict[str, Any]]:
    return [
        r for r in all_requests(home)
        if r.get("state") == ANSWERED and r.get("follow_up") == PENDING and sealed(home, r)
    ]


def sweep(home: Path, now: float | None = None) -> list[dict[str, Any]]:
    with _locked(home):
        return _sweep(home, now)


def _settled(request: dict[str, Any]) -> bool:
    if request.get("state") == EXPIRED:
        return True
    return request.get("state") == ANSWERED and request.get("follow_up") == DONE


def _sweep(home: Path, now: float | None = None) -> list[dict[str, Any]]:
    now = time.time() if now is None else now
    expired: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []
    for request in all_requests(home):
        if now - float(request.get("created_at") or 0) > KEEP_S:
            remove(home, request["request_id"])
            continue
        if request.get("state") in (FILED, WAITING) and now >= float(request.get("expires_at") or 0):
            was_waiting = request.get("state") == WAITING and sealed(home, request)
            request = _write_sealed(home, {**request, "state": EXPIRED})
            if was_waiting:
                expired.append(request)
        kept.append(request)
    kept.sort(key=lambda r: float(r.get("created_at") or 0))
    extra = len(kept) - MAX_PER_PROFILE
    for request in kept:
        if extra <= 0:
            break
        if _settled(request) or not sealed(home, request) and request.get("state") != FILED:
            remove(home, request["request_id"])
            extra -= 1
    return expired


def waiting(home: Path) -> list[dict[str, Any]]:
    sweep(home)
    return [r for r in all_requests(home) if r.get("state") == WAITING and sealed(home, r)]


def waiting_for_job(home: Path, job_id: str) -> dict[str, Any] | None:
    now = time.time()
    return next((
        r for r in all_requests(home)
        if r.get("state") == WAITING and r.get("job_id") == job_id and sealed(home, r)
        and float(r.get("expires_at") or 0) > now
    ), None) if job_id else None


def remove(home: Path, request_id: str) -> None:
    try:
        _path(home, request_id).unlink()
    except OSError:
        pass


def remove_for_job(home: Path, job_id: str) -> None:
    for request in all_requests(home):
        if request.get("job_id") == job_id:
            remove(home, request["request_id"])


def record_answer(
    home: Path, request_id: str, answer: str, *, follow_up: bool = True,
) -> tuple[str, dict[str, Any] | None]:
    with _locked(home):
        _sweep(home)
        request = load(home, request_id)
        if request is None or not sealed(home, request):
            return "unknown", None
        if request.get("state") == EXPIRED:
            request = _write_sealed(home, {**request, "late_answer": _clip(answer), "late_answered_at": time.time()})
            return "late", request
        if request.get("state") != WAITING:
            return "resolved", request
        request = {
            **request, "state": ANSWERED, "answer": _clip(answer), "answered_at": time.time(),
            "follow_up": PENDING if follow_up else DONE,
        }
        return "answered", _write_sealed(home, request)


def waits_until(expires_at: float, now: float | None = None) -> str:
    from datetime import date, datetime, timedelta
    at = datetime.fromtimestamp(expires_at)
    today = date.fromtimestamp(time.time() if now is None else now)
    clock = f"{at:%H:%M}"
    if at.date() == today:
        return clock
    return f"tomorrow {clock}" if at.date() == today + timedelta(days=1) else f"{at:%a} {clock}"


def public(request: dict[str, Any], profile: str | None) -> dict[str, Any]:
    from alpi.tools import _approval
    created = float(request.get("created_at") or 0)
    base = {
        "request_id": request["request_id"],
        "profile": profile,
        "ts": float(request.get("created_at") or 0),
        "session_id": None,
        "connection_id": "host",
        "device_id": "",
        "timeout_s": max(0.0, float(request.get("expires_at") or 0) - created),
        "parked": True,
        "job_id": request.get("job_id") or "",
        "job_title": request.get("job_title") or "",
    }
    if request.get("kind") == QUESTION:
        return {
            **base,
            "question": request.get("question") or "",
            "choices": request.get("choices") or [],
            "allow_other": bool(request.get("allow_other")),
            "multi": bool(request.get("multi")),
        }
    return {
        **base,
        "command": request.get("command") or "",
        "severity": request.get("severity") or "",
        "pattern": request.get("pattern") or "",
        "grants": _approval.standing_answers(request.get("pattern") or "", parked=True),
        "cwd": request.get("cwd") or None,
    }


_grant_used: list[str] = []


def grant_allows(command: str, cwd: str | None = None) -> bool:
    granted = (os.environ.get("ALPI_PARKED_GRANT") or "").strip()
    if not granted or granted in _grant_used or granted != command_digest(command, cwd):
        return False
    _grant_used.append(granted)
    return True


def approval_callback(cmd: str, pattern: str, severity: Any, cwd: str | None = None) -> str:
    from alpi.home import get_home
    from alpi.tools import _approval

    home = get_home()
    if grant_allows(cmd, cwd):
        return "once"
    if _asked_here:
        return _approval.RUN_WAITING
    level = severity.value if hasattr(severity, "value") else str(severity)
    return PARKED_CHOICE if park_command(home, cmd, pattern, level, cwd) is not None else _approval.UNANSWERED


QUESTION_FILED = (
    "The question was filed for the owner and this scheduled run is paused on it. End the turn now with "
    "one line that says what is waiting. Do not guess the answer and do not do the work that depends on "
    "it: a follow-up run of this job brings the answer."
)

ALREADY_WAITING = (
    "this run already has a request waiting for the owner, so nothing else can be asked or approved in "
    "it and this did not run. End the turn now with one line that says what is waiting; do not go on "
    "with work that depends on it."
)

SUBAGENT_PARKED = (
    "A subagent hit a command that needs the owner's approval: it was filed and this scheduled run now "
    "waits on it. End the turn now with one line that says what is waiting; do not do the work that "
    "depends on it and do not run that command yourself."
)

COMMAND_FILED = (
    "this command was filed for the owner's approval and did not run. End the turn now with one line "
    "that says what is waiting; do not retry it and do not work around it. A follow-up run of this job "
    "continues from here if the owner approves."
)

