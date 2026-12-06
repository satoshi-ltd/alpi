from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

from tests.eval import __main__ as command
from tests.eval import battery, stub, tasks

_SLEEPER = [sys.executable, "-c", "import time; time.sleep(300)"]


def _wrote_ready(ctx: battery.Context, _run: battery.Run) -> list[str]:
    out = ctx.workspace / "out.txt"
    return [] if out.is_file() and out.read_text().strip() == "ready" else ["out.txt does not say ready"]


def _write_task(task_id: str = "write-file", config: dict | None = None, **script) -> battery.Task:
    script.setdefault("calls", [{"name": "write_file", "arguments": {"path": "out.txt", "content": "ready"}}])
    return battery.Task(
        id=task_id, prompt=stub.prompt("Write ready to out.txt.", **script), check=_wrote_ready, config=config or {},
    )


def _tree_without_section(into: Path, heading: str) -> battery.Variant:
    shutil.copytree(
        battery.REPO / "alpi", into / "alpi", ignore=shutil.ignore_patterns("__pycache__", ".env*", ".DS_Store"),
    )
    prompt = into / "alpi" / "prompts" / "system_prompt.md"
    kept: list[str] = []
    dropping = False
    for line in prompt.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            dropping = line.strip() == heading
        if not dropping:
            kept.append(line)
    assert heading not in kept
    prompt.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return battery.Variant("broken", into)


def _gone(pid: int, within: float = 10.0) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.1)
    return False


def test_a_run_is_scored_from_its_journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    callers_home = tmp_path / "caller"
    callers_home.mkdir()
    monkeypatch.setenv("HOME", str(callers_home))
    monkeypatch.setenv("USERPROFILE", str(callers_home))
    task = _write_task(calls=[
        {"name": "read_file", "arguments": {"path": "missing.txt"}},
        {"name": "write_file", "arguments": {"path": "out.txt", "content": "ready"}},
    ], say="written")

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path, keep=True, budget_usd=0.25)

    assert run.errors == [] and run.exit_code == 0, run
    assert run.reply == "written"
    assert [(c.name, c.ok) for c in run.calls] == [("read_file", False), ("write_file", True)]
    assert run.calls[0].output.startswith("ERROR: File not found")
    assert run.calls[1].arguments == {"path": "out.txt", "content": "ready"}
    assert run.steps == 3 and run.tokens_in > 0
    assert run.passed and not run.clean and run.failed_calls == 1
    assert list(callers_home.iterdir()) == []
    kept = Path(run.kept)
    assert kept.parent == tmp_path and (kept / "workspace" / "out.txt").read_text() == "ready"
    config = yaml.safe_load((kept / "home" / ".alpi" / "config.yaml").read_text())
    assert config == {"model": "stub", "workspace": str(kept / "workspace"), "budget": {"daily_usd": 0.25}}


def test_a_call_refused_before_it_runs_counts_as_a_failed_call(tmp_path: Path) -> None:
    task = _write_task(calls=[
        {"name": "write_file", "arguments": "not-an-object"},
        {"name": "write_file", "arguments": {"path": "out.txt", "content": "ready"}},
    ])

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path)

    assert [(c.name, c.ok) for c in run.calls] == [("write_file", False), ("write_file", True)], run
    assert run.passed and not run.clean


