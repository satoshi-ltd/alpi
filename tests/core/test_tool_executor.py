from __future__ import annotations

import json
from pathlib import Path

from alpi import tools
from alpi.core.run_context import RunContext
from alpi.core.tool_executor import ToolCall, ToolExecutor, current, use
from alpi.tools.base import Tool, ToolResult


def _context(tmp_path: Path) -> RunContext:
    return RunContext.create(
        home=tmp_path,
        workspace=tmp_path,
        profile="default",
        source="user",
        session_id="session-1",
        connection_id="host",
    )


def test_public_execute_routes_through_bound_executor(monkeypatch, tmp_path: Path) -> None:
    executor = ToolExecutor(_context(tmp_path))
    seen = []

    def fake_execute(name, arguments, deny=None):
        seen.append((name, arguments, deny))
        return ToolResult(ok=True, output="routed")

    monkeypatch.setattr(executor, "execute", fake_execute)

    with use(executor):
        result = tools.execute("read_file", {"path": "x"}, deny={"terminal"})

    assert result.output == "routed"
    assert seen == [("read_file", {"path": "x"}, {"terminal"})]
    assert current() is None


def test_executor_preserves_registry_errors(tmp_path: Path) -> None:
    executor = ToolExecutor(_context(tmp_path))

    result = executor.execute("missing_tool", {})

    assert not result.ok
    assert result.error is not None and result.error.startswith("unknown tool:")


def test_executor_never_journals_terminal_commands(monkeypatch, tmp_path: Path) -> None:
    executor = ToolExecutor(_context(tmp_path))
    monkeypatch.setattr(
        tools, "_execute_registered",
        lambda name, arguments, deny=None, deny_reasons=None: ToolResult(ok=True, output="done"),
    )

    executor.execute("terminal", {
        "action": "run", "command": "export PRIVATE_VALUE=not-shaped-like-a-token",
        "cwd": "/workspace",
    })

    rows = [
        json.loads(line)
        for line in (tmp_path / "runs" / f"{executor.context.run_id}.jsonl").read_text().splitlines()
    ]
    dispatched = next(row for row in rows if row["kind"] == "tool.dispatched")
    assert dispatched["data"]["arguments"] == {"action": "run", "cwd": "/workspace"}
    assert "not-shaped-like-a-token" not in str(rows)


def test_executor_reports_phase_denial_separately_from_profile_config(tmp_path: Path) -> None:
    reason = (
        "tool unavailable in this workgroup turn: #media-qa is owned by @lens; "
        "this is a temporary phase boundary, not tools.deny in config.yaml"
    )
    executor = ToolExecutor(
        _context(tmp_path), deny={"write_file"},
        deny_reasons={"write_file": reason},
    )

    result = executor.execute("write_file", {"path": "x", "content": "y"})

    assert not result.ok
    assert result.error == reason


def test_parallel_calls_overlap_and_keep_input_order(monkeypatch, tmp_path: Path) -> None:
    import threading
    import time

    executor = ToolExecutor(_context(tmp_path))
    barrier = threading.Barrier(2)

    class ParallelTool(Tool):
        name = "test_parallel"
        description = "test"
        parallel_safe = True

        def run(self, value: str) -> ToolResult:
            barrier.wait(timeout=1)
            time.sleep(0.01 if value == "first" else 0)
            return ToolResult(ok=True, output=value)

    monkeypatch.setitem(tools._TOOLS, ParallelTool.name, ParallelTool)
    calls = [
        ToolCall("1", ParallelTool.name, {"value": "first"}),
        ToolCall("2", ParallelTool.name, {"value": "second"}),
    ]

    outcomes = executor.execute_parallel(calls, max_workers=2)

    assert [item.result.output for item in outcomes] == ["first", "second"]


def test_exclusive_call_forces_serial_batch(monkeypatch, tmp_path: Path) -> None:
    executor = ToolExecutor(_context(tmp_path))
    order = []

    class ExclusiveTool(Tool):
        name = "test_exclusive"
        description = "test"

        def run(self, value: str) -> ToolResult:
            order.append(value)
            return ToolResult(ok=True, output=value)

    monkeypatch.setitem(tools._TOOLS, ExclusiveTool.name, ExclusiveTool)
    calls = [
        ToolCall("1", ExclusiveTool.name, {"value": "first"}),
        ToolCall("2", ExclusiveTool.name, {"value": "second"}),
    ]

    outcomes = executor.execute_parallel(calls, max_workers=2)

    assert order == ["first", "second"]
    assert [item.result.output for item in outcomes] == order


