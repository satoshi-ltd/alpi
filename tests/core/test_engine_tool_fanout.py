from __future__ import annotations

import json
from pathlib import Path

from alpi.tools.base import ToolResult
from tests.core.test_engine_repeated_failures import _final, _make_engine, _stream, _tools


def _calls(count: int, name: str, arguments) -> list[dict]:
    return [
        {"id": f"t{i}", "name": name, "arguments": json.dumps(arguments(i) if callable(arguments) else arguments)}
        for i in range(count)
    ]


def _run(monkeypatch, tmp_path: Path, batch: list[dict]):
    engine = _make_engine(monkeypatch, tmp_path)
    executed = _tools(monkeypatch, lambda name, n: ToolResult(ok=True, output="the whole document " * 200))
    requests = _stream(monkeypatch, lambda i: _final("", tool_calls=batch) if i == 0 else _final("done"))
    events: list = []
    engine.run_turn("go", emit=events.append)
    return engine, executed, requests, events


def test_hundreds_of_identical_read_only_calls_in_one_reply_run_once(monkeypatch, tmp_path: Path) -> None:
    engine, executed, requests, events = _run(monkeypatch, tmp_path, _calls(1400, "read_file", {"path": "notes.md"}))

    assert executed == ["read_file"]
    stored = next(m for m in engine.session.messages if m.get("tool_calls"))
    assert len(stored["tool_calls"]) == 1
    assert len([m for m in engine.session.messages if m.get("role") == "tool"]) == 1
    note = next(e.text for e in events if e.kind == "engine_note")
    assert "carried 1400 tool calls" in note and "1399 repeated a read-only call" in note
    assert len(json.dumps(requests[-1])) < 60_000
    assert [e.kind for e in events if e.kind in ("error", "done")] == ["done"]


def test_a_reply_runs_no_more_calls_than_the_ceiling_and_says_how_many_were_left(monkeypatch, tmp_path: Path) -> None:
    from alpi.tools import _batch as engine_mod

    batch = _calls(300, "terminal", lambda i: {"command": f"echo {i}"})
    engine, executed, _requests, events = _run(monkeypatch, tmp_path, batch)

    assert executed == ["terminal"] * engine_mod.MAX_CALLS_PER_REPLY
    stored = next(m for m in engine.session.messages if m.get("tool_calls"))["tool_calls"]
    assert [c["id"] for c in stored] == [f"t{i}" for i in range(engine_mod.MAX_CALLS_PER_REPLY)]
    answered = [m["tool_call_id"] for m in engine.session.messages if m.get("role") == "tool"]
    assert answered == [c["id"] for c in stored]
    note = next(e.text for e in events if e.kind == "engine_note")
    assert "268 came after the first 32" in note and "were not run" in note


def test_identical_calls_that_change_something_all_run_and_an_ordinary_reply_gets_no_note(monkeypatch, tmp_path: Path) -> None:
    writes = _calls(3, "terminal", {"command": "date >> log"})
    reads = [*_calls(1, "read_file", {"path": "a.md"}), {"id": "x", "name": "read_file", "arguments": '{"path": "b.md"}'}]

    _engine, executed, _requests, events = _run(monkeypatch, tmp_path, [*writes, *reads])

    assert sorted(executed) == ["read_file", "read_file", "terminal", "terminal", "terminal"]
    assert not [e for e in events if e.kind == "engine_note"]


def test_a_tool_that_may_change_something_runs_an_identical_call_three_times_at_most(monkeypatch, tmp_path: Path) -> None:
    batch = _calls(1400, "terminal", {"command": "curl -s https://lobby.test/knowledge"})

    engine, executed, requests, events = _run(monkeypatch, tmp_path, batch)

    assert executed == ["terminal"] * 3
    assert len([m for m in engine.session.messages if m.get("role") == "tool"]) == 3
    note = next(e.text for e in events if e.kind == "engine_note")
    assert "1397 were the same call with the same arguments sent more than 3 times" in note
    assert "came after the first" not in note
    assert len(json.dumps(requests[-1])) < 60_000


def test_a_read_repeated_after_a_change_is_a_new_read(monkeypatch, tmp_path: Path) -> None:
    read = {"path": "a.md"}
    batch = [
        {"id": "r1", "name": "read_file", "arguments": json.dumps(read)},
        {"id": "r2", "name": "read_file", "arguments": json.dumps(read)},
        {"id": "e1", "name": "edit_file", "arguments": json.dumps({"path": "a.md", "old_string": "a", "new_string": "b"})},
        {"id": "r3", "name": "read_file", "arguments": json.dumps(read)},
    ]

    engine, executed, _requests, events = _run(monkeypatch, tmp_path, batch)

    assert executed == ["read_file", "edit_file", "read_file"]
    assert [m["tool_call_id"] for m in engine.session.messages if m.get("role") == "tool"] == ["r1", "e1", "r3"]
    assert "1 repeated a read-only call" in next(e.text for e in events if e.kind == "engine_note")


def test_a_sub_agent_reply_is_bounded_the_same_way(tmp_home_no_env, monkeypatch) -> None:
    import alpi.tools as tools_pkg
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.research import Research

    ran: list[str] = []
    asked: list[list[dict]] = []
    flood = Completion(
        content="", input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None,
        tool_calls=_calls(900, "web_fetch", {"url": "https://docs.test/page"}),
    )
    script = [flood, Completion(content="the page says so", input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None, tool_calls=[])]

    def complete(**kwargs):
        asked.append(list(kwargs["messages"]))
        return script.pop(0)

    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(
        tools_pkg, "execute", lambda name, *_a, **_k: ran.append(name) or ToolResult(ok=True, output="page body"), raising=False,
    )

    result = Research().run(brief="topic", depth="fast")

    assert result.ok and ran == ["web_fetch"]
    carried = next(m for m in asked[1] if m.get("tool_calls"))
    assert len(carried["tool_calls"]) == 1
    assert any(m.get("role") == "user" and "carried 900 tool calls" in str(m.get("content")) for m in asked[1])
