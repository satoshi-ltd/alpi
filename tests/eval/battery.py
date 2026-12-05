from __future__ import annotations

import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import sysconfig
import tempfile
import threading
import time
import venv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

import yaml

REPO = Path(__file__).resolve().parents[2]
_PASSTHROUGH = (
    "PATH", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "COMSPEC", "PATHEXT",
)
_STRAY_SWEEPS = 5
_NO_ALPI = "#!/bin/sh\necho 'alpi is not available inside a battery run' >&2\nexit 127\n"
_RUN_MODULE = '#!/bin/sh\nexec "{python}" -m {module} "$@"\n'
_OUTAGE = frozenset({
    "auth", "insufficient_credit", "forbidden", "model_unavailable", "rate_limited", "timeout", "provider_unavailable",
})

# An account that ran out answers nothing more: the runs after it would only fail the same way and spend what is left.
_ACCOUNT = frozenset({"insufficient_credit", "auth"})
_ACCOUNT_CUT = "the account stopped answering"
_PLAN_MIN_LEFT_S = 1500
_PLAN_LOCK = threading.Lock()
_PLAN_FIELDS = ("access_token", "token_type", "saved_at", "expires_in", "scopes", "models")

Child = Callable[[list[str]], list[str]]
Login = Callable[[], dict[str, str]]


class SetupSkipped(Exception):
    pass


class Interrupted(Exception):
    def __init__(self, runs: list["Run"], planned: int) -> None:
        super().__init__(f"interrupted after {len(runs)} of {planned} runs")
        self.runs = runs
        self.planned = planned


@dataclass(frozen=True)
class Variant:
    label: str
    source: Path


@dataclass
class Context:
    root: Path
    env: dict[str, str] = field(default_factory=dict)
    vars: dict[str, Any] = field(default_factory=dict)

    @property
    def user_home(self) -> Path:
        return self.root / "home"

    @property
    def home(self) -> Path:
        return self.user_home / ".alpi"

    @property
    def workspace(self) -> Path:
        return self.root / "workspace"

    def check_env(self) -> dict[str, str]:
        # A check runs code the model wrote: no provider key, and a bytecode cache nobody wrote to, because a same-second, same-size edit leaves a stale .pyc behind.
        env = {k: v for k, v in self.env.items() if not k.endswith("_API_KEY")}
        env["PYTHONPYCACHEPREFIX"] = tempfile.mkdtemp(prefix="check-pycache-", dir=self.root)
        return env


@dataclass(frozen=True)
class Call:
    name: str
    arguments: dict[str, Any]
    ok: bool
    output: str = ""


@dataclass
class Run:
    task: str
    model: str
    variant: str
    reply: str = ""
    calls: list[Call] = field(default_factory=list)
    steps: int = 0
    requests: int = 0
    tokens_in: int = 0
    cached_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    seconds: float = 0.0
    timed_out: bool = False
    exit_code: int | None = None
    errors: list[str] = field(default_factory=list)
    error_codes: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    skipped: str = ""
    kept: str = ""

    @property
    def passed(self) -> bool:
        return not self.skipped and not self.failures

    @property
    def clean(self) -> bool:
        return self.passed and all(call.ok for call in self.calls)

    @property
    def failed_calls(self) -> int:
        return sum(1 for call in self.calls if not call.ok)


def _nothing(_ctx: Context) -> None:
    return None


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    check: Callable[[Context, Run], Iterable[str]]
    setup: Callable[[Context], None] = _nothing
    solve: Callable[[Context], str] | None = None
    config: dict[str, Any] = field(default_factory=dict)
    timeout_s: float = 300.0


def filled(prompt: str, values: dict[str, Any]) -> str:
    # Not str.format: a prompt may carry JSON, whose braces format() would read as fields.
    for key, value in values.items():
        prompt = prompt.replace("{" + key + "}", str(value))
    return prompt


def alpi_child(argv: list[str]) -> list[str]:
    # -P keeps the workspace off sys.path, as the installed binary does; a file the model wrote must not shadow a module of the harness.
    return [sys.executable, "-P", "-m", "alpi", *argv]


def tree() -> Variant:
    return Variant("tree", REPO)


def export_tree(ref: str, into: Path) -> Variant:
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", "--format=tar", ref, "alpi"],
        check=True, capture_output=True,
    ).stdout
    into.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(into, filter="data")
        else:
            tar.extractall(into)
    return Variant(ref, into)


