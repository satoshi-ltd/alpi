from __future__ import annotations

import os
import re
import shlex
import signal
import sys
import time
from pathlib import Path

import pytest

from alpi.tools import _state, terminal
from alpi.tools.terminal import Terminal

pytestmark = pytest.mark.skipif(os.name != "posix", reason="process groups and signals")

PYTHON = shlex.quote(sys.executable)


@pytest.fixture
def jobs(tmp_home_no_env: Path):
    started: list[int] = []

    def _start(command: str) -> int:
        result = Terminal().run(action="background", command=command)
        assert result.ok, result.error
        pid = int(result.output.split("pid=")[1].split()[0])
        started.append(pid)
        return pid

    yield _start
    for pid in started:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    for key, proc in list(terminal._LIVE.items()):
        if key[1] in started:
            terminal._LIVE.pop(key, None)
            proc.wait(timeout=10)


def _gone(pid: int, within: float = 10.0) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if not terminal._pid_alive(pid) or terminal._zombie(pid):
            return True
        time.sleep(0.05)
    return False


def _logged(pid: int, pattern: str, within: float = 10.0) -> re.Match:
    deadline = time.monotonic() + within
    while True:
        found = re.search(pattern, Terminal().run(action="output", pid=pid).output)
        if found or time.monotonic() > deadline:
            assert found, f"{pattern!r} never reached the log"
            return found
        time.sleep(0.05)


@pytest.fixture
def blocking_stdin():
    read_end, write_end = os.pipe()
    saved = os.dup(0)
    os.dup2(read_end, 0)
    try:
        yield
    finally:
        os.dup2(saved, 0)
        for fd in (saved, read_end, write_end):
            os.close(fd)


def test_a_command_that_runs_out_of_time_returns_what_it_printed(tmp_home_no_env: Path) -> None:
    started = time.monotonic()

    result = Terminal().run(command="echo first; echo oops >&2; sleep 60", timeout=2)

    assert not result.ok and result.error == "Timed out after 2s"
    assert result.output.startswith("first\n\n[stderr]\noops\n")
    assert "[stopped: still running after 2s." in result.output and "action='wait'" in result.output
    assert time.monotonic() - started < 20


def test_a_timed_out_command_keeps_the_end_of_a_long_output_and_its_closing_line(tmp_home_no_env: Path) -> None:
    script = "import time; print('x' * 20000); print('LAST', flush=True); time.sleep(60)"

    result = Terminal().run(command=f"{PYTHON} -c {shlex.quote(script)}", timeout=4)

    lines = result.output.splitlines()
    assert lines[0] == "[12006 earlier bytes not shown]"
    assert "LAST\n\n[stopped: still running after 4s." in result.output and lines[-1].endswith("]")
    assert len(result.output) < 8400


