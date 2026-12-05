from __future__ import annotations

from alpi.tools import _policy


def actions(schemas: list[dict], name: str) -> set[str]:
    found: set[str] = set()
    for schema in schemas:
        function = schema.get("function") or {}
        if function.get("name") == name:
            found |= set(((function.get("parameters") or {}).get("properties") or {}).get("action", {}).get("enum") or [])
        target = _policy.SHORTCUTS.get(function.get("name"))
        if target is not None and target[0] == name:
            found.add(target[1])
    return found