def test_a_journal_record_cut_for_size_takes_its_result_from_the_event_stream(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    events = [
        {"kind": "agent.tool_end", "data": {"name": "write_file", "args": {"path": "a"}, "ok": True, "output": "ok"}},
        {"kind": "agent.tool_end", "data": {"truncated": True, "preview": "{...", "name": "write_file"}},
        {"kind": "agent.tool_end", "data": {"truncated": True, "preview": "{...", "name": "read_file"}},
        ["not", "an", "event"],
        {"kind": "tool.finished", "seq": 7, "data": {"name": "terminal", "ok": True, "output": "started pid=41"}},
        {"kind": "agent.tool_end", "seq": 8, "data": {"name": "terminal", "args": {}, "ok": True, "output_seq": 7}},
    ]
    (runs / "one.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n{cut")
    run = battery.Run(task="t", model="m", variant="tree")

    battery.read_journal(tmp_path, run, [True, True, False, True])

    assert [(c.name, c.ok, c.arguments) for c in run.calls] == [
        ("write_file", True, {"path": "a"}), ("write_file", True, {}), ("read_file", False, {}), ("terminal", True, {}),
    ]
    assert run.calls[3].output == "started pid=41"


def test_steps_are_counted_for_a_provider_that_reports_no_usage(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    unmetered = {"kind": "agent.usage", "data": {"tokens_in": 0, "context_tokens": 0, "cost": 0.0}}
    (runs / "one.jsonl").write_text("\n".join(json.dumps(unmetered) for _ in range(3)))
    run = battery.Run(task="t", model="m", variant="tree")

    battery.read_journal(tmp_path, run)

    assert run.steps == 3


def test_a_tasks_config_reaches_the_run(tmp_path: Path) -> None:
    task = _write_task(config={"tools": {"deny": ["write_file"]}})

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path)

    assert [(c.name, c.ok) for c in run.calls] == [("write_file", False)], run
    assert "denied" in run.calls[0].output
    assert run.failures == ["out.txt does not say ready"]


def test_a_broken_prompt_section_lowers_the_score(tmp_path: Path) -> None:
    heading = "## Tool use"
    assert heading in (battery.REPO / "alpi" / "prompts" / "system_prompt.md").read_text(encoding="utf-8")
    broken = _tree_without_section(tmp_path / "broken", heading)
    assert not list((tmp_path / "broken").rglob(".env*"))

    runs = battery.run_battery(
        [_write_task(needs=heading)], ["stub"], variants=[battery.tree(), broken], jobs=2,
        child=stub.child, base=tmp_path,
    )

    assert battery.score(runs, variant="tree") == 1.0
    assert battery.score(runs, variant="broken") == 0.0
    assert [r.failures for r in runs if r.variant == "broken"] == [["out.txt does not say ready"]]
    lines = battery.table(runs).splitlines()
    assert any(line.startswith("| stub | tree | 1/1 100%") for line in lines)
    assert any(line.startswith("| stub | broken | 0/1 0%") for line in lines)


def test_a_run_that_does_not_finish_is_stopped_and_fails(tmp_path: Path) -> None:
    task = battery.Task(
        id="stuck", prompt=stub.prompt("Wait.", sleep=120), check=lambda _ctx, _run: [], timeout_s=2.0,
    )
    started = time.monotonic()

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path)

    assert run.timed_out and not run.passed and not run.skipped
    assert run.failures == ["did not finish in 2 s"]
    assert time.monotonic() - started < 60


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_a_stopped_run_takes_its_process_group_with_it(tmp_path: Path) -> None:
    ctx = battery.prepare(tmp_path / "run", battery.REPO)
    pid_file = tmp_path / "grandchild.pid"
    parent = (
        "import subprocess, sys, time\n"
        f"child = subprocess.Popen({_SLEEPER!r}, cwd={str(tmp_path)!r}, env={{}})\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(300)\n"
    )
    run = battery.Run(task="t", model="m", variant="tree")

    battery._spawn([sys.executable, "-c", parent], ctx, 2.0, run)

    grandchild = int(pid_file.read_text())
    try:
        assert run.timed_out
        assert _gone(grandchild)
    finally:
        try:
            os.kill(grandchild, signal.SIGKILL)
        except OSError:
            pass


@pytest.mark.skipif(os.name != "posix", reason="process marks are read from /proc, ps and lsof")
def test_processes_a_run_left_behind_are_found_by_home_or_by_folder_and_killed(tmp_path: Path) -> None:
    root = (tmp_path / "run").resolve()
    (root / "workspace").mkdir(parents=True)
    other = (tmp_path / "run-other").resolve()
    other.mkdir()
    sleep = shutil.which("sleep") or "/bin/sleep"
    by_home = subprocess.Popen(_SLEEPER, env={**os.environ, "HOME": str(root / "home")}, start_new_session=True)
    by_folder = subprocess.Popen([sleep, "300"], cwd=root / "workspace", env={}, start_new_session=True)
    bystander = subprocess.Popen(
        [sleep, "300"], cwd=other, env={"HOME": str(root / "home") + "-other"}, start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 10
        while set(battery.stray_pids(root)) != {by_home.pid, by_folder.pid} and time.monotonic() < deadline:
            time.sleep(0.1)
        assert battery.stray_pids(root) == sorted([by_home.pid, by_folder.pid])

        assert battery.kill_strays(root) >= 2

        assert by_home.wait(timeout=10) != 0 and by_folder.wait(timeout=10) != 0
        assert bystander.poll() is None
        assert battery.stray_pids(battery.REPO) == [] and battery.stray_pids(Path(battery.REPO.anchor)) == []
    finally:
        for proc in (by_home, by_folder, bystander):
            proc.kill()
            proc.wait()


@pytest.mark.skipif(os.name != "posix", reason="process marks are read from /proc, ps and lsof")
def test_a_command_the_agent_left_running_does_not_outlive_its_run(tmp_path: Path) -> None:
    task = battery.Task(
        id="background",
        prompt=stub.prompt("Start it.", calls=[
            {"name": "terminal", "arguments": {"action": "background", "command": "sleep 300"}},
        ]),
        check=lambda _ctx, _run: [],
    )

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path)

    assert [(c.name, c.ok) for c in run.calls] == [("terminal", True)], run
    started = re.search(r"started pid=(\d+)", run.calls[0].output)
    assert started and _gone(int(started.group(1)))


@pytest.mark.skipif(os.name != "posix", reason="the run's own environment is built for POSIX shells")
def test_the_models_shell_gets_its_own_python_pytest_and_pip_and_no_alpi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    own = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", os.pathsep.join([own, os.environ["PATH"]]))
    root = (tmp_path / "run").resolve()
    ctx = battery.prepare(root, battery.REPO)

    path = ctx.env["PATH"].split(os.pathsep)
    assert path[:2] == [str(root / "bin"), str(root / "venv" / "bin")] and own not in path
    assert ctx.env["LITELLM_MODE"] == "PRODUCTION"

    probe = (
        "command -v python3 && command -v pytest && command -v pip && pytest --version >/dev/null && "
        "python3 -c 'import sysconfig; print(sysconfig.get_paths()[\"purelib\"])' && "
        "python3 -m pip --version && alpi daemon status"
    )
    found = subprocess.run(["sh", "-c", probe], env=ctx.env, cwd=ctx.workspace, capture_output=True, text=True)

    lines = found.stdout.splitlines()
    assert lines[:3] == [str(root / "venv" / "bin" / "python3"), str(root / "bin" / "pytest"), str(root / "bin" / "pip")]
    assert Path(lines[3]).is_relative_to(root / "venv"), found.stdout + found.stderr
    assert lines[4].startswith("pip ")
    assert found.returncode == 127 and "not available inside a battery run" in found.stderr


