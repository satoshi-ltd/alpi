from __future__ import annotations

from pathlib import Path

import pytest

import alpi.tools as tools_pkg
from alpi import llm
from alpi.llm import Completion
from alpi.tools.base import ToolResult
from alpi.tools.delegate import Delegate
from alpi.tools.research import Research


def _step(name: str, arguments: str, note: str) -> Completion:
    return Completion(
        content=note, input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None,
        tool_calls=[{"id": "c1", "name": name, "arguments": arguments}],
    )


def _provider(monkeypatch: pytest.MonkeyPatch, script: list) -> list[dict]:
    calls: list[dict] = []

    def complete(**kwargs):
        calls.append(kwargs)
        step = script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(tools_pkg, "execute", lambda *_a, **_k: ToolResult(ok=True, output="FINDING body"), raising=False)
    return calls


def test_research_returns_what_it_gathered_when_a_step_fails(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _provider(monkeypatch, [
        _step("web_fetch", '{"url": "https://docs.test/page"}', "the docs cover it"),
        llm.ProviderStreamDeadline("provider stream exceeded 600s"),
    ])
    result = Research().run(brief="topic", depth="fast")
    assert result.ok and result.output.startswith("[research: stopped by a failed model call (provider stream exceeded 600s)")
    assert "the docs cover it" in result.output
    assert "web_fetch: https://docs.test/page" in result.output and "FINDING body" in result.output
    assert all(call["rt"].stream_max_duration_s == 600.0 for call in calls)


def test_research_returns_what_it_gathered_when_the_synthesis_fails(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools import research as research_mod
    monkeypatch.setattr(research_mod, "_resolve_depth", lambda _cfg, _depth: 1)
    _provider(monkeypatch, [
        _step("web_search", '{"query": "topic"}', "first lead"),
        RuntimeError("boom"),
    ])
    result = Research().run(brief="topic", depth="fast")
    assert result.ok and "stopped by a failed model call (boom)" in result.output
    assert "first lead" in result.output and "web_search: topic" in result.output


def test_research_with_nothing_gathered_still_reports_the_failure(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _provider(monkeypatch, [RuntimeError("boom")])
    result = Research().run(brief="topic", depth="fast")
    assert not result.ok and result.error == "research LLM call failed: boom"


def test_delegate_returns_what_it_did_when_a_step_fails(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _provider(monkeypatch, [
        _step("write_file", '{"path": "notes.md", "content": "y"}', "writing the notes first"),
        llm.ProviderStreamDeadline("provider stream exceeded 600s"),
    ])
    result = Delegate().run(goal="write the notes", toolsets=["file"])
    assert result.ok and result.output.startswith("[delegate: stopped by a failed model call (provider stream exceeded 600s)")
    assert "writing the notes first" in result.output
    assert "write_file: notes.md" in result.output and "FINDING body" in result.output
    assert all(call["rt"].max_retries == 2 for call in calls)


def test_delegate_returns_what_it_did_when_the_summary_fails(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _provider(monkeypatch, [
        _step("terminal", '{"command": "make build"}', "building"),
        RuntimeError("boom"),
    ])
    result = Delegate().run(goal="build it", toolsets=["terminal"], max_steps=1)
    assert result.ok and "stopped by a failed model call (boom)" in result.output
    assert "building" in result.output and "terminal: make build" in result.output


def test_delegate_with_nothing_done_still_reports_the_failure(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _provider(monkeypatch, [RuntimeError("boom")])
    result = Delegate().run(goal="build it", toolsets=["file"])
    assert not result.ok and result.error == "delegate LLM call failed: boom"
