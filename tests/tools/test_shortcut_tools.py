from __future__ import annotations

import json
from pathlib import Path

import pytest

from alpi import tools
from alpi.tools import _policy
from alpi.tools.base import ToolResult
from tests.offered import actions


def _by_name(deny=()) -> dict[str, dict]:
    return {s["function"]["name"]: s["function"] for s in tools.schemas(deny=frozenset(deny))}


def test_running_a_skill_and_searching_knowledge_are_offered_as_tools_of_their_own() -> None:
    offered = _by_name()

    assert offered["skill_run"]["parameters"]["required"] == ["name"]
    assert sorted(offered["skill_run"]["parameters"]["properties"]) == ["args", "name"]
    assert sorted(offered["knowledge_search"]["parameters"]["properties"]) == ["k", "path", "query"]
    assert "run" not in offered["skill"]["parameters"]["properties"]["action"]["enum"]
    assert "search" not in offered["knowledge"]["parameters"]["properties"]["action"]["enum"]
    assert "query" not in offered["knowledge"]["parameters"]["properties"]
    assert list(offered) == sorted(offered)
    assert actions(tools.schemas(), "skill") >= {"run", "test", "invoke", "view"}


def test_a_pattern_written_for_other_tools_leaves_the_shortcuts_alone() -> None:
    denies = _policy.effective_denies(["*_search", "*_run"])

    offered = _by_name(denies)
    assert "knowledge_search" in offered and "skill_run" in offered and "web_search" not in offered


def test_doctor_knows_a_shortcut_named_in_the_denylist(tmp_home_no_env) -> None:
    from types import SimpleNamespace

    from alpi import doctor

    cfg = SimpleNamespace(tools=SimpleNamespace(deny=["skill_run", "knowledge_search", "nosuchtool"]))

    found = [c for c in doctor._check_tools(cfg) if "unknown tool name" in str(c)]

    assert len(found) == 1 and "nosuchtool" in str(found[0]) and "skill_run" not in str(found[0])


def test_a_workflow_step_that_names_a_shortcut_runs_and_is_journaled_as_its_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.tools.workflow import Workflow

    seen: list[tuple[str, dict]] = []
    monkeypatch.setattr(tools, "execute", lambda name, arguments, deny=None: seen.append((name, arguments)) or ToolResult(ok=True, output="ran"))

    Workflow().run(steps=[{"id": "a", "tool": "skill_run", "arguments": {"name": "badge", "args": ["--name", "x"]}}])

    assert seen == [("skill", {"name": "badge", "args": ["--name", "x"], "action": "run"})]


@pytest.mark.parametrize("deny", [["skill:run"], ["skill_run"], ["skill"], ["skill*"]])
def test_a_deny_of_the_action_the_tool_or_the_shortcut_takes_the_shortcut_away(deny: list[str]) -> None:
    denies = _policy.effective_denies(deny)

    assert "skill_run" not in _by_name(denies)
    for name, arguments in (("skill_run", {"name": "x"}), ("skill", {"action": "run", "name": "x"})):
        refused = tools._execute_registered(name, arguments, deny=denies)
        assert not refused.ok and "denied" in refused.error, (deny, name)


def test_a_shortcut_call_runs_its_parent_with_the_action_filled_in(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict] = []
    real = tools._TOOLS["skill"]
    stub = type(real.__name__, (real,), {"run": lambda self, **kw: seen.append(kw) or ToolResult(ok=True, output="ran")})
    monkeypatch.setitem(tools._TOOLS, "skill", stub)
    monkeypatch.setattr(tools, "is_available", lambda _cls: (True, ""))

    assert tools.execute("skill_run", {"name": "badge", "args": ["--name", "x"]}).ok
    assert tools.execute("skill_run", {"name": "badge", "action": "delete"}).ok
    assert tools.execute("skill", {"action": "run", "name": "badge"}).ok

    assert [kw["action"] for kw in seen] == ["run", "run", "run"] and seen[0]["args"] == ["--name", "x"]