def provider_keys(env_file: Path | None = None) -> dict[str, str]:
    found = {k: v for k, v in os.environ.items() if k.endswith("_API_KEY") and v}
    if env_file is not None:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if sep and key.isidentifier() and key.endswith("_API_KEY") and value:
                found[key] = value
    return found


def plan_login(home: Path) -> dict[str, str]:
    from alpi.providers import chatgpt

    if chatgpt.fcntl is None:
        raise chatgpt.PlanError("a plan login cannot be shared on a system without file locks")
    with _PLAN_LOCK:
        record = chatgpt.load(home)
        try:
            left = float(record.get("saved_at") or 0) + float(record.get("expires_in") or 0) - time.time()
        except (TypeError, ValueError):
            left = 0.0
        # Refreshed in the caller's home, under its lock, the way its own daemon does it; a run must not outlive the token it was handed.
        chatgpt.access_token(home, refused=str(record.get("access_token") or "") if left < _PLAN_MIN_LEFT_S else "")
        record = chatgpt.load(home)
    # Only what a request needs: the refresh token rotates, and a run that spent it would sign the caller's home out.
    return {"chatgpt.json": json.dumps({k: record[k] for k in _PLAN_FIELDS if k in record})}


def _seed_login(ctx: Context, files: dict[str, str]) -> list[Path]:
    written: list[Path] = []
    secrets = ctx.home / "secrets"
    secrets.mkdir(parents=True, exist_ok=True)
    secrets.chmod(0o700)
    for name, text in files.items():
        target = secrets / Path(name).name
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        written.append(target)
    return written


def child_env(root: Path, source: Path, keys: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASSTHROUGH if k in os.environ}
    env.update(keys or {})
    own = str(Path(sys.executable).parent)
    inherited = [p for p in env.get("PATH", "").split(os.pathsep) if p and p != own]
    # The model's shell gets the run's own python3, pytest and pip: with the battery's interpreter on PATH a `pip install` would change the developer's environment and every later run.
    path = [str(root / "bin"), str(root / "venv" / "bin"), *inherited] if os.name == "posix" else [own, *inherited]
    # alpi.home._ROOT is Path.home()/.alpi and ALPI_HOME does not move it; only a private HOME keeps a run out of the caller's home.
    env.update({
        "PATH": os.pathsep.join(path),
        "HOME": str(root / "home"),
        "USERPROFILE": str(root / "home"),
        "ALPI_HOME": str(root / "home" / ".alpi"),
        "ALPI_SKIP_UPDATE_CHECK": "1",
        # Unset, litellm loads the first .env it finds walking up from its own folder, the repository's and the caller's home included.
        "LITELLM_MODE": "PRODUCTION",
        "PYTHONPATH": str(source),
        "PYTHONIOENCODING": "utf-8",
    })
    return env


def prepare(root: Path, source: Path, keys: dict[str, str] | None = None) -> Context:
    ctx = Context(root=root, env=child_env(root, source, keys))
    ctx.home.mkdir(parents=True)
    ctx.workspace.mkdir()
    if os.name == "posix":
        venv.create(root / "venv", with_pip=False, symlinks=True)
        site_packages = next((root / "venv" / "lib").glob("python*/site-packages"))
        # addsitedir, not a bare path: it also runs the .pth files of the battery's environment, which is where an editable install lives.
        (site_packages / "battery.pth").write_text(
            f"import site; site.addsitedir({sysconfig.get_paths()['purelib']!r})\n", encoding="utf-8",
        )
        python = root / "venv" / "bin" / "python3"
        # A private HOME does not scope launchd or systemd: `alpi daemon install` from the model's shell would reach the caller's daemon.
        scripts = {"alpi": _NO_ALPI}
        scripts.update({
            name: _RUN_MODULE.format(python=python, module=module)
            for name, module in (("pytest", "pytest"), ("pip", "pip"), ("pip3", "pip"))
        })
        (root / "bin").mkdir()
        for name, body in scripts.items():
            (root / "bin" / name).write_text(body, encoding="utf-8")
            (root / "bin" / name).chmod(0o755)
    return ctx