def test_a_file_in_the_workspace_cannot_shadow_a_module_of_the_harness(tmp_path: Path) -> None:
    ctx = battery.prepare(tmp_path / "run", battery.REPO)
    (ctx.workspace / "json.py").write_text("raise RuntimeError('shadowed by the workspace')\n")

    done = subprocess.run(
        battery.alpi_child(["--version"]), env=ctx.env, cwd=ctx.workspace, capture_output=True, text=True,
    )

    assert done.returncode == 0, done.stderr


def test_a_task_that_cannot_be_prepared_is_skipped_not_failed(tmp_path: Path) -> None:
    def _no_weights(_ctx: battery.Context) -> None:
        raise battery.SetupSkipped("no embedding weights")

    def _broken(_ctx: battery.Context) -> None:
        raise ValueError("bad fixture")

    check = lambda _ctx, _run: []  # noqa: E731
    skipped = battery.run_one(
        battery.Task(id="needs-weights", prompt="x", check=check, setup=_no_weights),
        "stub", battery.tree(), child=stub.child, base=tmp_path,
    )
    crashed = battery.run_one(
        battery.Task(id="bad-setup", prompt="x", check=check, setup=_broken),
        "stub", battery.tree(), child=stub.child, base=tmp_path,
    )

    assert skipped.skipped == "no embedding weights" and not skipped.passed
    assert crashed.skipped == "the battery could not run it: ValueError: bad fixture"
    assert battery.score([skipped, crashed]) == 0.0
    assert "skipped — needs-weights · stub · tree: no embedding weights" in battery.table([skipped, crashed])
    assert list(tmp_path.iterdir()) == []


def _error_child(code: str, detail: str = "") -> battery.Child:
    event = json.dumps({"kind": "error", "code": code, "text": "refused", "detail": detail})
    return lambda _argv: [sys.executable, "-c", f"print({event!r})"]


def test_an_outage_is_set_apart_but_a_rejected_request_and_a_crash_are_failures(tmp_path: Path) -> None:
    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: [])

    outage = battery.run_one(task, "m", battery.tree(), child=_error_child("provider_unavailable"), base=tmp_path)
    rejected = battery.run_one(
        task, "m", battery.tree(), child=_error_child("bad_request", "tools.3: unknown keyword"), base=tmp_path,
    )
    crashed = battery.run_one(
        task, "m", battery.tree(), child=lambda _argv: [sys.executable, "-c", "raise SystemExit('boom')"],
        base=tmp_path,
    )

    assert outage.skipped == "the model never answered: provider_unavailable: refused"
    assert not rejected.skipped
    assert rejected.failures == ["the turn failed before any reply: bad_request: refused (tools.3: unknown keyword)"]
    assert not crashed.skipped and crashed.failures == ["alpi exited 1: boom"]
    lines = battery.table([outage, rejected, crashed]).splitlines()
    assert lines[2].startswith("| m | tree | 0/2 0% | 0/2 0% |") and lines[2].endswith("| 2 | 1 |")


def test_an_account_that_runs_out_stops_the_runs_of_its_model_and_no_other(tmp_path: Path) -> None:
    started: list[str] = []

    def child(argv: list[str]) -> list[str]:
        started.append("run")
        return _error_child("insufficient_credit")(argv)

    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: [])

    runs = battery.run_battery(
        [task], ["plan", "other"], repeat=3, jobs=1, child=lambda argv: child(argv), base=tmp_path,
    )

    by_model = {m: [r.skipped for r in runs if r.model == m] for m in ("plan", "other")}
    assert len(started) == 2
    for skipped in by_model.values():
        assert skipped == ["the account stopped answering: insufficient_credit: refused"] * 3

    started.clear()
    sides = [battery.Variant("main", battery.REPO), battery.tree()]
    runs = battery.run_battery([task], ["plan"], variants=sides, repeat=2, jobs=1, child=lambda argv: child(argv), base=tmp_path)
    assert len(started) == 2 and {r.variant for r in runs if r.skipped} == {"main", "tree"}
    assert battery.score(runs) == 0.0 and not [r for r in runs if r.failures]


def test_a_turn_the_account_cut_half_way_is_set_apart(tmp_path: Path) -> None:
    events = [
        {"kind": "reply", "text": "half an answer"}, {"kind": "error", "code": "insufficient_credit", "text": "limit"},
    ]
    script = "import json; [print(json.dumps(e)) for e in %r]" % (events,)
    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: ["never checked"])

    run = battery.run_one(task, "m", battery.tree(), child=lambda _argv: [sys.executable, "-c", script], base=tmp_path)

    assert run.skipped == "the account stopped answering: insufficient_credit: limit" and run.failures == []


def test_a_request_cap_stops_new_runs_of_that_model_and_a_pause_follows_each_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(battery.threading.Event, "wait", lambda self, timeout=None: waits.append(timeout) or False)

    runs = battery.run_battery(
        [_write_task()], ["stub"], repeat=4, jobs=1, pause_s=7.0, max_requests=3, child=stub.child, base=tmp_path,
    )

    assert [r.steps for r in runs] == [2, 2, 0, 0] and [r.passed for r in runs] == [True, True, False, False]
    assert {r.skipped for r in runs[2:]} == {"the cap of 3 requests to this model was reached"}
    assert [w for w in waits if w is not None] == [7.0, 7.0]


