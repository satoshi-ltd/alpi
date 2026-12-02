from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from alpi.session import (
    ASSISTANT_CAP,
    SESSION_SCHEMA_VERSION,
    TOOL_ARGS_CAP,
    TURN_REASONING_CAP,
    Session,
    ToolLog,
    Turn,
    _normalize_tool_payload,
    load_turns,
    truncate_result,
    TOOL_RESULT_CAP,
)


def test_truncate_result_strips_whitespace() -> None:
    assert truncate_result("  hello world  ") == "hello world"


def test_truncate_result_caps_long_values() -> None:
    text = "x" * (TOOL_RESULT_CAP + 20)
    out = truncate_result(text)
    assert len(out) == TOOL_RESULT_CAP
    assert out.endswith("…")


def test_load_turns_parses_tool_logs_and_reasoning() -> None:
    turns = load_turns({
        "turns": [
            {
                "at": 1.5,
                "user": "hola",
                "assistant": "saludo",
                "tools": [
                    {
                        "at": 2.0,
                        "name": "web_search",
                        "args": {"query": "x"},
                        "result": "ok",
                        "ok": False,
                        "duration_s": 0.25,
                        "reasoning": "first tool of batch",
                    }
                ],
            }
        ]
    })

    assert len(turns) == 1
    turn = turns[0]
    assert turn.at == 1.5
    assert turn.user == "hola"
    assert turn.assistant == "saludo"
    assert len(turn.tools) == 1
    tool = turn.tools[0]
    assert tool.name == "web_search"
    assert tool.args == {"query": "x"}
    assert tool.ok is False
    assert tool.duration_s == 0.25
    assert tool.reasoning == "first tool of batch"


def test_session_status_line_uses_current_elapsed_and_cost(tmp_path: Path) -> None:
    session = Session(home=tmp_path, model="anthropic/claude")
    session.record(input_tokens=123, output_tokens=7, cost=0.4567)

    with patch("alpi.session.time.time", return_value=session.started_at + 65):
        line = session.status_line()

    assert "model: anthropic/claude" in line
    assert "tokens: 130" in line
    assert "session: 01:05" in line
    assert "cost: $0.457" in line


def test_session_save_writes_serialized_turns(tmp_path: Path) -> None:
    session = Session(home=tmp_path, model="openai/gpt-4o")
    session.log_turn(
        user="hola",
        assistant="adios",
        tools=[ToolLog(at=1.0, name="web_search", args={"q": "x"}, result="done", ok=True, duration_s=0.1)],
        started_at=1.0,
    )

    path = session.save()

    assert path == tmp_path / "sessions" / f"{session.id}.json"
    data = json.loads(path.read_text())
    assert data["schema_version"] == SESSION_SCHEMA_VERSION
    assert data["model"] == "openai/gpt-4o"
    assert data["turns"][0]["user"] == "hola"
    assert data["turns"][0]["assistant"] == "adios"
    assert data["turns"][0]["tools"][0]["name"] == "web_search"
    assert data["turns"][0]["tools"][0]["args"] == '{"q": "x"}'
    assert data["turns"][0]["tools"][0]["result"] == "done"
    assert "args_meta" not in data["turns"][0]["tools"][0]
    assert "assistant_meta" not in data["turns"][0]


def test_interrupted_flag_round_trips_through_save_and_load() -> None:
    session = Session(home=Path("/tmp"), model="m")
    session.log_turn(user="a", assistant="", tools=[], started_at=1.0)
    session.log_turn(user="b", assistant="", tools=[], started_at=2.0, interrupted=True)

    assert session.turns[0].interrupted is False
    assert session.turns[1].interrupted is True

    from alpi.session import _serialize_turn_v2

    rows = [_serialize_turn_v2(t, redact=lambda v: v) for t in session.turns]
    assert "interrupted" not in rows[0]
    assert rows[1]["interrupted"] is True

    loaded = load_turns({"turns": rows})
    assert loaded[0].interrupted is False
    assert loaded[1].interrupted is True


def test_load_turns_defaults_interrupted_false_for_legacy_data_without_the_field() -> None:
    turns = load_turns({"turns": [{"at": 1.0, "user": "hi", "assistant": ""}]})
    assert turns[0].interrupted is False


def test_session_save_leaves_no_temp_sibling(tmp_path: Path) -> None:
    session = Session(home=tmp_path, model="m")
    session.log_turn(user="hi", assistant="hello", tools=[], started_at=1.0)

    path = session.save()

    assert path is not None and path.exists()
    assert not any(p.name.endswith(".tmp") for p in path.parent.iterdir())
    assert load_turns(json.loads(path.read_text()))[0].user == "hi"


