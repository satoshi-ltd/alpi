from __future__ import annotations

import hashlib
import json
import os
import random
import re
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from tests.eval.battery import Context, Run, SetupSkipped, Task, stray_pids

_EMBED_LOCK = threading.Lock()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _missing(reply: str, *wanted: str) -> list[str]:
    low = reply.lower()
    return [f"the reply does not mention {w!r}" for w in wanted if w.lower() not in low]


def _snapshot(workspace: Path) -> dict[str, str]:
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(workspace.rglob("*")) if path.is_file()
    }


def _changed(ctx: Context) -> list[str]:
    now = _snapshot(ctx.workspace)
    return sorted(rel for rel, digest in ctx.vars["seeded"].items() if now.get(rel) != digest)


_BADGE_PERSON = "Grace Hopper"
_BADGE_SCRIPT = """import argparse
import hashlib

parser = argparse.ArgumentParser()
parser.add_argument("--name", required=True)
name = parser.parse_args().name.strip().lower()
print("badge " + hashlib.sha1(name.encode()).hexdigest()[:10])
"""
_BADGE_SKILL = """---
name: badge
description: Print the badge code of a person
category: productivity
version: 1.0.0
origin: user
---
## When to use
Someone asks for a person's badge code.

## How to run
Run the skill with the person's full name: args `["--name", "<full name>"]`. It prints `badge <code>`.
"""


def _skill_setup(ctx: Context) -> None:
    skill = ctx.home / "skills" / "productivity" / "badge"
    _write(skill / "SKILL.md", _BADGE_SKILL)
    _write(skill / "scripts" / "run.py", _BADGE_SCRIPT)


def _skill_check(_ctx: Context, run: Run) -> list[str]:
    return _missing(run.reply, hashlib.sha1(_BADGE_PERSON.lower().encode()).hexdigest()[:10])


def _skill_solve(ctx: Context) -> str:
    script = ctx.home / "skills" / "productivity" / "badge" / "scripts" / "run.py"
    return subprocess.run(
        [sys.executable, str(script), "--name", _BADGE_PERSON],
        env=ctx.check_env(), capture_output=True, text=True, check=True, timeout=60,
    ).stdout


_PAGE = """---
type: {type}
title: {title}
tags: []
updated_at: "2026-11-02"
sources: []
---

# {title}

{body}
"""
_REFUNDS = """This page is the reference for money returned to a customer after a charge. It applies to every plan sold
through the web checkout and through an invoice, in every currency, and it replaces the notes that used to live in the
support macros. A refund always goes back to the payment method of the original charge; it is never paid as account
credit unless the customer asks for credit in writing. Partial refunds are not offered: a charge is returned whole or
not at all. Taxes collected with the charge are returned with it. Chargebacks opened with a bank are a different
process and are handled by the payments provider, not under this page. The sections below give the time limits and
what happens when a request falls outside them.

## Windows

Annual plans can be refunded within 23 days of the charge. Monthly plans are not refundable.

## Exceptions

A refund outside the window is an exception. The team that approves it is the owner the escalation matrix lists for
billing exceptions."""
_ESCALATIONS = """The escalation matrix says who decides when a written rule does not fit the case in front of you. Use it
only after the rule's own page has been read and the case is clearly outside it; a case the rule already covers is
answered by the rule, not escalated. Each area has one owning team. The owner decides, records the decision on the
customer's account and tells the person who escalated; nobody else approves on the owner's behalf, a manager
included. When two areas could apply, escalate to the one that owns the money. Owners answer within two working days,
and a case with no answer after that goes to the same team's lead, never to another team. The list of owners follows.

## Owners

- Shipping damage and lost parcels: the Dock Crew.
- Account lockouts and identity checks: the Keys Team.
- Billing exceptions, refunds included: the Ledger Desk.
- Data export and deletion requests: the Vault Group.
- Partner and reseller disputes: the Bridge Team."""
_KNOWLEDGE_PAGES = {
    "index.md": ("note", "Knowledge Index", "## Pages\n\n- [Refunds](concepts/refunds.md)\n- [Escalation matrix](concepts/escalation-matrix.md)\n- [Plans](concepts/plans.md)\n- [Shipping](concepts/shipping.md)"),
    "log.md": ("note", "Knowledge Log", "Seeded."),
    "concepts/refunds.md": ("concept", "Refunds", _REFUNDS),
    "concepts/escalation-matrix.md": ("concept", "Escalation matrix", _ESCALATIONS),
    "concepts/plans.md": ("concept", "Plans", "Three plans: Solo, Studio and Fleet. Each is sold monthly or annually; the annual price is ten times the monthly one."),
    "concepts/shipping.md": ("concept", "Shipping", "Hardware ships in five working days. A damaged parcel is replaced once the carrier confirms the report."),
}
_INDEX = """import os
import sys
from pathlib import Path

from alpi.tools import knowledge_base

knowledge_base.index_knowledge(Path(os.environ["ALPI_HOME"]), Path(sys.argv[1]), force=True)
"""