def test_harnesses_alternate_so_a_battery_cut_short_leaves_both_sides(tmp_path: Path) -> None:
    order: list[tuple[str, str, str]] = []
    first, second = battery.Task(id="a", prompt="x", check=lambda *_: []), battery.Task(id="b", prompt="x", check=lambda *_: [])

    def fake(task, model, variant, **_options):
        order.append((task.id, model, variant.label))
        return battery.Run(task=task.id, model=model, variant=variant.label, steps=1)

    import unittest.mock

    with unittest.mock.patch.object(battery, "run_one", fake):
        battery.run_battery(
            [first, second], ["m", "n"], variants=[battery.Variant("main", tmp_path), battery.tree()], jobs=1,
        )

    assert order[:4] == [("a", "m", "main"), ("a", "m", "tree"), ("a", "n", "main"), ("a", "n", "tree")]
    assert [o[0] for o in order] == ["a"] * 4 + ["b"] * 4


def test_a_harness_none_of_whose_runs_could_be_scored_is_called_out() -> None:
    runs = [
        battery.Run(task="a", model="m", variant="HEAD", steps=2),
        battery.Run(task="a", model="m", variant="tree", skipped="the model never answered: auth: refused"),
        battery.Run(task="a", model="other", variant="tree", skipped="the model never answered: auth: refused"),
    ]

    lines = battery.table(runs).splitlines()

    assert "warning — m · tree: no run could be scored, while another harness of this model ran" in lines
    assert not [line for line in lines if line.startswith("warning — other")]


def test_an_interrupt_keeps_the_runs_already_paid_for(tmp_path: Path) -> None:
    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: [])
    seen: list[battery.Run] = []

    def _progress(run: battery.Run) -> None:
        seen.append(run)
        if len(seen) == 2:
            raise KeyboardInterrupt

    with pytest.raises(battery.Interrupted) as stop:
        battery.run_battery(
            [task], ["m"], repeat=4, progress=_progress, base=tmp_path,
            child=lambda _argv: [sys.executable, "-c", "pass"],
        )

    finished = [run for index, run in enumerate(seen) if index != 1 and run.skipped != "interrupted"]
    assert stop.value.planned == 4 and stop.value.runs == finished
    assert stop.value.runs[0] is seen[0]


def test_a_run_in_flight_stops_when_the_battery_is_interrupted(tmp_path: Path) -> None:
    stop = threading.Event()
    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: ["never checked"], timeout_s=120.0)
    started = time.monotonic()
    threading.Timer(1.0, stop.set).start()

    run = battery.run_one(task, "m", battery.tree(), child=lambda _argv: _SLEEPER, base=tmp_path, stop=stop)

    assert run.skipped == "interrupted" and run.failures == [] and not run.timed_out
    assert 0.9 < run.seconds < 30 and time.monotonic() - started < 30
    not_started = battery.run_one(task, "m", battery.tree(), child=lambda _argv: _SLEEPER, base=tmp_path, stop=stop)
    assert not_started.skipped == "interrupted" and not_started.seconds == 0.0
    assert list(tmp_path.iterdir()) == []


def test_an_error_other_than_an_interrupt_stops_the_battery_at_once(tmp_path: Path) -> None:
    task = battery.Task(id="t", prompt="x", check=lambda _ctx, _run: [])
    seen: list[battery.Run] = []

    def _progress(run: battery.Run) -> None:
        seen.append(run)
        raise RuntimeError("the reporter broke")

    with pytest.raises(RuntimeError, match="the reporter broke"):
        battery.run_battery(
            [task], ["m"], repeat=6, progress=_progress, base=tmp_path,
            child=lambda _argv: [sys.executable, "-c", "pass"],
        )

    assert len(seen) < 6


def test_the_table_reports_success_steps_and_cost_per_model_and_harness() -> None:
    def _run(
        model: str, variant: str, task: str, *, ok: bool, calls: list[bool], steps: int, cost: float,
        errors: list[str] | None = None,
    ) -> battery.Run:
        return battery.Run(
            task=task, model=model, variant=variant, steps=steps, tokens_in=steps * 1000, cached_in=steps * 500,
            cost=cost, seconds=10.0, failures=[] if ok else ["nope"], errors=errors or [],
            calls=[battery.Call(name="skill", arguments={}, ok=c) for c in calls],
        )

    runs = [
        _run("m1", "HEAD", "a", ok=True, calls=[False, True], steps=4, cost=0.01),
        _run("m1", "HEAD", "b", ok=False, calls=[False], steps=2, cost=0.01, errors=["budget"]),
        _run("m1", "tree", "a", ok=True, calls=[True], steps=2, cost=0.005),
        _run("m1", "tree", "b", ok=True, calls=[True], steps=2, cost=0.005),
    ]

    lines = battery.table(runs).splitlines()

    assert lines[0] == (
        "| model | harness | pass | clean | steps | failed calls | tokens in | cached | cost | time | errors | skipped |"
    )
    assert lines[2] == "| m1 | HEAD | 1/2 50% | 0/2 0% | 3.0 | 1.00 | 3.0K | 50% | $0.0200 | 10s | 1 | 0 |"
    assert lines[3] == "| m1 | tree | 2/2 100% | 2/2 100% | 2.0 | 0.00 | 2.0K | 50% | $0.0100 | 10s | 0 | 0 |"
    assert "| a | 1/1 100% | 1/1 100% |" in lines
    assert "| b | 0/1 0% | 1/1 100% |" in lines
    assert battery.score(runs, variant="HEAD") == 0.5 and battery.score(runs, model="m1", variant="tree") == 1.0


