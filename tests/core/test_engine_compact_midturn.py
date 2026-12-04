from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from alpi.config import Config, ToolsConfig
from alpi.engine import Engine
from alpi.tools.base import ToolResult


def _engine(monkeypatch, tmp_path: Path, max_steps: int) -> Engine:
    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 100_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.spend_fraction", lambda *a, **kw: None)
    cfg = Config(home=home, model="gpt-5.4-mini", tools=ToolsConfig(max_steps_per_turn=max_steps), raw={})
    return Engine(home=home, cfg=cfg)


def _tool_loop(monkeypatch, tool_steps: int, output_chars: int, text_chars: int = 0):
    seen = {"messages": [], "summaries": 0}

    def fake_stream(messages, tools, **kwargs):
        seen["messages"].append([dict(m) for m in messages])
        step = len(seen["messages"]) - 1
        if not tools:
            yield {"text_delta": "wrapped"}
            yield {"final": True, "tool_calls": [], "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.0}
            return
        if step < tool_steps:
            if text_chars:
                yield {"text_delta": "".join(str(i) for i in range(text_chars))[:text_chars]}
            yield {"tool_calls_delta": True}
            yield {
                "final": True, "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.0,
                "tool_calls": [{"id": f"c{step}", "name": "search", "arguments": "{}"}],
            }
            return
        yield {"text_delta": "final answer"}
        yield {"final": True, "tool_calls": [], "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.0}

    def fake_complete(**kw):
        seen["summaries"] += 1
        return SimpleNamespace(content="[BRIEFING]", input_tokens=1, output_tokens=1, cost_usd=0.0)

    monkeypatch.setattr("alpi.llm.stream", fake_stream)
    monkeypatch.setattr("alpi.llm.complete", fake_complete)
    monkeypatch.setattr(
        "alpi.tools.execute",
        lambda name, args, deny=frozenset(): ToolResult(ok=True, output="x" * output_chars),
    )
    return seen


def _no_orphans(messages: list[dict]) -> None:
    pending: set[str] = set()
    for m in messages:
        if m.get("role") == "assistant":
            assert not pending, pending
            pending = {c["id"] for c in (m.get("tool_calls") or [])}
        elif m.get("role") == "tool":
            assert m["tool_call_id"] in pending, m["tool_call_id"]
            pending.discard(m["tool_call_id"])
        else:
            assert not pending, (m.get("role"), pending)
    assert not pending, pending


def test_compaction_fires_mid_turn_and_prunes_old_tool_outputs(monkeypatch, tmp_path: Path) -> None:
    engine = _engine(monkeypatch, tmp_path, max_steps=30)
    seen = _tool_loop(monkeypatch, tool_steps=14, output_chars=30_000)
    events: list = []
    engine.run_turn("read everything", emit=events.append)

    kinds = [e.kind for e in events]
    assert "auto_compact" in kinds
    assert kinds.index("auto_compact") > kinds.index("tool_end")
    last = seen["messages"][-1]
    assert any("elided by auto-compact" in str(m.get("content") or "") for m in last)
    _no_orphans(last)
    done = next(e for e in events if e.kind == "assistant_done" and e.final)
    assert done.text == "final answer"
    assert (tmp_path / "h" / "logs" / "compaction.jsonl").exists()


def test_compaction_summarizes_mid_turn_when_pruning_is_not_enough(monkeypatch, tmp_path: Path) -> None:
    engine = _engine(monkeypatch, tmp_path, max_steps=30)
    seen = _tool_loop(monkeypatch, tool_steps=14, output_chars=1_000, text_chars=25_000)
    events: list = []
    engine.run_turn("read everything", emit=events.append)

    assert seen["summaries"] >= 1
    last = seen["messages"][-1]
    assert any(str(m.get("content") or "").startswith("[engine] Auto-compacted summary") for m in last)
    _no_orphans(last)
    assert next(e for e in events if e.kind == "assistant_done" and e.final).text == "final answer"


def test_wrap_up_still_runs_after_a_mid_turn_compaction(monkeypatch, tmp_path: Path) -> None:
    engine = _engine(monkeypatch, tmp_path, max_steps=12)
    seen = _tool_loop(monkeypatch, tool_steps=40, output_chars=30_000)
    events: list = []
    engine.run_turn("never ends", emit=events.append)

    assert "auto_compact" in [e.kind for e in events]
    assert len(seen["messages"]) == 13
    done = next(e for e in events if e.kind == "assistant_done" and e.final)
    assert done.text == "wrapped"


def test_a_mid_turn_summary_keeps_the_request_and_the_sessions_open_todos(monkeypatch, tmp_path: Path) -> None:
    from alpi import compaction

    engine = _engine(monkeypatch, tmp_path, max_steps=30)
    engine.session.todos.extend([
        {"content": "already done", "status": "completed"},
        {"content": "read the last file", "status": "in_progress"},
    ])
    seen = _tool_loop(monkeypatch, tool_steps=14, output_chars=1_000, text_chars=25_000)
    engine.run_turn("read everything and report the totals", emit=lambda _e: None)

    last = seen["messages"][-1]
    assert any(str(m.get("content") or "").startswith("[engine] Auto-compacted summary") for m in last)
    assert [m for m in last if m.get("role") == "user" and "read everything and report the totals" in str(m.get("content"))]
    assert [m["content"] for m in last if str(m.get("content") or "").startswith(compaction.TODO_NOTE)] == [
        f"{compaction.TODO_NOTE}\n#1 [in_progress] read the last file",
    ]
    _no_orphans(last)


def _empty_summariser(monkeypatch, replies: list[str]):
    calls: list[int] = []

    def fake_complete(**kw):
        calls.append(len(str(kw.get("messages"))))
        text = replies[min(len(calls) - 1, len(replies) - 1)]
        return SimpleNamespace(content=text, input_tokens=1, output_tokens=1, cost_usd=0.0)

    monkeypatch.setattr("alpi.llm.complete", fake_complete)
    return calls


def test_a_summariser_that_gives_nothing_is_not_asked_again_on_every_step(monkeypatch, tmp_path: Path) -> None:
    import json

    engine = _engine(monkeypatch, tmp_path, max_steps=40)
    seen = _tool_loop(monkeypatch, tool_steps=22, output_chars=1_000, text_chars=2_000)
    calls = _empty_summariser(monkeypatch, [""])
    for n in range(12):
        engine.session.messages.append({"role": "user" if n % 2 == 0 else "assistant", "content": "y" * 25_000})
    engine.run_turn("read everything", emit=lambda _e: None)

    assert len(seen["messages"]) >= 10 and 1 <= len(calls) <= 2 * (len(seen["messages"]) // 5 + 1)
    assert len(calls) < len(seen["messages"]) / 3
    rows = [json.loads(line) for line in (tmp_path / "h" / "logs" / "compaction.jsonl").read_text().splitlines()]
    failed = [row for row in rows if row["trigger"] == "summary_failed"]
    assert len(failed) == len(calls) and not failed[0]["fired"]


def test_a_summariser_that_recovers_is_used_again_and_clears_the_wait(monkeypatch, tmp_path: Path) -> None:
    engine = _engine(monkeypatch, tmp_path, max_steps=40)
    seen = _tool_loop(monkeypatch, tool_steps=24, output_chars=1_000, text_chars=25_000)
    calls = _empty_summariser(monkeypatch, ["", "[BRIEFING]"])
    engine.run_turn("read everything", emit=lambda _e: None)

    assert len(calls) >= 2 and engine._summary_backoff is None
    assert any(str(m.get("content") or "").startswith("[engine] Auto-compacted summary") for m in seen["messages"][-1])


def test_a_manual_compaction_ignores_the_wait(monkeypatch, tmp_path: Path) -> None:
    engine = _engine(monkeypatch, tmp_path, max_steps=40)
    _tool_loop(monkeypatch, tool_steps=15, output_chars=1_000, text_chars=25_000)
    calls = _empty_summariser(monkeypatch, [""])
    engine.run_turn("read everything", emit=lambda _e: None)
    before = len(calls)
    assert before >= 1 and engine._summary_backoff is not None

    engine._run_compaction(lambda _e: None, force=True)

    assert len(calls) == before + 1


def _failed_once(monkeypatch, tmp_path: Path) -> tuple[Engine, list[int]]:
    engine = _engine(monkeypatch, tmp_path, max_steps=40)
    _tool_loop(monkeypatch, tool_steps=15, output_chars=1_000, text_chars=25_000)
    calls = _empty_summariser(monkeypatch, [""])
    engine.run_turn("read everything", emit=lambda _e: None)
    assert calls and engine._summary_backoff is not None
    return engine, calls


def test_ten_passes_with_a_dead_summariser_ask_it_at_most_twice(monkeypatch, tmp_path: Path) -> None:
    engine, calls = _failed_once(monkeypatch, tmp_path)
    monkeypatch.setattr("alpi.compaction.SUMMARY_RETRY_CEILING", 100.0)
    del calls[:]
    engine._summary_backoff.update(steps=0, tokens=10**9)

    for _ in range(10):
        engine._run_compaction(lambda _e: None, force=False)

    assert len(calls) == 2


def test_the_wait_ends_early_when_the_conversation_grows_by_a_quarter(monkeypatch, tmp_path: Path) -> None:
    from alpi import compaction

    engine, calls = _failed_once(monkeypatch, tmp_path)
    monkeypatch.setattr("alpi.compaction.SUMMARY_RETRY_CEILING", 100.0)
    del calls[:]
    wait = engine._summary_backoff
    wait.update(steps=0, tokens=compaction.estimate_messages_tokens(engine.session.messages), middle=40_000)

    engine._run_compaction(lambda _e: None, force=False)
    assert calls == []
    engine.session.messages.append({"role": "assistant", "content": "z" * 44_000})
    engine._run_compaction(lambda _e: None, force=False)

    assert len(calls) == 1


def test_the_wait_is_dropped_near_the_window_and_for_another_session(monkeypatch, tmp_path: Path) -> None:
    engine, calls = _failed_once(monkeypatch, tmp_path)
    del calls[:]
    monkeypatch.setattr("alpi.compaction.SUMMARY_RETRY_CEILING", 100.0)
    engine._summary_backoff.update(steps=0, tokens=10**9)
    engine._run_compaction(lambda _e: None, force=False)
    assert calls == []

    monkeypatch.setattr("alpi.compaction.SUMMARY_RETRY_CEILING", 0.5)
    engine._run_compaction(lambda _e: None, force=False)
    assert len(calls) == 1

    del calls[:]
    monkeypatch.setattr("alpi.compaction.SUMMARY_RETRY_CEILING", 100.0)
    engine._summary_backoff.update(steps=0, tokens=10**9, session="another-session")
    engine._run_compaction(lambda _e: None, force=False)
    assert len(calls) == 1
