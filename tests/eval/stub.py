from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

MARK = "STUB "


def child(argv: list[str]) -> list[str]:
    return [sys.executable, str(Path(__file__).resolve()), *argv]


def prompt(text: str, **script: Any) -> str:
    return f"{text}\n{MARK}{json.dumps(script)}"


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return ""


def _script(messages: list[dict[str, Any]]) -> tuple[dict[str, Any], int]:
    for index in range(len(messages) - 1, -1, -1):
        if messages[index].get("role") != "user":
            continue
        for line in _text(messages[index].get("content")).splitlines():
            if not line.startswith(MARK):
                continue
            try:
                script = json.loads(line[len(MARK):])
            except ValueError:
                continue
            answered = sum(1 for later in messages[index + 1:] if later.get("role") == "tool")
            return script, answered
    return {}, 0


def stream(messages: list[dict[str, Any]], tools: Any = None, **_kwargs: Any):
    script, answered = _script(messages)
    if script.get("sleep"):
        time.sleep(float(script["sleep"]))
    usage = {
        "final": True,
        "input_tokens": max(1, len(json.dumps(messages, default=str)) // 4),
        "output_tokens": 8,
        "cost_usd": 0.0,
    }
    system = "\n".join(_text(m.get("content")) for m in messages if m.get("role") == "system")
    needs = script.get("needs")
    if needs and needs not in system:
        yield {"text_delta": "I was not told how to do that."}
        yield {**usage, "tool_calls": []}
        return
    calls = script.get("calls") or []
    if answered < len(calls):
        call = calls[answered]
        yield {**usage, "tool_calls": [{
            "id": f"stub-{answered}",
            "name": call["name"],
            "arguments": json.dumps(call.get("arguments") or {}),
        }]}
        return
    last_result = next((_text(m.get("content")) for m in reversed(messages) if m.get("role") == "tool"), "")
    yield {"text_delta": script.get("say") or last_result or "done"}
    yield {**usage, "tool_calls": []}


def main() -> None:
    from alpi import cli, llm

    llm.stream = stream
    cli.main(sys.argv[1:])


if __name__ == "__main__":
    main()