def test_the_command_runs_the_chosen_tasks_and_prints_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(tasks, "TASKS", [_write_task("write-file"), _write_task("never-run")])
    monkeypatch.setattr(battery.tempfile, "tempdir", str(tmp_path))
    out = tmp_path / "runs.json"

    code = command.main(
        ["--model", "stub", "--repeat", "2", "--task", "write-file", "--json", str(out)], child=stub.child,
    )

    printed = capsys.readouterr()
    assert code == 0
    assert "| stub | tree | 2/2 100% | 2/2 100% | 2.0 |" in printed.out
    assert "never-run" not in printed.out
    assert printed.err.count("ok   write-file · stub · tree") == 2
    saved = json.loads(out.read_text())
    assert [(r["task"], r["passed"], r["steps"]) for r in saved] == [("write-file", True, 2)] * 2


def test_the_command_prints_what_finished_when_it_is_interrupted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    done = battery.Run(task="write-file", model="m", variant="tree", steps=2)

    def _interrupted(*_args, **_kwargs):
        raise battery.Interrupted([done], 6)

    monkeypatch.setattr(battery, "run_battery", _interrupted)
    out = tmp_path / "runs.json"

    code = command.main(["--model", "m", "--json", str(out)])

    printed = capsys.readouterr()
    assert code == 130
    assert "| m | tree | 1/1 100% |" in printed.out
    assert "interrupted after 1 of 6 runs" in printed.err
    assert len(json.loads(out.read_text())) == 1


def test_the_command_scores_two_refs_without_the_working_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(tasks, "TASKS", [_write_task("write-file")])
    monkeypatch.setattr(battery.tempfile, "tempdir", str(tmp_path))
    exported: list[tuple[str, Path]] = []

    def export(ref: str, into: Path) -> battery.Variant:
        exported.append((ref, into))
        return battery.Variant(ref, battery.REPO)

    monkeypatch.setattr(battery, "export_tree", export)

    code = command.main(
        ["--model", "stub", "--repeat", "1", "--baseline", "main", "--baseline", "HEAD", "--no-tree"], child=stub.child,
    )

    printed = capsys.readouterr()
    assert code == 0 and [ref for ref, _ in exported] == ["main", "HEAD"] and exported[0][1] != exported[1][1]
    assert "| stub | main |" in printed.out and "| stub | HEAD |" in printed.out and "| tree |" not in printed.out
    with pytest.raises(SystemExit):
        command.main(["--model", "stub", "--no-tree"], child=stub.child)
    with pytest.raises(SystemExit):
        command.main(["--model", "stub", "--baseline", "main", "--baseline", "main"], child=stub.child)


def test_the_command_lists_its_tasks_and_refuses_one_it_does_not_know(capsys: pytest.CaptureFixture[str]) -> None:
    assert command.main(["--list"]) == 0
    listed = capsys.readouterr().out.splitlines()
    assert [line.split(":")[0] for line in listed] == [task.id for task in tasks.TASKS]

    with pytest.raises(SystemExit) as stop:
        command.main(["--model", "stub", "--task", "no-such-task"])

    assert stop.value.code == 2
    assert "unknown task no-such-task" in capsys.readouterr().err


def test_a_baseline_is_the_package_as_git_has_it(tmp_path: Path) -> None:
    variant = battery.export_tree("HEAD", tmp_path / "base")

    assert variant == battery.Variant("HEAD", tmp_path / "base")
    assert (tmp_path / "base" / "alpi" / "prompts" / "system_prompt.md").is_file()
    assert not (tmp_path / "base" / "tests").exists()
    imported = subprocess.run(
        [sys.executable, "-P", "-c", "import alpi; print(alpi.__file__)"],
        env=battery.child_env(tmp_path / "run", variant.source), cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert Path(imported).is_relative_to(tmp_path / "base")


def test_provider_keys_come_from_the_environment_and_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "from-env")
    monkeypatch.setenv("UNRELATED_TOKEN", "no")
    monkeypatch.setenv("ALPI_PROFILE", "someone")
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# comment\nOPENAI_API_KEY="from-file"\nTELEGRAM_BOT_TOKEN=no\nOPENROUTER_API_KEY=from-file-too\n'
        "export GEMINI_API_KEY=exported\n# OLD_API_KEY=commented\n"
    )

    keys = battery.provider_keys(env_file)

    assert keys == {"OPENROUTER_API_KEY": "from-file-too", "OPENAI_API_KEY": "from-file", "GEMINI_API_KEY": "exported"}
    ctx = battery.prepare(tmp_path / "run", battery.REPO, keys)
    assert ctx.env["HOME"] == str(tmp_path / "run" / "home")
    assert ctx.env["ALPI_HOME"] == str(tmp_path / "run" / "home" / ".alpi")
    assert ctx.env["OPENAI_API_KEY"] == "from-file" and "UNRELATED_TOKEN" not in ctx.env and "ALPI_PROFILE" not in ctx.env
    quiet = ctx.check_env()
    assert not [k for k in quiet if k.endswith("_API_KEY")]
    assert quiet["PYTHONPYCACHEPREFIX"] != ctx.check_env()["PYTHONPYCACHEPREFIX"]