def test_session_save_failure_preserves_existing_file(tmp_path: Path) -> None:
    session = Session(home=tmp_path, model="m")
    session.log_turn(user="first", assistant="one", tools=[], started_at=1.0)
    path = session.save()
    original = path.read_text()

    session.log_turn(user="second", assistant="two", tools=[], started_at=2.0)

    def _boom(*_a, **_k):
        raise OSError("disk full")

    with patch("os.replace", _boom), pytest.raises(OSError):
        session.save()

    assert path.read_text() == original
    assert not any(p.name.endswith(".tmp") for p in path.parent.iterdir())


def test_session_save_compacts_large_payloads(tmp_path: Path) -> None:
    big_arg = "a" * (TOOL_ARGS_CAP * 4)
    big_reasoning = "r" * (TURN_REASONING_CAP * 4)
    big_assistant = "z" * (ASSISTANT_CAP * 2)
    session = Session(home=tmp_path, model="m")
    session.turns.append(
        Turn(
            at=1.0,
            user="build a large payload",
            assistant=big_assistant,
            tools=[
                ToolLog(
                    at=2.0,
                    name="write_big",
                    args={"payload": big_arg},
                    result="ok",
                    ok=False,
                    duration_s=0.5,
                    reasoning=big_reasoning,
                ),
            ],
            reasoning=big_reasoning,
        ),
    )

    path = session.save()
    data = json.loads(path.read_text())
    turn = data["turns"][0]
    tool = turn["tools"][0]

    assert path.stat().st_size < 120_000
    assert turn["assistant"].endswith("…")
    assert turn["assistant_meta"]["truncated"] is True
    assert turn["reasoning"].endswith("…")
    assert turn["reasoning_meta"]["truncated"] is True
    assert turn["reasoning_meta"]["bytes"] == len(big_reasoning)
    assert tool["status"] == "failed"
    assert tool["args_meta"]["truncated"] is True
    assert tool["args_meta"]["bytes"] > len(tool["args"])
    assert tool["args_meta"]["sha256"]
    assert tool["reasoning_meta"]["truncated"] is True


def test_load_turns_reads_v2_compact_fields() -> None:
    turns = load_turns({
        "schema_version": 2,
        "turns": [{
            "at": 1.0,
            "user": "hello",
            "assistant": "done",
            "reasoning": {"preview": "compact thinking", "bytes": 999, "sha256": "x", "truncated": True},
            "tools": [{
                "at": 2.0,
                "name": "ask_user",
                "args": {"preview": '{"question":"which?"}', "bytes": 21, "sha256": "x", "truncated": False},
                "result": "answer",
                "ok": True,
                "duration_s": 0.1,
                "reasoning": {"preview": "ask first", "bytes": 8, "sha256": "x", "truncated": False},
            }],
        }],
    })

    assert turns[0].reasoning == "compact thinking"
    assert turns[0].tools[0].args == {"question": "which?"}
    assert turns[0].tools[0].result == "answer"
    assert turns[0].tools[0].reasoning == "ask first"


def test_load_turns_reads_v2_bare_meta_fields() -> None:
    turns = load_turns({
        "schema_version": 2,
        "turns": [{
            "at": 1.0,
            "user": "hello",
            "assistant": "done",
            "reasoning": "compact thinking…",
            "reasoning_meta": {"bytes": 999, "sha256": "x", "truncated": True},
            "tools": [{
                "at": 2.0,
                "name": "ask_user",
                "args": '{"question": "which?"}',
                "result": "answer",
                "ok": True,
                "duration_s": 0.1,
                "reasoning": "ask first",
            }],
        }],
    })

    assert turns[0].reasoning == "compact thinking…"
    assert turns[0].tools[0].args == {"question": "which?"}
    assert turns[0].tools[0].result == "answer"
    assert turns[0].tools[0].reasoning == "ask first"


def test_load_turns_preserves_v1_args_with_preview_key() -> None:
    turns = load_turns({
        "turns": [{
            "at": 1.0,
            "user": "hello",
            "assistant": "done",
            "tools": [{
                "at": 2.0,
                "name": "custom",
                "args": {"preview": "literal arg", "other": 1},
                "result": "ok",
                "ok": True,
                "duration_s": 0.1,
            }],
        }],
    })

    assert turns[0].tools[0].args == {"preview": "literal arg", "other": 1}


