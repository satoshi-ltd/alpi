"""schedule tool — manage scheduled jobs in ~/.alpi/schedule/jobs.json."""

from __future__ import annotations

import json
import shlex
import uuid

from alpi.home import get_home
from alpi.scheduler import jobs_store
from alpi.scheduler.run import (
    DEFAULT_RUN_TIMEOUT_SECONDS,
    MAX_RUN_TIMEOUT_SECONDS,
    InvalidTimeout,
    InvalidZone,
    clears_tz,
    describe_run_timeout,
    describe_tz,
    parse_run_timeout,
    parse_tz,
)
from alpi.tools.base import Tool, ToolResult

DESCRIPTION_MAX = 160


class Schedule(Tool):
    name = "schedule"
    description = (
        "Schedule a proactive job. CALL this tool — do NOT just say "
        "\"done, you'll get X at Y\" in the reply; nothing is "
        "scheduled unless this tool is invoked.\n"
        "\n"
        "Actions: list, add, update, remove, fire.\n"
        "\n"
        "`fire` requests an ad-hoc run through the daemon when available; "
        "success means accepted, not completed. Follow Activity or outputs for "
        "the result. Without a daemon it runs locally and returns the result. "
        "Both use the scheduler's threat-scan and dispatch path. "
        "A fire is refused while the same job is running. Firing a once-job "
        "before its `run_at` is a test and leaves it scheduled; firing it after "
        "`run_at` is its run, and it is deleted when that run succeeds.\n"
        "\n"
        "Pick `kind`:\n"
        "  once       — fires on a single date/time, then deletes itself; "
        "if that run fails it stays listed with `status: failed` until you "
        "fire it again or remove it (field: `run_at`, ISO 8601, e.g. "
        "'2026-04-21T09:00:00')\n"
        "  cron       — recurring cron expression (field: `expression`, e.g. '0 9 * * *')\n"
        "  inactivity — fires after N hours of user silence (field: `after_hours`)\n"
        "\n"
        "Rule of thumb: user named a specific date or said \"in 10 min / "
        "tomorrow at 9 / the 25th\" → `once`. User said \"every day / "
        "every Monday / at 5pm\" without a date → `cron`.\n"
        "\n"
        "Times are evaluated in the machine's local timezone. When the "
        "user says \"at 2pm\" write `0 14 * * *` for cron or "
        "`...T14:00:00` for once — do NOT convert to UTC. When they name "
        "another place or zone, set `tz` to it and still write the wall-clock "
        "time: the job follows that zone through daylight saving.\n"
        "\n"
        "`prompt` is what alpi should do when the job fires. Give every job "
        "a short `title` and a one-sentence `description` of what it does; "
        "clients list jobs by them.\n"
        "\n"
        "Notification: set `notify: true` and the fired reply is pushed "
        "natively to the user's Alpi apps (use for reminders / alerts / "
        "results). `notify: false` (default) = silent maintenance: "
        "`schedule.done` is activity history, not an interrupt. Failures "
        "always notify (`schedule.failed`).\n"
        "\n"
        "To reach a THIRD PARTY (not the user) — e.g. email a report to "
        "someone — the prompt should call the `email` tool; that "
        "is separate from `notify` and not a schedule field.\n"
        "\n"
        "If a job's OUTPUT must be in another language "
        "(e.g. a Spanish daily message), say so inside the prompt: "
        "``\"Email a greeting in Spanish: 'Buenos dias' …\"`` "
        "— English instruction, target-language content."
    )
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list", "add", "update", "remove", "fire"],
            },
            "force": {
                "type": "boolean",
                "description": (
                    "Bypass the duplicate-detection guard on `add`. Default "
                    "false: a job whose (kind + cron + first 80 chars of "
                    "prompt) matches an existing job is rejected so you "
                    "don't end up with two copies of the same daily summary. "
                    "Set true only when you genuinely want a near-duplicate."
                ),
                "default": False,
            },
            "kind": {
                "type": "string",
                "enum": ["once", "cron", "inactivity"],
                "description": "Job kind. Default: cron.",
                "default": "cron",
            },
            "run_at": {
                "type": "string",
                "description": "ISO 8601 datetime for kind=once, e.g. '2026-04-21T09:00:00'. Without an offset it is read in the job's `tz`, else the machine's.",
            },
            "expression": {
                "type": "string",
                "description": "Cron expression for kind=cron, e.g. '0 9 * * *'.",
            },
            "tz": {
                "type": "string",
                "description": "IANA time zone the cron or `run_at` follows, e.g. 'Europe/Madrid'. Omit for the machine's; on update, '' goes back to it.",
            },
            "after_hours": {
                "type": "number",
                "description": "Inactivity threshold for kind=inactivity.",
            },
            "prompt": {
                "type": "string",
                "description": "What to ask alpi to do when the job fires.",
            },
            "title": {
                "type": "string",
                "description": (
                    "Optional short human label shown in clients (e.g. the "
                    "desktop schedule list) instead of the raw prompt. A few "
                    "words: 'Sports this weekend', 'Morning brief'. Especially "
                    "useful for no_agent script jobs whose prompt is an ugly "
                    "shell command. Falls back to the prompt when unset. On "
                    "update, pass an empty string to remove an existing title."
                ),
            },
            "description": {
                "type": "string",
                "description": (
                    "Optional one sentence saying what the job does, shown under "
                    "its title in clients: 'Compares every hotel's listings with "
                    "its intake and posts the differences to the hub.' Not the "
                    "cron expression and not the prompt. At most "
                    f"{DESCRIPTION_MAX} characters. On update, pass an empty "
                    "string to remove it."
                ),
            },
            "notify": {
                "type": "boolean",
                "description": (
                    "true → push the fired reply to the user's Alpi apps "
                    "(native notification: reminders, alerts, results). "
                    "false (default) → silent run, activity history only. To "
                    "message a third party, have the prompt call the `email` tool."
                ),
                "default": False,
            },
            "id": {"type": "string", "description": "Job id (for update / remove / fire)."},
            "paused": {
                "type": "boolean",
                "description": "Pause/resume an existing job (update only).",
            },
            "no_agent": {
                "type": "boolean",
                "description": (
                    "When true, `prompt` is executed as a shell command via "
                    "shlex (no LLM, no token cost). `${ALPI_HOME}` expands "
                    "to the profile home; the profile's .env is loaded. "
                    "Name the script by its absolute path, "
                    "`${ALPI_HOME}/skills/<category>/<name>/scripts/<file>`; "
                    "a relative path is refused. "
                    "Use for deterministic skills (data sync, file "
                    "processors) where an agent invocation adds nothing. "
                    "Empty stdout = silent ok. Non-empty stdout is pushed "
                    "to the user's apps if `notify` is true, otherwise logged."
                ),
                "default": False,
            },
            "then": {
                "type": "string",
                "description": (
                    "Only with `no_agent: true`: a prompt for one agent turn that runs "
                    "when the script exits 0 and printed something, with that output as "
                    "untrusted data. A script that prints nothing costs no model call: "
                    "use it for a watch. An empty string removes it (update)."
                ),
            },
            "thread": {
                "type": "boolean",
                "description": (
                    "When true, each run sees the replies of the job's latest 20 runs, "
                    "so it can tell what it already reported. Off by default."
                ),
            },
            "timeout": {
                "type": "integer",
                "description": (
                    f"Max seconds a fired run may take before it is killed "
                    f"(default {DEFAULT_RUN_TIMEOUT_SECONDS}, max "
                    f"{MAX_RUN_TIMEOUT_SECONDS}). Raise it for heavy jobs — deep "
                    "research, multi-step writing/publishing — that genuinely "
                    "need longer; the cap is a stuck-process backstop for "
                    "unattended runs, not the spending cap, and not a hint that "
                    "jobs must be short."
                ),
            },
            "tier": {
                "type": "string",
                "enum": ["fast", "main", "deep"],
                "description": (
                    "Model tier the fired agent turn runs on (profiles with "
                    "`tiers` configured). fast = cheap routine jobs (digests, "
                    "syncs), main = default, deep = heavy reasoning jobs. "
                    "Unconfigured tiers run on the main model. On update, "
                    "pass 'main' to remove a previously set tier."
                ),
            },
        },
        "required": ["action"],
    }

    # No ``datetime.now()`` here — it would shift the tool-defs cache key every call; the per-turn ``# NOW`` block handles relative-time grounding.

    def run(self, action: str, kind: str = "", expression: str = "",
            after_hours: float | None = None, prompt: str = "",
            notify: bool | None = None,
            run_at: str = "", id: str | None = None,
            force: bool = False,
            paused: bool | None = None,
            no_agent: bool | None = None,
            title: str | None = None,
            description: str | None = None,
            timeout: int | None = None,
            tier: str | None = None,
            then: str | None = None,
            thread: bool | None = None,
            tz: str | None = None) -> ToolResult:
        home = get_home()

        if tier is not None:
            tier = tier.strip().lower()
            if tier not in ("fast", "main", "deep"):
                return ToolResult(
                    ok=False, output="",
                    error=f"unknown tier: {tier!r}. Use fast, main, or deep.",
                )

        if action == "list":
            try:
                jobs = jobs_store.read(home)
            except jobs_store.CorruptJobsFile as e:
                return ToolResult(ok=False, output="", error=f"jobs.json corrupt: {e}")
            from alpi.scheduler.run import job_status
            listed = [
                {**j, **describe_run_timeout(j), **describe_tz(j), "status": job_status(j, home=home)} if isinstance(j, dict) else j
                for j in jobs
            ]
            return ToolResult(ok=True, output=json.dumps(listed, indent=2))

        if action == "add":
            if not prompt:
                return ToolResult(ok=False, output="", error="'prompt' is required")
            auto_no_agent = False
            if no_agent is None and _looks_like_shell_command(prompt):
                no_agent = True
                auto_no_agent = True
            if no_agent:
                from alpi.scheduler.run import validate_no_agent_command
                err = validate_no_agent_command(prompt, home)
                if err:
                    return ToolResult(ok=False, output="", error=err)
            else:
                err = _validate_prompt(prompt)
                if err:
                    return ToolResult(ok=False, output="", error=err)
            from datetime import datetime, timezone
            now_iso = datetime.now(timezone.utc).isoformat()
            job: dict = {
                "id": uuid.uuid4().hex[:8],
                "kind": kind or "cron",
                "prompt": prompt,
                "notify": bool(notify),
                "last_run_at": now_iso if (kind or "cron") == "cron" else None,
            }
            from alpi.host.connection_context import current
            job["connection_id"] = current().connection_id
            if no_agent:
                job["no_agent"] = True
            if then is not None and str(then).strip():
                if not no_agent:
                    return ToolResult(ok=False, output="", error="'then' needs a script job (no_agent: true)")
                err = _validate_prompt(str(then))
                if err:
                    return ToolResult(ok=False, output="", error=err)
                job["then"] = str(then).strip()
            if thread:
                job["thread"] = True
            if tier and tier != "main":
                job["tier"] = tier
            if title and title.strip():
                job["title"] = title.strip()
            if description is not None and (not isinstance(description, str) or description.strip()):
                err = _validate_description(description)
                if err:
                    return ToolResult(ok=False, output="", error=err)
                job["description"] = description.strip()
            if timeout is not None:
                err = _validate_timeout(timeout)
                if err:
                    return ToolResult(ok=False, output="", error=err)
                job["timeout"] = parse_run_timeout(timeout)
            if not clears_tz(tz):
                try:
                    job["tz"] = parse_tz(tz)
                except InvalidZone as e:
                    return ToolResult(ok=False, output="", error=str(e))
            if job["kind"] == "cron":
                if not expression:
                    return ToolResult(
                        ok=False, output="",
                        error="'expression' is required for kind=cron",
                    )
                job["expression"] = expression
            elif job["kind"] == "once":
                if not run_at:
                    return ToolResult(
                        ok=False, output="",
                        error="'run_at' (ISO 8601) is required for kind=once",
                    )
                try:
                    datetime.fromisoformat(run_at)
                except ValueError:
                    return ToolResult(
                        ok=False, output="",
                        error=f"'run_at' is not a valid ISO 8601 datetime: {run_at!r}",
                    )
                job["run_at"] = run_at
            elif job["kind"] == "inactivity":
                if after_hours is None or after_hours <= 0:
                    return ToolResult(
                        ok=False, output="",
                        error="'after_hours' must be > 0 for kind=inactivity",
                    )
                job["after_hours"] = float(after_hours)
            else:
                return ToolResult(ok=False, output="", error=f"unknown kind: {kind}")

            outcome: list[ToolResult] = []

            def _add(jobs: list[dict]) -> list[dict] | None:
                if not force:
                    dup = _find_duplicate(jobs, kind or "cron", expression,
                                           run_at, after_hours, prompt, job.get("tz"))
                    if dup is not None:
                        outcome.append(ToolResult(
                            ok=False, output="",
                            error=(
                                f"a similar job already exists (id={dup['id']}, "
                                f"kind={dup.get('kind')}). Run "
                                f"schedule(action='list') to inspect, then "
                                f"either remove the old one or pass force=true "
                                f"to add this one anyway."
                            ),
                        ))
                        return None
                jobs.append(job)
                return jobs
            try:
                jobs_store.update(home, _add)
            except jobs_store.CorruptJobsFile as e:
                return ToolResult(ok=False, output="", error=f"jobs.json corrupt: {e}")
            if outcome:
                return outcome[0]

            from alpi import home as home_mod
            from alpi import service as svc
            running = svc.daemon_running_pid(home_mod._ROOT) is not None
            if running:
                hint = "daemon is running — job will fire on schedule"
            else:
                hint = "start the daemon ('alpi daemon start' or install it) to fire jobs"

            suffix = " · auto-inferred no_agent=true (prompt is a shell command)" if auto_no_agent else ""
            return ToolResult(
                ok=True,
                output=f"Added {job['kind']} job {job['id']} — {hint}{suffix}",
            )

        if action == "update":
            if not id:
                return ToolResult(ok=False, output="", error="'id' required")
            outcome: list[ToolResult] = []

            def _update(jobs: list[dict]) -> list[dict] | None:
                job = next((j for j in jobs if j.get("id") == id), None)
                if job is None:
                    outcome.append(ToolResult(ok=False, output="", error=f"job {id} not found"))
                    return None

                changes: list[str] = []
                was_no_agent = bool(job.get("no_agent"))
                effective_no_agent = no_agent if no_agent is not None else was_no_agent
                if prompt:
                    if effective_no_agent:
                        from alpi.scheduler.run import validate_no_agent_command
                        err = validate_no_agent_command(prompt, home)
                        if err:
                            outcome.append(ToolResult(ok=False, output="", error=err))
                            return None
                    else:
                        err = _validate_prompt(prompt)
                        if err:
                            outcome.append(ToolResult(ok=False, output="", error=err))
                            return None
                    job["prompt"] = prompt
                    changes.append("prompt")
                    # The owner opened the job to outside input for the prompt it had; a rewritten prompt needs the owner again.
                    if job.pop("fire_from", None):
                        changes.append("fire_from withdrawn")
                if notify is not None:
                    job["notify"] = bool(notify)
                    changes.append("notify")
                if title is not None:
                    if title.strip():
                        job["title"] = title.strip()
                    else:
                        job.pop("title", None)
                    changes.append("title")
                if description is not None:
                    if not isinstance(description, str) or description.strip():
                        err = _validate_description(description)
                        if err:
                            outcome.append(ToolResult(ok=False, output="", error=err))
                            return None
                        job["description"] = description.strip()
                    else:
                        job.pop("description", None)
                    changes.append("description")
                if paused is not None:
                    job["paused"] = bool(paused)
                    changes.append("paused")
                if tier is not None:
                    if tier == "main":
                        job.pop("tier", None)
                    else:
                        job["tier"] = tier
                    changes.append("tier")
                if no_agent is not None:
                    if no_agent:
                        if not was_no_agent:
                            from alpi.scheduler.run import validate_no_agent_command
                            err = validate_no_agent_command(job.get("prompt", ""), home)
                            if err:
                                outcome.append(ToolResult(ok=False, output="", error=err))
                                return None
                        job["no_agent"] = True
                    else:
                        if was_no_agent:
                            err = _validate_prompt(job.get("prompt", ""))
                            if err:
                                outcome.append(ToolResult(ok=False, output="", error=err))
                                return None
                        job.pop("no_agent", None)
                    changes.append("no_agent")
                if then is not None:
                    text = str(then).strip()
                    if not text:
                        job.pop("then", None)
                    elif not job.get("no_agent"):
                        outcome.append(ToolResult(ok=False, output="", error="'then' needs a script job (no_agent: true)"))
                        return None
                    else:
                        err = _validate_prompt(text)
                        if err:
                            outcome.append(ToolResult(ok=False, output="", error=err))
                            return None
                        job["then"] = text
                    changes.append("then")
                if not job.get("no_agent") and job.get("then"):
                    job.pop("then", None)
                if thread is not None:
                    if thread:
                        job["thread"] = True
                    else:
                        job.pop("thread", None)
                    changes.append("thread")

                if kind:
                    job["kind"] = kind
                    changes.append("kind")
                job_kind = job.get("kind") or "cron"
                if expression:
                    job["expression"] = expression
                    changes.append("expression")
                if run_at:
                    from datetime import datetime
                    try:
                        datetime.fromisoformat(run_at)
                    except ValueError:
                        outcome.append(ToolResult(
                            ok=False, output="",
                            error=f"'run_at' is not a valid ISO 8601 datetime: {run_at!r}",
                        ))
                        return None
                    job["run_at"] = run_at
                    changes.append("run_at")
                if after_hours is not None:
                    if after_hours <= 0:
                        outcome.append(ToolResult(
                            ok=False, output="",
                            error="'after_hours' must be > 0 for kind=inactivity",
                        ))
                        return None
                    job["after_hours"] = float(after_hours)
                    changes.append("after_hours")
                if timeout is not None:
                    err = _validate_timeout(timeout)
                    if err:
                        outcome.append(ToolResult(ok=False, output="", error=err))
                        return None
                    job["timeout"] = parse_run_timeout(timeout)
                    changes.append("timeout")
                if tz is not None:
                    if clears_tz(tz):
                        job.pop("tz", None)
                    else:
                        try:
                            job["tz"] = parse_tz(tz)
                        except InvalidZone as e:
                            outcome.append(ToolResult(ok=False, output="", error=str(e)))
                            return None
                    changes.append("tz")

                err = _validate_job_shape(job)
                if err:
                    outcome.append(ToolResult(ok=False, output="", error=err))
                    return None
                if job_kind == "cron" and "last_run_at" not in job:
                    from datetime import datetime, timezone
                    job["last_run_at"] = datetime.now(timezone.utc).isoformat()
                changed = ", ".join(dict.fromkeys(changes)) or "nothing"
                outcome.append(ToolResult(ok=True, output=f"Updated job {id}: {changed}"))
                return jobs
            try:
                jobs_store.update(home, _update)
            except jobs_store.CorruptJobsFile as e:
                return ToolResult(ok=False, output="", error=f"jobs.json corrupt: {e}")
            return outcome[0]

        if action == "remove":
            if not id:
                return ToolResult(ok=False, output="", error="'id' required")
            outcome: list[ToolResult] = []

            def _remove(jobs: list[dict]) -> list[dict] | None:
                new_jobs = [j for j in jobs if j.get("id") != id]
                if len(new_jobs) == len(jobs):
                    outcome.append(ToolResult(ok=False, output="", error=f"job {id} not found"))
                    return None
                outcome.append(ToolResult(ok=True, output=f"Removed job {id}"))
                return new_jobs
            try:
                jobs_store.update(home, _remove)
            except jobs_store.CorruptJobsFile as e:
                return ToolResult(ok=False, output="", error=f"jobs.json corrupt: {e}")
            if outcome[0].ok:
                from alpi.scheduler.run import forget_job
                forget_job(home, id)
            return outcome[0]

        if action == "fire":
            if not id:
                return ToolResult(ok=False, output="", error="'id' required")
            from alpi.scheduler.run import fire_from_console
            ok, msg = fire_from_console(home, id)
            return ToolResult(ok=ok, output=msg, error=None if ok else msg)

        return ToolResult(ok=False, output="", error=f"unknown action: {action}")