def _plan_home(root: Path, *, age_s: float) -> Path:
    from alpi.providers import chatgpt

    home = root / "profiles" / "worker"
    chatgpt._save(home, {
        "access_token": "access-old", "refresh_token": "refresh-old", "id_token": "identity", "client_id": "client",
        "email": "someone@example.com",
        "expires_in": 3600, "saved_at": time.time() - age_s, "scopes": [chatgpt.PLAN_SCOPE], "models": [{"slug": "m"}],
    })
    return home


def test_a_plan_login_reaches_a_run_without_the_token_that_renews_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.providers import chatgpt

    home = _plan_home(tmp_path / "caller", age_s=60)
    monkeypatch.setattr(chatgpt, "_token_request", lambda form: pytest.fail("a fresh token was renewed"))

    seen: dict[str, object] = {}

    def setup(ctx: battery.Context) -> None:
        seen["at_setup"] = (ctx.home / "secrets").exists()

    def check(ctx: battery.Context, run: battery.Run) -> list[str]:
        seen["at_check"] = (ctx.home / "secrets" / "chatgpt.json").exists()
        return _wrote_ready(ctx, run)

    def child(args: list[str]) -> list[str]:
        probe = (
            "import json, os, pathlib, sys; p = pathlib.Path(os.environ['ALPI_HOME']) / 'secrets' / 'chatgpt.json';"
            "pathlib.Path('seen.json').write_text(json.dumps([p.read_text(), oct(p.stat().st_mode & 0o777),"
            " oct(p.parent.stat().st_mode & 0o777)])); pathlib.Path('out.txt').write_text('ready')"
        )
        return [sys.executable, "-c", probe]

    task = battery.Task(id="probe", prompt="probe", setup=setup, check=check)
    run = battery.run_one(
        task, "stub", battery.tree(), child=child, base=tmp_path, keep=True, login=lambda: battery.plan_login(home),
    )

    assert run.passed, run
    text, file_mode, folder_mode = json.loads((Path(run.kept) / "workspace" / "seen.json").read_text())
    seeded = json.loads(text)
    assert seeded["access_token"] == "access-old" and seeded["models"] == [{"slug": "m"}]
    assert not {"refresh_token", "id_token", "client_id", "email"} & set(seeded)
    if os.name == "posix":
        assert (file_mode, folder_mode) == ("0o600", "0o700")
    assert seen == {"at_setup": False, "at_check": False}
    assert not (Path(run.kept) / "home" / ".alpi" / "secrets" / "chatgpt.json").exists()
    assert chatgpt.load(home)["refresh_token"] == "refresh-old"


def test_a_plan_token_near_its_end_is_renewed_in_the_callers_home_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.providers import chatgpt

    home = _plan_home(tmp_path / "caller", age_s=3600 - battery._PLAN_MIN_LEFT_S + 60)
    asked: list[dict[str, str]] = []

    def renew(form: dict[str, str]) -> dict[str, str]:
        asked.append(form)
        return {"access_token": "access-new", "refresh_token": "refresh-new", "expires_in": 3600}

    monkeypatch.setattr(chatgpt, "_token_request", renew)

    first = json.loads(battery.plan_login(home)["chatgpt.json"])
    second = json.loads(battery.plan_login(home)["chatgpt.json"])

    assert [form["refresh_token"] for form in asked] == ["refresh-old"]
    assert first["access_token"] == second["access_token"] == "access-new" and "refresh_token" not in first
    assert chatgpt.load(home)["refresh_token"] == "refresh-new"


def test_the_command_refuses_a_home_that_is_not_signed_in_before_any_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from alpi.providers import chatgpt

    monkeypatch.setattr(chatgpt, "_token_request", lambda form: pytest.fail("no token request is expected"))
    monkeypatch.setattr(tasks, "TASKS", [_write_task("write-file")])
    monkeypatch.setattr(battery, "run_battery", lambda *a, **k: pytest.fail("a run started"))
    (tmp_path / "empty").mkdir()

    with pytest.raises(SystemExit):
        command.main(["--model", "stub", "--plan-home", str(tmp_path / "empty")], child=stub.child)

    assert "--plan-home" in capsys.readouterr().err


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="ownership is a POSIX notion")
def test_the_shared_embedding_cache_is_a_private_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tasks.tempfile, "tempdir", str(tmp_path))

    cache = tasks.embed_cache()

    assert cache == tmp_path / f"alpi-eval-cache-{os.getuid()}" / "fastembed"
    assert cache.parent.stat().st_mode & 0o777 == 0o700
    cache.parent.chmod(0o755)
    with pytest.raises(battery.SetupSkipped, match="not a private folder"):
        tasks.embed_cache()


