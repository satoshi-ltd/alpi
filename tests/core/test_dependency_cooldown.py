from pathlib import Path
import re
import shlex
import tomllib

import pytest
import yaml
from packaging.specifiers import SpecifierSet


ROOT = Path(__file__).resolve().parents[2]
PIP_BOOTSTRAP = "pip==26.2.1"


def _cooldown_days() -> int:
    span = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["uv"]["exclude-newer"]
    match = re.fullmatch(r"(\d+) days", span)
    assert match, span
    return int(match.group(1))


def _commands(script):
    return [
        shlex.split(line)
        for line in re.split(r"&&|;|\n", script.replace("\\\n", " "))
        if re.match(r"^\s*(?:RUN\s+(?:--\S+\s+)*)?(?:sudo )?(?:python3? -m pip|pip3?|uv|uvx)\s", line)
    ]


def _check_pip(command):
    command = command[1:] if command[0] == "sudo" else command
    args = command[command.index("install") + 1 :]
    if PIP_BOOTSTRAP in args:
        assert args == ["--upgrade", PIP_BOOTSTRAP], command
    else:
        assert ["--uploaded-prior-to", f"P{_cooldown_days()}D"] == args[:2], command


def test_uv_lock_records_the_pyproject_cooldown():
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    assert lock["options"]["exclude-newer-span"] == f"P{_cooldown_days()}D"


def test_docker_image_installs_with_the_same_cooldown():
    commands = _commands((ROOT / "docker/Dockerfile").read_text())
    installs = [command for command in commands if "pip" in command and "install" in command]
    assert len(installs) == 3
    for command in installs:
        _check_pip(command)


def test_docker_image_installs_only_what_uv_lock_records():
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    assert re.search(r"^COPY [^\n]*\buv\.lock\b", dockerfile, re.M)
    commands = _commands(dockerfile)
    exports = [c for c in commands if "uv" in c and c[c.index("uv") + 1 : c.index("uv") + 2] == ["export"]]
    assert len(exports) == 1 and {"--frozen", "--no-dev", "--no-cache"} <= set(exports[0]) and "--no-hashes" not in exports[0]
    assert "useradd" in dockerfile.split("uv export", 1)[1], "uv must not touch $HOME before useradd creates it"
    resolving = []
    for command in commands:
        if "pip" not in command or "install" not in command:
            continue
        args = command[command.index("install") + 1 :]
        if args == ["--upgrade", PIP_BOOTSTRAP]:
            continue
        if "--no-deps" not in args or ("-r" not in args and "--no-build-isolation" not in args):
            resolving.append(command)
        if "-r" in args:
            assert "--require-hashes" in args, command
    assert not resolving, f"a pip install resolves dependencies outside uv.lock: {resolving}"


@pytest.mark.parametrize("name", ["pull-request.yml", "publish.yml"])
def test_ci_installs_with_the_same_cooldown(name):
    workflow = yaml.safe_load((ROOT / ".github/workflows" / name).read_text())
    installs = []
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            installs.extend(
                command
                for command in _commands(step.get("run", ""))
                if "pip" in command and "install" in command
            )
    assert len(installs) == (4 if name == "pull-request.yml" else 2)
    for command in installs:
        _check_pip(command)


def test_release_build_tools_and_smoke_install_use_the_cooldown():
    workflow = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())
    commands = [
        command
        for job in workflow["jobs"].values()
        for step in job.get("steps", [])
        for command in _commands(step.get("run", ""))
        if command[0] in ("uv", "uvx") and command[:3] != ["uv", "export", "--frozen"]
    ]
    assert len(commands) == 4
    for command in commands:
        index = command.index("--exclude-newer") if "--exclude-newer" in command else -1
        assert index >= 0, command
        assert command[index + 1] == f"{_cooldown_days()} days", command


def test_every_workflow_pip_install_uses_the_cooldown():
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        workflow = yaml.safe_load(path.read_text())
        for job in workflow["jobs"].values():
            for step in job.get("steps", []):
                for command in _commands(step.get("run", "")):
                    if "install" in command and any(word.startswith("pip") for word in command[:4]):
                        _check_pip(command)


def test_playwright_stays_below_the_release_whose_driver_broke_the_image():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    spec = next(d for d in deps if re.match(r"playwright(?![\w-])", d))
    assert not SpecifierSet(spec[len("playwright"):]).contains("1.65.0"), spec

