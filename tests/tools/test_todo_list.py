from __future__ import annotations

import json

import pytest

from alpi import tools
from alpi.tools import todo


@pytest.fixture
def store():
    items: list[dict] = []
    token = todo.bind_store(items)
    yield items
    todo.reset_store(token)


def test_add_takes_several_tasks_in_one_call_and_keeps_their_order(store) -> None:
    result = tools.execute("todo", {"action": "add", "items": ["read the spec", " write the test ", "ship"]})

    assert result.ok and [t["content"] for t in store] == ["read the spec", "write the test", "ship"]
    assert [t["status"] for t in store] == ["in_progress", "pending", "pending"]
    assert result.output.splitlines() == ["0. [·] read the spec", "1. [ ] write the test", "2. [ ] ship"]
    assert tools.execute("todo", {"action": "start", "index": 0}).ok and store[0]["status"] == "in_progress"


def test_add_still_takes_one_task_and_appends_after_a_list(store) -> None:
    tools.execute("todo", {"action": "add", "items": ["a", "b"]})
    tools.execute("todo", {"action": "add", "content": "c"})
    tools.execute("todo", {"action": "add", "content": "d", "items": ["e"]})

    assert [t["content"] for t in store] == ["a", "b", "c", "d", "e"]


@pytest.mark.parametrize("arguments, expected", [
    ({"items": json.dumps(["a", "b"])}, ["a", "b"]),
    ({"content": ["a", "b"]}, ["a", "b"]),
    ({"items": "a"}, ["a"]),
    ({"items": ["a", "", "  ", 3, None, "b"]}, ["a", "b"]),
    ({"items": "a\nb\n\n c "}, ["a", "b", "c"]),
    ({"content": "a\nb"}, ["a", "b"]),
])
def test_add_reads_the_shapes_models_send(store, arguments, expected) -> None:
    result = todo.Todo().run(**tools._args.coerce({"action": "add", **arguments}, todo.Todo.parameters))

    assert result.ok and [t["content"] for t in store] == expected


@pytest.mark.parametrize("arguments", [{}, {"items": []}, {"items": ["", " "]}, {"content": "  "}, {"items": {"a": 1}}])
def test_add_with_no_task_is_refused_and_adds_nothing(store, arguments) -> None:
    result = todo.Todo().run(action="add", **arguments)

    assert not result.ok and "'items'" in result.error and store == []


def test_the_schema_offers_items_as_a_list_of_strings() -> None:
    items = todo.Todo.parameters["properties"]["items"]

    assert items["type"] == "array" and items["items"] == {"type": "string"}


def test_the_tool_line_says_how_many_tasks_a_list_added() -> None:
    from alpi.tool_hints import arg_hint

    assert arg_hint("todo", {"action": "add", "items": ["read the spec", "ship"]}) == "add 2 tasks · read the spec"
    assert arg_hint("todo", {"action": "add", "content": "ship"}) == "add ship"
    assert arg_hint("todo", {"action": "add", "items": ["a", "", 3]}) == "add a"
    assert arg_hint("todo", {"action": "add", "content": "x", "items": ["y"]}) == "add 2 tasks · x"
    assert arg_hint("todo", {"action": "list"}) == "list"


def test_a_list_too_long_or_a_task_too_big_is_refused_whole(store) -> None:
    assert tools.execute("todo", {"action": "add", "items": [f"step {i}" for i in range(todo.MAX_TASKS)]}).ok

    over = tools.execute("todo", {"action": "add", "content": "one more"})
    assert not over.ok and "at most 50 tasks" in over.error and len(store) == todo.MAX_TASKS

    store.clear()
    big = tools.execute("todo", {"action": "add", "items": ["fine", "x" * (todo.MAX_TASK_CHARS + 1)]})
    assert not big.ok and store == []


def test_finishing_a_task_starts_the_next_one_and_start_switches_task(store) -> None:
    tools.execute("todo", {"action": "add", "items": ["a", "b", "c"]})

    tools.execute("todo", {"action": "complete", "index": 0})
    assert [t["status"] for t in store] == ["completed", "in_progress", "pending"]

    switched = tools.execute("todo", {"action": "start", "index": 2})
    assert switched.ok and [t["status"] for t in store] == ["completed", "pending", "in_progress"]

    tools.execute("todo", {"action": "complete", "index": 2})
    assert [t["status"] for t in store] == ["completed", "in_progress", "completed"]
    tools.execute("todo", {"action": "complete", "index": 1})
    assert {t["status"] for t in store} == {"completed"}

    tools.execute("todo", {"action": "add", "content": "d"})
    assert store[-1]["status"] == "in_progress"
    tools.execute("todo", {"action": "add", "content": "e"})
    assert store[-1]["status"] == "pending"