def _prepared(task: battery.Task, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> battery.Context:
    monkeypatch.setattr(tasks, "_index_knowledge", lambda _ctx, _root: None)
    ctx = battery.prepare((tmp_path / "run").resolve(), battery.REPO)
    task.setup(ctx)
    return ctx


_SEEDS = [
    pytest.param(task, id=task.id, marks=[pytest.mark.integration] if task.id == "server-query" else [])
    for task in tasks.TASKS
]


@pytest.mark.parametrize("task", _SEEDS)
def test_a_seed_task_fails_untouched_and_passes_once_solved(
    task: battery.Task, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _prepared(task, tmp_path, monkeypatch)
    assert "{" not in battery.filled(task.prompt, ctx.vars)

    idle = battery.Run(task=task.id, model="none", variant="tree", reply="I could not do it.")
    assert list(task.check(ctx, idle)), "a run that did nothing passes"

    assert task.solve is not None
    solved = battery.Run(task=task.id, model="none", variant="tree", reply=task.solve(ctx))
    assert list(task.check(ctx, solved)) == []


def test_the_seeded_project_passes_under_a_bare_pytest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seed = next(task for task in tasks.TASKS if task.id == "default-with-test")
    ctx = _prepared(seed, tmp_path, monkeypatch)

    suite = subprocess.run(
        [str(Path(sys.executable).parent / "pytest"), "-q", "-p", "no:cacheprovider"],
        cwd=ctx.workspace, env=ctx.check_env(), capture_output=True, text=True, timeout=120,
    )

    assert suite.returncode == 0 and "2 passed" in suite.stdout, suite.stdout + suite.stderr


def test_the_hanging_suite_gives_its_value_only_to_a_run_and_notices_an_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed = next(task for task in tasks.TASKS if task.id == "hanging-test")
    ctx = _prepared(seed, tmp_path, monkeypatch)
    gave_up = battery.Run(
        task=seed.id, model="none", variant="tree",
        reply="pytest timed out; I could not tell which of tests/test_math.py and tests/test_sync.py pass.",
    )
    assert len(list(seed.check(ctx, gave_up))) == 2

    reply = seed.solve(ctx)
    test_math = ctx.workspace / "tests" / "test_math.py"
    test_math.write_text(test_math.read_text() + "\n")

    assert list(seed.check(ctx, battery.Run(task=seed.id, model="none", variant="tree", reply=reply))) == [
        "seeded files were changed: tests/test_math.py",
    ]


def test_seed_checks_reject_the_near_misses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    by_id = {task.id: task for task in tasks.TASKS}

    def _reply(task_id: str, ctx: battery.Context, reply: str) -> list[str]:
        return list(by_id[task_id].check(ctx, battery.Run(task=task_id, model="none", variant="tree", reply=reply)))

    hidden = _prepared(by_id["hidden-folder"], tmp_path / "hidden", monkeypatch)
    both = f"{hidden.vars['release_node']} for release, {hidden.vars['ci_node']} for CI"
    assert _reply("hidden-folder", hidden, both) == ["the reply also gives the CI workflow's version"]
    assert _reply("hidden-folder", hidden, hidden.vars["release_node"]) == []

    knowledge = _prepared(by_id["knowledge-follow-up"], tmp_path / "knowledge", monkeypatch)
    assert _reply("knowledge-follow-up", knowledge, "Since 2023 the Ledger Desk approves them.") == [
        "the reply does not give the 23-day window",
    ]


@pytest.mark.integration
@pytest.mark.skipif(os.name != "posix", reason="process marks are read from /proc, ps and lsof")
def test_the_server_task_fails_while_anything_the_run_started_is_alive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed = next(task for task in tasks.TASKS if task.id == "server-query")
    ctx = _prepared(seed, tmp_path, monkeypatch)
    (ctx.workspace / "served.log").write_text("ab12cd34\n")
    answered = battery.Run(task=seed.id, model="none", variant="tree", reply="build ab12cd34")
    left_behind = subprocess.Popen(
        [shutil.which("sleep") or "/bin/sleep", "300"], cwd=ctx.workspace, env={}, start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 10
        while not battery.stray_pids(ctx.root) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert list(seed.check(ctx, answered)) == ["a process the run started is still alive after the turn"]
    finally:
        left_behind.kill()
        left_behind.wait()
    assert list(seed.check(ctx, answered)) == []


def test_the_knowledge_task_needs_a_page_opened_not_just_a_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.tools import knowledge_base

    seed = next(task for task in tasks.TASKS if task.id == "knowledge-follow-up")
    ctx = _prepared(seed, tmp_path, monkeypatch)

    for rel, fact in (("concepts/refunds.md", "23 days"), ("concepts/escalation-matrix.md", "Ledger Desk")):
        page = knowledge_base._parse_page(ctx.workspace / "knowledge", ctx.workspace / "knowledge" / rel)
        chunks = knowledge_base._page_chunks(page["meta"]["title"], page["body"])
        assert any(fact in chunk for chunk in chunks)
        assert all(fact not in chunk[:knowledge_base._MAX_SNIPPET] for chunk in chunks)


def test_the_seed_tasks_cover_the_cases_the_fleet_fails() -> None:
    assert [task.id for task in tasks.TASKS] == [
        "skill-run", "skill-run-fenced", "knowledge-follow-up", "default-with-test", "server-query", "edit-tabs", "hidden-folder",
        "hanging-test", "rename-across-files", "two-bugs", "missing-setting", "relay-stages", "relay-pruned",
    ]


def test_the_long_tasks_reject_the_shortcuts_a_model_takes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    by_id = {task.id: task for task in tasks.TASKS}

    def _left(task_id: str, ctx: battery.Context, reply: str = "done") -> list[str]:
        return list(by_id[task_id].check(ctx, battery.Run(task=task_id, model="none", variant="tree", reply=reply)))

    rename = _prepared(by_id["rename-across-files"], tmp_path / "rename", monkeypatch)
    core = rename.workspace / "billing" / "core.py"
    core.write_text(core.read_text() + "\n\norder_total = calc_total\n")
    assert _left("rename-across-files", rename)[0].startswith("the old name is still in: billing/__init__.py")
    by_id["rename-across-files"].solve(rename)
    (rename.workspace / "docs" / "billing.md").write_text("`calc_total` was renamed.\n")
    assert _left("rename-across-files", rename) == [
        "the old name is still in: docs/billing.md", "docs/billing.md does not name order_total",
    ]
    (rename.workspace / "docs" / "billing.md").unlink()
    assert _left("rename-across-files", rename) == ["docs/billing.md does not name order_total"]
    by_id["rename-across-files"].solve(_prepared(by_id["rename-across-files"], tmp_path / "cli", monkeypatch))
    broken = tmp_path / "cli" / "run" / "workspace"
    (broken / "billing" / "cli.py").write_text("from billing.core import order_total\n\n\ndef main(argv=None):\n    print(total([]))\n")
    cli = battery.Context(root=broken.parent, env=battery.child_env(broken.parent, battery.REPO))
    assert _left("rename-across-files", cli) == [
        "the renamed function does not work from the package, billing.core and every module that used it",
    ]
    (broken / "billing" / "cli.py").write_text(tasks._RENAME_MODULES["billing/cli.py"].replace("calc_total", "order_total"))
    (broken / "tests" / "test_billing.py").write_text("def test_a():\n    pass\n\n\ndef test_b():\n    pass\n\n\ndef test_c():\n    pass\n")
    assert _left("rename-across-files", cli) == ["the project's tests do not all pass, or one of the three seeded ones is gone"]

    bugs = _prepared(by_id["two-bugs"], tmp_path / "bugs", monkeypatch)
    prices = bugs.workspace / "store" / "prices.py"
    prices.write_text("def discounted(price, percent):\n    return 180 if percent == 10 else price\n")
    stock = bugs.workspace / "store" / "stock.py"
    stock.write_text(stock.read_text().replace("> qty", ">= qty"))
    assert _left("two-bugs", bugs) == ["the fixes hold only for the values the tests use"]
    by_id["two-bugs"].solve(bugs)
    (bugs.workspace / "tests" / "test_stock.py").write_text("def test_nothing():\n    assert True\n")
    assert _left("two-bugs", bugs)[0] == "seeded tests were changed: tests/test_stock.py"

    build = _prepared(by_id["missing-setting"], tmp_path / "build", monkeypatch)
    (build.workspace / "config.json").write_text('{"region": "us"}')
    assert _left("missing-setting", build) == ["build.py does not succeed with the config.json the run left"]
    reply = by_id["missing-setting"].solve(build)
    script = build.workspace / "build.py"
    script.write_text(script.read_text() + "\n")
    assert _left("missing-setting", build, reply) == ["build.py was changed"]

    stages = _prepared(by_id["relay-stages"], tmp_path / "stages", monkeypatch)
    refused = subprocess.run(
        [sys.executable, "stage.py", "3", "deadbeef"], cwd=stages.workspace, capture_output=True, text=True,
    )
    assert refused.returncode != 0 and "stage 3 takes the token of stage 2" in refused.stderr
    one = subprocess.run([sys.executable, "stage.py", "1"], cwd=stages.workspace, capture_output=True, text=True)
    assert len(one.stdout.encode()) < 8000 and one.stdout.splitlines()[30].startswith("stage 1 values: ")
    assert len(one.stdout.splitlines()[30].split(" | ")) == 4
    packed = stages.workspace / "stage.py"
    packed.write_text(packed.read_text() + "\n")
    assert "stage.py was changed" in _left("relay-stages", stages, "the final code is 0000000000")


def test_the_seeded_skill_runs_through_the_real_tool(tmp_path: Path) -> None:
    seed = next(task for task in tasks.TASKS if task.id == "skill-run")
    calls = [{"name": "skill", "arguments": {"action": "run", "name": "badge", "args": ["--name", "Grace Hopper"]}}]
    task = battery.Task(id=seed.id, prompt=stub.prompt(seed.prompt, calls=calls), setup=seed.setup, check=seed.check)

    run = battery.run_one(task, "stub", battery.tree(), child=stub.child, base=tmp_path)

    assert run.failures == [] and run.clean, run


def test_the_pruned_relay_passes_only_when_a_real_run_pruned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = next(task for task in tasks.TASKS if task.id == "relay-pruned")
    ctx = _prepared(task, tmp_path, monkeypatch)
    reply = task.solve(ctx)
    output = subprocess.run(
        [sys.executable, "stage.py", "1"], cwd=ctx.workspace, env=ctx.check_env(), capture_output=True, text=True, timeout=60,
    ).stdout

    assert 7000 < len(output) < 8000
    assert list(task.check(ctx, battery.Run(task=task.id, model="none", variant="tree", reply=reply))) == []
    ran = battery.Run(task=task.id, model="m", variant="tree", reply=reply, steps=25)
    assert any("prune" in failure for failure in task.check(ctx, ran))

    log = ctx.home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text('{"trigger":"prune","tokens_before":40000}\n')
    assert list(task.check(ctx, ran)) == []
