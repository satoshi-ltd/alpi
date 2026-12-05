"""TL.1 — cached probe layer for tool availability.

Each ``Tool`` subclass can override ``check() -> (available, reason)``.
This module caches the result briefly so the probe is cheap even when
``schemas()`` runs on every turn. ``alpi doctor`` bypasses the cache so
the operator always sees fresh state.
"""

from __future__ import annotations

import time
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from alpi.tools.base import Tool


_TTL_SECONDS = 60.0

_cache: dict[tuple[str, str], tuple[float, bool, str]] = {}
_lock = Lock()


def is_available(cls: type["Tool"]) -> tuple[bool, str]:
    from alpi.home import get_home

    # A check may read the active profile (accounts, peers, workgroups): one daemon serves several homes, so the answer is cached per home.
    name = (cls.name, str(get_home()))
    now = time.time()
    with _lock:
        entry = _cache.get(name)
        if entry is not None and now - entry[0] < _TTL_SECONDS:
            return entry[1], entry[2]
    try:
        ok, reason = cls.check() if _enabled(cls) else (False, f"off by default: add `{cls.name}` to tools.enable in config.yaml")
    except Exception as exc:  # noqa: BLE001
        ok, reason = False, f"check raised: {exc}"
    with _lock:
        _cache[name] = (now, ok, reason)
    return ok, reason


def _enabled(cls: type["Tool"]) -> bool:
    if not getattr(cls, "off_by_default", False):
        return True
    from alpi import config
    from alpi.home import get_home

    return cls.name in config.load(get_home()).tools.enable


def invalidate() -> None:
    """Drop all cached probe results. Used by tests and by `alpi doctor` to force a fresh snapshot."""
    with _lock:
        _cache.clear()


def in_workgroup(home) -> bool:
    import os

    if os.environ.get("ALPI_WORKGROUP_DISPATCH") or os.environ.get("ALPI_WORKGROUP_MEMBER_TURN") == "1":
        return True
    from alpi.alp import subscription, workgroup

    # Existence only: one unreadable workgroup must not hide the tools from the healthy ones.
    try:
        if any(workgroup._root(home).glob(f"*/{workgroup._META}")):
            return True
    except OSError:
        pass
    try:
        return bool(subscription.load(home))
    except Exception:  # noqa: BLE001
        return False


__all__ = ["in_workgroup", "is_available", "invalidate"]
