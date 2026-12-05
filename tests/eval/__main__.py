from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from tests.eval import battery, tasks


def _progress(run: battery.Run) -> None:
    state = "skip" if run.skipped else "ok" if run.passed else "FAIL"
    why = run.skipped or "; ".join([*run.failures, *run.errors][:2])
    line = f"{state:4} {run.task} · {run.model} · {run.variant} · {run.steps} steps · {run.seconds:.0f}s"
    try:
        print(f"{line} · {why}" if why else line, file=sys.stderr, flush=True)
    except OSError:
        pass


def main(argv: list[str] | None = None, *, child: battery.Child = battery.alpi_child) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m tests.eval",
        description="Score the working tree's harness on the task battery, per model. Real model calls cost money.",
    )
    parser.add_argument("--model", action="append", default=[], help="model id as config.yaml takes it; repeatable")
    parser.add_argument("--repeat", type=int, default=3, help="runs per task, model and harness (default 3)")
    parser.add_argument("--task", action="append", default=[], help="task id; repeatable (default: every task)")
    parser.add_argument(
        "--baseline", metavar="REF", action="append", default=[],
        help="also score the alpi package as it is at this git ref; repeatable",
    )
    parser.add_argument(
        "--no-tree", action="store_true",
        help="score only the --baseline refs, so the working tree can change while the battery runs",
    )
    parser.add_argument("--jobs", type=int, default=2, help="runs in parallel (default 2)")
    parser.add_argument("--budget-usd", type=float, default=0.5, help="spend cap of each run (default 0.5)")
    parser.add_argument("--pause", type=float, default=0.0, metavar="S", help="seconds to wait after each run")
    parser.add_argument(
        "--max-requests", type=int, default=0, metavar="N",
        help="stop starting runs of a model once it has answered N requests (default: no cap)",
    )
    parser.add_argument("--env-file", type=Path, help="read provider keys (*_API_KEY) from this file")
    parser.add_argument(
        "--plan-home", type=Path, metavar="DIR",
        help="alpi home signed in to a ChatGPT plan; each run gets its access token, never the refresh token",
    )
    parser.add_argument("--json", type=Path, help="write every run to this file")
    parser.add_argument("--keep", action="store_true", help="keep each run's temporary home and workspace")
    parser.add_argument("--list", action="store_true", help="list the tasks and exit")
    args = parser.parse_args(argv)

    known = {task.id: task for task in tasks.TASKS}
    if args.list:
        for task in tasks.TASKS:
            print(f"{task.id}: {task.prompt}")
        return 0
    if not args.model:
        parser.error("give at least one --model")
    unknown = [task_id for task_id in args.task if task_id not in known]
    if unknown:
        parser.error(f"unknown task {', '.join(unknown)}; known: {', '.join(known)}")
    chosen = [known[task_id] for task_id in args.task] or list(tasks.TASKS)
    if args.no_tree and not args.baseline:
        parser.error("--no-tree needs at least one --baseline")
    if len(set(args.baseline)) != len(args.baseline):
        parser.error("each --baseline once")
    if "tree" in args.baseline and not args.no_tree:
        parser.error("a ref named tree would be scored together with the working tree; add --no-tree")

    login = None
    if args.plan_home:
        from alpi.providers import chatgpt

        plan_home = args.plan_home.expanduser().resolve()
        login = lambda: battery.plan_login(plan_home)  # noqa: E731
        try:
            login()
        except chatgpt.PlanError as exc:
            parser.error(f"--plan-home {args.plan_home}: {exc}")
    code = 0
    with tempfile.TemporaryDirectory(prefix="alpi-eval-baseline-") as scratch:
        variants = [
            battery.export_tree(ref, Path(scratch) / str(index)) for index, ref in enumerate(args.baseline)
        ]
        if not args.no_tree:
            variants.append(battery.tree())
        try:
            runs = battery.run_battery(
                chosen, args.model, variants=variants, repeat=args.repeat, jobs=args.jobs, progress=_progress,
                pause_s=args.pause, max_requests=args.max_requests,
                child=child, keys=battery.provider_keys(args.env_file), login=login, budget_usd=args.budget_usd,
                keep=args.keep,
            )
        except battery.Interrupted as stopped:
            runs, code = stopped.runs, 130
            print(str(stopped), file=sys.stderr)
    if runs:
        print(battery.table(runs))
    for run in runs:
        if run.kept:
            print(f"kept {run.task} · {run.model} · {run.variant}: {run.kept}", file=sys.stderr)
    if args.json:
        args.json.write_text(battery.as_json(runs), encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