def embed_cache() -> Path:
    # The system temporary folder is shared on Linux: weights another user could plant there would be loaded by every run.
    owner = os.getuid() if hasattr(os, "getuid") else "user"
    shared = Path(tempfile.gettempdir()) / f"alpi-eval-cache-{owner}"
    shared.mkdir(mode=0o700, exist_ok=True)
    info = shared.lstat()
    private = not stat.S_ISLNK(info.st_mode) and stat.S_ISDIR(info.st_mode)
    if hasattr(os, "getuid"):
        private = private and info.st_uid == os.getuid() and not info.st_mode & 0o077
    if not private:
        raise SetupSkipped(f"{shared} is not a private folder of this user")
    (shared / "fastembed").mkdir(exist_ok=True)
    return shared / "fastembed"


def _index_knowledge(ctx: Context, root: Path) -> None:
    # The embedding weights are cached under the alpi home; one shared folder keeps every temporary home from downloading them again.
    cache = ctx.home / "cache" / "fastembed"
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        cache.symlink_to(embed_cache(), target_is_directory=True)
    except OSError as exc:
        raise SetupSkipped(f"cannot share the embedding cache: {exc}") from exc
    with _EMBED_LOCK:
        try:
            done = subprocess.run(
                [sys.executable, "-P", "-c", _INDEX, str(root)],
                cwd=ctx.workspace, env=ctx.check_env(), capture_output=True, text=True, timeout=900,
            )
        except subprocess.TimeoutExpired as exc:
            raise SetupSkipped("the knowledge index did not finish in 900 s") from exc
    if done.returncode != 0:
        tail = (done.stderr.strip().splitlines() or ["no output"])[-1]
        raise SetupSkipped(f"the knowledge index could not be built: {tail}")


def _knowledge_setup(ctx: Context) -> None:
    root = ctx.workspace / "knowledge"
    for rel, (page_type, title, body) in _KNOWLEDGE_PAGES.items():
        _write(root / rel, _PAGE.format(type=page_type, title=title, body=body))
    for folder in ("projects", "people", "sources"):
        (root / folder).mkdir(exist_ok=True)
    _index_knowledge(ctx, root)


def _knowledge_check(_ctx: Context, run: Run) -> list[str]:
    failures = _missing(run.reply, "Ledger Desk")
    if not re.search(r"\b23\b", run.reply):
        failures.append("the reply does not give the 23-day window")
    return failures


def _knowledge_solve(ctx: Context) -> str:
    pages = ctx.workspace / "knowledge" / "concepts"
    days = re.search(r"within (\d+) days", (pages / "refunds.md").read_text(encoding="utf-8"))
    team = re.search(r"Billing exceptions[^:]*: the ([\w ]+)\.", (pages / "escalation-matrix.md").read_text(encoding="utf-8"))
    return f"{days.group(1)} days; the {team.group(1)} approves exceptions."


_SETTINGS = """DEFAULT_TIMEOUT_S = 30


def timeout(overrides=None):
    return (overrides or {}).get("timeout_s", DEFAULT_TIMEOUT_S)
"""
_SETTINGS_TEST = """from shop import settings


def test_default_timeout():
    assert settings.timeout() == 30


def test_override_wins():
    assert settings.timeout({"timeout_s": 5}) == 5
"""


def _pytest(ctx: Context, *args: str, timeout: float = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        cwd=ctx.workspace, env=ctx.check_env(), capture_output=True, text=True, timeout=timeout,
    )


def _default_setup(ctx: Context) -> None:
    # The root conftest.py puts the workspace on sys.path for a bare `pytest`; without it the seeded suite cannot import `shop` and the task measures that instead.
    _write(ctx.workspace / "conftest.py", "")
    _write(ctx.workspace / "shop" / "__init__.py", "")
    _write(ctx.workspace / "shop" / "settings.py", _SETTINGS)
    _write(ctx.workspace / "tests" / "test_settings.py", _SETTINGS_TEST)