def test_a_registered_tool_with_a_shortcuts_name_is_not_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    class Mine(tools.Tool):
        name = "skill_run"
        description = "an MCP tool that happens to carry the name"
        parameters = {"type": "object", "properties": {"x": {"type": "string"}}}

        def run(self, **kw) -> ToolResult:
            return ToolResult(ok=True, output="mine")

    monkeypatch.setitem(tools._TOOLS, "skill_run", Mine)

    assert _by_name()["skill_run"]["description"].startswith("an MCP tool")
    assert "run" in _by_name()["skill"]["parameters"]["properties"]["action"]["enum"]
    assert tools.execute("skill_run", {"x": "1"}).output == "mine"


def test_the_engine_checks_and_records_the_parent_and_keeps_the_name_the_model_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from tests.core.test_engine_repeated_failures import _final, _make_engine, _stream

    engine = _make_engine(monkeypatch, tmp_path)
    executed: list[tuple[str, dict]] = []

    def _run(name, args, deny=frozenset(), deny_reasons=None):
        executed.append((name, args))
        return ToolResult(ok=True, output="badge 42")

    monkeypatch.setattr("alpi.tools.execute", _run)
    monkeypatch.setattr("alpi.tools._execute_registered", _run)
    sent = json.dumps({"name": "badge", "args": ["--name", "x"]})

    def script(i):
        if i == 0:
            return _final("", tool_calls=[{"id": "t0", "name": "skill_run", "arguments": sent}])
        return _final("done")

    _stream(monkeypatch, script)
    events: list = []
    engine.run_turn("go", emit=events.append)

    assert executed == [("skill", {"name": "badge", "args": ["--name", "x"], "action": "run"})]
    started = next(e for e in events if e.kind == "tool_start")
    assert started.name == "skill" and started.args["action"] == "run"
    call = next(m for m in engine.session.messages if m.get("tool_calls"))["tool_calls"][0]["function"]
    assert call["name"] == "skill_run" and json.loads(call["arguments"]) == {"name": "badge", "args": ["--name", "x"]}


def test_the_prompt_sections_of_a_tool_follow_its_shortcut() -> None:
    from types import SimpleNamespace

    from alpi import prompt_cache

    deny = ["knowledge:ingest", "knowledge:maintain", "knowledge:lint", "knowledge:index"]
    cfg = SimpleNamespace(tools=SimpleNamespace(deny=deny, write_paths=None))

    names = prompt_cache._profile_tools(cfg)

    assert "knowledge_search" in names and "knowledge" in names


def test_a_fenced_peer_is_neither_offered_nor_allowed_the_shortcut_and_a_granted_one_is(tmp_home) -> None:
    from alpi.host.connection_context import ConnectionContext, use
    from alpi.tools._paths import PEER_HISTORY_TOOLS

    peer = ConnectionContext(connection_id="peer:carol", source="peer")
    with use(peer), _policy.use(None, "peer 'carol'", PEER_HISTORY_TOOLS, fence_without_policy=True):
        refused = tools.execute("skill_run", {"name": "x"})
        assert not refused.ok and "cannot use" in f"{refused.output}{refused.error}"
        assert "skill_run" not in _by_name() and "knowledge_search" in _by_name()
    with use(peer), _policy.use(frozenset({"skill:run"}), "peer 'dave'", PEER_HISTORY_TOOLS, fence_without_policy=True):
        assert "cannot use" not in (tools.execute("skill_run", {"name": "x"}).error or "")
        assert "skill_run" in _by_name() and "skill" not in _by_name()
    with use(peer), _policy.use(frozenset({"skill_run"}), "peer 'erin'", PEER_HISTORY_TOOLS, fence_without_policy=True):
        assert "skill_run" not in _by_name()
        assert not tools.execute("skill_run", {"name": "x"}).ok
