"""Unit tests for every registered tool (no LLM)."""

from __future__ import annotations

from pathlib import Path

import pytest

from alpi import tools
from alpi.tools.terminal import Terminal
from alpi.tools.edit_file import EditFile
from alpi.tools.delete_file import DeleteFile
from alpi.tools.read_file import ReadFile
from alpi.tools.search import Search
from alpi.tools.todo import Todo, bind_store, reset_store
from alpi.tools.write_file import WriteFile


EXPECTED_TOOLS = {
    "read_file", "read_image", "write_file", "edit_file", "delete_file", "terminal", "search",
    "todo", "web_search", "web_fetch", "web_extract", "schedule",
    "memory", "skill", "research", "delegate",
    "session_search", "email",
}


def test_registry_has_all_expected_tools() -> None:
    names = {cls.name for cls in tools.all_tools()}
    missing = EXPECTED_TOOLS - names
    assert not missing, f"missing tools: {missing}"


def test_read_write_roundtrip(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "hello.txt"
    assert WriteFile().run(path=str(target), content="hi alpi").ok
    r = ReadFile().run(path=str(target))
    assert r.ok and "hi alpi" in r.output


def test_edit_file_single_match(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "f.txt"
    WriteFile().run(path=str(target), content="foo bar baz")
    r = EditFile().run(path=str(target), old_string="bar", new_string="qux")
    assert r.ok and target.read_text() == "foo qux baz"


def test_edit_file_rejects_missing(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "f.txt"
    WriteFile().run(path=str(target), content="abc")
    assert not EditFile().run(path=str(target), old_string="X", new_string="Y").ok


def test_edit_file_rejects_multi_match(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "f.txt"
    WriteFile().run(path=str(target), content="a a a")
    assert not EditFile().run(path=str(target), old_string="a", new_string="b").ok


def test_delete_file_removes_workspace_file(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "obsolete.txt"
    target.write_text("obsolete")

    result = DeleteFile().run(path=str(target))

    assert result.ok
    assert not target.exists()


def test_delete_file_rejects_outside_workspace(
    tmp_home_no_env: Path, tmp_path_factory,
) -> None:
    outside = tmp_path_factory.mktemp("outside") / "baseline.json"
    outside.write_text("protected")

    result = DeleteFile().run(path=str(outside))

    assert not result.ok
    assert outside.read_text() == "protected"


def test_delete_file_rejects_workspace_symlink(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "target.txt"
    target.write_text("protected")
    link = tmp_home_no_env / "link.txt"
    link.symlink_to(target)

    result = DeleteFile().run(path=str(link))

    assert not result.ok
    assert target.exists()


def test_file_writes_follow_active_workgroup_phase_paths(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\n")
    allowed = tmp_home_no_env / "projects" / "hotel" / "src" / "content" / "page.json"
    denied = tmp_home_no_env / "projects" / "hotel" / "phase_baselines" / "content.json"
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "projects/hotel", "paths": ["src/content/**"],
    }))

    assert WriteFile().run(path=str(allowed), content="{}\n").ok
    result = WriteFile().run(path=str(denied), content="{}\n")
    assert not result.ok
    assert not denied.exists()


def test_the_text_advice_in_a_scoped_phase_names_a_place_write_file_accepts(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from alpi.tools._approval import unreadable_text_advice

    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\n")
    repo = tmp_home_no_env / "projects" / "hotel"
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({"root": "projects/hotel", "paths": ["docs/**"]}))

    advice = unreadable_text_advice()
    assert f"`{(repo / 'docs' / 'ALPI_MSG_<task>').resolve()}`" in advice and ".git" not in advice
    assert "do not stage it" in advice
    assert WriteFile().run(path=str(repo / "docs" / "ALPI_MSG"), content="it's done\n").ok
    assert not WriteFile().run(path=str(repo / ".git" / "ALPI_MSG"), content="it's done\n").ok


@pytest.mark.parametrize("scope", [
    '{"root": "", "paths": []}', "not json", '{"paths": ["index.html", "src/*.css"]}',
    '{"root": "../out", "paths": ["**"]}', '{"root": "projects/hotel", "paths": ["./docs/**"]}',
])
def test_the_text_advice_in_a_phase_with_no_writable_folder_offers_no_file(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, scope: str,
) -> None:
    from alpi.tools._approval import unreadable_text_advice

    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\n")
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", scope)
    advice = unreadable_text_advice()
    assert "write_file" not in advice and ".git" not in advice and "index.html" not in advice
    assert "in your reply" in advice


def test_the_text_advice_outside_a_phase_names_a_place_write_file_accepts(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools._approval import unreadable_text_advice

    monkeypatch.delenv("ALPI_WORKGROUP_WRITE_SCOPE", raising=False)
    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\n")
    git_dir = tmp_home_no_env / "projects" / "hotel" / ".git"
    git_dir.mkdir(parents=True)

    assert "<repo>/.git/ALPI_MSG" in unreadable_text_advice()
    assert WriteFile().run(path=str(git_dir / "ALPI_MSG_t1"), content="it's done\n").ok


def test_phase_scope_root_cannot_escape_workspace(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\n")
    target = tmp_home_no_env.parent / "outside.txt"
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "..", "paths": ["**"],
    }))

    result = WriteFile().run(path=str(target), content="blocked\n")

    assert not result.ok
    assert not target.exists()


def test_phase_scope_requires_configured_workspace(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    target = tmp_home_no_env / "projects" / "hotel" / "src" / "content" / "page.json"
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "projects/hotel", "paths": ["src/content/**"],
    }))

    result = WriteFile().run(path=str(target), content="{}\n")

    assert not result.ok
    assert "phase boundary" in (result.error or "")
    assert not target.exists()


def test_workspace_root_fails_closed_on_corrupt_config(
    tmp_home_no_env: Path,
) -> None:
    (tmp_home_no_env / "config.yaml").write_text("workspace: [unclosed\n")

    result = WriteFile().run(path="relative.txt", content="x\n")

    assert not result.ok
    assert "config failed to load" in (result.error or "")
    assert not (tmp_home_no_env / "relative.txt").exists()


def test_terminal_success() -> None:
    r = Terminal().run(command="echo hi")
    assert r.ok
    assert "hi" in r.output
    assert "[exit 0]" in r.output


def test_scoped_terminal_is_unavailable_in_docker(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    allowed = tmp_home_no_env / "project" / "assets"
    allowed.mkdir(parents=True)
    (tmp_home_no_env / "config.yaml").write_text(
        f"workspace: {tmp_home_no_env}\n"
    )
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "project", "paths": ["assets/**"],
    }))

    result = Terminal().run(command="true")

    assert not result.ok
    assert "unavailable during scoped workgroup phases in Docker" in result.error
    assert "Daemon gates still run" in result.error


