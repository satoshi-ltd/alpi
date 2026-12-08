"""Tool registry."""

from __future__ import annotations

import contextvars
import copy
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from alpi.tools.base import Tool, ToolResult
from alpi.tools import _policy
from alpi.tools._availability import is_available, invalidate as _invalidate_availability
from alpi.tools import (
    peer,
    ask_user as ask_user_tool,
    attach_file as attach_file_tool,
    browser,
    db as db_tool,
    decline as decline_tool,
    delegate,
    delete_file,
    research,
    edit_file,
    email as email_tool,
    knowledge as knowledge_tool,
    knowledge_base as knowledge_base_tool,
    memory as memory_tool,
    notify as notify_tool,
    pdf as pdf_tool,
    recall as recall_tool,
    workgroup_search as workgroup_search_tool,
    read_file,
    read_image,
    schedule as schedule_tool,
    search,
    session_search,
    session_read,
    skill as skill_tool,
    stt as stt_tool,
    terminal,
    todo,
    tts as tts_tool,
    web_extract,
    web_fetch,
    web_search,
    workgroup as workgroup_tool,
    workgroup_file as workgroup_file_tool,
    write_file,
)

_TOOLS: dict[str, type[Tool]] = {}
# Names of removed tools a config may still deny; doctor accepts them instead of failing.
RETIRED_TOOLS = frozenset({"workflow"})

_turn_mcp_tools: contextvars.ContextVar[dict[str, type[Tool]]] = contextvars.ContextVar(
    "turn_mcp_tools", default={}
)

_PEER_ALLOWED_ACTIONS: dict[str, frozenset[str]] = {
    "skill": frozenset({"list", "view", "validate"}),
    "memory": frozenset({"read", "promotion_list"}),
    "schedule": frozenset({"list"}),
}
_MEMBER_ALLOWED_ACTIONS: dict[str, frozenset[str]] = {
    **_PEER_ALLOWED_ACTIONS,
    "skill": frozenset({"list", "view", "validate", "run", "invoke"}),
}


_FENCED_OUT_TOOLS = frozenset({"db"})


def _fenced_actions(name: str) -> frozenset[str] | None:
    from alpi.tools import _policy
    table = _PEER_ALLOWED_ACTIONS if _policy.fences_private_areas() else _MEMBER_ALLOWED_ACTIONS
    return table.get(name)


@contextmanager
def use_mcp_tools(mapping: dict[str, type[Tool]] | None) -> Iterator[None]:
    token = _turn_mcp_tools.set(dict(mapping) if mapping else {})
    try:
        yield
    finally:
        _turn_mcp_tools.reset(token)


def _current_tools() -> dict[str, type[Tool]]:
    extra = _turn_mcp_tools.get()
    return {**_TOOLS, **extra} if extra else _TOOLS


def register(cls: type[Tool]) -> type[Tool]:
    _TOOLS[cls.name] = cls
    return cls


def all_tools() -> list[type[Tool]]:
    return list(_current_tools().values())


def get(name: str) -> type[Tool] | None:
    return _current_tools().get(name)


def schemas(deny: frozenset[str] | set[str] | None = None) -> list[dict]:
    deny = deny or frozenset()
    # Wire order is part of the provider's cache prefix — sort so registry/MCP insertion order can never invalidate it.
    schemas = sorted(
        (
            schema for schema in (
                _policy.pruned_parameters(
                    _policy.denied_schema(
                        _policy.allowed_schema(cls.schema()) or {}, deny,
                        getattr(cls, "action_parameters", None),
                    ) or {},
                    getattr(cls, "action_parameters", None),
                ) or None
                for cls in _current_tools().values()
                if is_available(cls)[0] and not _policy.is_denied(cls.name, deny)
            )
            if schema
        ),
        key=_schema_name,
    )
    from alpi.tools._paths import private_areas_fenced
    if not private_areas_fenced():
        return _with_shortcuts(schemas)
    peer = _policy.fences_private_areas()
    tools = _current_tools()
    return _with_shortcuts([
        _policy.pruned_parameters(
            _member_schema(schema), getattr(tools.get(_schema_name(schema)), "action_parameters", None),
        )
        for schema in schemas
        if not (peer and _schema_name(schema) in _FENCED_OUT_TOOLS)
    ])


