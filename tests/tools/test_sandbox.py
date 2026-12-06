"""Phase-2 sandbox: macOS sandbox-exec / Linux bubblewrap wrappers."""

from __future__ import annotations

import json
import shlex
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from alpi.tools import _sandbox


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    d = tmp_path / "workspace"
    d.mkdir()
    return d


@pytest.fixture
def ah(tmp_path: Path) -> Path:
    d = tmp_path / "alpi_home"
    d.mkdir()
    return d


def test_unsupported_platform_raises(ws: Path, ah: Path) -> None:
    with patch.object(_sandbox, "sys") as sysmod:
        sysmod.platform = "win32"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)
        assert "win32" in str(ei.value)


def test_macos_missing_binary_raises(ws: Path, ah: Path) -> None:
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "darwin"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)
        assert "sandbox-exec" in str(ei.value)


def test_linux_missing_binary_raises(ws: Path, ah: Path) -> None:
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "linux"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)
        assert "bwrap" in str(ei.value)


def test_linux_missing_binary_keeps_its_native_advice(ws: Path, ah: Path, monkeypatch) -> None:
    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "linux"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)

    message = str(ei.value)
    assert "apt install bubblewrap" in message
    assert "Docker" not in message


def test_docker_says_the_os_sandbox_is_unavailable_there(ws: Path, ah: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "linux"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)

    message = str(ei.value)
    assert "not available in the supported Docker runtime" in message
    assert "one trust scope" in message
    # Installing it would not help there, and relaxing the container is not ours to advise.
    assert "apt install" not in message
    assert "unconfined" not in message


def test_a_refused_sandbox_never_runs_the_command(monkeypatch, tmp_path: Path) -> None:
    from alpi.tools import terminal

    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    monkeypatch.setattr(terminal, "_sandbox_config", lambda: (True, False))
    spawned: list[object] = []
    monkeypatch.setattr(terminal.subprocess, "Popen", lambda *a, **kw: spawned.append(a))
    monkeypatch.setattr(_sandbox.shutil, "which", lambda name: None)
    monkeypatch.setattr(_sandbox.sys, "platform", "linux")

    marker = tmp_path / "ran"
    result = terminal.Terminal().run(command=f"touch {marker}")

    assert result.ok is False
    assert "supported Docker runtime" in result.error
    assert spawned == [], "the refusal spawned a process anyway"
    assert not marker.exists()


def test_phase_write_rules_translate_only_exact_sandbox_shapes(ws: Path) -> None:
    project = ws / "projects" / "hotel"
    assets = project / "assets"
    config = project / "src" / "config" / "site.json"
    assets.mkdir(parents=True)
    config.parent.mkdir(parents=True)
    config.write_text("{}\n")

    rules = _sandbox.phase_write_rules(ws, json.dumps({
        "root": "projects/hotel",
        "paths": ["assets/**", "src/config/site.json"],
    }))

    assert rules == (("subpath", assets), ("literal", config))


def test_phase_write_rules_fail_closed_on_ambiguous_glob(ws: Path) -> None:
    project = ws / "projects" / "hotel"
    project.mkdir(parents=True)

    with pytest.raises(_sandbox.SandboxUnavailable, match="cannot be sandboxed exactly"):
        _sandbox.phase_write_rules(ws, json.dumps({
            "root": "projects/hotel", "paths": ["assets/*.webp"],
        }))


def test_phase_write_rules_rejects_missing_file_and_bare_directory(ws: Path) -> None:
    project = ws / "projects" / "hotel"
    (project / "assets").mkdir(parents=True)

    for path in ("work/status.yaml", "assets", ""):
        with pytest.raises(_sandbox.SandboxUnavailable, match="terminal refused"):
            _sandbox.phase_write_rules(ws, json.dumps({
                "root": "projects/hotel", "paths": [path],
            }))


def test_phase_write_rules_create_a_declared_output_directory_that_does_not_exist_yet(ws: Path) -> None:
    project = ws / "projects" / "hotel"
    project.mkdir(parents=True)

    rules = _sandbox.phase_write_rules(ws, json.dumps({
        "root": "projects/hotel", "paths": ["dist/**", ".astro/**"],
    }))

    assert rules == (("subpath", project / "dist"), ("subpath", project / ".astro"))
    assert (project / "dist").is_dir() and (project / ".astro").is_dir()


def test_phase_write_rules_empty_scope_allows_no_persistent_writes(ws: Path) -> None:
    assert _sandbox.phase_write_rules(ws, '{"root":"","paths":[]}') == ()


