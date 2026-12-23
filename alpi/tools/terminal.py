"""Terminal tool — run shell commands in foreground or background."""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from alpi.home import alpi_root, get_home
from alpi.tools import _state as tool_state_mod
from alpi.tools._approval import check as approval_check
from alpi.tools._sandbox import (
    SandboxUnavailable, member_root_paths, phase_write_rules, scoped_temp_dir, shell_path, wrap_command,
)
from alpi.tools.base import Tool, ToolResult

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[@-_]")
# Heartbeat for a blocking fg command (npm build): posts tool_state so the daemon idle-timeout sees a live producer.
_FG_HEARTBEAT_SECONDS = 15
_DRAIN_SECONDS = 3
_LIST_MAX = 50
_KILL_GRACE_SECONDS = 5
_OUTPUT_CAP_BYTES = 8000
_TIMEOUT_TAIL_BYTES = 8000
# A background child this process started, keyed by the job folder as well as the pid (one daemon serves several homes): only its parent can read its exit code, and until poll() reaps it a finished child still answers kill(pid, 0) as alive.
_LIVE: dict[tuple[str, int], subprocess.Popen] = {}
# What a job's shell left running when it ended, as (pid, identity): in memory only, so the job's own meta file cannot name a stranger's process.
_SURVIVORS: dict[tuple[str, int], list[tuple[int, str]]] = {}
_NOTE_LOCK = threading.Lock()


def _strip_ansi(s: str) -> str:
    return _ANSI_RE.sub("", s)

_SAFE_ENV_KEYS = (
    "PATH", "HOME", "USER", "LOGNAME", "SHELL",
    "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ",
    "PWD", "TMPDIR",
)


def _profile_env() -> tuple[dict[str, str], str]:
    try:
        from alpi import config as cfg_mod
        configured = dict(cfg_mod.load(get_home()).tools.terminal.env)
    except Exception:  # noqa: BLE001
        return {}, ""
    extra_path = configured.pop("PATH", "")
    return configured, extra_path


def _build_subprocess_env() -> dict[str, str]:
    from alpi.home import effective_profile_env
    from alpi.tools import _state
    parent = effective_profile_env(get_home())
    out: dict[str, str] = {}
    for key in _SAFE_ENV_KEYS:
        if key in parent:
            out[key] = parent[key]
    for key in parent:
        if key.startswith("LC_") and key not in out:
            out[key] = parent[key]
    # Intentional: an active skill's *declared* env reaches ad-hoc terminal so prose-mode skills (no scripts/run.py) can run their CLI steps; scoped to declared keys, not all secrets.
    skill_keys = () if _is_member() else tuple(_state.get_active_skills_env())
    for key in skill_keys:
        if key in parent and key not in out:
            out[key] = parent[key]
    # Owner settings: a member's fenced turn does not get them, and a skill's declared value wins over a same-named one.
    profile_env, extra_path = ({}, "") if _is_member() else _profile_env()
    out.update({key: value for key, value in profile_env.items() if key not in skill_keys})
    from alpi.core.execution_world import current as current_world
    host_world = current_world()
    # In the Docker world this env belongs to the host's docker CLI, whose helpers are found by PATH; the image gets PATH from the command prefix.
    if extra_path and (host_world is None or host_world.backend == "local"):
        out["PATH"] = f"{extra_path}{os.pathsep}{out['PATH']}" if out.get("PATH") else extra_path
    out["ALPI_HOME"] = str(get_home())
    # cli._agent_shell reads this.
    out["ALPI_AGENT_SHELL"] = "1"
    from alpi import authority
    out.update(authority.environ())
    from alpi.home import workspace_env
    ws = workspace_env(get_home())
    out.update(ws)
    if "ALPI_WORKSPACE" in ws:
        out["WORKSPACE"] = ws["ALPI_WORKSPACE"]
    from alpi.core.execution_world import current
    world = current()
    if (
        os.environ.get("ALPI_WORKGROUP_WRITE_SCOPE") is not None
        and sys.platform == "darwin"
        and (world is None or world.backend == "local")
    ):
        out["TMPDIR"] = str(scoped_temp_dir())
    return out


def _bg_dir() -> Path:
    root = get_home() / "run" / "bg"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _default_cwd() -> str:
    try:
        from alpi import config as cfg_mod
        cfg = cfg_mod.load(get_home())
        wp = cfg.workspace_path
        if wp is not None:
            return str(wp)
    except Exception:
        pass
    return os.getcwd()


_MEMBER_NO_SANDBOX = (
    "terminal is unavailable here to member devices, to peers without a tool policy and to chats with variables: their "
    "commands run only inside an OS "
    "sandbox that hides the whole alpi home and every other process, which only Linux bubblewrap "
    "provides outside Docker (the macOS sandbox cannot hide other processes' arguments and "
    "environment). An admin device can run it in a chat without variables."
)
_MEMBER_OUTSIDE_WORKSPACE = (
    "terminal is unavailable to member devices and peers without a tool policy for cwd {path}: with the "
    "Docker execution backend their commands run only inside the profile's workspace ({workspace}). "
    "Use a directory inside it, or run it from an admin device."
)
_MEMBER_INSIDE_HOME = (
    "terminal is unavailable to member devices and peers without a tool policy for {what} {path}: "
    "it is inside the alpi home or a credentials folder, or contains one, which their commands never "
    "see. Set the profile's workspace outside them, or run it from an admin device."
)


