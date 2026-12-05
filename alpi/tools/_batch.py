from __future__ import annotations

import json

MAX_CALLS_PER_REPLY = 32
MAX_IDENTICAL_CALLS = 3


def args_key(args: dict | None) -> str:
    try:
        return json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        return str(args)


def bounded(tool_calls: list[dict], decoded_args: list) -> tuple[list[int], str]:
    # What is dropped here never enters the conversation: a reply of a thousand calls must not come back as a thousand results.
    from alpi import tools

    kept: list[int] = []
    read: set[tuple[str, str]] = set()
    sent: dict[tuple[str, str], int] = {}
    repeated = identical = 0
    for i, (tc, (args, error)) in enumerate(zip(tool_calls, decoded_args)):
        if error is not None or args is None:
            kept.append(i)
            continue
        key = (tc["name"], args_key(args))
        cls = tools.get(tc["name"])
        try:
            read_only = cls is not None and cls.is_parallel_safe(args) is True
        except Exception:  # noqa: BLE001
            read_only = False
        if read_only:
            if key in read:
                repeated += 1
                continue
            read.add(key)
        else:
            # A read after a call that may have changed something is a new read, not a repeat.
            read.clear()
            sent[key] = sent.get(key, 0) + 1
            if sent[key] > MAX_IDENTICAL_CALLS:
                identical += 1
                continue
        kept.append(i)
    over = max(0, len(kept) - MAX_CALLS_PER_REPLY)
    kept = kept[:MAX_CALLS_PER_REPLY]
    parts = []
    if repeated:
        parts.append(
            f"{repeated} repeated a read-only call of the same reply, same tool and same arguments, with nothing "
            "changed in between, and that call ran once"
        )
    if identical:
        parts.append(
            f"{identical} were the same call with the same arguments sent more than {MAX_IDENTICAL_CALLS} times "
            f"and were not run: an identical call runs at most {MAX_IDENTICAL_CALLS} times in one reply"
        )
    if over:
        parts.append(
            f"{over} came after the first {MAX_CALLS_PER_REPLY}, which is the most one reply runs, and were "
            "not run: send only the ones still needed, in a later reply"
        )
    if not parts:
        return kept, ""
    return kept, f"[engine] Your last reply carried {len(tool_calls)} tool calls: " + "; ".join(parts) + "."
