"""`_run_once` writes only the terminal assistant reply to stdout — preamble emitted before tool calls is discarded."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from alpi import cli as _cli_mod
from alpi.config import Config
from alpi.engine import AgentEvent


def _make_run_turn(event_sequence: list[AgentEvent]):
    """Return a fake run_turn that fires the given events and returns."""
    def fake_run_turn(self, user_text: str, emit=None, **_kwargs):
        if emit:
            for ev in event_sequence:
                emit(ev)
    return fake_run_turn


def test_preamble_stripped_before_tool_call(tmp_home: Path, monkeypatch) -> None:
    """Text emitted before a tool_start must not appear in the final reply."""
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    events = [
        AgentEvent(kind="assistant_done", text="Let me load the skill first."),
        AgentEvent(kind="tool_start", name="skill", args={}),
        AgentEvent(kind="tool_end", name="skill", ok=True),
        AgentEvent(kind="assistant_done", text="Now let me check the recent joke history."),
        AgentEvent(kind="tool_start", name="read_file", args={}),
        AgentEvent(kind="tool_end", name="read_file", ok=True),
        AgentEvent(
            kind="assistant_done",
            text="¡Buenos días! El café también llora los lunes.",
            final=True,
        ),
    ]
    monkeypatch.setattr(
        "alpi.engine.Engine.run_turn",
        _make_run_turn(events),
    )

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "buenos días", emit_events=False, persist=False)

    output = buf.getvalue().strip()
    assert output == "¡Buenos días! El café también llora los lunes."
    assert "Let me load the skill first" not in output
    assert "recent joke history" not in output


def test_no_tool_calls_keeps_full_reply(tmp_home: Path, monkeypatch) -> None:
    """When there are no tool calls the single assistant_done is the reply."""
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    events = [
        AgentEvent(
            kind="assistant_done",
            text="Aquí tienes la respuesta directa.",
            final=True,
        ),
    ]
    monkeypatch.setattr(
        "alpi.engine.Engine.run_turn",
        _make_run_turn(events),
    )

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "pregunta simple", emit_events=False, persist=False)

    output = buf.getvalue().strip()
    assert output == "Aquí tienes la respuesta directa."


def test_emit_events_serializes_tool_state(tmp_home: Path, monkeypatch) -> None:
    import json

    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    events = [
        AgentEvent(kind="tool_start", name="terminal", args={"command": "npm run build"}),
        AgentEvent(kind="tool_state", name="terminal", text="running… 15s"),
        AgentEvent(kind="tool_end", name="terminal", ok=True),
        AgentEvent(kind="tool_end", name="peer", ok=False, transient=True),
        AgentEvent(kind="assistant_done", text="build green", final=True),
    ]
    monkeypatch.setattr("alpi.engine.Engine.run_turn", _make_run_turn(events))

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "build it", emit_events=True, persist=False)

    payloads = [
        json.loads(line)
        for line in buf.getvalue().splitlines() if line.strip().startswith("{")
    ]
    kinds = [payload["kind"] for payload in payloads]
    assert "tool_state" in kinds
    assert kinds.index("tool_state") > kinds.index("tool_start")
    peer_end = next(payload for payload in payloads if payload.get("name") == "peer")
    assert peer_end["transient"] is True


def test_workgroup_dispatch_does_not_parse_internal_peer_mentions(
    tmp_home: Path, monkeypatch,
) -> None:
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setenv("ALPI_WORKGROUP_DISPATCH", "wg_1")

    def unexpected_parse(*args, **kwargs):
        raise AssertionError("internal dispatch prompts are not direct mentions")

    monkeypatch.setattr("alpi.alp.mention.parse", unexpected_parse)
    monkeypatch.setattr(
        "alpi.engine.Engine.run_turn",
        _make_run_turn([
            AgentEvent(kind="assistant_done", text="workgroup handled", final=True),
        ]),
    )

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(
        tmp_home, "internal example @bob", emit_events=False, persist=False,
    )

    assert buf.getvalue().strip() == "workgroup handled"


def test_direct_mention_emits_transient_peer_failure(
    tmp_home: Path, monkeypatch,
) -> None:
    import json

    from alpi.alp.mention import Mention, Result

    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.delenv("ALPI_WORKGROUP_DISPATCH", raising=False)
    monkeypatch.setattr(
        "alpi.alp.mention.parse", lambda *a, **k: Mention("bob", "ping"),
    )

    async def fake_execute(*args, **kwargs):
        return Result(
            ok=False, error="-32007 target-busy", transient=True,
        )

    monkeypatch.setattr("alpi.alp.mention.execute", fake_execute)

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(
        tmp_home, "@bob ping", emit_events=True, persist=False,
    )

    events = [json.loads(line) for line in buf.getvalue().splitlines()]
    peer_end = next(
        event for event in events
        if event.get("kind") == "tool_end" and event.get("name") == "peer"
    )
    assert peer_end["transient"] is True


def test_emit_events_identifies_accepted_workgroup_post(
    tmp_home: Path, monkeypatch,
) -> None:
    import json

    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr(
        "alpi.engine.Engine.run_turn",
        _make_run_turn([
            AgentEvent(
                kind="tool_end", name="workgroup_post", ok=True,
                args={"wg_id": "wg_target", "text": "delivery"},
            ),
            AgentEvent(kind="assistant_done", text="done", final=True),
        ]),
    )

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "deliver", emit_events=True, persist=False)

    events = [
        json.loads(line) for line in buf.getvalue().splitlines()
        if line.strip().startswith("{")
    ]
    post = next(event for event in events if event.get("name") == "workgroup_post")
    assert post == {
        "kind": "tool_end", "name": "workgroup_post", "ok": True,
        "wg_id": "wg_target",
    }


def test_emit_events_coalesces_model_progress_without_content(tmp_home: Path, monkeypatch) -> None:
    import json

    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    events = [
        AgentEvent(kind="reasoning_delta", text="private reasoning"),
        AgentEvent(kind="assistant_delta", text="partial answer"),
        AgentEvent(kind="model_state"),
        AgentEvent(kind="assistant_done", text="done", final=True),
    ]
    monkeypatch.setattr("alpi.engine.Engine.run_turn", _make_run_turn(events))

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "work", emit_events=True, persist=False)

    payloads = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert [p for p in payloads if p["kind"] == "model_state"] == [
        {"kind": "model_state"},
    ]
    assert "private reasoning" not in buf.getvalue()
    assert "partial answer" not in buf.getvalue()


def test_run_once_prints_attachment_listing_without_text(tmp_home: Path, monkeypatch) -> None:
    """An attachment-only final event still prints the textual listing (MM.2)."""
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr("alpi.config.load", lambda _h: Config(home=tmp_home, model="stub", raw={}))
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    events = [AgentEvent(
        kind="assistant_done", text="", final=True,
        attachments=[{"mime": "image/jpeg", "name": "hero.jpg", "path": "/p/out/hero.jpg"}],
    )]
    monkeypatch.setattr("alpi.engine.Engine.run_turn", _make_run_turn(events))

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(tmp_home, "make a hero", emit_events=False, persist=False)

    output = buf.getvalue().strip()
    assert output.startswith("Attachments:")
    assert "image/jpeg hero.jpg /p/out/hero.jpg" in output


def test_once_mention_reply_tells_the_user_when_the_peer_shares_history(
    tmp_home: Path, monkeypatch,
) -> None:
    import json

    from alpi.alp import mention as alp_mention
    from alpi.alp.mention import Mention, Result

    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr(
        "alpi.config.load",
        lambda _h: Config(home=tmp_home, model="stub", raw={}),
    )
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.delenv("ALPI_WORKGROUP_DISPATCH", raising=False)
    monkeypatch.setattr(
        "alpi.alp.mention.parse", lambda *a, **k: Mention("bob", "ping"),
    )
    seen: dict = {}

    async def fake_execute(*args, **kwargs):
        seen["kwargs"] = kwargs
        return Result(ok=True, reply="pong", history="peer", history_shared=True)

    monkeypatch.setattr("alpi.alp.mention.execute", fake_execute)

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    _cli_mod._run_once(
        tmp_home, "@bob ping", emit_events=True, persist=False,
    )

    events = [json.loads(line) for line in buf.getvalue().splitlines()]
    reply = next(event for event in events if event.get("kind") == "reply")
    assert reply["text"] == f"pong\n\n{alp_mention.shared_history_note('bob')}"
    assert isinstance(seen["kwargs"].get("source_session"), str) and seen["kwargs"]["source_session"]


def _stub_once(tmp_home: Path, monkeypatch, events: list[AgentEvent]) -> None:
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr("alpi.config.load", lambda _h: Config(home=tmp_home, model="stub", raw={}))
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.engine.Engine.run_turn", _make_run_turn(events))


def test_once_shows_the_plain_error_and_its_detail(tmp_home: Path, monkeypatch) -> None:
    _stub_once(tmp_home, monkeypatch, [AgentEvent(
        kind="error", text="The model took too long to answer. Try again.",
        code="timeout", detail="Timeout: no bytes for 60 s",
    )])
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)

    import pytest

    with pytest.raises(SystemExit) as stopped:
        _cli_mod._run_once(tmp_home, "hi", emit_events=False, persist=False)
    assert stopped.value.code == _cli_mod.ONCE_FAILED_EXIT

    assert "[error] The model took too long to answer. Try again. (Timeout: no bytes for 60 s)" in buf.getvalue()


def test_once_events_carry_the_error_code_and_detail(tmp_home: Path, monkeypatch) -> None:
    import json

    _stub_once(tmp_home, monkeypatch, [AgentEvent(
        kind="error", text="The model took too long to answer. Try again.",
        code="timeout", detail="Timeout: no bytes for 60 s", transient=True,
    )])
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)

    _cli_mod._run_once(tmp_home, "hi", emit_events=True, persist=False)

    frames = [json.loads(line) for line in buf.getvalue().splitlines() if line.startswith("{")]
    error = next(frame for frame in frames if frame.get("kind") == "error")
    assert error == {
        "kind": "error", "text": "The model took too long to answer. Try again.",
        "transient": True, "code": "timeout", "detail": "Timeout: no bytes for 60 s",
    }


def _stubbed(tmp_home: Path, monkeypatch, events: list[AgentEvent]) -> io.StringIO:
    monkeypatch.setattr(_cli_mod, "_bootstrap", lambda _h: None)
    monkeypatch.setattr("alpi.config.load", lambda _h: Config(home=tmp_home, model="stub", raw={}))
    monkeypatch.setattr("alpi.engine.Engine.save_session", lambda self: None)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr("alpi.engine.Engine._build_system_prompt", lambda self: "stub")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 200_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.engine.Engine.run_turn", _make_run_turn(events))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    return buf


def test_a_turn_that_only_ended_in_an_error_exits_non_zero(tmp_home: Path, monkeypatch) -> None:
    import pytest

    buf = _stubbed(tmp_home, monkeypatch, [AgentEvent(kind="error", text="provider refused")])

    with pytest.raises(SystemExit) as stopped:
        _cli_mod._run_once(tmp_home, "hi", emit_events=False, persist=False)

    assert stopped.value.code == _cli_mod.ONCE_FAILED_EXIT != 0 and buf.getvalue().strip() == "[error] provider refused"


def test_a_reply_or_the_event_stream_keeps_status_zero(tmp_home: Path, monkeypatch) -> None:
    replied = [AgentEvent(kind="error", text="one tool failed"), AgentEvent(kind="assistant_done", text="done anyway", final=True)]
    buf = _stubbed(tmp_home, monkeypatch, replied)
    _cli_mod._run_once(tmp_home, "hi", emit_events=False, persist=False)
    assert "done anyway" in buf.getvalue()

    buf = _stubbed(tmp_home, monkeypatch, [AgentEvent(kind="error", text="provider refused")])
    _cli_mod._run_once(tmp_home, "hi", emit_events=True, persist=False)
    assert '"kind": "error"' in buf.getvalue()


def test_a_delegated_turn_that_only_ended_in_an_error_exits_non_zero(monkeypatch, capsys) -> None:
    import pytest

    async def refused(*_args, **_kwargs):
        return "[error] provider refused", [], True

    monkeypatch.setattr(_cli_mod, "_host_chat_delegate", refused)
    with pytest.raises(SystemExit) as stopped:
        _cli_mod._run_once_delegated("p", "conn", "hi")
    assert stopped.value.code == _cli_mod.ONCE_FAILED_EXIT and "[error] provider refused" in capsys.readouterr().out

    _cli_mod._run_once_delegated("p", "conn", "hi", emit_events=True)
    assert '"kind": "reply"' in capsys.readouterr().out


def test_a_peer_mention_that_failed_exits_non_zero(tmp_home: Path, monkeypatch) -> None:
    import pytest
    from types import SimpleNamespace

    from alpi.alp import mention as alp_mention

    buf = _stubbed(tmp_home, monkeypatch, [])
    monkeypatch.setattr(alp_mention, "parse", lambda *_a, **_k: SimpleNamespace(peer_id="bob", prompt="ping"))

    async def unreachable(*_args, **_kwargs):
        return SimpleNamespace(ok=False, error="peer unreachable", reply="", history_shared=False)

    monkeypatch.setattr(alp_mention, "execute", unreachable)

    with pytest.raises(SystemExit) as stopped:
        _cli_mod._run_once(tmp_home, "@bob ping", emit_events=False, persist=False)

    assert stopped.value.code == _cli_mod.ONCE_FAILED_EXIT and buf.getvalue().strip() == "[error] peer unreachable"
