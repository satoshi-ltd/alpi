"""Schedule daemon — polls ``jobs.json`` every TICK_SECONDS, fires due jobs."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from croniter import croniter

from alpi.scheduler import jobs_store

log = logging.getLogger("alpi.schedule")


@dataclass
class JobOutcome:
    # `delivered_to`: "" (silent) | "alpi" (native auto-notify) | "external" (agent notified itself). `silent`: True only when ok AND no user-facing output. Contract referenced by host event consumers — see docs/ARCHITECTURE.md.
    ok: bool
    message: str
    reply: str = ""
    delivered_to: str = ""
    silent: bool = False
    exit_code: int | None = None
    timeout_reason: str | None = None
    run_id: str | None = None
    last_tool: str | None = None
    tool_count: int | None = None
    # llm_errors class of the failure that ended the run, when the engine reported one; feeds the provider pause.
    provider_code: str = ""
    # True when a model turn ran inside a `no_agent` job (its `then` prompt), so the run feeds the provider pause.
    model_turn: bool = False
    # True when the fire ran nothing because a request of the job waits for the owner: no provider outcome, no ledger row.
    skipped: bool = False

    def __iter__(self):
        # Back-compat tuple unpack `ok, msg, reply = run_job(...)`.
        yield self.ok
        yield self.message
        yield self.reply


@dataclass
class ParsedEvents:
    notified_natively: bool
    reply: str
    agent_messages: list[dict]
    # Presence is tracked apart from the text: the engine builds it from str(exc), which can be empty.
    errored: bool = False
    error: str = ""
    error_detail: str = ""
    error_code: str = ""


# How often to wake up and check for due jobs. 30s is fine-grained enough
# for "every minute" expressions while keeping CPU ~0.
TICK_SECONDS = 30

DEFAULT_RUN_TIMEOUT_SECONDS = 900
MIN_RUN_TIMEOUT_SECONDS = 30
# One fire holds its profile's serial tick, so a day is the longest a run may keep every other job of the profile waiting.
MAX_RUN_TIMEOUT_SECONDS = 86400


class InvalidTimeout(ValueError):
    pass


def parse_run_timeout(raw: object) -> int:
    if raw is None:
        return DEFAULT_RUN_TIMEOUT_SECONDS
    secs: int | None = None
    if isinstance(raw, int) and not isinstance(raw, bool):
        secs = raw
    elif isinstance(raw, float) and math.isfinite(raw) and raw.is_integer():
        secs = int(raw)
    elif isinstance(raw, str) and re.fullmatch(r"[0-9]{1,6}", raw.strip()):
        secs = int(raw.strip())
    if secs is None or not MIN_RUN_TIMEOUT_SECONDS <= secs <= MAX_RUN_TIMEOUT_SECONDS:
        raise InvalidTimeout(
            f"'timeout' must be a whole number of seconds between {MIN_RUN_TIMEOUT_SECONDS} "
            f"and {MAX_RUN_TIMEOUT_SECONDS}, got {repr(raw)[:80]}"
        )
    return secs


def job_run_timeout(job: dict) -> int:
    return parse_run_timeout(job.get("timeout"))


def describe_run_timeout(job: dict) -> dict:
    try:
        return {"run_timeout": job_run_timeout(job)}
    except InvalidTimeout as e:
        return {"run_timeout": None, "timeout_error": str(e)}


class InvalidZone(ValueError):
    pass


def parse_tz(raw: object) -> str:
    from zoneinfo import ZoneInfo

    name = raw.strip() if isinstance(raw, str) else ""
    try:
        if not name or len(name) > 64:
            raise ValueError(name)
        ZoneInfo(name)
    except Exception:  # noqa: BLE001
        raise InvalidZone(
            f"'tz' must be an IANA time zone such as 'Europe/Madrid' or 'UTC', got {repr(raw)[:80]}"
        ) from None
    return name


def job_zone(job: dict):
    from zoneinfo import ZoneInfo

    raw = job.get("tz")
    return None if raw is None else ZoneInfo(parse_tz(raw))


def clears_tz(raw: object) -> bool:
    return raw is None or (isinstance(raw, str) and raw.strip().lower() in ("", "local"))


def set_job_tz(home: Path, job_id: str, raw: object) -> str | None:
    tz = None if clears_tz(raw) else parse_tz(raw)

    def _set(jobs: list[dict]) -> list[dict]:
        for job in jobs:
            if job.get("id") == job_id:
                if tz is None:
                    job.pop("tz", None)
                else:
                    job["tz"] = tz
                return jobs
        raise KeyError(job_id)

    jobs_store.update(home, _set)
    return tz


def describe_tz(job: dict) -> dict:
    try:
        job_zone(job)
    except InvalidZone as e:
        return {"tz_error": str(e)}
    return {}


def soft_turn_budget(secs: int) -> int | None:
    reserve = max(60, secs // 10)
    soft = secs - reserve
    return soft if soft >= 60 else None


def jobs_path(home: Path) -> Path:
    return home / "schedule" / "jobs.json"


def pid_path(home: Path) -> Path:
    return home / "schedule" / "scheduler.pid"


def _sessions_dir(home: Path) -> Path:
    return home / "sessions"



def _load_jobs(home: Path) -> list[dict]:
    return jobs_store.read(home)


def _job_notifies(job: dict) -> bool:
    return bool(job.get("notify"))


def _save_jobs(home: Path, jobs: list[dict]) -> None:
    jobs_store.update(home, lambda _old: jobs)



def _now() -> datetime:
    return datetime.now().astimezone()


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _cron_anchor(job: dict, now: datetime) -> datetime | None:
    at = _parse_iso(job.get("last_run_at")) or _parse_iso(job.get("first_seen_at"))
    if at is None:
        return None
    at = at.astimezone(now.tzinfo) if at.tzinfo else at.replace(tzinfo=now.tzinfo)
    zone = job_zone(job)
    return at.astimezone(zone) if zone else at


def _cron_next(job: dict, anchor: datetime, now: datetime) -> datetime:
    zone = job_zone(job)
    expr = job.get("expression", "")
    nxt = croniter(expr, anchor.astimezone(zone) if zone else anchor).get_next(datetime)
    # When clocks go back an hour repeats: a job pinned to an hour runs on its first pass only; one with `*` in the hour field follows elapsed time.
    if zone and nxt.fold and "*" not in (expr.split() + ["", ""])[1] and nxt.utcoffset() != nxt.replace(fold=0).utcoffset():
        nxt = croniter(expr, nxt).get_next(datetime)
    return nxt.replace(tzinfo=zone or now.tzinfo) if nxt.tzinfo is None else nxt


def _needs_first_seen(job: dict) -> bool:
    return (
        job.get("kind", "cron") == "cron"
        and bool(job.get("id"))
        and not job.get("paused")
        and _parse_iso(job.get("last_run_at")) is None
        and _parse_iso(job.get("first_seen_at")) is None
    )


def is_due(job: dict, now: datetime | None = None, home: Path | None = None) -> bool:
    """True if the job should run right now."""
    # Paused jobs never auto-fire from the tick. ``fire_by_id`` still
    # runs them — pause is a "stop the schedule" knob, not "delete".
    if job.get("paused"):
        return False
    now = now or _now()
    kind = job.get("kind", "cron")
    last = _parse_iso(job.get("last_run_at"))

    if kind == "cron":
        expr = job.get("expression", "")
        if not expr:
            return False
        try:
            croniter(expr)
        except Exception as e:  # noqa: BLE001
            log.warning("bad cron expression for %s: %s", job.get("id"), e)
            return False
        try:
            anchor = _cron_anchor(job, now)
            return anchor is not None and _cron_next(job, anchor, now) <= now
        except InvalidZone as e:
            log.warning("job %s never fires: %s", job.get("id"), e)
            return False

    if kind == "once":
        if _once_spent(job):
            return False
        run_at = _once_run_at(job)
        return run_at is not None and run_at <= now

    if kind == "inactivity":
        after_hours = float(job.get("after_hours") or 0)
        if after_hours <= 0 or home is None:
            return False
        threshold = timedelta(hours=after_hours)
        # Cooldown: don't re-fire within `after_hours` of our own last fire.
        if last and (now - last) < threshold:
            return False
        last_activity = _last_user_activity(home)
        if last_activity is None:
            # No session ever — treat as "very inactive" and fire once.
            return True
        return (now - last_activity) >= threshold

    return False


def next_fire(job: dict, now: datetime | None = None, home: Path | None = None) -> datetime | None:
    if job.get("paused"):
        return None
    now = now or _now()
    if is_due(job, now, home):
        return now
    kind = job.get("kind", "cron")
    if kind == "cron":
        expr = job.get("expression", "")
        if not expr:
            return None
        try:
            return _cron_next(job, _cron_anchor(job, now) or now, now)
        except Exception:  # noqa: BLE001
            return None
    if kind == "once":
        return None if _once_spent(job) else _once_run_at(job)
    return None


def _once_run_at(job: dict) -> datetime | None:
    run_at = _parse_iso(job.get("run_at"))
    if run_at is not None and run_at.tzinfo is None:
        try:
            zone = job_zone(job)
        except InvalidZone as e:
            log.warning("job %s never fires: %s", job.get("id"), e)
            return None
        run_at = run_at.replace(tzinfo=zone) if zone else run_at.astimezone()
    return run_at


def _once_spent(job: dict) -> bool:
    # An ad-hoc fire before run_at is a test and leaves the job due; a run at or after run_at is its one run.
    last = _parse_iso(job.get("last_run_at"))
    if last is None or describe_tz(job):
        return False
    if last.tzinfo is None:
        last = last.astimezone()
    run_at = _once_run_at(job)
    return run_at is None or last >= run_at


def job_state(job: dict, now: datetime | None = None, home: Path | None = None) -> tuple[str, datetime | None]:
    if job.get("paused"):
        return "paused", None
    if job.get("kind", "cron") == "once" and _once_spent(job):
        return ("failed" if job.get("last_run_status") == "error" else "done"), None
    now = now or _now()
    nxt = next_fire(job, now, home)
    if nxt is None:
        return ("idle-gated" if job.get("kind") == "inactivity" else "none"), None
    return ("due" if nxt <= now else "scheduled"), nxt


def job_status(job: dict, now: datetime | None = None, home: Path | None = None) -> str:
    return job_state(job, now, home)[0]


def _last_user_activity(home: Path) -> datetime | None:
    sdir = _sessions_dir(home)
    if not sdir.exists():
        return None
    files = list(sdir.glob("*.json"))
    if not files:
        return None
    newest = max(files, key=lambda p: p.stat().st_mtime)
    return datetime.fromtimestamp(newest.stat().st_mtime, tz=timezone.utc)



_PYTHON_FLAGS_RE = re.compile(r"-[uBIEsO]+")
_INTERPRETER_NAME_RE = re.compile(r"python3?(?:\.\d+)?")
_PYTHON_FLAGS_ALLOWED = "-u -B -I -E -s -O -OO"


_INTERPRETER_FIX = (
    "name an absolute interpreter outside the profile, the workspace and the temp folders, "
    "for example /usr/bin/python3"
)
_SCRIPT_FIX = "write the script as ${ALPI_HOME}/skills/<category>/<name>/scripts/<file>"
_SCRIPT_SUFFIXES = (".py", ".sh")


def _agent_writable_roots(home: Path) -> list[Path]:
    import tempfile
    from alpi import config as cfg_mod
    roots = [home, Path(tempfile.gettempdir()), Path("/tmp"), Path("/private/tmp")]
    if sys.platform == "darwin":
        roots.append(Path("/private/var/folders"))
    try:
        workspace = cfg_mod.load(home).workspace_path
    except Exception:  # noqa: BLE001
        workspace = None
    if workspace:
        roots.append(Path(workspace))
    return roots


def _under_any(path: str, roots: list[Path]) -> Path | None:
    for form in (Path(os.path.abspath(path)), Path(path).resolve()):
        for root in roots:
            try:
                form.relative_to(root.resolve())
            except (OSError, ValueError):
                continue
            return root
    return None


def _interpreter_problem(exe: str, home: Path) -> str | None:
    if "/" not in exe:
        return None
    if not Path(exe).is_absolute():
        return f"no_agent python must be a bare name or an absolute path; {_INTERPRETER_FIX} — got: {exe!r}"
    root = _under_any(exe, _agent_writable_roots(home))
    if root is None:
        return None
    resolved = str(Path(exe).resolve())
    named = exe if resolved == exe else f"{exe} (resolves to {resolved})"
    return f"no_agent python {named} is under {root}, a folder the agent can write; {_INTERPRETER_FIX}"


def _script_job_path(path: str, home: Path) -> str:
    roots = _agent_writable_roots(home)
    kept = [
        entry for entry in path.split(os.pathsep)
        if entry and os.path.isabs(entry) and _under_any(entry, roots) is None
    ]
    if kept:
        return os.pathsep.join(kept)
    return os.pathsep.join(d for d in ("/usr/bin", "/bin") if _under_any(d, roots) is None)


def _relative_hint(tok: str, is_a_script: bool = True) -> str:
    if Path(tok).is_absolute() or not is_a_script:
        return ""
    return f"; a relative path is never accepted, {_SCRIPT_FIX}"


def validate_no_agent_command(prompt: str, home: Path) -> str | None:
    home = Path(os.path.abspath(home))
    expanded = prompt.replace("${ALPI_HOME}", str(home)).replace(
        "$ALPI_HOME", str(home),
    )
    try:
        argv = shlex.split(expanded)
    except ValueError as e:
        return f"command parse error: {e}"
    if not argv:
        return "empty command"

    skills_root = (home / "skills").resolve()

    def _under_skills(tok: str) -> bool:
        # Never resolve a relative token: the verdict would follow the caller's folder, and a file named python3 there would pass any flags as a script.
        if not Path(tok).is_absolute():
            return False
        try:
            rel = Path(tok).resolve().relative_to(skills_root)
        except (OSError, ValueError, RuntimeError):
            return False
        parts = rel.parts
        return len(parts) >= 4 and parts[2] == "scripts"

    def _script_problem(tok: str) -> str | None:
        path = Path(tok)
        if not path.is_file() or path.is_symlink():
            return f"the script must exist as a regular file under {home}/skills/<category>/<name>/scripts/ — got: {tok!r}"
        return None

    exe = argv[0]
    rest = argv[1:]

    if _under_skills(exe):
        return _script_problem(exe)

    if not _INTERPRETER_NAME_RE.fullmatch(Path(exe).name):
        return (
            f"no_agent executable must be python or a script under "
            f"{home}/skills/ — got: {exe!r}{_relative_hint(exe, Path(exe).suffix in _SCRIPT_SUFFIXES)}"
        )
    problem = _interpreter_problem(exe, home)
    if problem:
        return problem

    for tok in rest:
        if tok.startswith("-"):
            if _PYTHON_FLAGS_RE.fullmatch(tok):
                continue
            return (
                f"python flag not allowed in no_agent: {tok!r}; "
                f"only {_PYTHON_FLAGS_ALLOWED}, so a job cannot carry inline code"
            )
        if _under_skills(tok):
            return _script_problem(tok)
        return (
            f"first non-flag python arg must be a script under "
            f"{home}/skills/ — got: {tok!r}{_relative_hint(tok)}"
        )
    return f"no_agent python invocation needs a script under {home}/skills/"


def _skill_folder_of(argv: list[str], home: Path) -> Path:
    skills = home / "skills"
    root = skills.resolve()
    for token in argv:
        try:
            parts = Path(token).resolve().relative_to(root).parts
        except (OSError, ValueError, RuntimeError):
            continue
        if Path(token).is_absolute() and len(parts) >= 4 and parts[2] == "scripts":
            return skills / parts[0] / parts[1]
    return skills


def _run_script_only(job: dict, home: Path, secs: int) -> JobOutcome:
    # Threat scan intentionally skipped: validator restricts the prompt to skill scripts on disk, so prompt-injection heuristics don't apply.
    cmd_str = (job.get("prompt") or "").strip()
    if not cmd_str:
        return JobOutcome(False, "empty command (no_agent)")

    err = validate_no_agent_command(cmd_str, home)
    if err:
        return JobOutcome(False, f"no_agent rejected: {err}")

    expanded = cmd_str.replace("${ALPI_HOME}", str(home)).replace(
        "$ALPI_HOME", str(home),
    )
    try:
        argv = shlex.split(expanded)
    except ValueError as e:
        return JobOutcome(False, f"command parse error: {e}")
    if not argv:
        return JobOutcome(False, "empty command after parsing")
    folder = _skill_folder_of(argv, home)
    from alpi.tools import skill as _skill_mod
    if folder != home / "skills" and folder.name in _skill_mod.disabled_skill_names(_skill_mod._load_cfg_raw(home)):
        return JobOutcome(False, f"no_agent rejected: skill {folder.name} is {_skill_mod.SKILL_OFF}")

    from alpi.home import effective_profile_env as _effective_profile_env, workspace_env
    from alpi.runtime import deploy_env
    env = _effective_profile_env(home, extra={
        "ALPI_HOME": str(home),
        "ALPI_PLATFORM": "cron",
        **deploy_env(),
        **workspace_env(home),
    })
    env["PATH"] = _script_job_path(env.get("PATH") or os.defpath, home)
    if not env["PATH"]:
        return JobOutcome(
            False,
            "no_agent rejected: no folder is left on the job's PATH outside the profile, "
            "the workspace and the temp folders; move the workspace off a system folder",
        )

    if _INTERPRETER_NAME_RE.fullmatch(Path(argv[0]).name):
        resolved = argv[0] if "/" in argv[0] else shutil.which(argv[0], path=env.get("PATH"))
        if not resolved or not os.path.isabs(resolved):
            return JobOutcome(False, f"no_agent rejected: interpreter not found as an absolute path on the job's PATH: {argv[0]!r}")
        problem = _interpreter_problem(resolved, home)
        if problem:
            return JobOutcome(False, f"no_agent rejected: {problem}")
        argv[0] = resolved

    from alpi.tools._sandbox import SandboxUnavailable
    from alpi.tools.skill import _confined
    program = argv[0]
    try:
        argv = _confined(argv, home, _skill_folder_of(argv, home), enter=False)
    except SandboxUnavailable as e:
        return JobOutcome(False, f"no_agent rejected: the script is held to the terminal's sandbox, which is on and unavailable: {e}")

    try:
        proc = subprocess.run(
            argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=secs,
        )
    except subprocess.TimeoutExpired:
        return JobOutcome(False, "script timed out", timeout_reason=f"timeout_{secs}s")
    except FileNotFoundError:
        return JobOutcome(False, f"executable not found: {program!r}")

    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        return JobOutcome(
            False, f"script rc={proc.returncode}: {err[:300]}",
            exit_code=proc.returncode,
        )

    reply = (proc.stdout or "").strip()

    if not reply:
        return JobOutcome(True, "silent run ok", silent=True)

    if then_prompt(job):
        return JobOutcome(True, "script output", reply=reply)

    if _job_notifies(job):
        return JobOutcome(True, "notified", reply=reply, delivered_to="alpi")

    summary = (reply[:120] + "…") if len(reply) > 120 else reply
    return JobOutcome(True, f"silent run ok: {summary}", reply=reply)


def _timeout_detail(home: Path, run_id: str, secs: int) -> tuple[str, str | None, int | None]:
    """What a killed run was doing, from its journal: the step in flight and for how long, calls made, last words."""
    message = f"agent timed out after {secs}s"
    try:
        return _timeout_detail_from_journal(home, run_id, message)
    except Exception:  # noqa: BLE001
        # A diagnostic read of a journal the killed child may have left half-written must never replace the timeout itself.
        log.debug("could not read the journal of timed-out run %s", run_id[:8], exc_info=True)
        return message, None, None


def _timeout_detail_from_journal(home: Path, run_id: str, message: str) -> tuple[str, str | None, int | None]:
    from alpi import runs
    lines = runs.run_path(home, run_id).read_text(encoding="utf-8", errors="replace").splitlines()
    open_tools: dict[str, tuple[float, str]] = {}
    tool_count = 0
    last_words = ""
    ended_at = 0.0
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        try:
            at = float(ev.get("at") or 0)
        except (TypeError, ValueError):
            at = 0.0
        ended_at = max(ended_at, at)
        name = data.get("name")
        if ev.get("kind") == "agent.tool_start" and isinstance(name, str) and name:
            tool_count += 1
            args = json.dumps(data.get("args") or {}, ensure_ascii=False)
            label = f"`{name}` {args[:120]}"
            open_tools[str(data.get("tool_id"))] = (at, label)
        elif ev.get("kind") == "agent.tool_end":
            open_tools.pop(str(data.get("tool_id")), None)
        elif ev.get("kind") == "agent.assistant_done" and isinstance(data.get("text"), str) and data["text"].strip():
            last_words = data["text"].strip().replace("\n", " ")[:160]
    parts = [f"{tool_count} tool calls made"]
    if last_words:
        parts.append(f"last message: {last_words!r}")
    last_tool = None
    if open_tools:
        started_at, label = max(open_tools.values())
        last_tool = label.split("`")[1] if "`" in label else None
        running = max(0, int(ended_at - started_at))
        # Last, on purpose: the run ledger keeps only the tail of this message.
        parts.append(f"killed {running // 60}m{running % 60:02d}s into {label}")
    return f"{message} — " + "; ".join(parts), last_tool, tool_count


def _close_supervised_journal(home: Path, run_id: str) -> None:
    try:
        from alpi import runs
        # Before the close, which forgets the registry: after it no sweep sees this run again.
        runs.kill_run_leftovers(home, run_id)
        runs.finish_if_running(home, run_id, "interrupted")
    except Exception:  # noqa: BLE001
        log.debug("could not close journal %s after the child was ended", run_id[:8])


FIRE_INPUT_CAP = 8000
_FIRE_INPUT_DROPPED = re.compile("[\x00\ud800-\udfff\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")


class FireRefused(ValueError):
    pass


def check_fire_input(job: dict, connection_id: str, fire_input: object) -> str:
    granted = job.get("fire_from")
    if not isinstance(granted, str) or not granted or granted != connection_id:
        raise FireRefused("this job takes no input from this connection")
    if job.get("paused"):
        raise FireRefused("this job is paused")
    if not isinstance(fire_input, str):
        raise FireRefused("'input' must be a non-empty string")
    if len(fire_input) > FIRE_INPUT_CAP:
        raise FireRefused(f"'input' is {len(fire_input)} characters; the limit is {FIRE_INPUT_CAP}")
    # NUL and lone surrogates cannot cross argv; zero-width and bidi controls can hide an envelope marker from the sanitizer.
    fire_input = _FIRE_INPUT_DROPPED.sub("", fire_input)
    if not fire_input.strip():
        raise FireRefused("'input' must be a non-empty string")
    if job.get("no_agent"):
        raise FireRefused("a script job takes no input")
    return fire_input.strip()


def set_job_fire_from(home: Path, job_id: str, raw: object) -> str | None:
    name = raw.strip() if isinstance(raw, str) else ""
    if name and not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", name):
        raise FireRefused(f"not a connection id: {name[:80]!r}")

    def _set(jobs: list[dict]) -> list[dict]:
        for job in jobs:
            if job.get("id") == job_id:
                if name:
                    job["fire_from"] = name
                else:
                    job.pop("fire_from", None)
                return jobs
        raise KeyError(job_id)

    jobs_store.update(home, _set)
    return name or None


def _fire_prompt(prompt: str, fire_input: str) -> str:
    from alpi.tools._sanitizer import sanitize_tool_payload
    return f"{prompt}\n\n{sanitize_tool_payload('schedule_fire_input', fire_input, is_error=False)}"


def run_job(job: dict, home: Path, fire_input: str = "") -> JobOutcome:
    # `notify: false` (default) runs silent; `notify: true` pushes the reply to the owner's apps — unless the agent already notified itself, in which case the auto-notify is suppressed to avoid duplicates.
    try:
        secs = job_run_timeout(job)
    except InvalidTimeout as e:
        return JobOutcome(False, f"invalid stored timeout: {e}")
    from alpi import parked
    asked = parked.waiting_for_job(home, str(job.get("id") or ""))
    if asked is not None:
        text = str(asked.get("question") or asked.get("command") or "")[:200]
        return JobOutcome(True, f"{WAITING_FOR_OWNER}: {text}", silent=True, skipped=True)
    from alpi.tools.skill import scan_skill_body
    if job.get("no_agent"):
        then = then_prompt(job)
        if then:
            flags = scan_skill_body(then)
            if flags:
                return JobOutcome(False, f"threat scan blocked fire: {', '.join(flags)}")
        began = time.time()
        script = _run_script_only(job, home, secs)
        if not then or not script.ok or not script.reply.strip():
            return script
        if _provider_paused_skip(home, {**job, "no_agent": False}):
            return JobOutcome(True, WATCH_TURN_SKIPPED, silent=True)
        left = max(MIN_RUN_TIMEOUT_SECONDS, secs - int(time.time() - began))
        try:
            turn = _run_agent_turn(job, home, left, _watch_prompt(then, script.reply))
        except Exception as exc:  # noqa: BLE001
            from alpi._redact import redact
            turn = JobOutcome(False, redact(f"{type(exc).__name__}: {exc}")[:RAISED_MESSAGE_CAP])
        turn.model_turn = True
        if turn.ok:
            return turn
        turn.message = f"{WATCH_TURN_FAILED}: {turn.message}"
        return turn

    prompt = job.get("prompt", "").strip()
    if not prompt:
        return JobOutcome(False, "empty prompt")

    flags = scan_skill_body(prompt)
    if flags:
        return JobOutcome(False, f"threat scan blocked fire: {', '.join(flags)}")
    return _run_agent_turn(job, home, secs, _fire_prompt(prompt, fire_input) if fire_input else prompt)


WATCH_TURN_FAILED = "the script ran, its follow-up turn failed"
WATCH_TURN_SKIPPED = "the script reported, its turn was skipped: the provider is paused"
WATCH_OUTPUT_CAP = 8000


def then_prompt(job: dict) -> str:
    return str(job.get("then") or "").strip() if job.get("no_agent") else ""


def _watch_prompt(then: str, output: str) -> str:
    from alpi.tools._sanitizer import sanitize_tool_payload
    text = output.strip()
    if len(text) > WATCH_OUTPUT_CAP:
        text = text[:WATCH_OUTPUT_CAP] + "\n[output cut]"
    return f"{then}\n\n{sanitize_tool_payload('scheduled_script', text, is_error=False)}"


def thread_session_id(job: dict) -> str:
    job_id = re.sub(r"[^A-Za-z0-9_-]", "", str(job.get("id") or ""))
    return f"job-{job_id}" if job_id else ""


def _park_session_id(job: dict, run_id: str) -> str:
    thread = thread_session_id(job)
    return f"{thread}-{run_id[:12]}" if thread else ""


def forget_job(home: Path, job_id: str) -> None:
    from alpi import parked
    sessions = _sessions_dir(home)
    prefix = thread_session_id({"id": job_id})
    if prefix:
        for path in [sessions / f"{prefix}.json", *sessions.glob(f"{prefix}-*.json")]:
            try:
                path.unlink()
            except OSError:
                pass
    from alpi.home import profile_name
    from alpi.host import events as host_events
    for request in parked.all_requests(home):
        if request.get("job_id") != job_id:
            continue
        if request.get("state") == parked.WAITING:
            try:
                host_events.emit(f"{request['kind']}.resolved", {
                    "request_id": request["request_id"], "profile": profile_name(home), "connection_id": "host",
                    "device_id": "", "choice": "", "timed_out": True, "parked": True, "ts": time.time(),
                })
            except Exception as e:  # noqa: BLE001
                log.debug("parked request event failed: %s", e)
        parked.remove(home, request["request_id"])


def _run_agent_turn(
    job: dict, home: Path, secs: int, prompt: str, *,
    session: str = "", depth: int = 0, grant: str = "", follow_up: bool = False,
) -> JobOutcome:
    notify_user = _job_notifies(job)
    soft = soft_turn_budget(secs)
    time_line = (
        f" This run has about {soft // 60} minutes before it is stopped; plan the work to finish inside them."
        if soft is not None else ""
    )
    if notify_user:
        wrap_header = (
            "[SCHEDULED: running from cron; the user is not watching live. "
            "Answer concisely — your reply is auto-delivered to the user's "
            "Alpi apps as a native notification. Do NOT also call `notify` "
            f"with the same content; that would notify twice.{time_line}]"
        )
    else:
        wrap_header = (
            "[SCHEDULED: running from cron; no user is watching live. This "
            "job is silent — `schedule.done` is activity history, not an "
            "interrupt. To alert the user, call `notify(text=…, title=…)` "
            "explicitly (a notification in their apps). To reach a third "
            "party, use the `email` tool. If there is nothing to report, "
            f"finish with an empty reply.{time_line}]"
        )
    if follow_up:
        wrap_header = wrap_header.replace("[SCHEDULED: running from cron;", "[SCHEDULED FOLLOW-UP: the owner answered what this job asked;", 1)
    wrapped = wrap_header + "\n\n" + prompt

    from alpi.home import effective_profile_env as _effective_profile_env, workspace_env
    from alpi.runtime import deploy_env as _deploy_env
    # The scheduler supervises this child, so it owns the journal: on a kill it closes it itself instead of leaving it for the sweep to find (and alert on) a second time.
    run_id = uuid.uuid4().hex
    extra = {
        "ALPI_HOME": str(home),
        "ALPI_PLATFORM": "cron",
        "ALPI_RUN_ID": run_id,
        "ALPI_SCHEDULE_CHILD": "1",
        # Stable cache-affinity scope: repeated runs of one job share a provider sticky key instead of minting one per run.
        "ALPI_SCHEDULE_ID": str(job.get("id") or ""),
        "ALPI_PARENT_EMITS_AGENT_MESSAGE": "1",
        **_deploy_env(),
        **workspace_env(home),
    }
    # job.connection_id is provenance (who created it); the daemon owns every scheduled run, so accounting stays under host.
    extra["ALPI_CONNECTION_ID"] = "host"
    extra["ALPI_CONNECTION_SOURCE"] = "schedule"
    extra["ALPI_RUN_TIMEOUT_S"] = str(secs)
    from alpi.config import TIER_NAMES
    job_tier = str(job.get("tier") or "").strip().lower()
    if job_tier in TIER_NAMES:
        extra["ALPI_TIER"] = job_tier
    if soft is not None:
        extra["ALPI_TURN_BUDGET_S"] = str(soft)
    if not notify_user:
        extra["ALPI_SILENT_JOB"] = "1"
    threaded = bool(job.get("thread")) and bool(thread_session_id(job))
    session = session or (thread_session_id(job) if threaded else "")
    park_session = session or _park_session_id(job, run_id)
    extra["ALPI_PARK_DEPTH"] = str(depth)
    extra["ALPI_PARK_SESSION"] = park_session
    if grant:
        extra["ALPI_PARKED_GRANT"] = grant
    save_args = ["--thread", session] if session else ["--no-save"]
    env = _effective_profile_env(home, extra=extra)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "alpi",
                "chat",
                "--once",
                wrapped,
                "--emit-events",
                *save_args,
            ],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=secs,
        )
    except subprocess.TimeoutExpired:
        _close_supervised_journal(home, run_id)
        message, last_tool, tool_count = _timeout_detail(home, run_id, secs)
        return JobOutcome(
            False, message, timeout_reason=f"timeout_{secs}s",
            run_id=run_id, last_tool=last_tool, tool_count=tool_count,
        )
    if proc.returncode != 0:
        _close_supervised_journal(home, run_id)
        return JobOutcome(
            False, f"agent rc={proc.returncode}: {proc.stderr[:300]}",
            exit_code=proc.returncode, run_id=run_id,
        )

    parsed = _parse_events(proc.stdout or "")
    _emit_agent_messages(home, parsed.agent_messages, job_id=str(job.get("id") or ""), run_id=run_id)
    reply = parsed.reply

    # The child exits 0 whether the turn succeeded or died, so its error event is the only failure signal.
    if parsed.errored:
        shown = parsed.error or "no message"
        if parsed.error_detail:
            shown = f"{shown} ({parsed.error_detail})"
        return JobOutcome(False, f"agent error: {shown}", run_id=run_id, provider_code=parsed.error_code)

    waiting = _publish_parked(home, job, run_id, park_session, depth)
    if waiting:
        return JobOutcome(True, f"{WAITING_FOR_OWNER}: {waiting}", silent=True, run_id=run_id)

    if parsed.notified_natively:
        # The agent already notified the user (called notify) — don't double-notify the reply.
        return JobOutcome(
            True, "agent notified the user; no duplicate", delivered_to="external", run_id=run_id,
        )

    if notify_user and not reply:
        return JobOutcome(False, "agent produced no reply", run_id=run_id)
    if notify_user:
        return JobOutcome(True, "notified", reply=reply, delivered_to="alpi", run_id=run_id)

    summary = (reply[:120] + "…") if len(reply) > 120 else reply
    return JobOutcome(
        True, f"silent run ok{(': ' + summary) if summary else ''}",
        reply=reply, silent=(not reply), run_id=run_id,
    )


WAITING_FOR_OWNER = "waiting for the owner"


def _publish_parked(home: Path, job: dict, run_id: str, session_id: str, depth: int = 0) -> str:
    from alpi import parked
    from alpi._redact import redact
    from alpi.home import profile_name
    from alpi.host import events as host_events
    filed = parked.filed_by_run(home, run_id)
    if not filed:
        return ""
    home_token = None
    try:
        from alpi import home as home_mod
        home_token = home_mod.set_active_home(home)
        clean = parked.published(filed[0], job_id=str(job.get("id") or ""), run_id=run_id, depth=depth)
    finally:
        if home_token is not None:
            home_mod.reset_active_home(home_token)
    for extra in filed:
        if clean is None or extra["request_id"] != clean["request_id"]:
            parked.remove(home, extra["request_id"])
    if clean is None:
        return ""
    title = redact(str(job.get("title") or job.get("prompt") or ""))[:120]
    snapshot = {k: job[k] for k in ("id", "notify", "tier", "timeout", "thread") if k in job}
    snapshot["title"] = title
    try:
        request = parked.mark_waiting(home, {**clean, "job": snapshot}, session_id=session_id, job_title=title)
    except (OSError, ValueError) as e:
        log.error("a parked request could not be sealed: %s", e)
        parked.remove(home, clean["request_id"])
        return ""
    kind = request["kind"]
    try:
        host_events.emit(f"{kind}.request", parked.public(request, profile_name(home)))
    except Exception as e:  # noqa: BLE001
        log.debug("parked request event failed: %s", e)
    return str(request.get("question") or request.get("command") or "")[:200]


def follow_up_prompt(request: dict) -> str:
    from alpi import parked
    answer = str(request.get("answer") or "")
    if request.get("kind") == parked.QUESTION:
        return (
            "You paused this job to ask the owner a question. Carry on from where you stopped.\n"
            f"Question: {request.get('question') or ''}\n"
            f"The owner's answer: {answer}"
        )
    if answer in ("once", "session", "always"):
        return (
            "You paused this job because a command needed the owner's approval. The owner approved it: "
            "run that exact command once, unchanged, and carry on from where you stopped.\n"
            f"Command: {request.get('command') or ''}"
        )
    return (
        "You paused this job because a command needed the owner's approval. The owner denied it: do not "
        "run it or anything equivalent. Finish what can be finished without it and say what was left out.\n"
        f"Command: {request.get('command') or ''}"
    )


def _follow_up_session(job_id: str, request: dict) -> str:
    session_id = str(request.get("session_id") or "")
    prefix = thread_session_id({"id": job_id})
    if not prefix or not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        return ""
    return session_id if session_id == prefix or session_id.startswith(f"{prefix}-") else ""


def run_follow_up(home: Path, request: dict) -> JobOutcome | bool | None:
    from alpi import parked
    request_id = str(request.get("request_id") or "")
    request = parked.load(home, request_id)
    if request is None or not parked.sealed(home, request):
        return None
    job_id = str(request.get("job_id") or "")
    snapshot = request.get("job") if isinstance(request.get("job"), dict) else {}
    try:
        current = next((j for j in jobs_store.read(home) if j.get("id") == job_id), None)
    except Exception:  # noqa: BLE001
        return False
    job = {**snapshot, **(current or {}), "id": job_id}
    if _profile_paused(home) or job.get("paused") or _provider_paused_skip(home, {**job, "no_agent": False}):
        return False
    session_id = _follow_up_session(job_id, request)
    with jobs_store.run_lock(home, job_id) as acquired:
        if not acquired:
            return False
        # STARTED is only ever written under the run lock: _tend_parked reads STARTED with the lock free as a follow-up that died.
        if not parked.set_follow_up(home, request_id, parked.STARTED, only_from=parked.PENDING):
            return None
        try:
            secs = job_run_timeout(job)
        except InvalidTimeout:
            secs = DEFAULT_RUN_TIMEOUT_SECONDS
        started = time.time()
        approved = request.get("kind") == parked.COMMAND and request.get("answer") in ("once", "session", "always")
        grant = parked.command_digest(str(request.get("command") or ""), str(request.get("cwd") or "")) if approved else ""
        from alpi.host.activity import scheduled_run
        try:
            with scheduled_run(home, job):
                outcome = _run_agent_turn(
                    job, home, secs, follow_up_prompt(request),
                    session=session_id, depth=int(request.get("depth") or 0) + 1,
                    grant=grant, follow_up=True,
                )
        except Exception as exc:  # noqa: BLE001
            from alpi._redact import redact
            outcome = JobOutcome(False, redact(f"the follow-up raised {type(exc).__name__}: {exc}")[:RAISED_MESSAGE_CAP])
        elapsed = time.time() - started
        outcome.model_turn = True
        _note_provider_outcome(home, job, outcome)
        parked.set_follow_up(home, request_id, parked.DONE)
        keeps_thread = bool((current or {}).get("thread")) and session_id == thread_session_id(job)
        if session_id and not keeps_thread and not outcome.message.startswith(WAITING_FOR_OWNER):
            try:
                (_sessions_dir(home) / f"{session_id}.json").unlink()
            except OSError:
                pass
    _emit_schedule_event(home, job, outcome)
    _record_schedule_run(home, job, outcome, started=started, elapsed=elapsed)
    return outcome


FOLLOW_UP_INTERRUPTED = "the follow-up of the owner's answer was cut off before it finished and was not run again"


def _close_interrupted_follow_up(home: Path, request: dict) -> None:
    from alpi import parked
    job_id = str(request.get("job_id") or "")
    request_id = str(request.get("request_id") or "")
    with jobs_store.run_lock(home, job_id) as acquired:
        if not acquired or not parked.set_follow_up(home, request_id, parked.DONE, only_from=parked.STARTED):
            return
    snapshot = request.get("job") if isinstance(request.get("job"), dict) else {}
    job = {**snapshot, "id": job_id}
    asked = str(request.get("question") or request.get("command") or "")[:200]
    outcome = JobOutcome(False, f"{FOLLOW_UP_INTERRUPTED}: {asked}")
    _emit_schedule_event(home, job, outcome)
    _record_schedule_run(home, job, outcome, started=time.time(), elapsed=0.0)


def _tend_parked(home: Path) -> None:
    from alpi import parked
    from alpi.home import profile_name
    from alpi.host import events as host_events
    try:
        for request in parked.sweep(home):
            host_events.emit(f"{request['kind']}.resolved", {
                "request_id": request["request_id"], "profile": profile_name(home), "connection_id": "host",
                "device_id": "", "choice": "", "timed_out": True, "parked": True, "ts": time.time(),
            })
        for request in parked.follow_ups_interrupted(home):
            try:
                _close_interrupted_follow_up(home, request)
            except Exception as e:  # noqa: BLE001
                log.error("an interrupted follow-up could not be closed: %s", e)
        for request in parked.follow_ups_due(home):
            run_follow_up(home, request)
    except Exception as e:  # noqa: BLE001
        log.error("parked requests could not be tended: %s", e)


def _parse_events(stdout: str) -> ParsedEvents:
    notified_natively = False
    reply = ""
    errored = False
    error = ""
    error_detail = ""
    error_code = ""
    pending: dict[str, list[dict]] = {"notify": []}
    agent_messages: list[dict] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = ev.get("kind")
        name = ev.get("name")
        if kind == "tool_start" and name == "notify":
            args = ev.get("args")
            pending[name].append(args if isinstance(args, dict) else {})
        elif kind == "tool_end" and name == "notify":
            args = pending[name].pop(0) if pending[name] else {}
            if ev.get("ok") is True:
                args = {**args, "channel": "alpi"}  # notify is always the native channel
                notified_natively = True
                agent_messages.append(args)
        elif kind == "reply":
            reply = (ev.get("text") or "").strip()
        elif kind == "error":
            errored = True
            error = (ev.get("text") or "").strip()
            error_detail = (ev.get("detail") or "").strip()
            error_code = str(ev.get("code") or "").strip()
    return ParsedEvents(notified_natively, reply, agent_messages, errored, error, error_detail, error_code)


def _emit_agent_messages(home: Path, messages: list[dict], *, job_id: str = "", run_id: str = "") -> None:
    if not messages:
        return
    try:
        from alpi import outputs as outputs_mod
    except Exception:  # noqa: BLE001
        return
    for args in messages:
        outputs_mod.record_child_native_message(home, args, job_id=job_id, run_id=run_id)


# Tick + main loop


def fire_from_console(home: Path, job_id: str, fire_input: str = "") -> tuple[bool, str]:
    import asyncio

    from alpi.home import profile_name
    from alpi.tui import host_client

    if not host_client.daemon_present():
        return fire_by_id(home, job_id, fire_input) if fire_input else fire_by_id(home, job_id)
    try:
        # A separate verb for input: an older daemon answers method-not-found instead of firing the job without its data.
        result = asyncio.run(host_client.acall("host.schedule.fire_input" if fire_input else "host.schedule.fire", {
            "profile": profile_name(home), "id": job_id, **({"input": fire_input} if fire_input else {}),
        }))
    except host_client.HostNotConnected:
        return fire_by_id(home, job_id, fire_input) if fire_input else fire_by_id(home, job_id)
    except host_client.HostError as exc:
        if getattr(exc, "code", None) == -32009:
            return False, f"job {job_id!r} is already running; wait for that run to finish"
        if fire_input and exc.missing_verb:
            return False, "this daemon is older than the console and cannot take input; restart it"
        if fire_input and getattr(exc, "code", None) == -32001:
            return False, f"job {job_id!r} takes no input from this console; name it with `alpi schedule fire-from {job_id} host`"
        if fire_input and getattr(exc, "code", None) == -32602:
            return False, f"the daemon refused the input: {exc}"
        return False, f"daemon fire failed: {exc}; check Activity before retrying"
    except host_client.HostUnavailable as exc:
        return False, f"daemon fire failed: {exc}; check Activity before retrying"
    if not isinstance(result, dict) or result.get("ok") is not True:
        return False, "invalid daemon fire response; check Activity before retrying"
    return True, f"job {job_id} accepted by daemon; follow its result in Activity or outputs"


def fire_by_id(home: Path, job_id: str, fire_input: str = "", connection_id: str = "host") -> tuple[bool, str]:
    try:
        jobs = jobs_store.read(home)
    except jobs_store.CorruptJobsFile as e:
        log.error("jobs.json corrupt — refusing to fire (preserve disk state): %s", e)
        return False, f"jobs.json corrupt: {e}"
    target = next((j for j in jobs if j.get("id") == job_id), None)
    if target is None:
        import difflib
        available = [str(j.get("id", "")) for j in jobs if j.get("id")]
        hit = difflib.get_close_matches(job_id, available, n=1, cutoff=0.6)
        hint = f". Did you mean {hit[0]!r}?" if hit else ""
        return False, f"no job with id {job_id!r}{hint}"
    with jobs_store.run_lock(home, job_id) as acquired:
        if not acquired:
            return False, f"job {job_id!r} is already running; wait for that run to finish"
        try:
            target = next((j for j in jobs_store.read(home) if j.get("id") == job_id), None)
        except jobs_store.CorruptJobsFile as e:
            return False, f"jobs.json corrupt: {e}"
        if target is None:
            return False, f"job {job_id!r} was removed before it could run"
        if fire_input:
            # Checked again under the run lock: the grant may have been withdrawn since the request was accepted.
            try:
                fire_input = check_fire_input(target, connection_id, fire_input)
            except FireRefused as e:
                return False, str(e)
        # The start time decides test vs real run of a once job: a fire begun before run_at must leave it due.
        stamp_at = _now().isoformat()
        log.info("firing job %s ad-hoc (%s)", job_id, target.get("kind", "?"))
        started = time.time()
        outcome = _run_guarded(target, home, fire_input)
        elapsed = time.time() - started
        _note_provider_outcome(home, target, outcome)
        log.info("job %s ad-hoc %s — %s", job_id,
                 "OK" if outcome.ok else "FAIL", outcome.message)

        def _stamp(current: list[dict]) -> list[dict] | None:
            for i, j in enumerate(current):
                if j.get("id") == job_id:
                    if _unspent_wait(j, outcome):
                        return None
                    _record_outcome(j, outcome.ok, outcome.message, stamp_at)
                    if outcome.ok and j.get("kind") == "once" and _once_spent(j):
                        del current[i]
                    return current
            return None
        try:
            jobs_store.update(home, _stamp)
        except Exception as e:  # noqa: BLE001
            log.error("could not stamp ad-hoc run of %s: %s", job_id, e)
    _emit_schedule_event(home, target, outcome)
    _record_schedule_run(home, target, outcome, started=started, elapsed=elapsed)
    return outcome.ok, outcome.message


RAISED_MESSAGE_CAP = 500


def _note_provider_outcome(home: Path, job: dict, outcome: JobOutcome) -> None:
    if job.get("no_agent") and not outcome.model_turn:
        return
    from alpi import provider_pause
    from alpi.home import profile_name
    profile = profile_name(home)
    if outcome.skipped:
        provider_pause.release_probe(profile)
        return
    if outcome.ok:
        closed = provider_pause.record_success(profile)
        if closed is not None:
            provider_pause.notify_closed(home, profile, closed)
    elif outcome.provider_code:
        opened = provider_pause.record_failure(profile, outcome.provider_code)
        if opened is not None:
            provider_pause.notify_opened(home, profile, opened)
        if outcome.provider_code not in provider_pause.ACCOUNT_CODES | provider_pause.TRANSPORT_CODES:
            provider_pause.release_probe(profile)
    else:
        provider_pause.release_probe(profile)


def _provider_paused_skip(home: Path, job: dict) -> bool:
    if job.get("no_agent"):
        return False
    from alpi import provider_pause
    from alpi.home import profile_name
    profile = profile_name(home)
    state = provider_pause.paused(profile)
    if state is None:
        return False
    job_id = str(job.get("id", "?"))
    if provider_pause.announce_once(profile, f"job:{job_id}"):
        log.info(
            "job %s skipped: provider paused until %s (%s)",
            job_id, time.strftime("%H:%M", time.localtime(state.until)), state.code,
        )
    return True


def _run_guarded(job: dict, home: Path, fire_input: str = "") -> JobOutcome:
    from alpi._redact import redact
    from alpi.host.activity import scheduled_run
    outcome: JobOutcome | None = None
    try:
        with scheduled_run(home, job):
            outcome = run_job(job, home, fire_input) if fire_input else run_job(job, home)
    except Exception as exc:  # noqa: BLE001
        import traceback
        log.error("job %s raised: %s", job.get("id", "?"), redact(traceback.format_exc()))
        if outcome is None:
            detail = str(exc)
            message = f"the run raised {type(exc).__name__}" + (f": {detail}" if detail else "")
            outcome = JobOutcome(False, redact(message)[:RAISED_MESSAGE_CAP])
    return outcome


FAILURE_BODY_CAP = 2000
REPLY_BODY_CAP = 8000
FENCE = "`" * 3


def reply_body(reply: str) -> str:
    text = (reply or "").strip()
    if len(text) <= REPLY_BODY_CAP:
        return text
    kept = text[:REPLY_BODY_CAP].rstrip()
    if sum(line.lstrip().startswith(FENCE) for line in kept.splitlines()) % 2:
        kept += f"\n{FENCE}"
    return f"{kept}\n\n*Cut at {REPLY_BODY_CAP:,} of {len(text):,} characters.*"


REASON_CAP = 300


def failure_reason(outcome: JobOutcome) -> str:
    lines = [line.strip() for line in (outcome.message or "").splitlines() if line.strip()]
    if not lines:
        return "unknown error"
    if any("Traceback (most recent call last)" in line for line in lines):
        return lines[-1][:REASON_CAP]
    return lines[0][:REASON_CAP]


def failure_summary(outcome: JobOutcome) -> str:
    parts = [failure_reason(outcome)]
    if outcome.exit_code is not None:
        parts.append(f"exit {outcome.exit_code}")
    if outcome.timeout_reason:
        parts.append(f"timeout: {outcome.timeout_reason}")
    return "; ".join(parts)


def failure_body(outcome: JobOutcome) -> str:
    lines = [f"**Reason:** {failure_reason(outcome)}"]
    if outcome.exit_code is not None:
        lines.append(f"**Exit:** {outcome.exit_code}")
    if outcome.timeout_reason:
        lines.append(f"**Timeout:** {outcome.timeout_reason}")
    body = "\n".join(lines)
    _, _, trace = (outcome.message or "").partition("\n")
    trace = trace.strip("\n").rstrip().replace(FENCE, "'''")
    room = FAILURE_BODY_CAP - len(body) - len(f"\n\n{FENCE}text\n\n{FENCE}")
    if trace and room >= 40:
        body += f"\n\n{FENCE}text\n{trace[:room]}\n{FENCE}"
    return body


def _emit_schedule_event(home: Path, job: dict, outcome: JobOutcome) -> None:
    """Output rules:
    - failure → file an alert (type=error) carrying the job title + enriched reason; schedule.failed is the notify trigger (clients already raise it) — no separate agent.message.
    - notify:true reply (delivered_to="alpi") → file the reply (type=info) + emit agent.message.
    - agent self-notified (delivered_to="external") → skip; the notify call already filed it.
    - no delivery (delivered_to="") → skip; stdout the user never saw isn't state.
    """
    try:
        from alpi import outputs as outputs_mod
        from alpi.home import profile_name
        from alpi.host import events as host_events
        profile = profile_name(home)
        job_id = str(job.get("id", "?"))
        kind = str(job.get("kind", "cron"))
        title = str(job.get("title") or f"job {job_id}")
        event_kind = "schedule.done" if outcome.ok else "schedule.failed"
        payload = {
            "profile": profile,
            "job_id": job_id,
            "title": title,
            "kind": kind,
            "message": outcome.message,
            "reply": (outcome.reply or "")[:2000],
            "delivered_to": outcome.delivered_to,
            "silent": outcome.silent,
        }
        output_id = ""
        out_type = ""
        fail_body = ""
        if not outcome.ok:
            fail_body = failure_body(outcome)
            payload["body"] = failure_summary(outcome)
            try:
                output = outputs_mod.append(
                    home,
                    profile=profile,
                    body=fail_body,
                    type="error",
                    title=f"{title} failed",
                    delivered_to=[],
                    job_id=str(job.get("id") or ""),
                    run_id=outcome.run_id or "",
                )
                output_id = output["id"]
                out_type = "error"
            except Exception:  # noqa: BLE001
                output_id = ""
        elif (
            outcome.delivered_to
            and outcome.delivered_to != "external"
            and outcome.reply
            and outcome.reply.strip()
            and not outcome.silent
        ):
            delivered_to_list = [outcome.delivered_to]
            try:
                output = outputs_mod.append(
                    home,
                    profile=profile,
                    body=reply_body(outcome.reply),
                    type="info",
                    title=str(job.get("title") or ""),
                    delivered_to=delivered_to_list,
                    job_id=str(job.get("id") or ""),
                    run_id=outcome.run_id or "",
                )
                output_id = output["id"]
                out_type = "info"
            except Exception:  # noqa: BLE001
                output_id = ""
        if output_id:
            payload["output_id"] = output_id
            payload["deep_link"] = f"/outputs/{profile}/{output_id}"
        host_events.emit(event_kind, payload)
        if output_id:
            host_events.emit("output.created", {
                "profile": profile,
                "id": output_id,
                "type": out_type,
            })
        if output_id and outcome.delivered_to == "alpi":
            host_events.emit("agent.message", {
                "profile": profile,
                "title": output.get("title") or profile or "alpi",
                "summary": outputs_mod.message_summary(output),
                "body": output["body"],
                "type": out_type or "info",
                "output_id": output_id,
                "deep_link": f"/outputs/{profile}/{output_id}",
            })
    except Exception:  # noqa: BLE001
        pass


def _record_schedule_run(
    home: Path, job: dict, outcome: JobOutcome, *, started: float, elapsed: float,
) -> None:
    if outcome.skipped:
        return
    try:
        from alpi import run_ledger
        from alpi.home import profile_name
        if outcome.ok:
            result = "ok"
        elif outcome.timeout_reason:
            result = "timeout"
        else:
            result = "error"
        from alpi.host.connection_context import ConnectionContext, use
        with use(ConnectionContext(connection_id="host", source="schedule")):
            run_ledger.record(
                home, kind="schedule", outcome=result, elapsed_s=elapsed, at=started,
                profile=profile_name(home),
                job_id=str(job.get("id") or "") or None,
                backend=("script" if job.get("no_agent") else "agent-subprocess"),
                exit_code=outcome.exit_code, timeout_reason=outcome.timeout_reason,
                run_id=outcome.run_id, last_tool=outcome.last_tool, tool_count=outcome.tool_count,
                output_tail=(outcome.reply or outcome.message),
            )
    except Exception:  # noqa: BLE001
        pass


def _profile_paused(home: Path) -> bool:
    # fail-open: an unreadable config must not silence the scheduler
    from alpi import config as cfg_mod
    try:
        return bool(cfg_mod.load(home).paused)
    except Exception:  # noqa: BLE001
        return False


_pending_stamps: dict[str, dict[str, tuple[str, bool, str, str, str | None]]] = {}
FAILURE_MESSAGE_CAP = 300


# A `once` job has one run: a fire that only found a request waiting did not run it, so it must stay due.
def _unspent_wait(job: dict, outcome: JobOutcome) -> bool:
    return outcome.skipped and job.get("kind") == "once"


def _request_waiting(home: Path, job_id: str) -> bool:
    from alpi import parked

    return parked.waiting_for_job(home, job_id) is not None


def _record_outcome(job: dict, ok: bool, message: str, at: str) -> None:
    from alpi._redact import redact

    job["last_run_at"] = at
    job["last_run_status"] = "ok" if ok else "error"
    if ok:
        job["last_ok_at"] = at
        job.pop("last_run_message", None)
    else:
        job["last_run_message"] = str(redact(message or ""))[:FAILURE_MESSAGE_CAP]


def _same_run(entry: tuple[str, bool, str, str, str | None], job: dict) -> bool:
    return entry[0] == job.get("kind", "cron") and entry[4] == job.get("run_at")


def _overlay_pending(job: dict, pending: dict[str, tuple[str, bool, str, str, str | None]]) -> dict | None:
    entry = pending.get(str(job.get("id")))
    if entry is None or not _same_run(entry, job):
        return job
    kind, ok, at, message, _run_at = entry
    if not _older(job.get("last_run_at"), at):
        return job
    if kind == "once" and ok:
        return None
    merged = dict(job)
    _record_outcome(merged, ok, message, at)
    return merged


def _older(disk: str | None, at: str) -> bool:
    before, after = _parse_iso(disk), _parse_iso(at)
    if before is None or after is None:
        return True
    return before.astimezone() < after.astimezone()


def tick(home: Path, now: datetime | None = None) -> list[tuple[str, bool, str]]:
    """Run one pass: fire every due job, stamping each one as soon as it returns."""
    _tend_parked(home)
    now = now or _now()
    stamp_at = now.isoformat()
    pending = _pending_stamps.setdefault(str(home), {})
    unseen: set[str] = set()

    def _stamp(fired: dict[str, tuple[str, bool, str, str | None]]) -> None:
        pending.update({jid: (kind, ok, stamp_at, message, run_at) for jid, (kind, ok, message, run_at) in fired.items()})

        def _apply(current: list[dict]) -> list[dict]:
            kept: list[dict] = []
            for j in current:
                jid = str(j.get("id"))
                if jid in unseen and _needs_first_seen(j):
                    j["first_seen_at"] = stamp_at
                if jid in pending and _same_run(pending[jid], j):
                    kind, ok, at, message, _run_at = pending[jid]
                    if _older(j.get("last_run_at"), at):
                        if kind == "once" and ok:
                            continue
                        _record_outcome(j, ok, message, at)
                kept.append(j)
            return kept
        try:
            jobs_store.update(home, _apply)
        except Exception as e:  # noqa: BLE001
            log.error("could not stamp %s; retrying next tick: %s", sorted(pending) or "first-seen", e)
            return
        pending.clear()

    if pending:
        _stamp({})
    try:
        jobs = jobs_store.read(home)
    except jobs_store.CorruptJobsFile as e:
        log.error("jobs.json corrupt — skipping tick (preserve disk state): %s", e)
        return []
    jobs = [j for j in (_overlay_pending(j, pending) for j in jobs) if j is not None]
    results: list[tuple[str, bool, str]] = []
    unseen.update(str(j["id"]) for j in jobs if _needs_first_seen(j))

    def _due(job: dict) -> bool:
        try:
            return is_due(job, now=now, home=home)
        except Exception as e:  # noqa: BLE001
            log.warning("skipping job %s: due check failed: %s", job.get("id", "?"), e)
            return False

    stamped = False
    for job in jobs:
        if not _due(job):
            continue
        # per-job re-check (a job may run for hours; pause can land mid-tick); break, not return — finished jobs must keep their stamp
        if _profile_paused(home):
            break
        job_id = str(job.get("id", "?"))
        with jobs_store.run_lock(home, job_id) as acquired:
            # Unstamped on purpose: a job a manual fire is running stays due for the next tick.
            if not acquired:
                log.info("job %s skipped: a manual fire of it is running", job_id)
                continue
            # Re-read under the run lock: a manual fire that just finished has stamped the job.
            try:
                current = next((j for j in jobs_store.read(home) if j.get("id") == job.get("id")), None)
            except Exception as e:  # noqa: BLE001
                log.error("jobs.json unreadable — ending the pass: %s", e)
                break
            current = _overlay_pending(current, pending) if current is not None else None
            if current is None or not _due(current):
                continue
            job = current
            # Unstamped on purpose: the job stays due and fires on the first tick after the pause lifts.
            if _provider_paused_skip(home, job):
                continue
            # Unstamped and silent: a `once` job has one run, and a fire that would only find its request waiting is not it. No event, no log line, every tick until the request is settled.
            if job.get("kind") == "once" and _request_waiting(home, job_id):
                continue
            log.info("firing job %s (%s)", job_id, job.get("kind", "cron"))
            _started = time.time()
            outcome = _run_guarded(job, home)
            _elapsed = time.time() - _started
            _note_provider_outcome(home, job, outcome)
            # Stamp even on failure to avoid a tight re-fire loop; keep it ahead of the I/O below.
            _stamp({job_id: (str(job.get("kind", "cron")), outcome.ok, outcome.message, job.get("run_at"))})
            stamped = True
        log.info("job %s %s — %s", job_id,
                 "OK" if outcome.ok else "FAIL", outcome.message)
        _emit_schedule_event(home, job, outcome)
        _record_schedule_run(home, job, outcome, started=_started, elapsed=_elapsed)
        results.append((job_id, outcome.ok, outcome.message))

    if unseen and not stamped:
        _stamp({})
    _reconcile_attention(home)
    return results


def _reconcile_attention(home: Path) -> None:
    try:
        from alpi import attention

        attention.reconcile(home)
    except Exception as e:  # noqa: BLE001
        log.warning("attention check failed: %s", e)


async def serve(home: Path) -> None:
    """Async entry point for the orchestrator. Sleeps between ticks
    using ``asyncio.sleep`` so other daemon tasks share the same loop.

    ``tick`` runs in a dedicated thread executor so a long-running
    ``subprocess.run`` (up to the per-job ``timeout``, default 900s,
    max 86400s) can't starve host.chat streaming or other coroutines.
    """
    import asyncio
    import concurrent.futures

    log.info("Scheduler started (tick=%ss).", TICK_SECONDS)
    loop = asyncio.get_running_loop()
    executor = concurrent.futures.ThreadPoolExecutor(
        max_workers=2, thread_name_prefix="alpi-sched",
    )
    try:
        while True:
            try:
                await loop.run_in_executor(executor, tick, home)
            except Exception as e:  # noqa: BLE001
                log.exception("tick crashed: %s", e)
            await asyncio.sleep(TICK_SECONDS)
    finally:
        executor.shutdown(wait=False)


# Process control (used by CLI start/stop/status)


def running_pid(home: Path) -> int | None:
    """Return the scheduler PID if it's alive, else None (clearing stale PID)."""
    p = pid_path(home)
    if not p.exists():
        return None
    try:
        pid = int(p.read_text().strip())
    except ValueError:
        p.unlink(missing_ok=True)
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        p.unlink(missing_ok=True)
        return None
    except PermissionError:
        # Process exists but owned by someone else — be conservative and
        # report it as running so we don't step on it.
        return pid
    return pid


def stop(home: Path) -> bool:
    pid = running_pid(home)
    if pid is None:
        return False
    os.kill(pid, signal.SIGTERM)
    return True


def ensure_running(home: Path) -> int | None:
    """Spawn a detached schedule daemon if one is not already running."""
    pid = running_pid(home)
    if pid:
        return pid

    from alpi._log import log_path
    log_file_path = log_path(home, "schedule")
    log_file_path.parent.mkdir(parents=True, exist_ok=True)
    # Open in append mode and hand the fd to the child. The parent
    # closes its handle immediately after spawn so we don't hold extra
    # fds open in the TUI.
    from alpi.secrets_io import open_private
    log_fd = open_private(log_file_path)
    from alpi.home import effective_profile_env as _effective_profile_env, workspace_env
    env = _effective_profile_env(home, extra={"ALPI_HOME": str(home), **workspace_env(home)})
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "alpi", "schedule", "start"],
            stdin=subprocess.DEVNULL,
            stdout=log_fd,
            stderr=log_fd,
            start_new_session=True,
            env=env,
        )
    finally:
        log_fd.close()
    return proc.pid