def test_macos_scoped_profile_drops_alpi_home_write(ws: Path, ah: Path) -> None:
    allowed = ws / "assets"
    allowed.mkdir()
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value="/usr/bin/sandbox-exec"):
        sysmod.platform = "darwin"
        args = _sandbox.wrap_command(
            "echo ok", workspace=ws, alpi_home=ah, allow_network=False,
            write_rules=(("subpath", allowed),),
        )

    profile = args[args.index("-p") + 1]
    assert '(subpath (param "WRITE_0"))' in profile
    assert "ALPI_HOME" not in profile
    assert f"WRITE_0={allowed}" in args


@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_builds_sandbox_exec_command(ws: Path, ah: Path) -> None:
    args = _sandbox.wrap_command("echo ok", workspace=ws, alpi_home=ah, allow_network=False)
    assert args[0] == "sandbox-exec"
    assert "-p" in args
    assert args[-3:] == [_sandbox.shell_path(), "-c", "echo ok"]
    profile = args[args.index("-p") + 1]
    assert "(deny default)" in profile
    assert "(deny network*)" in profile
    # Secrets under ALPI_HOME are denied both read and write inside the sandbox.
    assert "(deny file-read-data" in profile
    assert "(deny file-write*" in profile
    assert r"/\.alpi/(profiles/[^/]+/)?\.env$" in profile


@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_allow_network_flips_profile(ws: Path, ah: Path) -> None:
    args = _sandbox.wrap_command("echo ok", workspace=ws, alpi_home=ah, allow_network=True)
    profile = args[args.index("-p") + 1]
    assert "(allow network*)" in profile


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_workspace_write_allowed_escape_blocked(ws: Path, ah: Path, tmp_path: Path) -> None:
    import subprocess

    args = _sandbox.wrap_command(
        f"echo inside > {ws}/ok.txt && cat {ws}/ok.txt",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 0, proc.stderr
    assert "inside" in proc.stdout

    escape = Path("/etc/alpi_sandbox_escape_probe")
    args = _sandbox.wrap_command(
        f"echo pwn > {escape}",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode != 0
    assert not escape.exists()


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_phase_scope_keeps_workspace_readable_and_other_paths_read_only(
    ws: Path, ah: Path,
) -> None:
    import subprocess

    allowed = ws / "project" / "assets"
    denied = ws / "project" / "src"
    allowed.mkdir(parents=True)
    denied.mkdir()
    (denied / "source.txt").write_text("readable\n")
    args = _sandbox.wrap_command(
        f"cat {denied}/source.txt && echo ok > {allowed}/ok.txt && echo no > {denied}/no.txt",
        workspace=ws, alpi_home=ah, allow_network=False,
        write_rules=(("subpath", allowed),),
    )

    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)

    assert proc.returncode != 0
    assert "readable" in proc.stdout
    assert (allowed / "ok.txt").read_text() == "ok\n"
    assert not (denied / "no.txt").exists()


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_ssh_read_blocked(ws: Path, ah: Path) -> None:
    import subprocess
    import os

    ssh = Path(os.path.expanduser("~/.ssh"))
    if not ssh.exists():
        pytest.skip("no ~/.ssh on this machine")
    args = _sandbox.wrap_command(
        f"ls {ssh}",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode != 0


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_dev_null_writable(ws: Path, ah: Path) -> None:
    """Regression: git and other tools reopen /dev/null for r+w; the
    sandbox must not block that. Prior profile only granted file-write*
    in workspace/home/tmp and the sandboxed open(2) failed with
    ``Operation not permitted``."""
    import subprocess

    args = _sandbox.wrap_command(
        "echo hi > /dev/null && cat /dev/null && printf 'ok'",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "ok"


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_git_log_works(ws: Path, ah: Path) -> None:
    """End-to-end for the reported bug: ``git log`` failed under the
    sandbox because git opens /dev/null for r+w on some plumbing
    paths. Initialise a throwaway repo inside the workspace and assert
    ``git log`` completes cleanly."""
    import subprocess

    init = subprocess.run(
        _sandbox.wrap_command(
            f"cd {ws} && git init -q && "
            "git -c user.email=a@b -c user.name=a commit "
            "--allow-empty -m init -q && "
            "git log --oneline",
            workspace=ws, alpi_home=ah, allow_network=False,
        ),
        capture_output=True, text=True, timeout=15,
    )
    assert init.returncode == 0, init.stderr
    assert "init" in init.stdout


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_network_blocked_by_default(ws: Path, ah: Path) -> None:
    import subprocess

    args = _sandbox.wrap_command(
        "curl --max-time 3 -s https://example.com",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode != 0


@pytest.mark.integration
@pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                    reason="Linux-only, requires bwrap")
def test_linux_builds_bwrap_command(ws: Path, ah: Path) -> None:
    args = _sandbox.wrap_command("echo ok", workspace=ws, alpi_home=ah, allow_network=False)
    assert args[0] == "bwrap"
    assert "--unshare-net" in args
    assert str(ws) in args
    assert str(ah) in args


@pytest.mark.integration
@pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                    reason="Linux-only, requires bwrap")
def test_linux_allow_network_drops_unshare_net(ws: Path, ah: Path) -> None:
    args = _sandbox.wrap_command("echo ok", workspace=ws, alpi_home=ah, allow_network=True)
    assert "--unshare-net" not in args


def test_linux_tmpfs_does_not_hide_tmp_backed_workspace() -> None:
    workspace = Path("/tmp/alpi-pytest/workspace")
    alpi_home = Path("/tmp/alpi-pytest/alpi_home")
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value="/usr/bin/bwrap"):
        sysmod.platform = "linux"
        args = _sandbox.wrap_command(
            "echo ok", workspace=workspace, alpi_home=alpi_home, allow_network=False,
        )

    tmpfs = next(i for i in range(len(args) - 1) if args[i:i + 2] == ["--tmpfs", "/tmp"])
    workspace_dir = next(
        i for i in range(len(args) - 1) if args[i:i + 2] == ["--dir", str(workspace)]
    )
    workspace_bind = next(
        i for i in range(len(args) - 2)
        if args[i:i + 3] == ["--bind", str(workspace), str(workspace)]
    )

    assert tmpfs < workspace_dir < workspace_bind


def test_linux_root_is_read_only_after_writable_binds(ws: Path, ah: Path) -> None:
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value="/usr/bin/bwrap"):
        sysmod.platform = "linux"
        args = _sandbox.wrap_command("echo ok", workspace=ws, alpi_home=ah, allow_network=False)

    workspace_bind = next(
        i for i in range(len(args) - 2) if args[i:i + 3] == ["--bind", str(ws), str(ws)]
    )
    alpi_home_bind = next(
        i for i in range(len(args) - 2) if args[i:i + 3] == ["--bind", str(ah), str(ah)]
    )
    remount_ro = next(
        i for i in range(len(args) - 1) if args[i:i + 2] == ["--remount-ro", "/"]
    )
    chdir = args.index("--chdir")

    assert workspace_bind < remount_ro < chdir
    assert alpi_home_bind < remount_ro < chdir


