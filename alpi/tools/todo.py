"""In-session task list. State lives on ``Session.todos`` via a ContextVar so parallel sessions don't share."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from alpi.tools.base import Tool, ToolResult

_PENDING = "pending"
_IN_PROGRESS = "in_progress"
_COMPLETED = "completed"
# The whole list returns on every call and open tasks ride in engine notes that compaction keeps.
MAX_TASKS = 50
MAX_TASK_CHARS = 500

# Engine binds this around tool calls so each tool sees its own session's list.
_active_store: ContextVar[list[dict[str, Any]] | None] = ContextVar(
    "alpi_todo_store", default=None,
)


def bind_store(items: list[dict[str, Any]]):
    """Engine handle to swap the active todo list around tool execution."""
    return _active_store.set(items)


def reset_store(token) -> None:
    _active_store.reset(token)


def open_todos(store: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return todos in ``pending`` or ``in_progress`` — both are unfinished."""
    return [t for t in store if t.get("status") in (_PENDING, _IN_PROGRESS)]


class Todo(Tool):
    name = "todo"
    description = (
        "In-session task list. Use for multi-step work (3+ steps) so you "
        "can track progress without re-reading the whole transcript.\n"
        "\n"
        "Actions: list | add | start | complete | clear.\n"
        "\n"
        "Workflow:\n"
        "  • `add` every task upfront in ONE call with `items`; the first one starts by itself\n"
        "  • `complete` a task as soon as it is done; the next pending one starts by itself\n"
        "  • `start` only to work on another task than the one in progress (ONE at a time)\n"
        "  • if a step fails, `complete` it, `add` a revised one and `start` that one\n"
        "\n"
        "HARD RULE — open todos are a binding contract: while any task is "
        "`pending` or `in_progress`, the engine treats your turn as "
        "incomplete. A final assistant message with no tool_calls in that "
        "state is auto-rejected; you'll be re-prompted to continue and it "
        "consumes one of your remaining steps. Either keep emitting "
        "tool_calls until every todo is `complete`, or `clear` the list "
        "before you stop.\n"
        "\n"
        "Not persisted across sessions. For one-shot tasks (≤2 steps), "
        "skip this — just do the work."
    )
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list", "add", "start", "complete", "clear"],
            },
            "content": {"type": "string", "description": "One task for 'add'."},
            "items": {
                "type": "array", "items": {"type": "string"},
                "description": "Several tasks for 'add', in order.",
            },
            "index": {
                "type": "integer",
                "description": "Task index for 'start' or 'complete'.",
            },
        },
        "required": ["action"],
    }

    def run(self, action: str, content: Any = "", index: int | None = None, items: Any = None) -> ToolResult:
        store = _active_store.get()
        if store is None:
            # No binding → ephemeral list (non-engine callers, isolated tests).
            store = []
        if action == "list":
            if not store:
                return ToolResult(ok=True, output="(no todos)")
            return ToolResult(ok=True, output=_format(store))
        if action == "add":
            tasks = _tasks(content, items)
            if not tasks:
                return ToolResult(ok=False, output="", error="'items' (a list of tasks) or 'content' (one task) required for add")
            if len(store) + len(tasks) > MAX_TASKS or any(len(task) > MAX_TASK_CHARS for task in tasks):
                return ToolResult(
                    ok=False, output="",
                    error=f"too much for one list: at most {MAX_TASKS} tasks of {MAX_TASK_CHARS} characters each. Nothing was added; keep the plan to its main steps",
                )
            store.extend({"content": task, "status": _PENDING} for task in tasks)
            _advance(store, 0)
            return ToolResult(ok=True, output=_format(store))
        if action == "start":
            if index is None or not (0 <= index < len(store)):
                return ToolResult(ok=False, output="", error="valid 'index' required")
            active = next(
                (i for i, t in enumerate(store) if t["status"] == _IN_PROGRESS),
                None,
            )
            if active is not None and active != index:
                store[active]["status"] = _PENDING
            store[index]["status"] = _IN_PROGRESS
            return ToolResult(ok=True, output=_format(store))
        if action == "complete":
            if index is None or not (0 <= index < len(store)):
                return ToolResult(ok=False, output="", error="valid 'index' required")
            store[index]["status"] = _COMPLETED
            _advance(store, index + 1)
            return ToolResult(ok=True, output=_format(store))
        if action == "clear":
            store.clear()
            return ToolResult(ok=True, output="(cleared)")
        return ToolResult(ok=False, output="", error=f"unknown action: {action}")


def _advance(store: list[dict], start: int) -> None:
    if any(task["status"] == _IN_PROGRESS for task in store):
        return
    order = [*range(start, len(store)), *range(0, min(start, len(store)))]
    for i in order:
        if store[i]["status"] == _PENDING:
            store[i]["status"] = _IN_PROGRESS
            return


def _tasks(content: Any, items: Any) -> list[str]:
    given = [content, *items] if isinstance(items, list) else [content, items]
    flat = [task for entry in given for task in (entry if isinstance(entry, list) else [entry])]
    lines = [line for task in flat if isinstance(task, str) for line in task.splitlines()]
    return [line.strip() for line in lines if line.strip()]


_MARK = {_PENDING: "[ ]", _IN_PROGRESS: "[·]", _COMPLETED: "[x]"}


def _format(items: list[dict[str, Any]]) -> str:
    return "\n".join(
        f"{i}. {_MARK[t['status']]} {t['content']}"
        for i, t in enumerate(items)
    )


TOOL = Todo
