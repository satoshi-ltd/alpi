from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from alpi import config as cfg_mod
from alpi.tools import _policy

RISKY_OFF = frozenset({"skill", "ask_user"})
RISKY_ON = frozenset({"terminal", "email", "db"})


class SwitchRefused(ValueError):
    pass


def switchable_names() -> frozenset[str]:
    from alpi import tools

    return frozenset(cls.name for cls in tools.all_tools() if ":" not in cls.name and "__" not in cls.name)


def denied_actions(name: str, entries: list[str], *, write_limited: bool = False) -> list[str]:
    from alpi.tools._paths import dispatch_tool_denies

    effective = _policy.effective_denies(entries, write_limited=write_limited) - dispatch_tool_denies()
    return sorted(_policy.denied_actions(name, effective))


def denied_by(name: str, entries: list[str]) -> list[str]:
    covering = []
    for entry in entries:
        whole = "*" in _policy.denied_actions(name, {entry})
        if whole or _policy.is_denied(name, {entry}) or (name == "pdf" and _policy.is_denied("write_file", {entry})):
            covering.append(entry)
    return covering


def is_switchable(name: str, entries: list[str]) -> bool:
    covering = denied_by(name, entries)
    return not covering or covering == [name]


def _load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, UnicodeDecodeError, OSError):
        raise SwitchRefused("config.yaml could not be read, so the tool list was not changed") from None
    if not isinstance(data, dict):
        raise SwitchRefused("config.yaml is not a mapping, so the tool list was not changed")
    return data


def set_tool_denied(home: Path, name: str, denied: bool) -> list[str]:
    if name in _policy.SHORTCUTS:
        tool, action = _policy.SHORTCUTS[name]
        raise SwitchRefused(f"{name} is a shortcut for {tool}:{action}; switch {tool} itself, or deny {name} in config.yaml")
    if name not in switchable_names():
        raise SwitchRefused(f"{name!r} is not a tool this daemon has")
    try:
        return _write_denied(home, name, denied)
    except TimeoutError:
        raise SwitchRefused("config.yaml is busy with another writer; try again") from None


def _write_denied(home: Path, name: str, denied: bool) -> list[str]:
    with cfg_mod.config_lock(home):
        path = home / "config.yaml"
        data = _load(path)
        tools = data.get("tools")
        if tools is None:
            tools = {}
        if not isinstance(tools, dict):
            raise SwitchRefused("config.yaml holds `tools` as something other than a mapping, so it was not changed")
        raw = tools.get("deny") or []
        if not isinstance(raw, list):
            raise SwitchRefused("config.yaml holds `tools.deny` as something other than a list, so it was not changed")
        deny = [str(entry).strip() for entry in raw if str(entry).strip()]
        if denied:
            if name not in deny:
                deny.append(name)
        else:
            deny = [entry for entry in deny if entry != name]
            others = denied_by(name, deny)
            if others:
                raise SwitchRefused(f"{name} is still denied by {', '.join(others)} in config.yaml; change it there")
        if deny:
            tools["deny"] = deny
        else:
            tools.pop("deny", None)
        if tools:
            data["tools"] = tools
        else:
            data.pop("tools", None)
        cfg_mod.atomic_write_yaml(path, data)
    return deny
