from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

READS = "import sys\nprint('read', repr(sys.stdin.read()))\n"


@pytest.fixture
def open_stdin():
    # A pipe nobody writes to or closes: a child that inherits it waits on read until it is killed.
    saved = os.dup(0)
    reader, writer = os.pipe()
    os.dup2(reader, 0)
    yield
    os.dup2(saved, 0)
    for fd in (saved, reader, writer):
        os.close(fd)


def _skill(home: Path) -> Path:
    script = home / "skills" / "personal" / "asker" / "scripts" / "run.py"
    script.parent.mkdir(parents=True)
    (script.parent.parent / "SKILL.md").write_text("---\nname: asker\ndescription: asks\ncategory: personal\n---\nbody\n")
    script.write_text(READS)
    return script


def test_a_skill_script_reads_no_stdin(tmp_home_no_env: Path, monkeypatch, open_stdin) -> None:
    from alpi.tools import skill

    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    monkeypatch.setattr(skill, "_RUN_TIMEOUT_SECONDS", 5)
    _skill(tmp_home_no_env)

    result = skill.Skill().run(action="run", name="asker")

    assert result.ok and result.output.strip() == "read ''", result.error


def test_a_script_job_reads_no_stdin(tmp_home_no_env: Path, monkeypatch, open_stdin) -> None:
    from alpi.scheduler import run as scheduler

    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    script = _skill(tmp_home_no_env)

    outcome = scheduler._run_script_only({"prompt": f"{sys.executable} {script}", "no_agent": True, "then": "x"}, tmp_home_no_env, 5)

    assert outcome.ok and outcome.reply == "read ''", outcome


def test_a_pipeline_gate_reads_no_stdin(tmp_path: Path, monkeypatch, open_stdin) -> None:
    from alpi.alp import pipeline_gates

    (tmp_path / "ask.py").write_text(READS)
    monkeypatch.setattr(pipeline_gates, "GATE_TIMEOUT_SECONDS", 5)

    ok, tail = pipeline_gates._run_command((sys.executable, "ask.py"), "", tmp_path, "gate")

    assert ok and "read ''" in tail, tail


def test_a_git_helper_of_recipes_reads_no_stdin(tmp_path: Path, open_stdin) -> None:
    from alpi.host import recipes

    assert recipes._git(["hash-object", "--stdin"], cwd=tmp_path).strip() == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def test_the_scheduler_starts_its_agent_turn_with_no_stdin(tmp_home_no_env: Path, monkeypatch) -> None:
    import subprocess

    from alpi.scheduler import run as scheduler

    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    seen: list[dict] = []

    def started(argv, **kwargs):
        seen.append(kwargs)
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="stopped by the test")

    monkeypatch.setattr(scheduler.subprocess, "run", started)

    outcome = scheduler.run_job({"id": "j1", "kind": "cron", "prompt": "say hi"}, tmp_home_no_env)

    assert not outcome.ok and seen and seen[-1]["stdin"] is subprocess.DEVNULL
