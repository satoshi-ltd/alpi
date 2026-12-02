from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from alpi import home as home_mod
from alpi import parked
from alpi.host import events as host_events

log = logging.getLogger("alpi.host.parked")

CANCEL_SENTINEL = "User cancelled clarification."
APPROVAL_CHOICES = frozenset({"once", "session", "always", "deny"})


def _may_answer() -> bool:
    from alpi.host.connection_context import current
    ctx = current()
    if ctx.source != "remote":
        return True
    return ctx.role == "admin"


def _homes(only: Path | None = None) -> list[tuple[str, Path]]:
    if only is not None:
        return [(home_mod.profile_name(only), only)]
    out: list[tuple[str, Path]] = []
    for name in home_mod.list_profiles():
        if not _may_answer():
            continue
        try:
            out.append((name, home_mod.home_for(name)))
        except Exception:  # noqa: BLE001
            continue
    return out


def _announce_expired(profile: str, expired: list[dict[str, Any]]) -> None:
    for request in expired:
        host_events.emit(f"{request['kind']}.resolved", {
            "request_id": request["request_id"], "profile": profile, "connection_id": "host",
            "device_id": "", "choice": "", "timed_out": True, "parked": True, "ts": time.time(),
        })


def pending(kind: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for profile, home in _homes():
        _announce_expired(profile, parked.sweep(home))
        for request in parked.all_requests(home):
            if request.get("kind") == kind and request.get("state") == parked.WAITING and parked.sealed(home, request):
                out.append(parked.public(request, profile))
    return out


def _find(request_id: str, only: Path | None = None) -> tuple[str, Path, dict[str, Any]] | None:
    for profile, home in _homes(only):
        request = parked.load(home, request_id)
        if request is not None:
            return profile, home, request
    return None


def _question_answer(request: dict[str, Any], choice: str) -> tuple[str | None, str]:
    if choice == CANCEL_SENTINEL:
        return choice, ""
    labels = {c.get("label") for c in request.get("choices") or [] if isinstance(c, dict) and c.get("label")}
    if request.get("multi"):
        try:
            picked = json.loads(choice)
        except json.JSONDecodeError:
            return None, "multi answer must be a JSON array of labels"
        if not isinstance(picked, list) or not all(isinstance(item, str) for item in picked):
            return None, "multi answer must be a JSON array of labels"
        tokens: list[str] = []
        for item in picked:
            label = item.strip()
            if label and label not in tokens:
                tokens.append(label)
        if not tokens:
            return None, "multi answer requires at least one label"
        unknown = [t for t in tokens if t not in labels]
        if unknown:
            return None, f"unknown label(s): {', '.join(unknown)}"
        return ", ".join(tokens), ""
    if not request.get("allow_other") and choice not in labels:
        return None, "choice does not match any offered label"
    return choice, ""


def _start_follow_up(home: Path, request: dict[str, Any]) -> None:
    def _run() -> None:
        from alpi.scheduler import run as scheduler_run
        try:
            scheduler_run.run_follow_up(home, request)
        except Exception as e:  # noqa: BLE001
            log.error("follow-up of %s failed: %s", request.get("request_id"), e)

    threading.Thread(target=_run, name="alpi-parked-follow-up", daemon=True).start()


def answer(
    kind: str, request_id: Any, choice: Any, *, follow_up: Any = None, home: Path | None = None,
) -> dict[str, Any] | None:
    if not isinstance(request_id, str) or not request_id:
        return None
    found = _find(request_id, home)
    if found is None:
        return None
    profile, home, request = found
    if request.get("kind") != kind:
        return None
    if not isinstance(choice, str) or not choice.strip():
        return {"ok": False, "reason": "choice must be a non-empty string"}
    choice = choice.strip()
    if kind == parked.QUESTION:
        resolved, problem = _question_answer(request, choice)
        if resolved is None:
            return {"ok": False, "reason": problem}
    else:
        resolved = choice.lower()
        if resolved not in APPROVAL_CHOICES:
            return {"ok": False, "reason": f"choice must be one of {sorted(APPROVAL_CHOICES)}"}
    cancelled = kind == parked.QUESTION and resolved == CANCEL_SENTINEL
    state, stored = parked.record_answer(home, request_id, resolved, follow_up=not cancelled)
    if state == "late":
        return {"ok": False, "reason": "this request expired; the answer was recorded but came too late", "late": True}
    if state != "answered" or stored is None:
        return {"ok": False, "reason": "unknown or already resolved"}
    if kind == parked.COMMAND and resolved == "always":
        try:
            from alpi.tools import _approval
            token = home_mod.set_active_home(home)
            try:
                severity, pattern = _approval.classify(str(stored.get("command") or ""), stored.get("cwd") or None)
                if severity == _approval.Severity.CAUTION and pattern and pattern != _approval.UNPARSEABLE_DESC:
                    _approval._persist_always(pattern)
            finally:
                home_mod.reset_active_home(token)
        except Exception as e:  # noqa: BLE001
            log.warning("could not persist the allowlist entry of %s: %s", request_id, e)
    host_events.emit(f"{kind}.resolved", {
        "request_id": request_id, "profile": profile, "connection_id": "host", "device_id": "",
        "choice": resolved, "timed_out": False, "parked": True, "ts": time.time(),
    })
    if cancelled:
        return {"ok": True, "parked": True}
    started = (follow_up or _start_follow_up)(home, stored)
    return {"ok": True, "parked": True, **({"queued": True} if started is False else {})}


async def answer_async(kind: str, request_id: Any, choice: Any) -> dict[str, Any] | None:
    return await asyncio.to_thread(answer, kind, request_id, choice)


async def pending_async(kind: str) -> list[dict[str, Any]]:
    return await asyncio.to_thread(pending, kind)