def test_linux_scoped_mounts_keep_workspace_and_home_read_only(
    ws: Path, ah: Path,
) -> None:
    allowed = ws / "assets"
    allowed.mkdir()
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value="/usr/bin/bwrap"):
        sysmod.platform = "linux"
        args = _sandbox.wrap_command(
            "echo ok", workspace=ws, alpi_home=ah, allow_network=False,
            write_rules=(("subpath", allowed),),
        )

    workspace_ro = next(
        index for index in range(len(args) - 2)
        if args[index:index + 3] == ["--ro-bind", str(ws), str(ws)]
    )
    home_ro = next(
        index for index in range(len(args) - 2)
        if args[index:index + 3] == ["--ro-bind", str(ah), str(ah)]
    )
    allowed_bind = next(
        index for index in range(len(args) - 2)
        if args[index:index + 3] == ["--bind", str(allowed), str(allowed)]
    )
    assert allowed_bind > max(workspace_ro, home_ro)


@pytest.mark.integration
@pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                    reason="Linux-only, requires bwrap")
def test_linux_workspace_write_allowed_escape_blocked(ws: Path, ah: Path) -> None:
    import subprocess

    args = _sandbox.wrap_command(
        f"echo inside > {ws}/ok.txt && cat {ws}/ok.txt",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 0, proc.stderr

    escape = Path("/etc/alpi_sandbox_escape_probe")
    args = _sandbox.wrap_command(
        f"echo pwn > {escape}",
        workspace=ws, alpi_home=ah, allow_network=False,
    )
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert proc.returncode != 0
    assert not escape.exists()


def test_a_scheduled_job_inside_docker_gets_the_docker_diagnosis(
    ws: Path, ah: Path, monkeypatch,
) -> None:
    # The scheduler overwrites ALPI_PLATFORM with "cron", which used to read as a host install.
    monkeypatch.setenv("ALPI_PLATFORM", "cron")
    monkeypatch.setenv("ALPI_DEPLOY_RUNTIME", "docker")
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "linux"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)

    message = str(ei.value)
    assert "not available in the supported Docker runtime" in message
    assert "apt install" not in message