def _prompt_fingerprint(text: str) -> str:
    """Normalise to detect near-duplicate prompts: lowercase, collapse
    whitespace, take the first 80 chars. Two daily-summary prompts that
    differ only in trailing wording (e.g. one says 'email the summary')
    fingerprint to the same prefix and trip the duplicate guard."""
    norm = " ".join((text or "").lower().split())
    return norm[:80]


def _looks_like_shell_command(prompt: str) -> bool:
    # Discriminator: shlex-parsed first non-flag arg after `python*` is path-like; `"python is a language"` must stay on the agent path.
    try:
        argv = shlex.split((prompt or "").strip())
    except ValueError:
        return False
    if not argv:
        return False
    head = argv[0].rsplit("/", 1)[-1]
    if not (head in {"python", "python3"} or head.startswith("python3.")):
        return False
    for tok in argv[1:]:
        if tok.startswith("-"):
            continue
        return tok.startswith(("/", "~", "${ALPI_HOME}", "$ALPI_HOME"))
    return False


def _validate_prompt(prompt: str) -> str | None:
    from alpi.tools.skill import scan_skill_body
    flags = scan_skill_body(prompt)
    if flags:
        return (
            "threat scan blocked scheduled prompt "
            f"(runs unattended with full tool access): {', '.join(flags)}"
        )
    return None