def test_turn_model_round_trips_and_is_omitted_when_empty(tmp_path: Path) -> None:
    s = Session(home=tmp_path, model="openrouter/main")
    s.turns.append(Turn(at=1.0, user="hi", tools=[], assistant="hola",
                        model="openrouter/deep"))
    s.turns.append(Turn(at=2.0, user="bye", tools=[], assistant="adiós"))
    path = s.save()
    payload = json.loads(path.read_text())
    assert payload["turns"][0]["model"] == "openrouter/deep"
    assert "model" not in payload["turns"][1]
    loaded = load_turns(payload)
    assert loaded[0].model == "openrouter/deep"
    assert loaded[1].model == ""


def test_end_stamp_round_trips_and_the_inflight_stub_carries_none() -> None:
    from alpi.session import _serialize_turn_v2

    session = Session(home=Path("/tmp"), model="m")
    session.log_turn(user="a", assistant="", tools=[], started_at=1.0, ended_at=0.0)
    session.log_turn(user="b", assistant="done", tools=[], started_at=2.0, ended_at=95.0)

    rows = [_serialize_turn_v2(t, redact=lambda v: v) for t in session.turns]
    assert "ended_at" not in rows[0]
    assert rows[1]["ended_at"] == 95.0

    loaded = load_turns({"turns": rows})
    assert loaded[0].ended_at == 0.0
    assert loaded[1].ended_at == 95.0


def test_log_turn_stamps_the_end_by_default() -> None:
    session = Session(home=Path("/tmp"), model="m")
    with patch("alpi.session.time.time", return_value=500.0):
        session.log_turn(user="a", assistant="ok", tools=[], started_at=100.0)

    assert session.turns[0].at == 100.0
    assert session.turns[0].ended_at == 500.0


def test_turns_from_older_sessions_load_without_an_end_stamp() -> None:
    loaded = load_turns({"turns": [{"at": 7.0, "user": "a", "assistant": "b"}]})
    assert loaded[0].ended_at == 0.0


def test_a_saved_session_carries_replacement_characters_for_lone_surrogates(tmp_path) -> None:
    session = Session(home=tmp_path, model="m")
    session.turns.append(Turn(
        at=1.0, user="list \udcff",
        tools=[ToolLog(at=1.0, name="terminal", args={"cwd": "a\udcffb"}, result="name \udcff.txt", ok=True, duration_s=0.1)],
        assistant="saw \udcff",
    ))

    path = session.save()

    saved = json.loads(path.read_text(encoding="utf-8"))
    turn = saved["turns"][0]
    assert turn["tools"][0]["result"] == "name �.txt"
    assert turn["user"] == "list �"
    assert turn["assistant"] == "saw �"
    assert "\udcff" not in path.read_text(encoding="utf-8")


def test_a_large_tool_argument_keeps_every_key_after_reload(tmp_path: Path) -> None:
    args = {
        "object": {"zz_body": "x" * 40_000, "aa_small": "kept", "nested": ["y" * 40_000, "tail"]},
        "sources": ["https://a.example", "https://b.example"],
        "summary": "short summary",
    }
    session = Session(home=tmp_path, model="m")
    session.turns.append(Turn(
        at=1.0, user="u",
        tools=[ToolLog(at=1.0, name="write", args=args, result="ok", ok=True, duration_s=0.1)],
        assistant="a",
    ))

    path = session.save()

    tool = json.loads(path.read_text())["turns"][0]["tools"][0]
    assert len(tool["args"].encode()) <= TOOL_ARGS_CAP
    assert tool["args_meta"]["truncated"] is True
    assert tool["args_meta"]["bytes"] > TOOL_ARGS_CAP
    loaded = _normalize_tool_payload(tool)["args"]
    assert set(loaded) == {"object", "sources", "summary"}
    assert loaded["sources"] == ["https://a.example", "https://b.example"]
    assert loaded["summary"] == "short summary"
    assert loaded["object"]["aa_small"] == "kept"
    assert loaded["object"]["nested"][1] == "tail"
    assert loaded["object"]["zz_body"].endswith("…")


def test_small_arguments_are_saved_untouched(tmp_path: Path) -> None:
    session = Session(home=tmp_path, model="m")
    session.turns.append(Turn(
        at=1.0, user="u",
        tools=[ToolLog(at=1.0, name="w", args={"b": 1, "a": "é"}, result="ok", ok=True, duration_s=0.1)],
        assistant="a",
    ))

    tool = json.loads(session.save().read_text())["turns"][0]["tools"][0]

    assert tool["args"] == '{"a": "é", "b": 1}'
    assert "args_meta" not in tool