def _overlaps(path: Path, root: Path) -> bool:
    return path == root or root in path.parents or path in root.parents


def _is_member() -> bool:
    from alpi.tools._paths import private_areas_fenced
    return private_areas_fenced()


def _owner() -> str:
    from alpi.host.connection_context import current
    ctx = current()
    return f"{ctx.connection_id}:{ctx.device_id or ''}"


def _proc_start(stat: str) -> str | None:
    fields = stat.rpartition(")")[2].split()
    return f"proc:{fields[19]}" if len(fields) > 19 else None


def _process_identity(pid: int) -> str | None:
    try:
        return _proc_start(Path(f"/proc/{pid}/stat").read_text(encoding="utf-8"))
    except OSError:
        pass
    try:
        out = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out or None


def _sandbox_config() -> tuple[bool, bool]:
    try:
        from alpi import config as cfg_mod
        cfg = cfg_mod.load(get_home())
        return cfg.tools.terminal.sandbox, cfg.tools.terminal.allow_network
    except Exception:
        # Fail closed: unreadable config → sandbox required (wrap_command then raises, caller refuses).
        return True, False


def _docker_scoped_phase() -> bool:
    from alpi.runtime import is_docker
    return os.environ.get("ALPI_WORKGROUP_WRITE_SCOPE") is not None and is_docker()


def _resolve_popen_args(
    command: str,
    cwd: str | None = None,
    *,
    docker_container_name: str | None = None,
) -> list[str] | str:
    from alpi import authority
    from alpi.core.execution_world import current as current_world

    world = current_world()
    try:
        from alpi import config as cfg_mod
        cfg = cfg_mod.load(get_home())
        wp = cfg.workspace_path
    except Exception:
        wp = None
    if wp is None:
        wp = Path(_default_cwd())
    docker_scoped = _docker_scoped_phase()
    if docker_scoped:
        from alpi.tools._paths import dispatch_tool_denies
        if "terminal" in dispatch_tool_denies():
            raise SandboxUnavailable(
                "terminal is unavailable during scoped workgroup phases in Docker; "
                "use native file and search tools. Daemon gates still run"
            )
    unbounded: SandboxUnavailable | None = None
    try:
        write_rules = phase_write_rules(wp)
    except SandboxUnavailable as exc:
        if not docker_scoped:
            raise
        write_rules, unbounded = None, exc
    member_root = alpi_root().resolve() if _is_member() else None
    if member_root is not None:
        home_dir = Path(os.path.expanduser("~"))
        hidden = (*member_root_paths(alpi_root()), *(home_dir / d for d in (".ssh", ".aws", ".gnupg")))
        checked = [("workspace", wp), ("cwd", Path(cwd or _default_cwd()))]
        if world is not None and world.backend != "local":
            # The container mounts the workspace bound at turn start, which a config edit mid-turn does not move.
            checked.append(("workspace", world.context.workspace))
        for what, path in checked:
            for form in (path.absolute(), path.resolve()):
                if any(_overlaps(form, root) for root in hidden):
                    raise SandboxUnavailable(_MEMBER_INSIDE_HOME.format(what=what, path=path))
    if world is not None and world.backend != "local":
        if unbounded is not None:
            raise unbounded
        working = Path(cwd or _default_cwd()).resolve()
        fenced_root = world.context.workspace.resolve()
        if member_root is not None and working != fenced_root and fenced_root not in working.parents:
            raise SandboxUnavailable(_MEMBER_OUTSIDE_WORKSPACE.format(path=working, workspace=fenced_root))
        profile_env, extra_path = ({}, "") if member_root is not None else _profile_env()
        if extra_path:
            # The image has its own PATH; the forwarded host PATH may point at nothing inside it.
            command = f"PATH={shlex.quote(extra_path)}:\"$PATH\"; export PATH; {command}"
        return world.command(
            command, working,
            _SAFE_ENV_KEYS + ("ALPI_HOME", "ALPI_WORKSPACE", "WORKSPACE", authority.ENV) + tuple(sorted(profile_env)),
            container_name=docker_container_name, write_rules=write_rules,
            member=member_root is not None,
        )
    sandbox_enabled, allow_network = _sandbox_config()
    if unbounded is not None and (member_root is not None or sandbox_enabled):
        raise unbounded
    if member_root is not None:
        try:
            return wrap_command(
                command,
                workspace=wp,
                alpi_home=get_home(),
                allow_network=allow_network if sandbox_enabled else True,
                write_rules=write_rules,
                member_root=member_root,
            )
        except SandboxUnavailable as exc:
            raise SandboxUnavailable(_MEMBER_NO_SANDBOX) from exc
    # The supported Docker runtime has no OS sandbox: an opted-in phase owner's shell is unbounded there and only the gate audit attributes its writes.
    if not sandbox_enabled and (write_rules is None or docker_scoped):
        return command
    if not sandbox_enabled:
        allow_network = True
    return wrap_command(
        command,
        workspace=wp,
        alpi_home=get_home(),
        allow_network=allow_network,
        write_rules=write_rules,
    )


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _docker_container_name() -> str | None:
    from alpi.core.execution_world import current as current_world

    world = current_world()
    if world is None or world.backend != "docker":
        return None
    return f"alpi-{uuid.uuid4().hex}"


