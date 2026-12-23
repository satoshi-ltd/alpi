"""Host plane: introspect the agent's tool registry.

The desktop/mobile UI needs to surface "what tools does this agent
have?" without spawning an agent turn. The TUI does it through the
``/tools`` floating panel reading ``alpi.tools.all_tools()`` directly;
the desktop hits this host verb instead so the same answer flows over
the wire when the client is remote.
"""

from __future__ import annotations

from typing import Any

from alpi.host import server as host_server
from alpi.tools import _policy as _tool_policy


# UI-side categorisation. Tool names are stable identifiers, so a
# name-based map is plenty without burdening every Tool class with
# metadata that only the UI consumes.
_CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("Filesystem", ("read_file", "write_file", "edit_file", "delete_file", "read_image", "search", "attach_file", "pdf")),
    ("Knowledge", ("knowledge",)),
    ("Web", ("web_search", "web_fetch", "web_extract", "browser")),
    ("Memory", ("memory", "session_search", "session_read", "recall_sessions", "index_sessions")),
    ("Comms", ("email", "peer", "decline", "notify", "ask_user")),
    ("Agent", ("skill", "schedule", "delegate", "research", "todo", "alpi_knowledge")),
    ("Media", ("tts", "stt")),
    ("System", ("terminal", "db")),
    ("Collab", ("workgroup_post", "workgroup_file", "workgroup_search", "index_workgroups")),
]


def _category_for(name: str) -> str:
    # MCP tools are registered as `<server>__<tool>` (see
    # alpi/mcp/registry.py); group them by server so each MCP gets its
    # own section instead of falling into "Other".
    if "__" in name:
        server = name.split("__", 1)[0]
        return f"MCP · {server}"
    for label, members in _CATEGORIES:
        if name in members:
            return label
    return "Other"


def register(server: host_server.Server) -> None:
    server.register("host.tools.list", _tools_list)
    server.register("host.tools.set_denied", _tools_set_denied)


async def _tools_set_denied(
    params: dict[str, Any], _server: host_server.Server,
) -> dict[str, Any]:
    from alpi import tool_switches
    from alpi.host.device_state import _emit_config_changed
    from alpi.host.handlers import _resolve_home

    home = _resolve_home(str((params or {}).get("profile") or ""))
    name = str((params or {}).get("name") or "").strip()
    denied = (params or {}).get("denied")
    if not isinstance(denied, bool):
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "denied must be true or false"})
    try:
        deny = tool_switches.set_tool_denied(home, name, denied)
    except tool_switches.SwitchRefused as exc:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": str(exc)}) from None
    _emit_config_changed(home, scope="tools")
    return {"ok": True, "denied": denied, "deny": deny}


async def _tools_list(
    params: dict[str, Any], _server: host_server.Server,
) -> dict[str, Any]:
    import asyncio

    from alpi import config as cfg_mod, home as home_mod, tool_switches, tools as tools_mod
    from alpi.host.handlers import _resolve_home
    from alpi.tools._availability import is_available

    profile = str((params or {}).get("profile") or "").strip() or "default"
    home = _resolve_home(profile)
    deny: frozenset[str] = frozenset()
    entries: list[str] = []
    limited = False
    servers: list[str] = []
    try:
        cfg = cfg_mod.load(home)
        deny = _tool_policy.profile_denies(cfg)
        entries = [str(entry).strip() for entry in cfg.tools.deny]
        limited = _tool_policy.folder_limited(cfg)
    except Exception:  # noqa: BLE001 — config absent / malformed → no deny filter, list everything
        cfg = None
    raw_mcp = cfg.raw.get("mcp") if cfg is not None else None
    configured = raw_mcp.get("servers") if isinstance(raw_mcp, dict) else None
    if isinstance(configured, dict):
        servers = sorted(str(name) for name in configured)

    def rows() -> list[dict[str, Any]]:
        # A tool's probe may read the profile (accounts, peers, workgroups), so it runs bound to that home.
        token = home_mod.set_active_home(home)
        try:
            items: list[dict[str, Any]] = []
            for cls in tools_mod.all_tools():
                if ":" in cls.name or "__" in cls.name:
                    continue
                available, reason = is_available(cls)
                items.append({
                    "name": cls.name,
                    "category": _category_for(cls.name),
                    "description": cls.description,
                    "parameters": cls.parameters,
                    "denied": _tool_policy.is_denied(cls.name, deny),
                    "denied_by": tool_switches.denied_by(cls.name, entries),
                    "switchable": tool_switches.is_switchable(cls.name, entries),
                    "denied_actions": tool_switches.denied_actions(cls.name, entries, folder_limited=limited),
                    "available": available,
                    "unavailable_reason": "" if available else ("probe failed" if reason.startswith("check raised:") else reason),
                })
            return items
        finally:
            home_mod.reset_active_home(token)

    return {"tools": await asyncio.to_thread(rows), "mcp_servers": servers}