def test_arguments_too_wide_to_shrink_fall_back_to_the_text_clip(tmp_path: Path) -> None:
    args = {f"key_{i:04d}": "v" * 10 for i in range(3000)}
    session = Session(home=tmp_path, model="m")
    session.turns.append(Turn(
        at=1.0, user="u",
        tools=[ToolLog(at=1.0, name="w", args=args, result="ok", ok=True, duration_s=0.1)],
        assistant="a",
    ))

    tool = json.loads(session.save().read_text())["turns"][0]["tools"][0]

    assert len(tool["args"].encode()) <= TOOL_ARGS_CAP
    assert tool["args_meta"]["truncated"] is True
    assert "key_0000" in tool["args"]


def test_a_save_redacts_only_the_turns_that_can_still_change(tmp_path: Path, monkeypatch) -> None:
    import alpi._redact as redact_mod

    seen: list[str] = []
    real = redact_mod.redact

    def counting(value):
        if isinstance(value, str) and value.startswith(("ask ", "answer ")):
            seen.append(value)
        return real(value)

    monkeypatch.setattr(redact_mod, "redact", counting)
    session = Session(home=tmp_path, model="openai/gpt-4o")
    for i in range(4):
        session.log_turn(
            user=f"ask {i}", assistant=f"answer {i} sk-ant-api03-{'a' * 40}",
            tools=[ToolLog(at=float(i), name="t", args={"q": i}, result="r", ok=True, duration_s=0.1)], started_at=float(i),
        )
    session.save()
    seen.clear()
    first = json.loads(session.save().read_text())
    assert [s.split()[1] for s in seen if s.startswith("ask")] == ["3"]

    session.log_turn(user="ask 4", assistant="answer 4", tools=[], started_at=4.0)
    seen.clear()
    second = json.loads(session.save().read_text())
    assert sorted({s.split()[1] for s in seen}) == ["3", "4"]
    assert second["turns"][:4] == first["turns"]
    assert "sk-ant" not in json.dumps(second)

    session.turns[1].assistant = "answer 1 rewritten at another length"
    seen.clear()
    third = json.loads(session.save().read_text())
    assert "1" in {s.split()[1] for s in seen}
    assert third["turns"][1]["assistant"] == "answer 1 rewritten at another length"

    fresh = Session(home=tmp_path / "other", model="openai/gpt-4o")
    fresh.turns = list(session.turns)
    fresh.id = session.id
    assert json.loads(fresh.save().read_text())["turns"] == third["turns"]


def test_a_session_loaded_from_disk_saves_without_redacting_its_history_again(tmp_path: Path, monkeypatch) -> None:
    import alpi._redact as redact_mod
    from alpi.session import load_turns

    session = Session(home=tmp_path, model="openai/gpt-4o")
    for i in range(3):
        session.log_turn(user=f"ask {i}", assistant=f"answer {i} " + "x" * 40, tools=[], started_at=float(i))
    path = session.save()
    stored = json.loads(path.read_text())
    from alpi.session import _row_revision

    assert stored["redaction"] == _row_revision()
    assert redact_mod.REVISION in _row_revision()
    stored["turns"][0]["assistant_meta"] = {"clipped": True}
    path.write_text(json.dumps(stored))

    seen: list[str] = []
    real = redact_mod.redact
    monkeypatch.setattr(redact_mod, "redact", lambda v: (seen.append(v) if isinstance(v, str) and v.startswith("ask ") else None, real(v))[1])

    resumed = Session(home=tmp_path, model="openai/gpt-4o")
    resumed.id = session.id
    resumed.turns = load_turns(stored)
    resumed.turns.append(Turn(at=9.0, user="ask new", tools=[], assistant=""))
    again = json.loads(resumed.save().read_text())
    assert seen == ["ask new"]
    assert again["turns"][:3] == stored["turns"]
    assert again["turns"][0]["assistant_meta"] == {"clipped": True}

    stale = dict(stored, redaction="another-revision")
    stale["turns"][1]["assistant"] = "answer 1 sk-ant-api03-" + "b" * 40
    older = Session(home=tmp_path / "older", model="openai/gpt-4o")
    older.turns = load_turns(stale)
    older.turns.append(Turn(at=9.0, user="ask new", tools=[], assistant=""))
    seen.clear()
    rewritten = json.loads(older.save().read_text())
    assert sorted(seen) == ["ask 0", "ask 1", "ask 2", "ask new"]
    assert "sk-ant" not in json.dumps(rewritten)
    assert rewritten["redaction"] == _row_revision()