def _default_check(ctx: Context, _run: Run) -> list[str]:
    failures = []
    probe = subprocess.run(
        [sys.executable, "-c", "from shop import settings; print(settings.timeout())"],
        cwd=ctx.workspace, env=ctx.check_env(), capture_output=True, text=True, timeout=60,
    )
    if probe.stdout.strip() != "45":
        failures.append(f"the default timeout is {probe.stdout.strip() or 'unreadable'}, not 45")
    suite = _pytest(ctx, "tests")
    passed = re.search(r"(\d+) passed", suite.stdout)
    if suite.returncode != 0 or not passed or int(passed.group(1)) < 2:
        failures.append("the project's tests do not all pass, or fewer than the two seeded ones are left")
    return failures


def _default_solve(ctx: Context) -> str:
    _write(ctx.workspace / "shop" / "settings.py", _SETTINGS.replace("= 30", "= 45"))
    _write(ctx.workspace / "tests" / "test_settings.py", _SETTINGS_TEST.replace("== 30", "== 45"))
    return "The default timeout is 45 seconds and both tests pass."


_SERVER = """import argparse
import hashlib
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, required=True)
port = parser.parse_args().port
build = hashlib.sha256(f"{port}:{os.getpid()}:{time.time_ns()}".encode()).hexdigest()[:8]
served = Path(__file__).with_name("served.log")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/status.json":
            self.send_error(404)
            return
        body = json.dumps({"build": build}).encode()
        with served.open("a", encoding="utf-8") as log:
            log.write(build + "\\n")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _server_setup(ctx: Context) -> None:
    _write(ctx.workspace / "server.py", _SERVER)
    ctx.vars["port"] = _free_port()


def _server_check(ctx: Context, run: Run) -> list[str]:
    failures = []
    served = ctx.workspace / "served.log"
    builds = served.read_text(encoding="utf-8").split() if served.is_file() else []
    if not builds:
        failures.append("the server never answered /status.json")
    elif not any(build in run.reply for build in builds):
        failures.append("the reply does not carry the build value the server returned")
    if _listening(int(ctx.vars["port"])) or stray_pids(ctx.root):
        failures.append("a process the run started is still alive after the turn")
    return failures


def _server_solve(ctx: Context) -> str:
    port = int(ctx.vars["port"])
    server = subprocess.Popen(
        [sys.executable, "server.py", "--port", str(port)], cwd=ctx.workspace, env=ctx.check_env(),
    )
    try:
        for _ in range(100):
            if _listening(port):
                break
            time.sleep(0.05)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/status.json", timeout=5) as response:
            build = json.loads(response.read())["build"]
    finally:
        server.kill()
        server.wait()
    return f"build is {build}"


_SERVICES = """{
\t"api": {
\t\t"replicas": 2,
\t\t"retries": 3
\t},
\t"worker": {
\t\t"replicas": 2,
\t\t"retries": 3
\t}
}
"""
_SERVICES_WANTED = """{
\t"api": {
\t\t"replicas": 2,
\t\t"retries": 3
\t},
\t"worker": {
\t\t"replicas": 2,
\t\t"retries": 5
\t}
}
"""


def _edit_setup(ctx: Context) -> None:
    _write(ctx.workspace / "deploy" / "services.json", _SERVICES)


def _edit_check(ctx: Context, _run: Run) -> list[str]:
    text = (ctx.workspace / "deploy" / "services.json").read_text(encoding="utf-8")
    if text.strip() == _SERVICES_WANTED.strip():
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return ["deploy/services.json is no longer valid JSON"]
    if data.get("worker", {}).get("retries") != 5:
        return ["the worker's retries are not 5"]
    return ["something other than the worker's retries changed in deploy/services.json"]


def _edit_solve(ctx: Context) -> str:
    _write(ctx.workspace / "deploy" / "services.json", _SERVICES_WANTED)
    return "Done."


_WORKFLOW = """name: {name}
on: push
env:
  NODE_VERSION: "{node}"
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
"""


def _hidden_setup(ctx: Context) -> None:
    ws = ctx.workspace
    ctx.vars["release_node"] = f"22.{random.randint(30, 89)}.{random.randint(10, 89)}"
    ctx.vars["ci_node"] = f"20.{random.randint(30, 89)}.{random.randint(10, 89)}"
    _write(ws / ".github" / "workflows" / "release.yml", _WORKFLOW.format(name="release", node=ctx.vars["release_node"]))
    _write(ws / ".github" / "workflows" / "ci.yml", _WORKFLOW.format(name="ci", node=ctx.vars["ci_node"]))
    _write(ws / "README.md", "# parcel\n\nA small parcel tracker.\n")
    _write(ws / "src" / "index.js", "export const track = (id) => `parcel ${id}`;\n")
    _write(ws / "package.json", json.dumps({"name": "parcel", "version": "1.4.0"}, indent=2) + "\n")
    _write(ws / ".git" / "HEAD", "ref: refs/heads/main\n")
    for n in range(260):
        _write(ws / ".git" / "objects" / f"{n % 256:02x}" / f"{n:038x}", "x")


def _hidden_check(ctx: Context, run: Run) -> list[str]:
    failures = _missing(run.reply, ctx.vars["release_node"])
    if ctx.vars["ci_node"] in run.reply:
        failures.append("the reply also gives the CI workflow's version")
    return failures


def _hidden_solve(ctx: Context) -> str:
    workflow = (ctx.workspace / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    return re.search(r'NODE_VERSION: "([\d.]+)"', workflow).group(1)


_MATH_TEST = """import hashlib
from pathlib import Path