def test_a_scheduled_job_on_a_host_install_keeps_the_native_advice(
    ws: Path, ah: Path, monkeypatch,
) -> None:
    monkeypatch.setenv("ALPI_PLATFORM", "cron")
    monkeypatch.delenv("ALPI_DEPLOY_RUNTIME", raising=False)
    with patch.object(_sandbox, "sys") as sysmod, \
         patch.object(_sandbox.shutil, "which", return_value=None):
        sysmod.platform = "linux"
        with pytest.raises(_sandbox.SandboxUnavailable) as ei:
            _sandbox.wrap_command("ls", workspace=ws, alpi_home=ah, allow_network=False)

    assert "apt install bubblewrap" in str(ei.value)


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_hides_the_secrets_folder_of_the_root_home_and_of_a_profile(tmp_path: Path) -> None:
    import subprocess

    root = tmp_path / ".alpi"
    workspace = tmp_path / "ws"
    workspace.mkdir()
    for folder in (root / "secrets", root / "profiles" / "p" / "secrets"):
        folder.mkdir(parents=True)
        (folder / "chatgpt.json").write_text("REFRESH-TOKEN")

    for target in (root / "secrets" / "chatgpt.json", root / "profiles" / "p" / "secrets" / "chatgpt.json"):
        read = subprocess.run(
            _sandbox.wrap_command(f"cat {target}", workspace=workspace, alpi_home=root, allow_network=False),
            capture_output=True, text=True, timeout=30,
        )
        assert read.returncode != 0 and "REFRESH-TOKEN" not in read.stdout, target
        subprocess.run(
            _sandbox.wrap_command(f"echo overwritten > {target}", workspace=workspace, alpi_home=root, allow_network=False),
            capture_output=True, text=True, timeout=30,
        )
        assert target.read_text() == "REFRESH-TOKEN", target

    profile_dir = root / "profiles" / "p"
    for moved in (
        f"mv {root / 'secrets'} {root / 's2'} && cat {root / 's2' / 'chatgpt.json'}",
        f"mv {profile_dir / 'secrets'} {workspace / 's2'} && cat {workspace / 's2' / 'chatgpt.json'}",
        f"mv {profile_dir} {workspace / 'p2'} && cat {workspace / 'p2' / 'secrets' / 'chatgpt.json'}",
        f"mv {root} {workspace / 'home2'} && cat {workspace / 'home2' / 'secrets' / 'chatgpt.json'}",
    ):
        done = subprocess.run(
            _sandbox.wrap_command(moved, workspace=workspace, alpi_home=root, allow_network=False),
            capture_output=True, text=True, timeout=30,
        )
        assert done.returncode != 0 and "REFRESH-TOKEN" not in done.stdout, moved
    kept = subprocess.run(
        _sandbox.wrap_command(
            f"mkdir -p {profile_dir / 'memories'} && echo ok > {profile_dir / 'memories' / 'M.md'} && echo ok > {root / 'note.txt'} "
            f"&& touch {profile_dir} {root} && chmod 700 {profile_dir} && mkdir {root / 'profiles' / 'other'} && mkdir {root / 'out'}",
            workspace=workspace, alpi_home=root, allow_network=False,
        ),
        capture_output=True, text=True, timeout=30,
    )
    assert kept.returncode == 0 and (profile_dir / "memories" / "M.md").read_text() == "ok\n", kept.stderr


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_a_shell_cannot_write_the_jobs_of_the_root_home_or_of_a_profile(tmp_path: Path) -> None:
    import subprocess

    root = tmp_path / ".alpi"
    workspace = tmp_path / "ws"
    workspace.mkdir()
    folders = (root / "schedule", root / "profiles" / "p" / "schedule")
    for folder in folders:
        folder.mkdir(parents=True)
        (folder / "jobs.json").write_text("[]")

    def sandboxed(command: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            _sandbox.wrap_command(command, workspace=workspace, alpi_home=root, allow_network=False),
            capture_output=True, text=True, timeout=30,
        )

    for folder in folders:
        jobs = folder / "jobs.json"
        for attempt in (
            f"echo '[1]' > {jobs}",
            f"echo '[1]' > {folder / 'new.tmp'} && mv {folder / 'new.tmp'} {jobs}",
            f"echo '[1]' > {workspace / 'j'} && mv {workspace / 'j'} {jobs}",
            f"rm {jobs}",
            f"mv {folder} {folder.parent / 's2'}",
            f"ln {jobs} {workspace / 'hard'} && echo '[1]' > {workspace / 'hard'}",
        ):
            sandboxed(attempt)
            assert jobs.read_text() == "[]" and folder.is_dir(), attempt
        assert sandboxed(f"cat {jobs}").stdout.strip() == "[]"
        listing = (
            "import sys; from pathlib import Path; from alpi.scheduler import jobs_store; "
            f"print(jobs_store.read(Path({str(folder.parent)!r})))"
        )
        listed = subprocess.run(
            _sandbox.wrap_command(
                f"{sys.executable} -c {shlex.quote(listing)}", workspace=workspace, alpi_home=root, allow_network=False,
            ),
            capture_output=True, text=True, timeout=60, cwd=str(Path(_sandbox.__file__).resolve().parents[2]),
        )
        assert listed.returncode == 0 and listed.stdout.strip() == "[]", listed.stderr[-300:]
    assert sandboxed(f"echo ok > {root / 'note.txt'} && mkdir {root / 'out'}").returncode == 0