def _docker_scoped_home(
    home: Path, monkeypatch: pytest.MonkeyPatch, *, opted_in: bool, paths: list,
    workspace: Path | None = None, sandbox: bool = False,
) -> Path:
    import json

    workspace = workspace or home
    project = workspace / "project"
    (project / "assets").mkdir(parents=True, exist_ok=True)
    keys = (["docker_scoped: true"] if opted_in else []) + (["sandbox: true"] if sandbox else [])
    (home / "config.yaml").write_text(
        f"workspace: {workspace}\n" + ("tools:\n  terminal:\n" + "".join(f"    {k}\n" for k in keys) if keys else "")
    )
    monkeypatch.setenv("ALPI_HOME", str(home))
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "project", "paths": paths, "phase": "setup", "owner": "pixel",
    }))
    return project


def test_opted_in_phase_owner_runs_terminal_in_docker(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import runtime
    from alpi.tools._paths import dispatch_tool_denies

    project = _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**", "src/**/*.md"])

    assert "terminal" not in dispatch_tool_denies()
    result = Terminal().run(command="echo built > assets/out.txt && echo done", cwd=str(project))

    assert result.ok, result.error
    assert "done" in result.output
    assert (project / "assets" / "out.txt").read_text().strip() == "built"
    assert runtime.is_docker()


@pytest.mark.parametrize("opt", ["docker_scoped: false", "docker_scoped: \"true\"", "docker_scoped: 1", "sandbox: false"])
def test_only_a_literal_true_opts_a_profile_in(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, opt: str,
) -> None:
    from alpi.tools._paths import dispatch_tool_denies

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=False, paths=["assets/**"])
    (tmp_home_no_env / "config.yaml").write_text(f"workspace: {tmp_home_no_env}\ntools:\n  terminal:\n    {opt}\n")

    assert "terminal" in dispatch_tool_denies()
    result = Terminal().run(command="true")
    assert not result.ok
    assert "unavailable during scoped workgroup phases in Docker" in result.error


@pytest.mark.parametrize("paths", [[], None, "assets/**", [""], [1], ["assets/**", ""]])
def test_opt_in_never_reaches_a_profile_that_does_not_own_the_phase(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, paths,
) -> None:
    from alpi.tools._paths import dispatch_tool_denies, dispatch_tool_deny_reasons

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=paths)

    assert "terminal" in dispatch_tool_denies()
    reason = dispatch_tool_deny_reasons(frozenset())["terminal"]
    if paths == []:
        assert "only for the profile that owns the phase" in reason and "@pixel" in reason
    else:
        assert "terminal is unavailable during scoped workgroup phase #setup in Docker" in reason
    result = Terminal().run(command="true")
    assert not result.ok
    assert "unavailable during scoped workgroup phases in Docker" in result.error


def test_opt_in_with_an_unreadable_scope_keeps_terminal_out(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools._paths import dispatch_tool_denies

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", "{not json")

    from alpi.tools._paths import dispatch_tool_deny_reasons

    assert {"terminal", "write_file"} <= dispatch_tool_denies()
    assert "owns the phase" not in dispatch_tool_deny_reasons(frozenset())["terminal"]
    assert not Terminal().run(command="true").ok


def test_opt_in_refuses_background_jobs_in_a_scoped_docker_phase(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])

    result = Terminal().run(action="background", command="sleep 30")

    assert not result.ok
    assert "background commands are unavailable during scoped workgroup phases in Docker" in result.error


def test_opt_in_leaves_a_member_device_turn_refused(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory,
) -> None:
    from alpi.tools import terminal as terminal_mod
    from alpi.tools._sandbox import SandboxUnavailable

    workspace = tmp_path_factory.mktemp("ws")
    project = _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"], workspace=workspace)
    monkeypatch.setattr(terminal_mod, "_is_member", lambda: True)
    seen: dict = {}

    def no_sandbox(command, **kwargs):
        seen.update(kwargs)
        raise SandboxUnavailable("no bwrap")

    monkeypatch.setattr(terminal_mod, "wrap_command", no_sandbox)
    result = Terminal().run(command="true", cwd=str(project))

    assert not result.ok
    assert "only Linux bubblewrap" in result.error
    assert seen["member_root"] is not None and seen["write_rules"]


def test_opt_in_with_the_profile_sandbox_on_keeps_terminal_out(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools._paths import dispatch_tool_denies

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"], sandbox=True)

    assert "terminal" in dispatch_tool_denies()
    result = Terminal().run(command="true")
    assert not result.ok
    assert "unavailable during scoped workgroup phases in Docker" in result.error


@pytest.mark.parametrize("deny", ["terminal", "term*", "terminal:run", "terminal:*"])
def test_opt_in_does_not_override_the_profile_denying_terminal(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, deny: str,
) -> None:
    from alpi.tools._paths import docker_scoped_terminal

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])
    with (tmp_home_no_env / "config.yaml").open("a") as fh:
        fh.write(f"  deny: ['{deny}']\n")

    assert docker_scoped_terminal() is True
    assert docker_scoped_terminal(runs=True) is False