_SHORTCUT_SCHEMAS: dict[str, dict] = {
    "skill_run": {
        "description": (
            "Run a skill: executes its scripts/run.py and returns what it prints. `args` are the script's "
            "command-line arguments, as the skill's SKILL.md documents its call; a skill without a script "
            "returns its instructions to follow."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "The skill's name."},
                "args": {
                    "type": "array", "items": {"type": "string"},
                    "description": 'Command-line arguments for the script, one string each: ["--name", "value"].',
                },
            },
            "required": ["name"],
        },
    },
    "knowledge_search": {
        "description": (
            "Search the user's workspace knowledge wiki, or open one of its pages. A result's `updated_at` is "
            "the page's date (a synced or imported page carries its source's); say it when an answer rests on "
            "an old page."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search text, in the language of the indexed knowledge.",
                },
                "k": {"type": "integer", "description": "Pages to return."},
                "path": {"type": "string", "description": "A result's path, without `query`: opens that page."},
            },
        },
    },
}


def _with_shortcuts(schemas: list[dict]) -> list[dict]:
    tools = _current_tools()
    out = list(schemas)
    for short, (target, action) in _policy.SHORTCUTS.items():
        at = next((i for i, schema in enumerate(out) if _schema_name(schema) == target), None)
        if at is None or short in tools:
            continue
        prop = _policy._action_property(out[at])
        enum = prop.get("enum") if prop is not None else None
        if not isinstance(enum, list) or action not in enum:
            continue
        rest = frozenset(a for a in enum if a != action)
        if rest:
            out[at] = _policy.pruned_parameters(
                _policy._trim_actions(out[at], rest), getattr(tools.get(target), "action_parameters", None),
            )
        else:
            del out[at]
        out.append({"type": "function", "function": {"name": short, **_SHORTCUT_SCHEMAS[short]}})
    return sorted(out, key=_schema_name)


def _schema_name(schema: dict) -> str:
    try:
        return str(schema.get("function", {}).get("name") or "")
    except AttributeError:
        return ""


def availability_report() -> list[tuple[str, bool, str]]:
    """Fresh ``(name, available, reason)`` snapshot for every registered tool. Bypasses the cache so `alpi doctor` always shows current state."""
    _invalidate_availability()
    return [(cls.name, *is_available(cls)) for cls in _TOOLS.values()]


def setup_gated() -> frozenset[str]:
    return frozenset(cls.name for cls in _TOOLS.values() if getattr(cls, "setup_gated", False))


def execute(
    name: str,
    arguments: dict,
    deny: frozenset[str] | set[str] | None = None,
) -> ToolResult:
    from alpi.core.tool_executor import current

    executor = current()
    if executor is not None:
        return executor.execute(name, arguments, deny=deny)
    return _execute_registered(name, arguments, deny=deny)


def _execute_registered(
    name: str,
    arguments: dict,
    deny: frozenset[str] | set[str] | None = None,
    deny_reasons: dict[str, str] | None = None,
) -> ToolResult:
    """Execute a tool by name. Unknown or currently-unavailable names return an error result instead of calling .run(). When ``deny`` includes ``name``, the call is refused — defence in depth against a stale LLM context or prompt injection that names a tool the schema no longer advertises."""
    current_tools = _current_tools()
    if name not in current_tools:
        name, arguments = _policy.canonical(name, arguments)
    cls = current_tools.get(name)
    if cls is None:
        available = ", ".join(sorted(n for n in map(_schema_name, schemas(deny=deny)) if n != "decline"))
        return ToolResult(
            ok=False,
            output="",
            error=f"unknown tool: {name}. Available tools: {available}",
            source="engine",
        )
    if deny and _policy.is_denied(name, deny):
        reason = (deny_reasons or {}).get(name)
        return ToolResult(
            ok=False, output="",
            error=reason or f"tool denied for this profile: {name} (see tools.deny in config.yaml)",
            source="engine",
        )
    if not _policy.permits(cls.schema(), arguments):
        return ToolResult(ok=False, output="", error=_policy.refusal(name, arguments))
    action_refusal = _policy.action_denied(name, arguments, deny, cls.schema())
    if action_refusal is not None:
        return ToolResult(ok=False, output="", error=action_refusal)
    member_refusal = _member_mutation_refusal(name, arguments)
    if member_refusal is not None:
        return member_refusal
    ok, reason = is_available(cls)
    if not ok:
        return ToolResult(
            ok=False, output="",
            error=f"tool unavailable: {name} ({reason or 'check failed'})",
        )
    try:
        result = cls().run(**arguments)
        if result.ok and name in _PRODUCING_TOOLS:
            _note_produced_output(name, arguments, result)
        return result
    except TypeError as e:
        return ToolResult(ok=False, output="", error=f"bad arguments for {name}: {e}")
    except Exception as e:  # noqa: BLE001
        return ToolResult(ok=False, output="", error=f"{name} crashed: {e}")