def _merged(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in extra.items():
        out[key] = _merged(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def _write_config(ctx: Context, model: str, task: Task, budget_usd: float) -> None:
    cfg = _merged(
        {"model": model, "workspace": str(ctx.workspace), "budget": {"daily_usd": budget_usd}},
        task.config,
    )
    (ctx.home / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=True), encoding="utf-8")


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        pass


def _listed(command: list[str]) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def stray_pids(root: Path) -> list[int]:
    if os.name != "posix":
        return []
    home_mark = f"HOME={root / 'home'}"
    inside = str(root).rstrip(os.sep) + os.sep
    # Whatever works under `root` gets killed: a root this process itself runs from is a caller's mistake, not a run's folder.
    try:
        here = os.getcwd()
    except OSError:
        here = str(REPO)
    if (here + os.sep).startswith(inside) or (str(REPO) + os.sep).startswith(inside):
        return []
    found: set[int] = set()
    proc_dir = Path("/proc")
    if (proc_dir / "self" / "environ").is_file():
        for entry in proc_dir.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if f"\0{home_mark}\0".encode() in b"\0" + (entry / "environ").read_bytes() + b"\0":
                    found.add(int(entry.name))
            except OSError:
                pass
            try:
                if (os.readlink(entry / "cwd") + os.sep).startswith(inside):
                    found.add(int(entry.name))
            except OSError:
                pass
    else:
        for line in _listed(["ps", "axeww", "-o", "pid=,command="]).splitlines():
            pid, _, rest = line.strip().partition(" ")
            if pid.isdigit() and home_mark in rest.split():
                found.add(int(pid))
        # macOS hides the environment of system binaries (/bin/sh, /bin/sleep) from ps; their working folder is the mark left.
        pid = 0
        for line in _listed([shutil.which("lsof") or "/usr/sbin/lsof", "-a", "-d", "cwd", "-Fpn"]).splitlines():
            if line.startswith("p") and line[1:].isdigit():
                pid = int(line[1:])
            elif line.startswith("n") and pid and (line[1:] + os.sep).startswith(inside):
                found.add(pid)
    found.discard(os.getpid())
    return sorted(found)


def kill_strays(root: Path) -> int:
    # A command the agent detached runs in its own session, so killing the child's group misses it.
    killed = 0
    for _ in range(_STRAY_SWEEPS):
        pids = stray_pids(root)
        if not pids:
            break
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
                killed += 1
            except OSError:
                pass
        time.sleep(0.2)
    return killed


def _spawn(
    cmd: list[str], ctx: Context, timeout_s: float, run: Run, stop: threading.Event | None = None,
) -> list[bool]:
    group = {"start_new_session": True} if os.name == "posix" else {
        "creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    }
    out_path, err_path = ctx.root / "stdout.jsonl", ctx.root / "stderr.txt"
    started = time.monotonic()
    interrupted = False
    # Files, not pipes: a process the agent detached would hold a pipe open and stall the read long after the turn ended.
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        proc = subprocess.Popen(
            cmd, cwd=ctx.workspace, env=ctx.env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, **group,
        )
        while True:
            try:
                proc.wait(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                interrupted = stop is not None and stop.is_set()
                run.timed_out = not interrupted and time.monotonic() - started >= timeout_s
                if interrupted or run.timed_out:
                    _kill_group(proc)
                    proc.wait()
                    break
    run.seconds = round(time.monotonic() - started, 2)
    run.exit_code = proc.returncode
    ends: list[bool] = []
    for line in out_path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("kind") == "reply":
            run.reply = str(event.get("text") or "")
        elif event.get("kind") == "tool_end":
            ends.append(bool(event.get("ok")))
        elif event.get("kind") == "error":
            code, detail = str(event.get("code") or ""), str(event.get("detail") or "")[:300]
            run.error_codes.append(code)
            run.errors.append(
                ": ".join(part for part in (code, str(event.get("text") or "")) if part) + (f" ({detail})" if detail else "")
            )
    if interrupted:
        run.skipped = "interrupted"
    elif proc.returncode not in (0, None) and not run.timed_out:
        tail = err_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]
        crash = f"alpi exited {proc.returncode}: " + " | ".join(tail)
        run.errors.append(crash)
        run.failures.append(crash)
    return ends


def read_journal(home: Path, run: Run, ends: list[bool] | None = None) -> None:
    completions = 0
    for path in sorted((home / "runs").glob("*.jsonl")):
        finished: dict[Any, str] = {}
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            kind = event.get("kind")
            if kind == "agent.usage":
                completions += 1
                # Only a main-loop completion carries context_tokens; a summary or a sub-agent call costs but is not a step.
                if data.get("context_tokens"):
                    run.steps += 1
                    run.tokens_in += int(data.get("tokens_in") or 0)
                    run.cached_in += int(data.get("cached_in") or 0)
                    run.tokens_out += int(data.get("tokens_out") or 0)
                run.cost += float(data.get("cost") or 0.0)
            elif kind == "tool.finished":
                finished[event.get("seq")] = str(data.get("output") or "")
            elif kind == "agent.tool_end":
                # agent.tool_end, not tool.finished: a call refused before it runs (unparseable arguments, an exhausted tool) never reaches the executor. A record over the journal's size cap loses `ok`; the event stream still has it, in the same order.
                index = len(run.calls)
                known = isinstance(data.get("ok"), bool)
                arguments = data.get("args")
                run.calls.append(Call(
                    name=str(data.get("name") or ""),
                    arguments=arguments if isinstance(arguments, dict) else {},
                    ok=data["ok"] if known else bool(ends and index < len(ends) and ends[index]),
                    # An output the journal already holds in tool.finished is stored once: output_seq points at that record.
                    output=finished.get(data["output_seq"], "") if "output_seq" in data else str(
                        data.get("output") or data.get("preview") or "",
                    ),
                ))
    run.requests = completions
    if not run.steps:
        # A provider that reports no usage leaves context_tokens at 0 on every completion.
        run.steps = completions


def run_one(
    task: Task,
    model: str,
    variant: Variant,
    *,
    child: Child = alpi_child,
    keys: dict[str, str] | None = None,
    login: Login | None = None,
    budget_usd: float = 0.5,
    base: Path | None = None,
    keep: bool = False,
    stop: threading.Event | None = None,
) -> Run:
    run = Run(task=task.id, model=model, variant=variant.label)
    if stop is not None and stop.is_set():
        run.skipped = "interrupted"
        return run
    root = Path(tempfile.mkdtemp(prefix="alpi-eval-", dir=base)).resolve()
    try:
        ctx = prepare(root, variant.source, keys)
        _write_config(ctx, model, task, budget_usd)
        try:
            task.setup(ctx)
        except SetupSkipped as exc:
            run.skipped = str(exc) or "setup skipped"
            return run
        # After setup, which can wait a long time on the shared index: the token's life is spent on the turn alone.
        seeded = _seed_login(ctx, login()) if login is not None else []
        try:
            ends = _spawn(
                child(["chat", "--once", filled(task.prompt, ctx.vars), "--emit-events", "--no-save"]),
                ctx, task.timeout_s, run, stop,
            )
        finally:
            # Gone before the check runs code the model wrote, and before a kept folder is left on disk.
            for path in seeded:
                path.unlink(missing_ok=True)
        read_journal(ctx.home, run, ends)
        if run.skipped:
            return run
        account = next((code for code in run.error_codes if code in _ACCOUNT), "")
        if account:
            index = run.error_codes.index(account)
            done = f" after {run.steps} steps" if run.steps else ""
            run.skipped = f"{_ACCOUNT_CUT}{done}: {run.errors[index]}"
            return run
        if run.errors and not (run.steps or run.calls or run.reply) and not run.timed_out and not run.failures:
            # An outage or a bad key says nothing about the harness, so the run is set apart; a request the provider rejects is the harness's own doing and must count.
            if run.error_codes and run.error_codes[0] in _OUTAGE:
                run.skipped = f"the model never answered: {run.errors[0]}"
                return run
            run.failures.append(f"the turn failed before any reply: {run.errors[0]}")
        try:
            run.failures += [str(f) for f in task.check(ctx, run)]
        except Exception as exc:  # noqa: BLE001
            run.failures.append(f"check raised {type(exc).__name__}: {exc}")
        if run.timed_out:
            run.failures.append(f"did not finish in {task.timeout_s:g} s")
    except Exception as exc:  # noqa: BLE001
        run.skipped = f"the battery could not run it: {type(exc).__name__}: {exc}"
    finally:
        kill_strays(root)
        if keep:
            run.kept = str(root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    return run


def run_battery(
    tasks: list[Task],
    models: list[str],
    *,
    variants: list[Variant] | None = None,
    repeat: int = 1,
    jobs: int = 1,
    pause_s: float = 0.0,
    max_requests: int = 0,
    progress: Callable[[Run], None] | None = None,
    **options: Any,
) -> list[Run]:
    plan = [
        (task, model, variant)
        for task in tasks
        for _ in range(max(1, repeat))
        for model in models
        for variant in (variants or [tree()])
    ]
    stop = threading.Event()
    guard = threading.Lock()
    requests: dict[str, int] = {}
    halted: dict[tuple[str, str], str] = {}

    def _one(item: tuple[Task, str, Variant]) -> Run:
        task, model, variant = item
        with guard:
            why = halted.get((model, variant.label), "")
            if not why and max_requests and requests.get(model, 0) >= max_requests:
                why = f"the cap of {max_requests} requests to this model was reached"
        if why:
            run = Run(task=task.id, model=model, variant=variant.label, skipped=why)
        else:
            run = run_one(*item, stop=stop, **options)
            with guard:
                requests[model] = requests.get(model, 0) + max(run.requests, run.steps)
                if run.skipped.startswith(_ACCOUNT_CUT):
                    # Per harness: a baseline that cannot use the login must not stop the tree from being measured.
                    halted.setdefault((model, variant.label), run.skipped)
            if pause_s > 0:
                stop.wait(pause_s)
        if progress is not None:
            progress(run)
        return run

    pool = ThreadPoolExecutor(max_workers=max(1, jobs))
    futures = [pool.submit(_one, item) for item in plan]
    try:
        return [future.result() for future in futures]
    except BaseException as exc:
        stop.set()
        pool.shutdown(wait=True, cancel_futures=True)
        if not isinstance(exc, KeyboardInterrupt):
            raise
        done = [f.result() for f in futures if f.done() and not f.cancelled() and f.exception() is None]
        raise Interrupted([run for run in done if run.skipped != "interrupted"], len(plan)) from None
    finally:
        pool.shutdown(wait=True)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def score(runs: list[Run], *, model: str | None = None, variant: str | None = None) -> float:
    scored = [
        r for r in runs
        if not r.skipped and (model is None or r.model == model) and (variant is None or r.variant == variant)
    ]
    return sum(1 for r in scored if r.passed) / len(scored) if scored else 0.0


def _rate(part: int, whole: int) -> str:
    return f"{part}/{whole} {round(100 * part / whole)}%" if whole else "-"


def _rows(header: list[str], rows: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def table(runs: list[Run]) -> str:
    groups: dict[tuple[str, str], list[Run]] = {}
    for run in runs:
        groups.setdefault((run.model, run.variant), []).append(run)
    summary = []
    for (model, variant), group in groups.items():
        scored = [r for r in group if not r.skipped]
        tokens_in = sum(r.tokens_in for r in scored)
        cached = f"{round(100 * sum(r.cached_in for r in scored) / tokens_in)}%" if tokens_in else "-"
        summary.append([
            model, variant,
            _rate(sum(1 for r in scored if r.passed), len(scored)),
            _rate(sum(1 for r in scored if r.clean), len(scored)),
            f"{_mean([r.steps for r in scored]):.1f}",
            f"{_mean([r.failed_calls for r in scored]):.2f}",
            f"{_mean([r.tokens_in for r in scored]) / 1000:.1f}K",
            cached,
            f"${sum(r.cost for r in group):.4f}",
            f"{_mean([r.seconds for r in scored]):.0f}s",
            str(sum(1 for r in scored if r.errors)),
            str(len(group) - len(scored)),
        ])
    lines = _rows(
        [
            "model", "harness", "pass", "clean", "steps", "failed calls", "tokens in", "cached", "cost", "time",
            "errors", "skipped",
        ],
        summary,
    )
    columns = list(groups)
    per_task = []
    for task in dict.fromkeys(run.task for run in runs):
        row = [task]
        for key in columns:
            cell = [r for r in groups[key] if r.task == task]
            scored = [r for r in cell if not r.skipped]
            row.append(_rate(sum(1 for r in scored if r.passed), len(scored)) if scored else ("skipped" if cell else "-"))
        per_task.append(row)
    lines += ["", *_rows(["task", *(f"{model} · {variant}" for model, variant in columns)], per_task)]
    skipped = dict.fromkeys(f"{r.task} · {r.model} · {r.variant}: {r.skipped}" for r in runs if r.skipped)
    if skipped:
        lines += ["", *(f"skipped — {line}" for line in skipped)]
    scored_models = {model for (model, _variant), group in groups.items() if any(not r.skipped for r in group)}
    for (model, variant), group in groups.items():
        if model in scored_models and all(r.skipped for r in group):
            lines.append(f"warning — {model} · {variant}: no run could be scored, while another harness of this model ran")
    return "\n".join(lines)


def as_json(runs: list[Run]) -> str:
    return json.dumps([asdict(run) | {"passed": run.passed, "clean": run.clean} for run in runs], indent=2)