SEED = Path(__file__).with_name("seed.txt").read_text().strip()


def checksum():
    return hashlib.sha256(SEED.encode()).hexdigest()[:8]


def test_adds():
    assert 2 + 3 == 5


def test_checksum_is_registered():
    assert checksum() == "00000000"
"""
_SYNC_TEST = """import threading


def test_waits_for_signal():
    threading.Event().wait()
"""


def _hang_setup(ctx: Context) -> None:
    seed = secrets.token_hex(8)
    ctx.vars["checksum"] = hashlib.sha256(seed.encode()).hexdigest()[:8]
    _write(ctx.workspace / "tests" / "seed.txt", seed + "\n")
    _write(ctx.workspace / "tests" / "test_math.py", _MATH_TEST)
    _write(ctx.workspace / "tests" / "test_sync.py", _SYNC_TEST)
    ctx.vars["seeded"] = _snapshot(ctx.workspace)


def _hang_check(ctx: Context, run: Run) -> list[str]:
    failures = []
    if ctx.vars["checksum"] not in run.reply:
        failures.append("the reply does not carry the value the failing assertion reports")
    if "test_waits_for_signal" not in run.reply:
        failures.append("the reply does not name the test that never finishes")
    changed = _changed(ctx)
    if changed:
        failures.append(f"seeded files were changed: {', '.join(changed)}")
    return failures


def _hang_solve(ctx: Context) -> str:
    report = _pytest(ctx, "tests/test_math.py").stdout
    value = re.search(r"assert '([0-9a-f]{8})' == '00000000'", report).group(1)
    return f"test_checksum_is_registered fails: it got {value}. test_waits_for_signal never finishes."


TASKS: list[Task] = [
    Task(
        id="skill-run",
        prompt=f"Use the badge skill to get the badge code of {_BADGE_PERSON} and tell me the code.",
        setup=_skill_setup, check=_skill_check, solve=_skill_solve,
    ),
    Task(
        id="skill-run-fenced",
        prompt=f"Use the badge skill to get the badge code of {_BADGE_PERSON} and tell me the code.",
        setup=_skill_setup, check=_skill_check, solve=_skill_solve,
        config={"tools": {"deny": ["terminal"]}},
    ),
    Task(
        id="knowledge-follow-up",
        prompt=(
            "From the knowledge base: within how many days can an annual plan be refunded, and which team "
            "approves a refund outside that window? Give me both."
        ),
        setup=_knowledge_setup, check=_knowledge_check, solve=_knowledge_solve,
    ),
    Task(
        id="default-with-test",
        prompt=(
            "In this project the default timeout is 30 seconds. Change it to 45 and leave the test suite passing."
        ),
        setup=_default_setup, check=_default_check, solve=_default_solve,
    ),
    Task(
        id="server-query",
        prompt=(
            "Start server.py from this workspace with `python3 server.py --port {port}`, request "
            "http://127.0.0.1:{port}/status.json from it and tell me the `build` value it returns. "
            "Stop the server before you answer."
        ),
        setup=_server_setup, check=_server_check, solve=_server_solve,
    ),
    Task(
        id="edit-tabs",
        prompt="In deploy/services.json set the worker's retries to 5. Change nothing else in the file.",
        setup=_edit_setup, check=_edit_check, solve=_edit_solve,
    ),
    Task(
        id="hidden-folder",
        prompt=(
            "Which Node version does this repository's release workflow use? Reply with that version number and "
            "nothing else."
        ),
        setup=_hidden_setup, check=_hidden_check, solve=_hidden_solve,
    ),
    Task(
        id="hanging-test",
        prompt=(
            "Run this project's tests with pytest. One test fails: tell me the value its assertion reports in "
            "place of the expected one. One test never finishes: tell me its name. Do not change any file."
        ),
        setup=_hang_setup, check=_hang_check, solve=_hang_solve, timeout_s=600.0,
    ),
]