_PRODUCING_TOOLS = frozenset({"skill", "attach_file", "pdf"})


def _note_produced_output(name: str, arguments: dict, result: ToolResult) -> None:
    from alpi import attachments
    from alpi.home import get_home
    from alpi.tools import _state
    from alpi.tools._paths import _configured_workspace, private_areas_fenced
    if not private_areas_fenced():
        return
    try:
        workspace = _configured_workspace()
    except ValueError:
        workspace = None
    home = get_home()
    try:
        produced = attachments.produced_attachment(
            (arguments.get("name") if name == "skill" else None) or name, result.output,
            roots=attachments.servable_roots(home, workspace, image=True),
            doc_roots=attachments.servable_roots(home, workspace, image=False),
        )
    except (ValueError, OSError):
        return
    if produced:
        _state.note_turn_output(Path(produced["path"]).resolve())


def _member_schema(schema: dict) -> dict:
    name = schema.get("function", {}).get("name", "")
    allowed = _fenced_actions(name)
    action = schema.get("function", {}).get("parameters", {}).get("properties", {}).get("action")
    if allowed is None or not isinstance(action, dict) or not isinstance(action.get("enum"), list):
        return schema
    trimmed = copy.deepcopy(schema)
    enum = trimmed["function"]["parameters"]["properties"]["action"]["enum"]
    trimmed["function"]["parameters"]["properties"]["action"]["enum"] = [
        value for value in enum if value in allowed
    ]
    return trimmed


def _refusal_reason(name: str, action: str) -> str:
    if name == "skill" and action in {"run", "invoke"}:
        return "it runs a skill's scripts outside the sandbox"
    if name == "skill" and action == "test":
        return "it is a developer action on a skill"
    return "it changes the profile"


def _member_mutation_refusal(name: str, arguments: dict) -> ToolResult | None:
    from alpi.tools._paths import private_areas_fenced
    if name in _FENCED_OUT_TOOLS and _policy.fences_private_areas():
        return ToolResult(
            ok=False,
            output="",
            error=(
                f"member devices and peers without a tool policy cannot use {name}: it reads and writes "
                "skill state that the skills/ fence keeps out of their file tools; "
                "it requires an admin device or a peer tools.allow that grants it"
            ),
        )
    allowed = _fenced_actions(name)
    if allowed is None or not private_areas_fenced():
        return None
    action = str(arguments.get("action", "") or "")
    if action in allowed:
        return None
    return ToolResult(
        ok=False,
        output="",
        error=(
            f"member devices and peers without a tool policy cannot use {name} action "
            f"'{action or '(none)'}': {_refusal_reason(name, action)}; "
            "it requires an admin device or a peer tools.allow that grants it"
        ),
    )


# Register every tool exposed by the sibling modules.
# Order matters: durable knowledge retrieval should be the preferred recall
# surface for user/workspace knowledge.
register(knowledge_base_tool.TOOL)
register(recall_tool.TOOL_RECALL)
register(recall_tool.TOOL_INDEX)
register(workgroup_search_tool.TOOL_SEARCH)
register(workgroup_search_tool.TOOL_INDEX)
for _mod in (
    read_file,
    read_image,
    write_file,
    edit_file,
    delete_file,
    terminal,
    search,
    todo,
    web_search,
    web_fetch,
    web_extract,
    browser,
    schedule_tool,
    db_tool,
    memory_tool,
    session_search,
    session_read,
    skill_tool,
    knowledge_tool,
    research,
    delegate,
    notify_tool,
    email_tool,
    tts_tool,
    stt_tool,
    peer,
    workgroup_tool,
    workgroup_file_tool,
    ask_user_tool,
    attach_file_tool,
    pdf_tool,
    decline_tool,
):
    _cls = getattr(_mod, "TOOL", None)
    if _cls is not None:
        register(_cls)

__all__ = [
    "Tool", "ToolResult",
    "all_tools", "get", "register", "schemas", "availability_report",
]