def _pinned(args: list[str] | str) -> list[str] | str:
    # The child's PATH carries the profile's tools.terminal.env; the launcher (sandbox-exec, bwrap, docker) is found with the daemon's.
    if isinstance(args, list) and args and "/" not in args[0]:
        resolved = shutil.which(args[0])
        if resolved is None:
            raise SandboxUnavailable(f"{args[0]} is not installed")
        return [resolved, *args[1:]]
    return args


def _remove_docker_container(container_name: str | None, env: dict[str, str]) -> None:
    if container_name is None or not re.fullmatch(r"alpi-[a-f0-9]{32}", container_name):
        return
    docker = shutil.which("docker")
    if docker is None:
        return
    try:
        subprocess.run(
            [docker, "rm", "-f", container_name],
            capture_output=True, timeout=10, env=env,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _record_detached_child(pid: int) -> None:
    from alpi.runs import record_current_child

    record_current_child(pid)


def _stamped(env: dict[str, str]) -> dict[str, str]:
    from alpi.runs import stamp_env

    return stamp_env(env)


def _kill_group_survivors(pgid: int) -> None:
    # Only for a child started with start_new_session=True, whose group id is its pid; a job left behind with `&` would write after the phase's gate audit.
    try:
        os.killpg(pgid, signal.SIGKILL)
    except OSError:
        pass


def _kill_process_group(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        group = os.getpgid(proc.pid)
        # Only when the child leads its own group: otherwise this is OUR group and the
        # signal would take the daemon down with it.
        os.killpg(group, signal.SIGKILL) if group == proc.pid else proc.kill()
    except (ProcessLookupError, PermissionError, OSError, AttributeError):
        proc.kill()
    try:
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def _text(captured: object) -> str:
    if isinstance(captured, bytes):
        return captured.decode("utf-8", errors="replace")
    return captured if isinstance(captured, str) else ""


def _captured(child: subprocess.Popen, expired: subprocess.TimeoutExpired) -> tuple[str, str]:
    # With the group dead the pipes close and communicate() returns what was buffered; a grandchild that left the session can still hold them, so the wait is bounded and falls back to what the timeout itself carried.
    try:
        stdout, stderr = child.communicate(timeout=_DRAIN_SECONDS)
        return _text(stdout), _text(stderr)
    except subprocess.TimeoutExpired as late:
        expired = late
    except (OSError, ValueError):
        pass
    return _text(expired.stdout), _text(expired.stderr)


@contextlib.contextmanager
def _heartbeat(verb: str):
    # Capture here: _state's ContextVar doesn't propagate to the heartbeat thread, so it calls emit_cb directly.
    emit_cb = tool_state_mod.get_emit()
    stop_beat = threading.Event()
    beat_thread: threading.Thread | None = None
    if emit_cb is not None:
        def _beat() -> None:
            elapsed = 0
            while not stop_beat.wait(_FG_HEARTBEAT_SECONDS):
                elapsed += _FG_HEARTBEAT_SECONDS
                try:
                    emit_cb(f"{verb}… {elapsed}s", False)
                except Exception:  # noqa: BLE001
                    return
        beat_thread = threading.Thread(target=_beat, daemon=True)
        beat_thread.start()
    try:
        yield
    finally:
        stop_beat.set()
        if beat_thread is not None:
            beat_thread.join(timeout=1)


def _signal_job(pid: int, sig: int) -> None:
    # Only for a pid the caller has proved is the job's (a live leader of matching identity, or a child this process has not reaped): either one holds the group id, so the group is the job's too.
    try:
        leads = os.getpgid(pid) == pid
    except ProcessLookupError:
        leads = True
    except AttributeError:
        leads = False
    try:
        if leads and pid != os.getpgrp():
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _group_exists(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except (OSError, AttributeError):
        return False
    return True


def _zombie(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rpartition(")")[2].split()[0] == "Z"
    except (OSError, IndexError):
        pass
    if sys.platform == "darwin":
        # macOS answers kill(pid, 0) for a zombie but no longer finds its group: the pair tells one apart without forking `ps` on every poll.
        try:
            os.getpgid(pid)
        except ProcessLookupError:
            return _pid_alive(pid)
        except OSError:
            pass
        return False
    try:
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return state.strip().startswith("Z")


def _group_members(pgid: int) -> list[int]:
    found: list[int] = []
    proc_dir = Path("/proc")
    if (proc_dir / "self" / "stat").is_file():
        for entry in proc_dir.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                fields = (entry / "stat").read_text(encoding="utf-8").rpartition(")")[2].split()
            except OSError:
                continue
            if len(fields) > 2 and fields[0] != "Z" and fields[2] == str(pgid):
                found.append(int(entry.name))
        return found
    try:
        listed = subprocess.run(
            ["ps", "-axo", "pid=,pgid=,stat="], capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return found
    for line in listed.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[1] == str(pgid) and not fields[2].startswith("Z") and fields[0].isdigit():
            found.append(int(fields[0]))
    return found


def _keep_survivors(folder: str, pid: int) -> None:
    # Called the moment this process reaps the leader: while a member lives the group keeps its id, so what carries it now is the job's.
    key = (folder, pid)
    _SURVIVORS.pop(key, None)
    if os.name != "posix":
        return
    try:
        # In the group again after its identity was read: the pair pins the process, a pid alone could have changed hands in between.
        kept = [
            (member, ident) for member in _group_members(pid)
            if member != pid and (ident := _process_identity(member)) and _in_group(member, pid)
        ]
    except Exception:  # noqa: BLE001
        # Bookkeeping about what a finished job left behind must never fail the call that noticed it had finished.
        return
    if kept:
        _SURVIVORS[key] = kept


def _still(member: int, ident: str) -> bool:
    return _pid_alive(member) and not _zombie(member) and _process_identity(member) == ident


def _in_group(member: int, pgid: int) -> bool:
    try:
        return os.getpgid(member) == pgid
    except OSError:
        return False


def _left_running(folder: str, pid: int) -> list[tuple[int, str]]:
    key = (folder, pid)
    alive = [(member, ident) for member, ident in _SURVIVORS.get(key, []) if _still(member, ident)]
    anchors = [member for member, _ in alive if _in_group(member, pid)]
    if anchors:
        # A recorded member still in the group proves the group id is still the job's, so what joined it since (a server its launcher started late) is the job's too.
        known = {member for member, _ in alive}
        try:
            joined = [m for m in _group_members(pid) if m != pid and m not in known]
        except Exception:  # noqa: BLE001
            joined = []
        if joined and any(_in_group(member, pid) and _pid_alive(member) for member in anchors):
            alive += [
                (member, ident) for member in joined if (ident := _process_identity(member)) and _in_group(member, pid)
            ]
    if alive:
        _SURVIVORS[key] = alive
    else:
        _SURVIVORS.pop(key, None)
    return alive


def _left_line(pid: int, left: list[tuple[int, str]]) -> str:
    pids = ", ".join(str(member) for member, _ in left)
    return (
        f"its shell has ended, but {len(left)} process{'' if len(left) == 1 else 'es'} it started "
        f"{'is' if len(left) == 1 else 'are'} still running (pid {pids}); action='kill' with pid={pid} stops "
        f"{'it' if len(left) == 1 else 'them'}"
    )


def _note(meta_path: Path, key: str, value: object) -> None:
    # Replaced whole, and one writer at a time: a reader that met a half-written meta would take the job for a stranger's pid, and two writers would drop each other's key.
    scratch = meta_path.with_name(f"{meta_path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with _NOTE_LOCK:
        try:
            lines = [line for line in meta_path.read_text().splitlines() if not line.startswith(f"{key}=")]
            scratch.write_text("\n".join([*lines, f"{key}={value}"]) + "\n")
            os.replace(scratch, meta_path)
        except OSError:
            scratch.unlink(missing_ok=True)


def _reap_finished() -> None:
    # A job nobody waits for would stay a zombie, and its entry would later vouch for whoever inherits the pid.
    for (folder, pid), proc in list(_LIVE.items()):
        code = proc.poll()
        if code is not None:
            _keep_survivors(folder, pid)
            _LIVE.pop((folder, pid), None)
            _note(Path(folder) / f"{pid}.meta", "exit", code)


def _tail(text: str, limit: int) -> str:
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= limit:
        return text
    return f"[{len(raw) - limit} earlier bytes not shown]\n" + raw[-limit:].decode("utf-8", errors="replace")


def _record_terminal_run(
    *, outcome: str, at: float, elapsed: float,
    exit_code: int | None = None, timeout_reason: str | None = None,
    pid: int | None = None, output_tail: str | None = None,
) -> None:
    # Never persist the command (secrets in args); output_tail is the redacted output.
    try:
        from alpi import run_ledger
        from alpi.core.execution_world import current as current_world
        from alpi.home import get_home, profile_name
        sandbox_enabled, _ = _sandbox_config()
        home = get_home()
        run_ledger.record(
            home, kind="terminal", outcome=outcome, elapsed_s=elapsed, at=at,
            profile=profile_name(home),
            workgroup_id=os.environ.get("ALPI_WORKGROUP_DISPATCH") or None,
            backend=(
                current_world().backend if current_world() is not None
                else "sandbox" if sandbox_enabled else "local"
            ),
            exit_code=exit_code, timeout_reason=timeout_reason, pid=pid,
            output_tail=output_tail,
        )
    except Exception:  # noqa: BLE001
        pass


PIPELINE_RUN_TIMEOUT_SECONDS = 900
DEFAULT_RUN_TIMEOUT_SECONDS = 120


def default_run_timeout() -> int:
    # A bootstrap's cold `npm ci` under a full fleet outlives 120 s; the soft turn budget still bounds the turn.
    return PIPELINE_RUN_TIMEOUT_SECONDS if os.environ.get("ALPI_WORKGROUP_PIPELINE") == "1" else DEFAULT_RUN_TIMEOUT_SECONDS


class Terminal(Tool):
    call_timeout_exempt = True
    name = "terminal"
    description = (
        "Run shell commands. cwd defaults to your workspace.\n"
        "\n"
        "  action=run         blocks up to `timeout` seconds (default)\n"
        "  action=background  spawns detached, returns a pid\n"
        "  action=wait        blocks until that pid ends, returns new "
        "output and exit code; never poll status\n"
        "  action=status|output|kill  manage a background pid; action=list shows your background jobs\n"
        "\n"
        "Do NOT use `cat/head/tail/less` to read files — use `read_file`.\n"
        "Do NOT use `echo >` or `tee` to write files — use `write_file`.\n"
        "Do NOT use `sed/awk` to edit files — use `edit_file`.\n"
        "Do NOT use `grep/rg` to search file contents — use `search` "
        "(target='content').\n"
        "Do NOT use `find/fd` to locate files — use `search` "
        "(target='files').\n"
        "Do NOT use `ls` to list directories — use `search` "
        "(target='files') with pattern='*'.\n"
        "Do NOT use `curl/wget` for HTTP — use `web_fetch`/`web_search`/"
        "`web_extract`.\n"
        "Do NOT touch memory files (USER.md/MEMORY.md/AGENT.md) — "
        "use `memory`.\n"
        "Do NOT give a command its multi-line text through a heredoc — "
        "`write_file` it under the repo's git dir (absolute path, e.g. "
        "`<repo>/.git/ALPI_MSG`, never tracked) and pass that file "
        "(`git commit -F`, `gh pr create --body-file`); to create a file, "
        "`write_file` it directly. A command the approval gate cannot read "
        "is refused where nobody can approve it.\n"
        "\n"
        "Stay inside the workspace for exploratory shell work. If the user "
        "explicitly gives you a shell command with an absolute path or `~`, "
        "run that literal command instead of refusing in prose; the approval "
        "gate and OS sandbox decide whether it may execute."
    )
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["run", "background", "wait", "status", "output", "kill", "list"],
                "default": "run",
            },
            "command": {"type": "string", "description": "Shell command (run/background)."},
            "timeout": {"type": "integer", "description": "Seconds (run/wait). Defaults to 120, or 900 inside a pipeline turn where a cold `npm ci` must finish.", "default": 120},
            "cwd": {"type": "string", "description": "Working directory (absolute)."},
            "pid": {"type": "integer", "description": "PID of a background job."},
            "offset": {"type": "integer", "description": "output: start at this byte."},
        },
    }

    def run(
        self,
        action: str = "run",
        command: str | None = None,
        timeout: int | None = None,
        cwd: str | None = None,
        pid: int | None = None,
        offset: int | None = None,
    ) -> ToolResult:
        if action == "run":
            return self._run_fg(command or "", timeout or default_run_timeout(), cwd)
        if action == "background":
            return self._run_bg(command or "", cwd)
        if action == "list":
            return self._list()
        if action in ("wait", "status", "output", "kill"):
            if pid is None:
                return ToolResult(ok=False, output="", error=f"{action}: pid is required")
            # kill(-1) is every process of the user and kill(0) this process's own group; 1 is init.
            if pid <= 1:
                return ToolResult(ok=False, output="", error=f"{action}: {pid} is not the pid of a background job")
            if action == "wait":
                return self._wait(pid, timeout or default_run_timeout())
            if action == "output":
                return self._output(pid, offset)
            return getattr(self, f"_{action}")(pid)
        return ToolResult(ok=False, output="", error=f"unknown action: {action}")

    def _run_fg(self, command: str, timeout: int, cwd: str | None) -> ToolResult:
        if not command:
            return ToolResult(ok=False, output="", error="command is required")
        if timeout < 1:
            return ToolResult(ok=False, output="", error="timeout must be at least 1 second")
        effective_cwd = cwd or _default_cwd()
        docker_container_name = _docker_container_name()
        fenced_args = None
        if _is_member():
            try:
                fenced_args = _resolve_popen_args(
                    command, effective_cwd, docker_container_name=docker_container_name,
                )
            except (SandboxUnavailable, RuntimeError) as e:
                return ToolResult(ok=False, output="", error=str(e))
        decision = approval_check(command, cwd=effective_cwd)
        if not decision.allowed:
            return ToolResult(
                ok=False, output="",
                error=f"refused ({decision.severity.value}): {decision.reason}",
            )
        try:
            popen_args = _pinned(fenced_args if fenced_args is not None else _resolve_popen_args(
                command, effective_cwd, docker_container_name=docker_container_name,
            ))
        except (SandboxUnavailable, RuntimeError) as e:
            return ToolResult(ok=False, output="", error=str(e))
        use_shell = isinstance(popen_args, str)
        _started = time.time()
        subprocess_env = _build_subprocess_env()
        process_completed = False
        child: subprocess.Popen | None = None
        with _heartbeat("running"):
            try:
                # Its own session: the timeout can reach what the shell spawned, and Ctrl+C in the terminal cannot, so every exceptional exit below does the killing itself.
                child = subprocess.Popen(
                    popen_args, shell=use_shell, executable=shell_path() if use_shell else None, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    cwd=effective_cwd, env=_stamped(subprocess_env), start_new_session=True,
                )
                _record_detached_child(child.pid)
                stdout, stderr = child.communicate(timeout=timeout)
                if _docker_scoped_phase():
                    _kill_group_survivors(child.pid)
                proc = subprocess.CompletedProcess(
                    popen_args, child.returncode, stdout=stdout, stderr=stderr,
                )
                process_completed = True
            except subprocess.TimeoutExpired as expired:
                _kill_process_group(child)
                stdout, stderr = _captured(child, expired)
                # The end is what explains a hang: cut here, from the front.
                printed = _tail(_strip_ansi(stdout), _TIMEOUT_TAIL_BYTES)
                if stderr:
                    printed += "\n[stderr]\n" + _tail(_strip_ansi(stderr), _TIMEOUT_TAIL_BYTES)
                hint = (
                    "" if docker_container_name is not None or _docker_scoped_phase()
                    else " For a long command use action='background', then action='wait'."
                )
                _record_terminal_run(
                    outcome="timeout", at=_started, elapsed=time.time() - _started,
                    timeout_reason=f"timeout_{timeout}s", output_tail=printed,
                )
                return ToolResult(
                    ok=False, error=f"Timed out after {timeout}s",
                    output=f"{printed}\n[stopped: still running after {timeout}s. What it printed until then is above.{hint}]",
                )
            except BaseException:
                _kill_process_group(child)
                raise
            finally:
                if docker_container_name is not None:
                    if not process_completed:
                        _remove_docker_container(docker_container_name, subprocess_env)
        output = _strip_ansi(proc.stdout)
        if proc.stderr:
            output += "\n[stderr]\n" + _strip_ansi(proc.stderr)
        output += f"\n[exit {proc.returncode}]"
        _elapsed = time.time() - _started
        if proc.returncode == 0:
            _record_terminal_run(
                outcome="ok", at=_started,
                elapsed=_elapsed, exit_code=0, output_tail=output,
            )
            return ToolResult(ok=True, output=output)
        stderr_first = (_strip_ansi(proc.stderr).strip().splitlines() or [""])[0]
        short_err = stderr_first or f"command failed (exit {proc.returncode})"
        _record_terminal_run(
            outcome="error", at=_started,
            elapsed=_elapsed, exit_code=proc.returncode, output_tail=output,
        )
        return ToolResult(ok=False, output=output, error=short_err)

    def _run_bg(self, command: str, cwd: str | None) -> ToolResult:
        if not command:
            return ToolResult(ok=False, output="", error="command is required")
        from alpi.core.execution_world import current as current_world

        world = current_world()
        if world is not None and world.backend == "docker":
            return ToolResult(
                ok=False, output="",
                error="background commands are unavailable in the ephemeral Docker execution world",
            )
        if _docker_scoped_phase():
            return ToolResult(
                ok=False, output="",
                error=(
                    "background commands are unavailable during scoped workgroup phases in Docker: "
                    "a job that outlives the phase would write after its gate audit"
                ),
            )
        effective_cwd = cwd or _default_cwd()
        fenced_args = None
        if _is_member():
            try:
                fenced_args = _resolve_popen_args(command, effective_cwd)
            except SandboxUnavailable as e:
                return ToolResult(ok=False, output="", error=str(e))
        decision = approval_check(command, cwd=effective_cwd)
        if not decision.allowed:
            return ToolResult(
                ok=False, output="",
                error=f"refused ({decision.severity.value}): {decision.reason}",
            )
        try:
            popen_args = _pinned(fenced_args if fenced_args is not None else _resolve_popen_args(command, effective_cwd))
        except SandboxUnavailable as e:
            return ToolResult(ok=False, output="", error=str(e))
        # After every refusal: a call that starts nothing must spawn nothing, and reaping lists what a finished job left behind.
        _reap_finished()
        use_shell = isinstance(popen_args, str)
        log = tempfile.NamedTemporaryFile(
            prefix="alpi-bg-", suffix=".log", dir=_bg_dir(), delete=False,
        )
        log.close()
        # Popen dups the fd at spawn — closing our handle after is safe.
        with open(log.name, "ab") as out_fh:
            proc = subprocess.Popen(
                popen_args, shell=use_shell, executable=shell_path() if use_shell else None, cwd=effective_cwd, stdin=subprocess.DEVNULL,
                stdout=out_fh, stderr=subprocess.STDOUT,
                start_new_session=True, env=_stamped(_build_subprocess_env()),
            )
        _record_detached_child(proc.pid)
        registry = _bg_dir() / f"{proc.pid}.meta"
        registry.write_text(
            f"log={log.name}\nstarted={int(time.time())}\nowner={_owner()}\n"
            f"ident={_process_identity(proc.pid) or ''}\n"
        )
        # After the meta exists: a sweep that reaped a job with no meta yet would have nowhere to leave its exit code.
        _SURVIVORS.pop((str(_bg_dir()), proc.pid), None)
        _LIVE[(str(_bg_dir()), proc.pid)] = proc
        _record_terminal_run(
            outcome="ok", at=time.time(), elapsed=0.0, pid=proc.pid,
        )
        return ToolResult(ok=True, output=(
            f"started pid={proc.pid}\nlog={log.name}\n"
            f"Use terminal(action='wait', pid={proc.pid}) to block until it ends; "
            "action='output' reads its log, action='kill' stops it."
        ))

    def _meta(self, pid: int) -> dict[str, str]:
        path = _bg_dir() / f"{pid}.meta"
        if not path.exists():
            return {}
        out: dict[str, str] = {}
        for line in path.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k] = v
        if _is_member() and out.get("owner") != _owner():
            return {}
        return out

    def _same_process(self, pid: int, meta: dict[str, str]) -> bool:
        # A meta with no identity names no process: it may be a file someone wrote for a stranger's pid.
        ident = meta.get("ident")
        return bool(ident) and _process_identity(pid) == ident

    def _exit_code(self, pid: int, meta: dict[str, str]) -> int | None:
        key = (str(_bg_dir()), pid)
        proc = _LIVE.get(key)
        if proc is not None:
            code = proc.poll()
            if code is None:
                return None
            _keep_survivors(*key)
            _LIVE.pop(key, None)
            meta["exit"] = str(code)
            _note(_bg_dir() / f"{pid}.meta", "exit", code)
        if "exit" not in meta:
            # The sweep of another turn may have reaped the job and written its code after this call read the meta.
            meta.update({k: v for k, v in self._meta(pid).items() if k == "exit"})
        try:
            return int(meta["exit"])
        except (KeyError, ValueError):
            return None

    def _running(self, pid: int, meta: dict[str, str]) -> bool:
        if (str(_bg_dir()), pid) in _LIVE:
            return self._exit_code(pid, meta) is None
        if "exit" in meta:
            return False
        # Another process started it and may never reap it: a zombie is an ended job.
        return _pid_alive(pid) and not _zombie(pid) and self._same_process(pid, meta)

    def _log(self, meta: dict[str, str]) -> Path | None:
        # The meta is a file the agent's own tools can write: a `log=` that points outside the job folder would turn `output` into a way round the file denylist.
        try:
            log = Path(meta.get("log", "")).resolve()
            return log if log.is_file() and log.parent == _bg_dir().resolve() else None
        except OSError:
            return None

    def _read_log(self, log: Path, start: int | None) -> tuple[str, int, int]:
        size = log.stat().st_size
        if start is None:
            first = max(0, size - _OUTPUT_CAP_BYTES)
            last = size
        else:
            first = min(max(0, start), size)
            last = min(size, first + _OUTPUT_CAP_BYTES)
        with log.open("rb") as handle:
            handle.seek(first)
            data = handle.read(last - first)
        return _strip_ansi(data.decode("utf-8", errors="replace")), first, last

    def _list(self) -> ToolResult:
        rows: list[str] = []
        try:
            metas = sorted(_bg_dir().glob("*.meta"), key=lambda path: path.stat().st_mtime, reverse=True)
        except OSError:
            metas = []
        for path in metas[:_LIST_MAX]:
            if not path.stem.isdigit():
                continue
            pid = int(path.stem)
            meta = self._meta(pid)
            if not meta:
                continue
            alive = self._running(pid, meta)
            code = None if alive else self._exit_code(pid, meta)
            started = int(meta.get("started", "0") or 0)
            elapsed = int(time.time()) - started if started else 0
            state = "running" if alive else ("ended" if code is None else f"exit={code}")
            left = [] if alive else _left_running(str(_bg_dir()), pid)
            rows.append(f"pid={pid} {state} elapsed={elapsed}s" + (f" ({len(left)} left running)" if left else ""))
        return ToolResult(ok=True, output="\n".join(rows) if rows else "no background jobs")

    def _status(self, pid: int) -> ToolResult:
        meta = self._meta(pid)
        if not meta:
            return ToolResult(ok=False, output="", error=f"no background job with pid {pid}")
        alive = self._running(pid, meta)
        code = None if alive else self._exit_code(pid, meta)
        started = int(meta.get("started", "0"))
        elapsed = int(time.time()) - started if started else 0
        left = [] if alive else _left_running(str(_bg_dir()), pid)
        return ToolResult(ok=True, output=(
            f"pid={pid} running={alive}{'' if code is None else f' exit={code}'} elapsed={elapsed}s\n"
            f"log={meta.get('log', '')}" + (f"\n{_left_line(pid, left)}" if left else "")
        ))

    def _wait(self, pid: int, timeout: int) -> ToolResult:
        meta = self._meta(pid)
        log = self._log(meta)
        if log is None:
            return ToolResult(ok=False, output="", error=f"no background job with pid {pid}")
        if timeout < 1:
            return ToolResult(ok=False, output="", error="timeout must be at least 1 second")
        started_wait = time.monotonic()
        deadline = started_wait + timeout
        owned = _LIVE.get((str(_bg_dir()), pid))
        with _heartbeat("waiting"):
            # Identity is settled once, by _running; the loop only asks whether that process is still there.
            alive = self._running(pid, meta)
            while alive and time.monotonic() < deadline and not tool_state_mod.is_interrupted():
                if owned is not None:
                    try:
                        owned.wait(timeout=0.2)
                    except subprocess.TimeoutExpired:
                        continue
                    # At once: what the group holds is only provably the job's at the moment its leader is reaped.
                    self._exit_code(pid, meta)
                    alive = False
                else:
                    time.sleep(0.5)
                    alive = _pid_alive(pid) and not _zombie(pid)
        alive = alive and self._running(pid, meta)
        waited = int(time.monotonic() - started_wait)
        try:
            cursor = max(0, int(meta.get("cursor", "0")))
        except ValueError:
            cursor = 0
        try:
            size = log.stat().st_size
            cursor = min(cursor, size)
            skipped = max(0, size - cursor - _OUTPUT_CAP_BYTES)
            text, _first, last = self._read_log(log, cursor + skipped)
        except OSError:
            return ToolResult(ok=False, output="", error=f"no log for pid {pid}")
        _note(_bg_dir() / f"{pid}.meta", "cursor", last)
        code = None if alive else self._exit_code(pid, meta)
        if alive:
            head = f"pid={pid} still running after waiting {waited}s"
        elif code is None:
            head = f"pid={pid} ended"
        elif code < 0:
            head = f"pid={pid} ended by signal {-code}"
        else:
            head = f"pid={pid} ended exit={code}"
        parts = [head]
        left = [] if alive else _left_running(str(_bg_dir()), pid)
        if left:
            parts.append(_left_line(pid, left))
        if skipped:
            parts.append(f"[{skipped} earlier bytes not shown: action='output', offset={cursor}]")
        parts.append(text.rstrip("\n") or "(no new output)")
        parts.append(f"[next offset={last}]")
        output = "\n".join(parts)
        if code not in (None, 0):
            return ToolResult(ok=False, output=output, error=head)
        return ToolResult(ok=True, output=output)

    def _output(self, pid: int, offset: int | None = None) -> ToolResult:
        log = self._log(self._meta(pid))
        if log is None:
            return ToolResult(ok=False, output="", error=f"no log for pid {pid}")
        data, first, last = self._read_log(log, offset)
        if offset is None:
            if first > 0:
                data = "…\n" + data
            return ToolResult(ok=True, output=data or "(no output yet)")
        size = log.stat().st_size
        more = f"; {size - last} more bytes" if size > last else ""
        return ToolResult(ok=True, output=f"{data.rstrip(chr(10)) or '(no output from this offset)'}\n[next offset={last}{more}]")

    def _kill(self, pid: int) -> ToolResult:
        meta = self._meta(pid)
        if not meta:
            return ToolResult(ok=False, output="", error=f"no background job with pid {pid}: `kill` stops only jobs this tool started with action=background; stop any other process with a shell `kill <pid>`")
        # A group is signalled only on proof that its leader is this job: still running, and either this process's own child or of matching identity. A leader that has ended proves nothing, its id may be anyone's by now.
        if not self._running(pid, meta):
            self._exit_code(pid, meta)
            left = _left_running(str(_bg_dir()), pid)
            if not left:
                return ToolResult(ok=True, output=f"pid {pid} not running")
            return self._stop_left(pid, left)
        owned = _LIVE.get((str(_bg_dir()), pid))

        def _over() -> bool:
            if owned is not None:
                return owned.poll() is not None and not _group_exists(pid)
            # Someone else's child stays a zombie until its parent reaps it, and a zombie keeps the group id alive: past that this process cannot see.
            return _zombie(pid) if _pid_alive(pid) else not _group_exists(pid)

        _signal_job(pid, signal.SIGTERM)
        deadline = time.monotonic() + _KILL_GRACE_SECONDS
        while not _over() and time.monotonic() < deadline:
            time.sleep(0.1)
        forced = not _over()
        # From the first signal on, what is left of the group has kept its id taken, so it is still the job's.
        if forced or _group_exists(pid):
            _signal_job(pid, signal.SIGKILL)
            deadline = time.monotonic() + _KILL_GRACE_SECONDS
            while not _over() and time.monotonic() < deadline:
                time.sleep(0.1)
        self._exit_code(pid, meta)
        if not _over():
            return ToolResult(ok=False, output="", error=f"pid {pid} is still running after SIGKILL")
        how = "SIGKILL after it ignored SIGTERM" if forced else "SIGTERM"
        return ToolResult(ok=True, output=f"stopped pid {pid} and its process group ({how})")

    def _stop_left(self, pid: int, left: list[tuple[int, str]]) -> ToolResult:
        # The leader is gone, so its id proves nothing: each process is signalled by its own pid, and only while it is still the one that was recorded.
        folder = str(_bg_dir())
        stopped: list[int] = []
        for sig in (signal.SIGTERM, signal.SIGKILL):
            targets = _left_running(folder, pid)
            for member, ident in targets:
                if _process_identity(member) != ident:
                    continue
                stopped.append(member)
                try:
                    # A member still in the group proves the group is the job's at this instant: signalling it reaches what was started since the listing.
                    if _in_group(member, pid):
                        os.killpg(pid, sig)
                    os.kill(member, sig)
                except OSError:
                    pass
            deadline = time.monotonic() + _KILL_GRACE_SECONDS
            while any(_pid_alive(m) and not _zombie(m) for m, _ in targets) and time.monotonic() < deadline:
                time.sleep(0.1)
            if not _left_running(folder, pid):
                how = "SIGTERM" if sig == signal.SIGTERM else "SIGKILL after SIGTERM was ignored"
                listed = ", ".join(map(str, dict.fromkeys(stopped)))
                return ToolResult(ok=True, output=f"pid {pid} had ended; stopped what it left running (pid {listed}) with {how}")
        still = ", ".join(str(member) for member, _ in _left_running(folder, pid))
        return ToolResult(ok=False, output="", error=f"pid {still} still running after SIGKILL")


TOOL = Terminal
