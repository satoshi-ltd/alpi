from __future__ import annotations

import json

import pytest

from alpi import llm

_BAD = [
    {"role": "system", "content": "cwd: /data/café-\udcff"},
    {"role": "user", "content": [{"type": "text", "text": "see report-\udce9.txt"}, {"type": "text", "text": "plain"}]},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "t0", "type": "function", "function": {"name": "read_file", "arguments": '{"path": "a.md"}'}},
    ]},
    {"role": "tool", "tool_call_id": "t0", "name": "read_file", "content": "listing \U0001f600 ok"},
    {"role": "user", "content": "[engine] The last 3 calls failed with the same error: File not found. Similar: r-\udcff.txt"},
]


_TOOLS = [{"type": "function", "function": {
    "name": "lobby__get", "description": "from a server: \udcfe", "parameters": {"type": "object", "properties": {}},
}}]


class _Runtime:
    first_byte_timeout_s = 5
    stream_idle_timeout_s = 5
    stream_max_duration_s = 10
    max_retries = 0
    retry_backoff_s = 0.01


def test_messages_are_made_encodable_and_what_is_already_clean_is_not_copied() -> None:
    cleaned = llm._sendable(_BAD)

    json.dumps(cleaned, ensure_ascii=False).encode("utf-8")
    assert cleaned[0]["content"] == "cwd: /data/café-�"
    assert cleaned[1]["content"][0]["text"] == "see report-�.txt" and cleaned[1]["content"][1] is _BAD[1]["content"][1]
    assert cleaned[2] is _BAD[2] and cleaned[3] is _BAD[3]
    assert "r-�.txt" in cleaned[4]["content"]
    clean = [{"role": "user", "content": "hola ñ \U0001f600"}]
    assert llm._sendable(clean) is clean


@pytest.mark.parametrize("streaming", [True, False])
def test_a_request_never_carries_a_lone_surrogate_to_the_provider(monkeypatch: pytest.MonkeyPatch, streaming: bool) -> None:
    import litellm

    sent: list[dict] = []

    def capture(**kwargs):
        sent.append(kwargs)
        raise RuntimeError("stop before the network")

    monkeypatch.setattr(litellm, "completion", capture)
    with pytest.raises(Exception):
        if streaming:
            list(llm.stream(model="openai/gpt-5.4-mini", messages=_BAD, tools=_TOOLS, rt=_Runtime))
        else:
            llm.complete(model="openai/gpt-5.4-mini", messages=_BAD, tools=_TOOLS)

    assert sent, "the request never reached the provider library"
    json.dumps(sent[0]["messages"], ensure_ascii=False).encode("utf-8")
    assert "�" in sent[0]["messages"][0]["content"]