def test_the_closing_line_does_not_offer_background_where_it_is_refused(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(terminal, "_docker_scoped_phase", lambda: True)

    result = Terminal().run(command="sleep 60", timeout=1)

    assert result.output.endswith("[stopped: still running after 1s. What it printed until then is above.]")


def test_a_timed_out_command_returns_its_output_even_when_something_it_detached_holds_the_pipe(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(terminal, "_DRAIN_SECONDS", 1)
    script = (
        "import subprocess, time; "
        "p = subprocess.Popen(['sleep', '60'], start_new_session=True); "
        "print('held by', p.pid, flush=True); time.sleep(60)"
    )
    started = time.monotonic()

    result = Terminal().run(command=f"{PYTHON} -c {shlex.quote(script)}", timeout=3)

    try:
        assert result.error == "Timed out after 3s" and "[stopped: still running after 3s." in result.output
        assert time.monotonic() - started < 25
    finally:
        holder = re.search(r"held by (\d+)", result.output)
        if holder:
            os.kill(int(holder.group(1)), signal.SIGKILL)
    assert holder


def test_a_command_that_asks_a_question_reads_end_of_file(tmp_home_no_env: Path, blocking_stdin, jobs) -> None:
    started = time.monotonic()

    asked = Terminal().run(command="read answer; echo got:$answer.", timeout=15)

    assert asked.ok and asked.output.startswith("got:.\n")
    pid = jobs("read answer; echo got:$answer.")
    waited = Terminal().run(action="wait", pid=pid, timeout=15)
    assert waited.ok and "got:." in waited.output
    assert time.monotonic() - started < 14


def test_wait_blocks_until_the_command_ends_and_returns_its_output_and_exit_code(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("echo one; sleep 1; echo two")
    started = time.monotonic()

    result = Terminal().run(action="wait", pid=pid, timeout=30)

    assert result.ok, result.error
    assert result.output == f"pid={pid} ended exit=0\none\ntwo\n[next offset=8]"
    assert 0.5 < time.monotonic() - started < 15
    assert f"pid={pid} running=False exit=0" in Terminal().run(action="status", pid=pid).output


def test_wait_gives_up_after_its_timeout_and_then_returns_only_what_is_new(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("echo early; sleep 3; echo late; sleep 60")
    _logged(pid, "early")

    first = Terminal().run(action="wait", pid=pid, timeout=1)
    _logged(pid, "late")
    second = Terminal().run(action="wait", pid=pid, timeout=1)
    third = Terminal().run(action="wait", pid=pid, timeout=1)

    head = rf"pid={pid} still running after waiting \d+s\n"
    assert first.ok and re.fullmatch(head + r"early\n\[next offset=6\]", first.output), first.output
    assert re.fullmatch(head + r"late\n\[next offset=11\]", second.output), second.output
    assert re.fullmatch(head + r"\(no new output\)\n\[next offset=11\]", third.output), third.output


def test_a_background_command_that_fails_says_so_with_its_exit_code(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("echo bad; exit 3")

    result = Terminal().run(action="wait", pid=pid, timeout=30)

    assert not result.ok and result.error == f"pid={pid} ended exit=3"
    assert result.output.startswith(f"pid={pid} ended exit=3\nbad\n")
    assert "running=False exit=3" in Terminal().run(action="status", pid=pid).output


def test_status_sees_that_a_command_this_process_started_has_ended(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("true")
    deadline = time.monotonic() + 10

    while "running=True" in Terminal().run(action="status", pid=pid).output and time.monotonic() < deadline:
        time.sleep(0.05)

    assert f"pid={pid} running=False exit=0" in Terminal().run(action="status", pid=pid).output


def test_wait_shows_the_end_of_a_long_output_and_says_where_the_rest_is(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs(f"{PYTHON} -c \"print('x' * 20000); print('END')\"")

    result = Terminal().run(action="wait", pid=pid, timeout=30)

    lines = result.output.splitlines()
    assert lines[0] == f"pid={pid} ended exit=0"
    assert lines[1] == "[12005 earlier bytes not shown: action='output', offset=0]"
    assert lines[-2:] == ["END", "[next offset=20005]"]
    assert len(result.output) < 8200


def test_output_reads_from_an_offset_and_leaves_the_plain_form_as_it_was(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs(f"{PYTHON} -c \"print('abcdef' + 'x' * 9000, end='')\"")
    Terminal().run(action="wait", pid=pid, timeout=30)

    middle = Terminal().run(action="output", pid=pid, offset=2)
    end = Terminal().run(action="output", pid=pid, offset=9004)
    past = Terminal().run(action="output", pid=pid, offset=99999)
    plain = Terminal().run(action="output", pid=pid)

    assert middle.output == "cdef" + "x" * 7996 + "\n[next offset=8002; 1004 more bytes]"
    assert end.output == "xx\n[next offset=9006]"
    assert past.output == "(no output from this offset)\n[next offset=9006]"
    assert plain.output == "…\n" + "x" * 8000
    again = Terminal().run(action="wait", pid=pid, timeout=5)
    assert again.output == f"pid={pid} ended exit=0\n(no new output)\n[next offset=9006]"


def test_reading_at_an_offset_does_not_make_wait_repeat_or_skip_output(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("echo one; sleep 4; echo two; sleep 60")
    _logged(pid, "one")
    Terminal().run(action="wait", pid=pid, timeout=1)
    _logged(pid, "two")

    Terminal().run(action="output", pid=pid, offset=0)
    unread = Terminal().run(action="wait", pid=pid, timeout=1)
    Terminal().run(action="output", pid=pid, offset=0)
    nothing_new = Terminal().run(action="wait", pid=pid, timeout=1)

    assert unread.output.splitlines()[1:] == ["two", "[next offset=8]"]
    assert nothing_new.output.splitlines()[1:] == ["(no new output)", "[next offset=8]"]


def test_kill_stops_everything_the_command_started(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("sleep 300 & echo child=$!; wait")
    child = int(_logged(pid, r"child=(\d+)").group(1))

    result = Terminal().run(action="kill", pid=pid)

    assert result.ok and result.output == f"stopped pid {pid} and its process group (SIGTERM)"
    assert _gone(child) and _gone(pid)
    assert Terminal().run(action="kill", pid=pid).output == f"pid {pid} not running"
    assert Terminal().run(action="wait", pid=pid, timeout=5).error == f"pid={pid} ended by signal 15"


def test_kill_never_signals_a_group_whose_leader_has_ended(tmp_home_no_env: Path) -> None:
    import subprocess

    stranger = subprocess.Popen(
        ["sh", "-c", "sleep 300 & echo $!"], stdout=subprocess.PIPE, text=True, start_new_session=True,
    )
    try:
        survivor = int(stranger.stdout.readline())
        stranger.wait(timeout=10)
        bg = terminal._bg_dir()
        (bg / "old.log").write_text("")
        (bg / f"{stranger.pid}.meta").write_text(f"log={bg / 'old.log'}\nstarted=1\nowner=local\nident=\n")
        assert terminal._group_exists(stranger.pid)

        result = Terminal().run(action="kill", pid=stranger.pid)

        assert result.output == f"pid {stranger.pid} not running"
        time.sleep(0.3)
        assert terminal._pid_alive(survivor) and not terminal._zombie(survivor)
    finally:
        try:
            os.killpg(stranger.pid, signal.SIGKILL)
        except OSError:
            pass


def test_a_job_belongs_to_the_home_that_started_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ours, theirs = tmp_path / "ours", tmp_path / "theirs"
    monkeypatch.setenv("ALPI_HOME", str(ours))
    started = Terminal().run(action="background", command="sleep 300")
    pid = int(started.output.split("pid=")[1].split()[0])
    try:
        monkeypatch.setenv("ALPI_HOME", str(theirs))
        bg = terminal._bg_dir()
        (bg / "stale.log").write_text("")
        (bg / f"{pid}.meta").write_text(f"log={bg / 'stale.log'}\nstarted=1\nowner=local\nident=Mon Jan  1 00:00:00 2001\n")

        assert Terminal().run(action="kill", pid=pid).output == f"pid {pid} not running"
        assert "running=False" in Terminal().run(action="status", pid=pid).output

        monkeypatch.setenv("ALPI_HOME", str(ours))
        assert f"pid={pid} running=True" in Terminal().run(action="status", pid=pid).output
        assert "exit=" not in (bg / f"{pid}.meta").read_text()
    finally:
        monkeypatch.setenv("ALPI_HOME", str(ours))
        assert Terminal().run(action="kill", pid=pid).ok


def test_a_job_another_process_started_is_seen_ending_and_can_be_stopped(tmp_home_no_env: Path, jobs) -> None:
    folder = str(terminal._bg_dir())
    slow = jobs("sleep 300 & echo child=$!; wait")
    quick = jobs("echo done")
    adopted = {pid: terminal._LIVE.pop((folder, pid)) for pid in (quick, slow)}
    child = int(_logged(slow, r"child=(\d+)").group(1))
    try:
        deadline = time.monotonic() + 10
        while not terminal._zombie(quick) and time.monotonic() < deadline:
            time.sleep(0.05)

        waited = Terminal().run(action="wait", pid=quick, timeout=20)
        assert waited.ok and waited.output.startswith(f"pid={quick} ended\ndone\n")
        assert "running=False" in Terminal().run(action="status", pid=quick).output
        assert Terminal().run(action="kill", pid=quick).output == f"pid {quick} not running"

        stopped = Terminal().run(action="kill", pid=slow)
        assert stopped.ok and stopped.output == f"stopped pid {slow} and its process group (SIGTERM)"
        assert _gone(child)
    finally:
        for pid, proc in adopted.items():
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait(timeout=10)


def test_a_finished_job_nobody_asked_about_is_reaped_when_the_next_one_starts(tmp_home_no_env: Path, jobs) -> None:
    first = jobs("exit 4")
    key = (str(terminal._bg_dir()), first)
    deadline = time.monotonic() + 10
    while not terminal._zombie(first) and time.monotonic() < deadline:
        time.sleep(0.05)

    jobs("sleep 300")

    assert key not in terminal._LIVE
    assert "exit=4" in (terminal._bg_dir() / f"{first}.meta").read_text()
    assert f"pid={first} running=False exit=4" in Terminal().run(action="status", pid=first).output


@pytest.mark.parametrize("pid", [-1, 0, 1])
@pytest.mark.parametrize("action", ["kill", "wait", "status", "output"])
def test_a_pid_that_cannot_be_a_job_is_refused_before_anything_is_signalled(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, action: str, pid: int,
) -> None:
    monkeypatch.setattr(terminal.os, "kill", lambda *_a: pytest.fail("signalled"))

    result = Terminal().run(action=action, pid=pid)

    assert not result.ok and result.error == f"{action}: {pid} is not the pid of a background job"


def test_output_and_wait_only_read_a_log_inside_the_job_folder(tmp_home_no_env: Path) -> None:
    secret = tmp_home_no_env / ".env"
    secret.write_text("TOKEN=hunter2\n")
    (terminal._bg_dir() / "4321.meta").write_text(f"log={secret}\nstarted=1\nowner=local\n")

    link = terminal._bg_dir() / "linked.log"
    link.symlink_to(secret)
    (terminal._bg_dir() / "4322.meta").write_text(f"log={link}\nstarted=1\nowner=local\n")

    for pid in (4321, 4322):
        for action in ("output", "wait"):
            result = Terminal().run(action=action, pid=pid, timeout=1)
            assert not result.ok and "hunter2" not in result.output + (result.error or "")


def test_wait_takes_the_pipeline_default_when_no_timeout_is_given(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[int] = []
    monkeypatch.setattr(Terminal, "_wait", lambda _self, _pid, timeout: seen.append(timeout))

    Terminal().run(action="wait", pid=4321)
    monkeypatch.setenv("ALPI_WORKGROUP_PIPELINE", "1")
    Terminal().run(action="wait", pid=4321)
    Terminal().run(action="wait", pid=4321, timeout=7)

    assert seen == [120, 900, 7]


def test_kill_forces_a_command_that_ignores_sigterm(
    tmp_home_no_env: Path, jobs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(terminal, "_KILL_GRACE_SECONDS", 1)
    script = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('deaf', flush=True); time.sleep(300)"
    pid = jobs(f"exec {PYTHON} -c {shlex.quote(script)}")
    _logged(pid, "deaf")

    result = Terminal().run(action="kill", pid=pid)

    assert result.ok and result.output == f"stopped pid {pid} and its process group (SIGKILL after it ignored SIGTERM)"
    assert _gone(pid)


def test_wait_returns_at_once_when_the_turn_is_interrupted(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("sleep 60")
    previous = _state.get_interrupt_getter()
    _state.set_interrupt_getter(lambda: True)
    started = time.monotonic()
    try:
        result = Terminal().run(action="wait", pid=pid, timeout=60)
    finally:
        _state.set_interrupt_getter(previous)

    assert result.ok and result.output.startswith(f"pid={pid} still running after waiting 0s")
    assert time.monotonic() - started < 10


def test_wait_needs_a_job_it_knows(tmp_home_no_env: Path) -> None:
    assert Terminal().run(action="wait").error == "wait: pid is required"
    assert Terminal().run(action="wait", pid=999999).error == "no background job with pid 999999"


def test_wait_sends_a_sign_of_life_while_it_blocks(tmp_home_no_env: Path, jobs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal, "_FG_HEARTBEAT_SECONDS", 0.2)
    beats: list[str] = []
    previous = _state.get_emit()
    _state.set_emit(lambda text, _error=False: beats.append(text))
    pid = jobs("sleep 60")
    try:
        Terminal().run(action="wait", pid=pid, timeout=1)
    finally:
        _state.set_emit(previous)

    assert beats and all(beat.startswith("waiting…") for beat in beats)


def test_the_schema_offers_wait_and_an_offset() -> None:
    properties = Terminal.parameters["properties"]

    assert properties["action"]["enum"] == ["run", "background", "wait", "status", "output", "kill", "list"]
    assert set(properties) == {"action", "command", "timeout", "cwd", "pid", "offset"}
    assert "action=wait" in Terminal.description and "never poll status" in Terminal.description


def test_an_exit_code_a_sweep_recorded_meanwhile_still_reaches_the_waiter(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs("exit 6")
    key = (str(terminal._bg_dir()), pid)
    stale = Terminal()._meta(pid)
    terminal._LIVE[key].wait(timeout=10)
    terminal._reap_finished()

    assert key not in terminal._LIVE and "exit" not in stale
    assert Terminal()._exit_code(pid, stale) == 6


def test_a_job_that_dies_before_its_meta_exists_cannot_be_swept_without_leaving_its_code(
    tmp_home_no_env: Path, jobs, monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = terminal._process_identity

    def _slow_identity(pid: int):
        time.sleep(0.5)
        terminal._reap_finished()
        return real(pid)

    monkeypatch.setattr(terminal, "_process_identity", _slow_identity)
    pid = jobs("exit 5")
    monkeypatch.setattr(terminal, "_process_identity", real)

    result = Terminal().run(action="wait", pid=pid, timeout=10)

    assert result.error == f"pid={pid} ended exit=5"


def test_a_job_that_leads_no_group_is_still_forced_when_it_ignores_sigterm(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    monkeypatch.setattr(terminal, "_KILL_GRACE_SECONDS", 1)
    script = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('deaf', flush=True); time.sleep(300)"
    legacy = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    try:
        assert legacy.stdout.readline().strip() == "deaf"
        bg = terminal._bg_dir()
        (bg / "legacy.log").write_text("")
        (bg / f"{legacy.pid}.meta").write_text(
            f"log={bg / 'legacy.log'}\nstarted=1\nowner=local\nident={terminal._process_identity(legacy.pid)}\n"
        )

        Terminal().run(action="kill", pid=legacy.pid)

        assert legacy.wait(timeout=10) == -signal.SIGKILL
    finally:
        if legacy.poll() is None:
            legacy.kill()
            legacy.wait()


def _survivor(pid: int, within: float = 10.0) -> int:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        left = [member for member in terminal._group_members(pid) if member != pid]
        if left:
            return left[0]
        time.sleep(0.05)
    raise AssertionError("the job left nothing running")


def test_what_a_job_left_running_after_its_shell_ended_is_reported_and_can_be_stopped(tmp_home_no_env: Path, jobs) -> None:
    pid = jobs(f"{PYTHON} -c 'import time; time.sleep(300)' &")
    child = _survivor(pid)

    waited = Terminal().run(action="wait", pid=pid, timeout=20)
    status = Terminal().run(action="status", pid=pid)

    assert waited.ok and f"pid={pid} ended exit=0" in waited.output
    for seen in (waited.output, status.output):
        assert f"its shell has ended, but 1 process it started is still running (pid {child})" in seen
    assert "running=False" in status.output and terminal._pid_alive(child)

    killed = Terminal().run(action="kill", pid=pid)

    assert killed.ok and f"stopped what it left running (pid {child}) with SIGTERM" in killed.output
    assert _gone(child)
    assert "still running" not in Terminal().run(action="status", pid=pid).output
    assert Terminal().run(action="kill", pid=pid).output == f"pid {pid} not running"


def test_a_process_that_took_over_a_recorded_pid_is_never_signalled(tmp_home_no_env: Path, jobs) -> None:
    import subprocess

    pid = jobs("true")
    assert Terminal().run(action="wait", pid=pid, timeout=20).ok
    stranger = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], start_new_session=True)
    try:
        key = (str(terminal._bg_dir()), pid)
        terminal._SURVIVORS[key] = [(stranger.pid, "Thu Jan  1 00:00:00 1970")]

        status = Terminal().run(action="status", pid=pid)
        killed = Terminal().run(action="kill", pid=pid)

        assert "still running" not in status.output and killed.output == f"pid {pid} not running"
        time.sleep(0.3)
        assert stranger.poll() is None and key not in terminal._SURVIVORS
    finally:
        stranger.kill()
        stranger.wait(timeout=10)


def test_what_a_job_left_running_is_forced_when_it_ignores_sigterm(tmp_home_no_env: Path, jobs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal, "_KILL_GRACE_SECONDS", 1)
    stubborn = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(300)"
    pid = jobs(f"{PYTHON} -c {shlex.quote(stubborn)} &")
    child = _survivor(pid)
    _logged(pid, r"1")
    assert Terminal().run(action="wait", pid=pid, timeout=20).ok

    killed = Terminal().run(action="kill", pid=pid)

    assert killed.ok and "SIGKILL after SIGTERM was ignored" in killed.output and _gone(child)


def test_what_joined_the_group_after_the_shell_ended_is_stopped_too(tmp_home_no_env: Path, jobs) -> None:
    go = tmp_home_no_env / "go"
    late = (
        "import os, subprocess, sys, time\n"
        f"while not os.path.exists({str(go)!r}): time.sleep(0.05)\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\n"
        "time.sleep(300)\n"
    )
    pid = jobs(f"{PYTHON} -c {shlex.quote(late)} &")
    launcher = _survivor(pid)
    assert Terminal().run(action="wait", pid=pid, timeout=20).ok
    assert [member for member, _ in terminal._SURVIVORS[(str(terminal._bg_dir()), pid)]] == [launcher]
    go.write_text("")
    deadline = time.monotonic() + 15
    while len(terminal._group_members(pid)) < 2 and time.monotonic() < deadline:
        time.sleep(0.1)
    server = next(member for member in terminal._group_members(pid) if member not in (pid, launcher))

    status = Terminal().run(action="status", pid=pid)
    killed = Terminal().run(action="kill", pid=pid)

    assert "2 processes it started are still running" in status.output and str(server) in status.output
    assert killed.ok and _gone(launcher) and _gone(server)


def test_a_new_job_does_not_inherit_what_an_earlier_one_with_its_pid_left(tmp_home_no_env: Path, jobs) -> None:
    import subprocess

    earlier = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], start_new_session=True)
    try:
        real = terminal._process_identity(earlier.pid)
        pid = jobs("true")
        key = (str(terminal._bg_dir()), pid)
        terminal._SURVIVORS[key] = [(earlier.pid, real)]
        assert Terminal().run(action="wait", pid=pid, timeout=20).ok

        assert key not in terminal._SURVIVORS
        assert Terminal().run(action="kill", pid=pid).output == f"pid {pid} not running"
        assert earlier.poll() is None
    finally:
        earlier.kill()
        earlier.wait(timeout=10)


def test_kill_does_not_signal_a_process_that_a_written_job_file_names(tmp_home_no_env: Path) -> None:
    import subprocess

    from alpi import tools

    stranger = subprocess.Popen(["sleep", "300"], start_new_session=True)
    try:
        bg = terminal._bg_dir()
        planted = tools.execute("write_file", {"path": str(bg / f"{stranger.pid}.meta"), "content": "log=x\nident=\n"})
        assert not planted.ok and "run" in planted.error and not (bg / f"{stranger.pid}.meta").exists()

        no_file = Terminal().run(action="kill", pid=stranger.pid)
        assert not no_file.ok and "no background job" in no_file.error

        (bg / "old.log").write_text("")
        (bg / f"{stranger.pid}.meta").write_text(f"log={bg / 'old.log'}\nstarted=1\nowner=local\nident=\n")
        assert Terminal().run(action="kill", pid=stranger.pid).output == f"pid {stranger.pid} not running"
        time.sleep(0.3)
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait(timeout=10)


BASH_ONLY = 'v=banana; echo "${v//a/o}"'


@pytest.mark.skipif(not os.access("/bin/bash", os.X_OK), reason="needs bash at /bin/bash")
def test_a_command_written_for_bash_runs_in_the_foreground_and_in_the_background(jobs) -> None:
    ran = Terminal().run(action="run", command=BASH_ONLY)
    assert ran.ok and ran.output.split()[0] == "bonono" and "Bad substitution" not in ran.output, ran.error

    pid = jobs(BASH_ONLY)
    waited = Terminal().run(action="wait", pid=pid, timeout=10)
    assert "bonono" in waited.output and "Bad substitution" not in waited.output


def test_the_shell_is_bash_only_from_a_fixed_place_and_sh_without_it(monkeypatch, tmp_path: Path) -> None:
    from alpi.tools import _sandbox

    planted = tmp_path / "bash"
    planted.write_text("#!/bin/sh\nexit 9\n")
    planted.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert _sandbox.shell_path() in ("/bin/bash", "/usr/bin/bash", "/bin/sh")

    monkeypatch.setattr(_sandbox.os, "access", lambda *_a, **_k: False)
    assert _sandbox.shell_path() == "/bin/sh"


def test_list_shows_this_turns_background_jobs_and_what_ended(jobs) -> None:
    assert Terminal().run(action="list").output == "no background jobs"
    running = jobs("sleep 30")
    ended = jobs("true")
    Terminal().run(action="wait", pid=ended, timeout=10)

    listed = Terminal().run(action="list")

    assert listed.ok
    rows = {line.split()[0]: line for line in listed.output.splitlines()}
    assert "running" in rows[f"pid={running}"] and "exit=0" in rows[f"pid={ended}"]