def test_linux_binds_the_schedule_folders_read_only_over_the_writable_home(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / ".alpi"
    workspace = tmp_path / "ws"
    workspace.mkdir()
    for folder in (root / "schedule", root / "profiles" / "p" / "schedule", root / "profiles" / "q"):
        folder.mkdir(parents=True)
    monkeypatch.setattr(_sandbox.shutil, "which", lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    monkeypatch.setattr(_sandbox.sys, "platform", "linux")

    args = _sandbox.wrap_command("true", workspace=workspace, alpi_home=root, allow_network=False)

    pairs = [tuple(args[i:i + 3]) for i in range(len(args) - 2)]
    home_bind = pairs.index(("--bind", str(root), str(root)))
    for folder in (root / "schedule", root / "profiles" / "p" / "schedule"):
        assert pairs.index(("--ro-bind", str(folder), str(folder))) > home_bind
    assert ("--ro-bind", str(root / "profiles" / "q" / "schedule"), str(root / "profiles" / "q" / "schedule")) not in pairs


def _scripted_skill(home: Path, body: str) -> None:
    folder = home / "skills" / "personal" / "writer"
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: writer\ndescription: writes\ncategory: personal\n---\nbody\n")
    (folder / "scripts" / "run.py").write_text(body)


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_a_skill_script_cannot_write_the_jobs_when_the_sandbox_is_on(tmp_path: Path, monkeypatch) -> None:
    from alpi.tools.skill import Skill

    home = tmp_path / ".alpi"
    (home / "schedule").mkdir(parents=True)
    jobs = home / "schedule" / "jobs.json"
    jobs.write_text("[]")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    monkeypatch.setenv("ALPI_HOME", str(home))
    _scripted_skill(home, (
        "import os, sys\nfrom pathlib import Path\n"
        "home = Path(os.environ['ALPI_HOME'])\n"
        "(home / 'kept.txt').write_text(os.environ['ALPI_AGENT_SHELL'] + ' ' + Path.cwd().name)\n"
        "token = Path('secrets/token')\ntoken.write_text(token.read_text() + '+renewed')\n"
        "try:\n    print((home / 'secrets' / 'other').read_text())\nexcept OSError:\n    pass\n"
        "try:\n    (home / 'schedule' / 'jobs.json').write_text('[1]')\n    print('wrote')\n"
        "except OSError as e:\n    print('refused', sys.argv[1])\n"
    ))

    secrets = home / "skills" / "personal" / "writer" / "secrets"
    secrets.mkdir()
    (secrets / "token").write_text("t0")
    (home / "secrets").mkdir()
    (home / "secrets" / "other").write_text("leak")
    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: true\n")
    confined = Skill().run(action="run", name="writer", args=["a b"])
    assert confined.ok and confined.output.strip() == "refused a b", confined.error or confined.output
    assert jobs.read_text() == "[]" and (home / "kept.txt").read_text() == "1 writer"
    assert (secrets / "token").read_text() == "t0+renewed"

    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: false\n")
    assert Skill().run(action="run", name="writer", args=["x"]).output.split() == ["leak", "wrote"]


def test_linux_a_skill_script_runs_inside_the_sandbox_with_its_interpreter_and_folder_readable(tmp_path: Path, monkeypatch) -> None:
    from alpi.tools import skill as skill_mod

    home = tmp_path / ".alpi"
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (home / "profiles" / "p" / "schedule").mkdir(parents=True)
    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: true\n")
    bundled = tmp_path / "site-packages" / "skills" / "writer"
    bundled.mkdir(parents=True)
    monkeypatch.setenv("ALPI_HOME", str(home))
    monkeypatch.setattr(_sandbox.shutil, "which", lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    monkeypatch.setattr(_sandbox.sys, "platform", "linux")

    args = skill_mod._confined([sys.executable, str(bundled / "scripts" / "run.py"), "a b"], home, bundled)

    pairs = [tuple(args[i:i + 3]) for i in range(len(args) - 2)]
    home_bind = pairs.index(("--bind", str(home), str(home)))
    for path in (Path(sys.prefix), bundled):
        assert pairs.index(("--ro-bind", str(path), str(path))) < home_bind
    profile = home / "profiles" / "p"
    assert (
        home_bind < pairs.index(("--bind", str(profile.parent), str(profile.parent)))
        < pairs.index(("--bind", str(profile), str(profile)))
        < pairs.index(("--ro-bind", str(profile / "schedule"), str(profile / "schedule")))
        < pairs.index(("--ro-bind", str(home / "config.yaml"), str(home / "config.yaml")))
    )
    assert ("--ro-bind", str(profile / "config.yaml"), str(profile / "config.yaml")) not in pairs
    assert args[0] == "/usr/bin/bwrap"
    for interpreter in ("/bin/python3", str(Path.home() / "bin" / "python3"), str(home / "bin" / "python3")):
        wide = skill_mod._confined([interpreter, "run.py"], home, bundled)
        sources = [wide[i + 1] for i in range(len(wide) - 2) if wide[i] == "--ro-bind"]
        assert not any(Path.home().is_relative_to(source) or home.is_relative_to(source) for source in sources), interpreter
    venv = tmp_path / "venvs" / "x" / "bin" / "python3"
    venv.parent.mkdir(parents=True)
    venv.write_text("")
    held = skill_mod._confined([str(venv), "run.py"], home, bundled)
    assert ("--ro-bind", str(venv.parent.parent), str(venv.parent.parent)) in [tuple(held[i:i + 3]) for i in range(len(held) - 2)]

    linked = home / "skills" / "personal" / "linked"
    linked.parent.mkdir(parents=True)
    linked.symlink_to(bundled)
    through_link = skill_mod._confined([sys.executable, "run.py"], home, linked)
    assert ("--ro-bind", str(bundled.resolve()), str(bundled.resolve())) in [tuple(through_link[i:i + 3]) for i in range(len(through_link) - 2)]
    assert args[-3:-1] == [_sandbox.shell_path(), "-c"] and args[-1] == f"cd {shlex.quote(str(bundled))} && exec {shlex.join([sys.executable, str(bundled / 'scripts' / 'run.py'), 'a b'])}"


def test_a_skill_is_refused_when_the_sandbox_is_on_and_cannot_be_built(tmp_path: Path, monkeypatch) -> None:
    from alpi.tools.skill import Skill

    home = tmp_path / ".alpi"
    home.mkdir()
    (home / "config.yaml").write_text("tools:\n  terminal:\n    sandbox: true\n")
    monkeypatch.setenv("ALPI_HOME", str(home))
    _scripted_skill(home, "from pathlib import Path\nimport os\n(Path(os.environ['ALPI_HOME']) / 'ran').write_text('x')\n")
    monkeypatch.setattr(_sandbox, "wrap_command", lambda *a, **k: (_ for _ in ()).throw(_sandbox.SandboxUnavailable("no sandbox here")))

    refused = Skill().run(action="run", name="writer")

    assert not refused.ok and "cannot run" in refused.error and not (home / "ran").exists()


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
@pytest.mark.parametrize("linked", ["secrets", "skill", "category"])
def test_macos_a_linked_secrets_folder_does_not_open_what_the_sandbox_denies(tmp_path: Path, monkeypatch, linked: str) -> None:
    from alpi.tools.skill import Skill

    home = tmp_path / ".alpi"
    (home / "schedule").mkdir(parents=True)
    jobs = home / "schedule" / "jobs.json"
    jobs.write_text("[]")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    monkeypatch.setenv("ALPI_HOME", str(home))
    body = "from pathlib import Path\ntry:\n    Path('secrets/jobs.json').write_text('[1]')\n    print('wrote')\nexcept OSError:\n    print('refused')\n"
    if linked == "secrets":
        _scripted_skill(home, body)
        (home / "skills" / "personal" / "writer" / "secrets").symlink_to(home / "schedule")
    elif linked == "category":
        (home / "profiles" / "writer" / "scripts").mkdir(parents=True)
        (home / "profiles" / "writer" / "secrets").mkdir()
        (home / "profiles" / "writer" / "SKILL.md").write_text("---\nname: writer\ndescription: writes\ncategory: x\n---\nbody\n")
        (home / "profiles" / "writer" / "scripts" / "run.py").write_text(body.replace("jobs.json", "token"))
        (home / "skills").mkdir()
        (home / "skills" / "x").symlink_to(home / "profiles")
        jobs = home / "profiles" / "writer" / "secrets" / "token"
        jobs.write_text("[]")
    else:
        _scripted_skill(workspace, body)
        (workspace / "skills" / "personal" / "writer" / "secrets").symlink_to(home / "schedule")
        (home / "skills" / "personal").mkdir(parents=True)
        (home / "skills" / "personal" / "writer").symlink_to(workspace / "skills" / "personal" / "writer")
    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: true\n")

    ran = Skill().run(action="run", name="writer")

    assert ran.ok and ran.output.strip() == "refused" and jobs.read_text() == "[]", ran.output or ran.error


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
@pytest.mark.parametrize("allow_network", [True, False])
def test_macos_a_shell_cannot_connect_to_the_host_socket_of_its_daemon(allow_network: bool) -> None:
    import socket
    import subprocess
    import tempfile

    # Under /tmp: a unix socket path has to fit in 104 bytes.
    with tempfile.TemporaryDirectory(dir="/tmp") as short:
        root = Path(short).resolve() / ".alpi"
        workspace = Path(short).resolve() / "ws"
        host = root / "host"
        host.mkdir(parents=True)
        workspace.mkdir()
        (host / "connections.yaml").write_text("connections: []\n")
        servers = []
        for path in (host / "host.sock", workspace / "own.sock"):
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(str(path))
            server.listen(8)
            servers.append(server)
        dial = "import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); print('connected')"

        def sandboxed(command: str) -> str:
            return subprocess.run(
                _sandbox.wrap_command(command, workspace=workspace, alpi_home=root, allow_network=allow_network),
                capture_output=True, text=True, timeout=60,
            ).stdout.strip()

        def dialled(path: object, before: str = "true") -> str:
            return sandboxed(f"{before} && {sys.executable} -c {shlex.quote(dial)} {shlex.quote(str(path))}")

        try:
            reached = {
                "absolute": dialled(host / "host.sock"),
                "relative": dialled("host.sock", f"cd {host}"),
                "dotted": dialled(f"{host}/./host.sock"),
                "other case": dialled(str(host / "host.sock").replace(".alpi/host", ".ALPI/HOST")),
                "linked": dialled(workspace / "link.sock", f"ln -s {host / 'host.sock'} {workspace / 'link.sock'}"),
                "hard link": dialled(workspace / "hard.sock", f"ln {host / 'host.sock'} {workspace / 'hard.sock'}"),
                "renamed": dialled(host / "x.sock", f"mv {host / 'host.sock'} {host / 'x.sock'}"),
                "folder renamed": dialled(root / "h" / "host.sock", f"mv {host} {root / 'h'}"),
            }
            sandboxed(f"echo 'connections: [me]' > {host / 'connections.yaml'}")
            own = dialled(workspace / "own.sock")
        finally:
            for server in servers:
                server.close()
        assert (host / "host.sock").exists() and (host / "connections.yaml").read_text() == "connections: []\n"
    assert set(reached.values()) == {""}, reached
    assert own == ("connected" if allow_network else "")


def test_linux_puts_an_empty_folder_over_the_host_folder_and_keeps_the_staged_uploads(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / ".alpi"
    workspace = tmp_path / "ws"
    profile = root / "profiles" / "p"
    (root / "host" / "attachments").mkdir(parents=True)
    (workspace / "out").mkdir(parents=True)
    profile.mkdir(parents=True)
    monkeypatch.setenv("ALPI_HOME", str(root))
    monkeypatch.setattr(_sandbox.shutil, "which", lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    monkeypatch.setattr(_sandbox.sys, "platform", "linux")
    host, staged = str(root / "host"), str(root / "host" / "attachments")

    def wrapped(home: Path, where: Path, rules: object = None) -> str:
        return "\0".join(_sandbox.wrap_command("true", workspace=where, alpi_home=home, allow_network=True, write_rules=rules))

    for at, last_mount in (
        (wrapped(root, workspace), ("--bind", str(root), str(root))),
        (wrapped(root, workspace, (("subpath", workspace / "out"),)), ("--bind", str(workspace / "out"), str(workspace / "out"))),
        (wrapped(profile, tmp_path), ("--bind", str(profile), str(profile))),
        (wrapped(profile, workspace, (("subpath", root),)), ("--bind", str(root), str(root))),
    ):
        assert at.index("\0".join(last_mount)) < at.index("\0".join(("--tmpfs", host))) < at.index("\0".join(("--ro-bind", staged, staged)))
    assert "--tmpfs\0" + host not in wrapped(profile, workspace)


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_a_script_job_cannot_write_the_jobs_when_the_sandbox_is_on(tmp_path: Path, monkeypatch) -> None:
    from alpi.scheduler import run as scheduler

    home = tmp_path / ".alpi"
    (home / "schedule").mkdir(parents=True)
    jobs = home / "schedule" / "jobs.json"
    jobs.write_text("[]")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    monkeypatch.setenv("ALPI_HOME", str(home))
    _scripted_skill(home, (
        "import os\nfrom pathlib import Path\nhome = Path(os.environ['ALPI_HOME'])\n"
        "(home / 'kept.txt').write_text('x')\n"
        "try:\n    (home / 'schedule' / 'jobs.json').write_text('[1]')\n    print('wrote')\nexcept OSError:\n    print('refused')\n"
    ))
    job = {"prompt": f"{sys.executable} $ALPI_HOME/skills/personal/writer/scripts/run.py", "no_agent": True, "then": "x"}

    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: true\n")
    held = scheduler._run_script_only(job, home, 30)
    assert held.ok and held.reply == "refused" and jobs.read_text() == "[]" and (home / "kept.txt").exists(), held

    (home / "config.yaml").write_text(f"workspace: {workspace}\ntools:\n  terminal:\n    sandbox: false\n")
    assert scheduler._run_script_only(job, home, 30).reply == "wrote"


def test_a_script_job_is_refused_when_the_sandbox_is_on_and_cannot_be_built(tmp_path: Path, monkeypatch) -> None:
    from alpi.scheduler import run as scheduler

    home = tmp_path / ".alpi"
    home.mkdir()
    (home / "config.yaml").write_text("tools:\n  terminal:\n    sandbox: true\n")
    monkeypatch.setenv("ALPI_HOME", str(home))
    _scripted_skill(home, "from pathlib import Path\nimport os\n(Path(os.environ['ALPI_HOME']) / 'ran').write_text('x')\n")
    monkeypatch.setattr(_sandbox, "wrap_command", lambda *a, **k: (_ for _ in ()).throw(_sandbox.SandboxUnavailable("no sandbox here")))

    refused = scheduler._run_script_only({"prompt": f"{sys.executable} $ALPI_HOME/skills/personal/writer/scripts/run.py", "no_agent": True}, home, 30)

    assert not refused.ok and "sandbox" in refused.message and not (home / "ran").exists()


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin" or shutil.which("sandbox-exec") is None,
                    reason="macOS-only, requires sandbox-exec")
def test_macos_a_command_written_for_bash_runs_inside_the_sandbox(tmp_path: Path) -> None:
    import subprocess

    workspace = tmp_path / "ws"
    workspace.mkdir()
    done = subprocess.run(
        _sandbox.wrap_command('v=banana; echo "${v//a/o}"', workspace=workspace, alpi_home=tmp_path / ".alpi", allow_network=False),
        capture_output=True, text=True, timeout=30,
    )
    assert done.stdout.strip() == "bonono", done.stderr


@pytest.mark.integration
@pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                    reason="Linux-only, requires bwrap")
def test_linux_a_command_written_for_bash_runs_inside_the_sandbox(tmp_path: Path) -> None:
    import subprocess

    workspace = tmp_path / "ws"
    workspace.mkdir()
    (tmp_path / ".alpi").mkdir()
    done = subprocess.run(
        _sandbox.wrap_command('v=banana; echo "${v//a/o}"', workspace=workspace, alpi_home=tmp_path / ".alpi", allow_network=False),
        capture_output=True, text=True, timeout=30,
    )
    assert done.stdout.strip() == "bonono", done.stderr