def test_opt_in_refuses_a_member_turn_whose_scope_cannot_be_sandboxed(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory,
) -> None:
    from alpi.tools import terminal as terminal_mod

    workspace = tmp_path_factory.mktemp("ws")
    project = _docker_scoped_home(
        tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**/*.md"], workspace=workspace,
    )
    monkeypatch.setattr(terminal_mod, "_is_member", lambda: True)
    monkeypatch.setattr(terminal_mod, "wrap_command", lambda command, **kwargs: command)

    result = Terminal().run(command="true", cwd=str(project))

    assert not result.ok
    assert "cannot be sandboxed exactly" in result.error


@pytest.mark.parametrize("docker", [True, False])
def test_a_malformed_path_entry_keeps_the_owner_its_file_tools(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, docker: bool,
) -> None:
    from alpi.tools._paths import dispatch_tool_denies

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**", 404])
    if not docker:
        monkeypatch.delenv("ALPI_PLATFORM")

    denied = dispatch_tool_denies()
    assert not denied & {"write_file", "edit_file", "delete_file"}
    assert ("terminal" in denied) is docker


def test_a_job_left_running_in_an_opted_in_phase_dies_with_its_command(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time

    project = _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])

    result = Terminal().run(command="(sleep 1; echo late > late.txt) >/dev/null 2>&1 & echo started", cwd=str(project))

    assert result.ok and "started" in result.output
    time.sleep(1.8)
    assert not (project / "late.txt").exists()


def test_opt_in_outside_docker_still_sandboxes_the_phase(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools import terminal as terminal_mod

    _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])
    monkeypatch.delenv("ALPI_PLATFORM")
    seen: dict = {}

    def fake_wrap(command, **kwargs):
        seen.update(kwargs)
        return ["true"]

    monkeypatch.setattr(terminal_mod, "wrap_command", fake_wrap)
    terminal_mod._resolve_popen_args("true")

    assert seen["write_rules"]


def test_an_opted_in_shell_write_outside_the_phase_paths_reds_the_gate_audit(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import types

    from alpi.alp import pipeline_gates as gates

    project = _docker_scoped_home(tmp_home_no_env, monkeypatch, opted_in=True, paths=["assets/**"])
    (project / "README.md").write_text("demo\n")
    meta = types.SimpleNamespace(
        id="wg_scoped", name="site", hub_pubkey="HUB", paused=False,
        pipelines={"setup": ("setup",)}, launch_pipeline=None,
        pipeline_steps={"setup": {
            "owner": "pixel", "task": "bootstrap",
            "gate": {"argv": ["true"], "cwd": "project"}, "paths": ["assets/**"],
        }},
    )
    step = gates.step_for(meta, "setup")
    wg_dir = tmp_path / "wgdir"
    gates.snapshot_baseline(wg_dir, step, tmp_home_no_env)

    assert Terminal().run(command="echo ok > assets/site.txt", cwd=str(project)).ok
    assert gates.paths_violations(wg_dir, step, tmp_home_no_env) == ""

    assert Terminal().run(command="echo changed > README.md", cwd=str(project)).ok
    assert "README.md" in gates.paths_violations(wg_dir, step, tmp_home_no_env)


@pytest.mark.parametrize(
    ("sandbox_enabled", "expected_network"),
    [(False, True), (True, False)],
)
def test_scoped_terminal_preserves_profile_network_policy(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
    sandbox_enabled: bool, expected_network: bool,
) -> None:
    import json
    from alpi.tools import terminal as terminal_mod

    allowed = tmp_home_no_env / "project" / "assets"
    allowed.mkdir(parents=True)
    (tmp_home_no_env / "config.yaml").write_text(
        f"workspace: {tmp_home_no_env}\n"
    )
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "project", "paths": ["assets/**"],
    }))
    monkeypatch.setattr(
        terminal_mod, "_sandbox_config", lambda: (sandbox_enabled, False),
    )
    captured: dict = {}

    def fake_wrap(command, **kwargs):
        captured.update(kwargs)
        return ["/bin/sh", "-c", command]

    monkeypatch.setattr(terminal_mod, "wrap_command", fake_wrap)

    terminal_mod._resolve_popen_args("true")

    assert captured["allow_network"] is expected_network


def test_terminal_failure_surfaces_exit_code() -> None:
    r = Terminal().run(command="false")
    assert not r.ok
    assert "[exit 1]" in r.output


def test_terminal_foreground_emits_heartbeat(monkeypatch) -> None:
    from alpi.tools import _state as tool_state_mod
    from alpi.tools import terminal as terminal_mod

    monkeypatch.setattr(terminal_mod, "_FG_HEARTBEAT_SECONDS", 0.1)
    beats: list[str] = []
    tool_state_mod.set_emit(lambda label, is_err=False: beats.append(label))
    try:
        r = Terminal().run(command="sleep 0.35")
    finally:
        tool_state_mod.set_emit(None)
    assert r.ok
    assert any("running" in b for b in beats)


def test_terminal_background_and_kill(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    r = Terminal().run(action="background", command="sleep 30")
    assert r.ok
    pid = int(r.output.split("pid=")[1].split()[0])
    try:
        status = Terminal().run(action="status", pid=pid)
        assert status.ok and "running=True" in status.output
    finally:
        Terminal().run(action="kill", pid=pid)


def test_terminal_background_meta_omits_command(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    secret = "topsecrettoken42"
    r = Terminal().run(action="background", command=f"sleep 30 {secret}")
    assert r.ok
    pid = int(r.output.split("pid=")[1].split()[0])
    try:
        meta = (tmp_home_no_env / "run" / "bg" / f"{pid}.meta").read_text()
        assert "command=" not in meta
        assert secret not in meta
        status = Terminal().run(action="status", pid=pid)
        assert secret not in status.output
    finally:
        Terminal().run(action="kill", pid=pid)


@pytest.mark.integration
def test_terminal_forces_phase_scope_when_profile_sandbox_is_disabled(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    project = tmp_home_no_env / "project"
    allowed = project / "assets"
    denied = project / "src"
    allowed.mkdir(parents=True)
    denied.mkdir()
    (tmp_home_no_env / "config.yaml").write_text(
        f"workspace: {tmp_home_no_env}\ntools:\n  terminal:\n    sandbox: false\n"
    )
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "project", "paths": ["assets/**"],
    }))

    allowed_result = Terminal().run(command=f"echo ok > {allowed}/ok.txt")
    denied_result = Terminal().run(command=f"echo no > {denied}/no.txt")

    assert allowed_result.ok
    assert (allowed / "ok.txt").read_text() == "ok\n"
    assert not denied_result.ok
    assert not (denied / "no.txt").exists()


def test_search_content_finds_pattern() -> None:
    repo_root = Path(__file__).resolve().parents[2] / "alpi"
    r = Search().run(pattern="def run", path=str(repo_root), target="content")
    assert r.ok and "def run" in r.output


def test_search_content_skips_sensitive_descendants(
    tmp_home_no_env: Path,
) -> None:
    secret = "smith-search-must-not-return-this"
    (tmp_home_no_env / "safe.txt").write_text(f"safe {secret}\n")
    (tmp_home_no_env / ".env.production").write_text(f"TOKEN={secret}\n")
    (tmp_home_no_env / ".sentryclirc").write_text(f"token={secret}\n")

    result = Search().run(pattern=secret, path=str(tmp_home_no_env))

    assert result.ok
    assert "safe.txt" in result.output
    assert ".env.production" not in result.output
    assert ".sentryclirc" not in result.output


def test_search_stdlib_skips_sensitive_descendants(
    tmp_home_no_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "smith-search-stdlib-must-not-return-this"
    (tmp_home_no_env / ".sentryclirc").write_text(f"token={secret}\n")
    monkeypatch.setattr("alpi.tools.search._can_use_local_rg", lambda: False)

    result = Search().run(pattern=secret, path=str(tmp_home_no_env))

    assert result.ok
    assert result.output == "(no matches)"


def test_search_filename_finds_py_files() -> None:
    repo_root = Path(__file__).resolve().parents[2] / "alpi"
    r = Search().run(pattern="*.py", path=str(repo_root), target="files")
    assert r.ok and "cli.py" in r.output


def test_search_filename_smart_case_lowercase_is_insensitive(
    tmp_home_no_env: Path,
) -> None:
    (tmp_home_no_env / "Documents").mkdir()
    (tmp_home_no_env / "Documents" / "note.md").write_text("x")
    r = Search().run(pattern="documents/*.md",
                     path=str(tmp_home_no_env), target="files")
    assert r.ok
    assert "note.md" in r.output


def test_search_filename_smart_case_mixed_case_is_sensitive(
    tmp_home_no_env: Path,
) -> None:
    (tmp_home_no_env / "Documents").mkdir()
    (tmp_home_no_env / "Documents" / "note.md").write_text("x")
    r = Search().run(pattern="Documents/*.MD",
                     path=str(tmp_home_no_env), target="files")
    assert r.ok
    assert "note.md" not in r.output


def test_search_filename_case_sensitive_when_forced(
    tmp_home_no_env: Path,
) -> None:
    (tmp_home_no_env / "Documents").mkdir()
    (tmp_home_no_env / "Documents" / "note.md").write_text("x")
    r = Search().run(
        pattern="documents/*.md",
        path=str(tmp_home_no_env), target="files",
        case_sensitive=True,
    )
    assert r.ok
    assert "note.md" not in r.output


def test_search_target_aliases(tmp_home_no_env: Path) -> None:
    (tmp_home_no_env / "foo.py").write_text("x = 1\n")
    r = Search().run(pattern="*.py", path=str(tmp_home_no_env), target="find")
    assert r.ok and "foo.py" in r.output
    r = Search().run(pattern="x = 1", path=str(tmp_home_no_env), target="grep")
    assert r.ok and "foo.py" in r.output


def test_todo_lifecycle() -> None:
    store: list[dict] = []
    token = bind_store(store)
    try:
        t = Todo()
        assert t.run(action="add", content="paso 1").ok
        assert t.run(action="add", content="paso 2").ok
        assert "paso 1" in t.run(action="list").output
        assert t.run(action="start", index=0).ok
        assert "[·]" in t.run(action="list").output
        assert t.run(action="complete", index=0).ok
        assert "[x]" in t.run(action="list").output
        t.run(action="clear")
        assert "no todos" in t.run(action="list").output
    finally:
        reset_store(token)


def test_todo_single_in_progress() -> None:
    store: list[dict] = []
    token = bind_store(store)
    try:
        t = Todo()
        t.run(action="add", content="a")
        t.run(action="add", content="b")
        assert t.run(action="start", index=0).ok
        assert t.run(action="start", index=1).ok
        assert [task["status"] for task in store] == ["pending", "in_progress"]
    finally:
        reset_store(token)


def test_write_file_atomic_overwrite(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "data.txt"
    WriteFile().run(path=str(target), content="v1")
    WriteFile().run(path=str(target), content="v2")
    assert target.read_text() == "v2"
    # No lingering .tmp or .bak siblings — write_file is intentionally
    # clean, git (or user backups) handles version recovery.
    assert not list(tmp_home_no_env.glob("*.tmp"))
    assert not (tmp_home_no_env / "data.txt.bak").exists()


def test_write_file_takes_a_name_up_to_the_filesystem_limit(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / ("n" * 250 + ".md")
    assert WriteFile().run(path=str(target), content="long").ok
    assert target.read_text() == "long"
    assert not list(tmp_home_no_env.glob(".*.tmp"))


def test_write_file_leaves_no_staging_file_when_the_write_fails(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "broken.txt"
    refused = WriteFile().run(path=str(target), content="\ud800")
    assert not refused.ok and "not valid text" in refused.error
    assert not target.exists()
    assert not list(tmp_home_no_env.glob(".*.tmp"))


def test_write_file_rejects_malformed_json(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "jobs.json"
    r = WriteFile().run(path=str(target), content='{"id": "x",}')
    assert not r.ok
    assert "JSON parse error" in r.error
    assert not target.exists(), "malformed file must NOT hit disk"


def test_write_file_rejects_malformed_python(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "script.py"
    r = WriteFile().run(path=str(target), content="def f(:\n")
    assert not r.ok
    assert "Python syntax error" in r.error
    assert not target.exists()


def test_write_file_allows_unknown_suffix(tmp_home_no_env: Path) -> None:
    # .md has no linter — content lands as-is.
    target = tmp_home_no_env / "notes.md"
    r = WriteFile().run(path=str(target), content="# anything ! @ # $")
    assert r.ok
    assert target.read_text() == "# anything ! @ # $"


def test_edit_file_rejects_when_result_unparseable(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "config.json"
    WriteFile().run(path=str(target), content='{"a": 1}')
    r = EditFile().run(path=str(target), old_string='"a": 1', new_string='"a": 1,')
    assert not r.ok
    assert "unparseable" in r.error
    # Existing content untouched.
    assert target.read_text() == '{"a": 1}'


def test_terminal_strips_ansi() -> None:
    r = Terminal().run(
        command="printf '\\033[31mRED\\033[0m normal\\n'",
    )
    assert r.ok
    assert "RED" in r.output
    assert "\x1b" not in r.output


def test_search_excludes_noise(tmp_home_no_env: Path) -> None:
    (tmp_home_no_env / "src").mkdir()
    (tmp_home_no_env / "src" / "real.py").write_text("x")
    (tmp_home_no_env / "node_modules").mkdir()
    (tmp_home_no_env / "node_modules" / "junk.py").write_text("x")
    r = Search().run(pattern="*.py", path=str(tmp_home_no_env), target="files")
    assert "real.py" in r.output
    assert "node_modules" not in r.output
    r2 = Search().run(pattern="*.py", path=str(tmp_home_no_env),
                      target="files", include_noise=True)
    assert "node_modules" in r2.output


def test_schemas_shape() -> None:
    schemas = tools.schemas()
    assert all("type" in s and s["type"] == "function" for s in schemas)
    assert all("function" in s and "name" in s["function"] for s in schemas)


def test_schemas_honors_deny() -> None:
    base = {s["function"]["name"] for s in tools.schemas()}
    assert "write_file" in base
    assert "terminal" in base
    filtered = {
        s["function"]["name"]
        for s in tools.schemas(deny=frozenset({"write_file", "terminal"}))
    }
    assert "write_file" not in filtered
    assert "terminal" not in filtered
    assert base - {"write_file", "terminal"} == filtered


def test_schemas_deny_ignores_unknown_names() -> None:
    base = {s["function"]["name"] for s in tools.schemas()}
    filtered = {
        s["function"]["name"]
        for s in tools.schemas(deny=frozenset({"nonexistent_tool_xyz"}))
    }
    assert base == filtered


def test_execute_refuses_denied_tool() -> None:
    result = tools.execute(
        "write_file",
        {"path": "/tmp/should-not-write.txt", "content": "x"},
        deny=frozenset({"write_file"}),
    )
    assert not result.ok
    assert "denied" in (result.error or "")
    assert "tools.deny" in (result.error or "")


def test_execute_without_deny_runs_normally(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "ok.txt"
    result = tools.execute(
        "write_file",
        {"path": str(target), "content": "hello"},
    )
    assert result.ok, result.error
    assert target.read_text() == "hello"


def test_research_depth_resolves_from_config(tmp_home_no_env) -> None:
    from alpi.tools.research import _resolve_depth, DEPTH_STEPS_DEFAULTS
    from alpi import config as cfg_mod
    cfg = cfg_mod.load(tmp_home_no_env)
    for d in ("fast", "normal", "deep"):
        assert _resolve_depth(cfg, d) == DEPTH_STEPS_DEFAULTS[d]


def test_research_depth_ignores_user_overrides(tmp_home_no_env) -> None:
    """research.{fast,normal,deep}_steps is no longer configurable; depths are product."""
    (tmp_home_no_env / "config.yaml").write_text(
        "tools:\n  research:\n    deep_steps: 60\n    quick_steps: 3\n"
    )
    from alpi.tools.research import _resolve_depth, DEPTH_STEPS_DEFAULTS
    from alpi import config as cfg_mod
    cfg = cfg_mod.load(tmp_home_no_env)
    assert _resolve_depth(cfg, "fast") == DEPTH_STEPS_DEFAULTS["fast"]
    assert _resolve_depth(cfg, "normal") == DEPTH_STEPS_DEFAULTS["normal"]
    assert _resolve_depth(cfg, "deep") == DEPTH_STEPS_DEFAULTS["deep"]


def test_research_rejects_unknown_depth() -> None:
    from alpi.tools.research import Research
    r = Research().run(brief="x", depth="superdeep")
    assert not r.ok
    assert "depth" in (r.error or "")


def test_read_image_rejects_missing_file(tmp_home_no_env: Path) -> None:
    from alpi.tools.read_image import ReadImage
    r = ReadImage().run(path=str(tmp_home_no_env / "nope.png"), question="what is this?")
    assert not r.ok
    assert "no such file" in (r.error or "")


def test_read_image_rejects_non_image_extension(tmp_home_no_env: Path) -> None:
    from alpi.tools.read_image import ReadImage
    f = tmp_home_no_env / "data.txt"
    f.write_text("hi")
    r = ReadImage().run(path=str(f), question="?")
    assert not r.ok
    assert "not an image" in (r.error or "")


def test_read_image_rejects_bad_magic_bytes(tmp_home_no_env: Path) -> None:
    from alpi.tools.read_image import ReadImage
    f = tmp_home_no_env / "fake.png"
    f.write_bytes(b"not really a png")
    r = ReadImage().run(path=str(f), question="?")
    assert not r.ok
    assert "don't match" in (r.error or "")


def test_read_image_surfaces_vision_error_with_hint(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import llm
    from alpi.tools.read_image import ReadImage, MAGIC_BYTES
    f = tmp_home_no_env / "pic.png"
    f.write_bytes(MAGIC_BYTES["image/png"] + b"\x00" * 100)

    def _boom(**_):
        raise RuntimeError("model does not support image input")

    monkeypatch.setattr(llm, "complete", _boom)
    r = ReadImage().run(path=str(f), question="?")
    assert not r.ok
    assert "vision LLM call failed" in (r.error or "")
    assert "/model" in (r.error or "")


def test_read_image_calls_llm_with_multimodal_content(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.read_image import ReadImage, MAGIC_BYTES

    f = tmp_home_no_env / "pic.png"
    f.write_bytes(MAGIC_BYTES["image/png"] + b"\x00" * 100)

    captured: dict = {}

    def _fake_complete(**kwargs):
        captured.update(kwargs)
        return Completion(
            content="A white square.", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        )

    monkeypatch.setattr(llm, "complete", _fake_complete)
    r = ReadImage().run(path=str(f), question="what is this?")
    assert r.ok
    assert r.output == "A white square."
    msg = captured["messages"][0]
    assert msg["role"] == "user"
    parts = msg["content"]
    assert parts[0]["type"] == "text" and parts[0]["text"] == "what is this?"
    assert parts[1]["type"] == "image_url"
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_read_image_accepts_svg(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.read_image import ReadImage

    f = tmp_home_no_env / "vec.svg"
    f.write_text('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>')

    def _fake_complete(**kwargs):
        return Completion(
            content="A rectangle.", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        )

    monkeypatch.setattr(llm, "complete", _fake_complete)
    r = ReadImage().run(path=str(f), question="what?")
    assert r.ok
    assert r.output == "A rectangle."


def test_read_image_blocks_private_url() -> None:
    from alpi.tools.read_image import ReadImage
    r = ReadImage().run(path="http://127.0.0.1/foo.png", question="?")
    assert not r.ok
    assert "URL blocked" in (r.error or "") or "private" in (r.error or "").lower()


def test_read_image_rejects_non_image_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.tools import read_image as read_image_mod
    from alpi.tools.read_image import ReadImage

    monkeypatch.setattr(
        read_image_mod, "_download", lambda url: b"not an image",
    )
    r = ReadImage().run(path="https://example.com/x.png", question="?")
    assert not r.ok
    assert "don't match" in (r.error or "")


def test_read_image_uses_override_model_when_set(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_home_no_env / "config.yaml").write_text(
        'model: openrouter/a/b\n'
        'tools:\n  read_image:\n    model: openrouter/x/vision\n'
    )
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.read_image import ReadImage, MAGIC_BYTES

    f = tmp_home_no_env / "pic.png"
    f.write_bytes(MAGIC_BYTES["image/png"] + b"\x00" * 100)

    captured: dict = {}

    def _fake_complete(**kwargs):
        captured.update(kwargs)
        return Completion(
            content="seen.", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        )

    monkeypatch.setattr(llm, "complete", _fake_complete)
    r = ReadImage().run(path=str(f), question="?")
    assert r.ok
    assert captured.get("model") == "openrouter/x/vision"


def test_read_image_override_injects_profile_api_key(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The override path must run through resolve_model so each profile's .env feeds its own api_key — passing ``model=override`` raw would leak whatever happens to be in os.environ at the time."""
    (tmp_home_no_env / "config.yaml").write_text(
        'model: anthropic/claude-sonnet-4-6\n'
        'tools:\n  read_image:\n    model: openai/gpt-4o\n'
    )
    (tmp_home_no_env / ".env").write_text(
        "OPENAI_API_KEY=from-profile\nANTHROPIC_API_KEY=anth-from-profile\n",
    )
    # Make sure the test sees only what's in the profile, not whatever happens to be in the shell env.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.read_image import ReadImage, MAGIC_BYTES

    f = tmp_home_no_env / "pic.png"
    f.write_bytes(MAGIC_BYTES["image/png"] + b"\x00" * 100)

    captured: dict = {}

    def _fake_complete(**kwargs):
        captured.update(kwargs)
        return Completion(
            content="ok", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        )

    monkeypatch.setattr(llm, "complete", _fake_complete)
    r = ReadImage().run(path=str(f), question="?")
    assert r.ok
    assert captured.get("model") == "openai/gpt-4o"
    assert captured.get("api_key") == "from-profile"


def test_read_image_falls_back_to_main_when_override_fails(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_home_no_env / "config.yaml").write_text(
        'model: openrouter/a/b\n'
        'tools:\n  read_image:\n    model: openrouter/x/broken\n'
    )
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.read_image import ReadImage, MAGIC_BYTES

    f = tmp_home_no_env / "pic.png"
    f.write_bytes(MAGIC_BYTES["image/png"] + b"\x00" * 100)

    calls: list[str] = []

    def _fake_complete(**kwargs):
        model = kwargs.get("model", "")
        calls.append(model)
        if model == "openrouter/x/broken":
            raise RuntimeError("bad")
        return Completion(
            content="main answer", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        )

    monkeypatch.setattr(llm, "complete", _fake_complete)
    r = ReadImage().run(path=str(f), question="?")
    assert r.ok
    assert "main answer" in r.output
    assert "fallback" in r.output
    assert calls == ["openrouter/x/broken", "openrouter/a/b"]


def test_delegate_rejects_unknown_toolset() -> None:
    from alpi.tools.delegate import Delegate
    r = Delegate().run(goal="x", toolsets=["pollo"])
    assert not r.ok
    assert "pollo" in (r.error or "")


def test_delegate_resolves_toolsets_and_filters_blocked() -> None:
    from alpi.tools.delegate import _resolve_tools, BLOCKED_FOR_DELEGATE
    names, unknown = _resolve_tools(["file", "web"])
    assert not unknown
    assert {"read_file", "write_file", "edit_file", "search"} <= names
    assert {"web_search", "web_fetch", "web_extract"} <= names
    assert {"notify", "email"} <= BLOCKED_FOR_DELEGATE
    assert names.isdisjoint(BLOCKED_FOR_DELEGATE)


def test_delegate_defaults_to_file_plus_web() -> None:
    from alpi.tools.delegate import _resolve_tools
    names, _ = _resolve_tools(None)
    assert "write_file" in names
    assert "web_search" in names
    assert "terminal" not in names


def test_delegate_prefixes_inner_emit_with_step_counter(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools import _state as tool_state_mod
    from alpi.tools import delegate as delegate_mod
    from alpi.tools.delegate import Delegate

    captured: list[str] = []
    tool_state_mod.set_emit(lambda label, error: captured.append(label))

    calls = iter([
        Completion(
            content="", input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None,
            tool_calls=[{"id": "c1", "name": "write_file",
                         "arguments": '{"path": "x", "content": "y"}'}],
        ),
        Completion(
            content="done", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        ),
    ])
    monkeypatch.setattr(llm, "complete", lambda **_: next(calls))

    def _fake_execute(name: str, args: dict, **_kw):
        tool_state_mod.emit_state("writing file…")
        from alpi.tools.base import ToolResult
        return ToolResult(ok=True, output="written")

    monkeypatch.setattr(delegate_mod, "execute", _fake_execute, raising=False)
    import alpi.tools as tools_pkg
    monkeypatch.setattr(tools_pkg, "execute", _fake_execute, raising=False)

    result = Delegate().run(goal="write y to x", toolsets=["file"])
    assert result.ok
    assert any("step 1/" in s and "writing file…" in s for s in captured), (
        f"expected prefixed inner label, got: {captured}"
    )


def test_delegate_inherits_dispatch_write_denies(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools.delegate import Delegate

    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", json.dumps({
        "root": "projects/hotel", "paths": [],
    }))

    calls = iter([
        Completion(
            content="", input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None,
            tool_calls=[{"id": "c1", "name": "write_file",
                         "arguments": '{"path": "x", "content": "y"}'}],
        ),
        Completion(
            content="done", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        ),
    ])
    seen_schemas: list[list] = []
    seen_messages: list[list] = []

    def _fake_complete(messages=None, tools=None, **_kw):
        seen_schemas.append(tools or [])
        seen_messages.append(messages or [])
        return next(calls)

    monkeypatch.setattr(llm, "complete", _fake_complete)

    result = Delegate().run(goal="write y to x", toolsets=["file"])

    assert result.ok
    advertised = {s["function"]["name"] for s in seen_schemas[0]}
    assert advertised.isdisjoint({"write_file", "edit_file", "delete_file"})
    tool_payloads = [
        m.get("content", "") for m in seen_messages[1] if m.get("role") == "tool"
    ]
    assert any("tool denied" in p for p in tool_payloads)


def test_research_prefixes_inner_emit_with_step_counter(
    tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import llm
    from alpi.llm import Completion
    from alpi.tools import _state as tool_state_mod
    from alpi.tools import research as research_mod
    from alpi.tools.research import Research

    captured: list[str] = []
    tool_state_mod.set_emit(lambda label, error: captured.append(label))

    calls = iter([
        Completion(
            content="", input_tokens=1, output_tokens=1, cost_usd=0.0, raw=None,
            tool_calls=[{"id": "c1", "name": "web_search",
                         "arguments": '{"query": "x"}'}],
        ),
        Completion(
            content="final report", input_tokens=1, output_tokens=1,
            cost_usd=0.0, raw=None, tool_calls=[],
        ),
    ])
    monkeypatch.setattr(llm, "complete", lambda **_: next(calls))

    def _fake_execute(name: str, args: dict, **_kw):
        tool_state_mod.emit_state("searching the web…")
        from alpi.tools.base import ToolResult
        return ToolResult(ok=True, output="hit")

    monkeypatch.setattr(research_mod, "execute", _fake_execute, raising=False)
    import alpi.tools as tools_pkg
    monkeypatch.setattr(tools_pkg, "execute", _fake_execute, raising=False)

    result = Research().run(brief="test", depth="fast")
    assert result.ok
    assert any("step 1/" in s and "searching the web…" in s for s in captured), (
        f"expected prefixed inner label, got: {captured}"
    )
    assert any(s.startswith("fast · step 1/") for s in captured)


def test_terminal_default_timeout_grows_inside_pipeline_turns(monkeypatch):
    from alpi.tools import terminal as terminal_mod

    monkeypatch.delenv("ALPI_WORKGROUP_PIPELINE", raising=False)
    assert terminal_mod.default_run_timeout() == 120
    monkeypatch.setenv("ALPI_WORKGROUP_PIPELINE", "1")
    assert terminal_mod.default_run_timeout() == 900


def test_a_timed_out_command_takes_its_children_with_it(tmp_path: Path) -> None:
    import os
    import signal
    import time

    marker = tmp_path / "orphan.pid"
    # The shell exits immediately; the grandchild outlives the timeout unless the whole
    # process group is signalled.
    script = (
        f"python3 -c \"import os,time;open('{marker}','w').write(str(os.getpid()));"
        f"time.sleep(30)\" & sleep 30"
    )
    r = Terminal().run(command=script, timeout=2)
    assert not r.ok and "Timed out" in (r.error or "")

    deadline = time.time() + 5
    while time.time() < deadline and not marker.exists():
        time.sleep(0.05)
    assert marker.exists(), "the grandchild never started, so the test proves nothing"
    pid = int(marker.read_text())

    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    os.kill(pid, signal.SIGKILL)
    raise AssertionError(f"pid {pid} survived the timeout as an orphan")


def test_an_interrupted_command_is_killed_before_the_exception_travels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess
    from alpi.tools import terminal as terminal_mod

    spawned = []
    real_popen = subprocess.Popen

    class Interrupting(real_popen):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            spawned.append(self)

        def communicate(self, timeout=None):
            raise KeyboardInterrupt

    monkeypatch.setattr(terminal_mod.subprocess, "Popen", Interrupting)
    with pytest.raises(KeyboardInterrupt):
        Terminal().run(command="sleep 30", timeout=30)

    assert spawned, "nothing was spawned, so the test proves nothing"
    child = spawned[0]
    monkeypatch.setattr(terminal_mod.subprocess, "Popen", real_popen)
    # Its own session takes it out of the terminal's Ctrl+C, so the tool must do the
    # killing. A signalled child lingers as a zombie, so os.kill(pid, 0) still succeeds —
    # the return code is what says it died.
    try:
        returncode = child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        raise AssertionError("the command survived the interrupt") from None
    assert returncode < 0, f"expected death by signal, got exit {returncode}"


def test_a_command_that_never_starts_stops_the_heartbeat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import time
    from alpi.tools import _state as state_mod
    from alpi.tools import terminal as terminal_mod

    monkeypatch.setattr(terminal_mod, "_FG_HEARTBEAT_SECONDS", 0.05)
    beats: list[str] = []
    monkeypatch.setattr(state_mod, "get_emit", lambda: lambda text, done: beats.append(text))

    with pytest.raises(OSError):
        Terminal().run(command="true", cwd=str(tmp_path / "does-not-exist"), timeout=30)

    settled = len(beats)
    time.sleep(0.3)
    assert len(beats) == settled, "the heartbeat kept running after the spawn failed"