def _journal(executor: ToolExecutor) -> list[dict]:
    path = executor.context.home / "runs" / f"{executor.context.run_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_lone_surrogate_in_tool_output_does_not_break_the_journal(monkeypatch, tmp_path: Path) -> None:
    executor = ToolExecutor(_context(tmp_path))
    monkeypatch.setattr(
        tools, "_execute_registered",
        lambda name, arguments, deny=None, deny_reasons=None: ToolResult(ok=True, output="name \udcff.txt"),
    )

    result = executor.execute("terminal", {"action": "run", "cwd": "/workspace"})

    assert result.ok
    finished = next(row for row in _journal(executor) if row["kind"] == "tool.finished")
    assert finished["data"]["output"] == "name �.txt"


def test_runs_append_replaces_a_lone_surrogate_in_values_and_keys(tmp_path: Path) -> None:
    from alpi import runs

    runs.append(tmp_path, "r1", "tool.finished", {"output": "name \udcff.txt", "k\udcff": "v"})

    line = (tmp_path / "runs" / "r1.jsonl").read_text(encoding="utf-8")
    data = json.loads(line)["data"]
    assert data == {"output": "name �.txt", "k�": "v"}


def test_runs_append_scrubs_the_kind_and_tuple_values(tmp_path: Path) -> None:
    from alpi import runs

    runs.append(tmp_path, "r2", "a\udcffb", {"t": ("x \udcff",)})

    row = json.loads((tmp_path / "runs" / "r2.jsonl").read_text(encoding="utf-8"))
    assert row["kind"] == "a�b"
    assert row["data"] == {"t": ["x �"]}


def test_a_journal_write_that_raises_value_error_never_fails_the_tool(monkeypatch, tmp_path: Path) -> None:
    from alpi import runs

    def boom(*_args, **_kwargs):
        raise UnicodeEncodeError("utf-8", "x", 0, 1, "surrogates not allowed")

    monkeypatch.setattr(runs, "append", boom)
    monkeypatch.setattr(
        tools, "_execute_registered",
        lambda name, arguments, deny=None, deny_reasons=None: ToolResult(ok=True, output="done"),
    )

    assert ToolExecutor(_context(tmp_path)).execute("read_file", {"path": "x"}).output == "done"


def test_calls_of_one_serial_group_take_turns_while_other_calls_overlap(tmp_path, monkeypatch) -> None:
    import threading
    import time as time_mod

    from alpi import tools
    from alpi.core.run_context import RunContext
    from alpi.core.tool_executor import ToolCall, ToolExecutor
    from alpi.tools.base import Tool, ToolResult

    running: dict[str, int] = {"server": 0, "peak": 0}
    lock = threading.Lock()
    both = threading.Barrier(2)

    class OneServer(Tool):
        name = "test_one_server"
        description = "test"
        parallel_safe = True
        serial_group = "mcp:one"

        def run(self, value: str) -> ToolResult:
            with lock:
                running["server"] += 1
                running["peak"] = max(running["peak"], running["server"])
            time_mod.sleep(0.05)
            with lock:
                running["server"] -= 1
            return ToolResult(True, value)

    class Free(Tool):
        name = "test_free"
        description = "test"
        parallel_safe = True

        def run(self, value: str) -> ToolResult:
            both.wait(timeout=2)
            return ToolResult(True, value)

    monkeypatch.setitem(tools._TOOLS, OneServer.name, OneServer)
    monkeypatch.setitem(tools._TOOLS, Free.name, Free)
    executor = ToolExecutor(RunContext("r", tmp_path, tmp_path, "default", "user", "s", "host"))
    calls = [
        ToolCall("a", OneServer.name, {"value": "s1"}), ToolCall("b", Free.name, {"value": "f1"}),
        ToolCall("c", OneServer.name, {"value": "s2"}), ToolCall("d", Free.name, {"value": "f2"}),
        ToolCall("e", OneServer.name, {"value": "s3"}),
    ]

    outcomes = executor.execute_parallel(calls)

    assert [outcome.result.output for outcome in outcomes] == ["s1", "f1", "s2", "f2", "s3"]
    assert running["peak"] == 1