def _validate_description(description) -> str | None:
    if not isinstance(description, str):
        return "'description' must be a string"
    text = description.strip()
    if len(text) > DESCRIPTION_MAX:
        return f"'description' is {len(text)} characters; keep it to one sentence of at most {DESCRIPTION_MAX}"
    if len(text.splitlines()) > 1:
        return "'description' must be one line"
    return None


def _validate_timeout(timeout) -> str | None:
    try:
        parse_run_timeout(timeout)
    except InvalidTimeout as e:
        return str(e)
    return None


def _validate_job_shape(job: dict) -> str | None:
    kind = job.get("kind") or "cron"
    if not job.get("prompt"):
        return "'prompt' is required"
    if kind == "cron" and not job.get("expression"):
        return "'expression' is required for kind=cron"
    if kind == "once" and not job.get("run_at"):
        return "'run_at' (ISO 8601) is required for kind=once"
    if kind == "inactivity" and float(job.get("after_hours") or 0) <= 0:
        return "'after_hours' must be > 0 for kind=inactivity"
    if kind not in {"cron", "once", "inactivity"}:
        return f"unknown kind: {kind}"
    return None


def _find_duplicate(
    jobs: list[dict], kind: str, expression: str, run_at: str,
    after_hours: float | None, prompt: str, tz: str | None = None,
) -> dict | None:
    fp = _prompt_fingerprint(prompt)
    for j in jobs:
        if (j.get("kind") or "cron") != (kind or "cron"):
            continue
        if _prompt_fingerprint(j.get("prompt", "")) != fp:
            continue
        if kind == "cron" and j.get("expression") != expression:
            continue
        if kind != "inactivity" and j.get("tz") != tz:
            continue
        if kind == "once" and j.get("run_at") != run_at:
            continue
        if (kind == "inactivity"
                and float(j.get("after_hours") or 0) != float(after_hours or 0)):
            continue
        return j
    return None


TOOL = Schedule
