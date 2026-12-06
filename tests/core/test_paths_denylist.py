from __future__ import annotations

import pytest

from alpi.tools._paths import resolve_path


@pytest.mark.parametrize("path", [
    "/Users/user/.alpi/.env",
    "/Users/user/.alpi/config.yaml",
    "/Users/user/.alpi/profiles/mirai/.env",
    "/Users/user/.alpi/profiles/work/config.yaml",
    "/home/foo/.alpi/.env",
    "/home/foo/.alpi/profiles/laptop/.env",
])
def test_alpi_profile_secrets_are_refused(path: str) -> None:
    with pytest.raises(ValueError, match="sensitive"):
        resolve_path(path)


@pytest.mark.parametrize("path", [
    "/Users/user/.ssh/authorized_keys",
    "/Users/user/.netrc",
    "/Users/user/.npmrc",
    "/Users/user/project/.sentryclirc",
    "/Users/user/.aws/config",
    "/Users/user/.config/gh/hosts.yml",
    "/Users/user/.zshrc",
    "/Users/user/.bashrc",
    "/Users/user/Library/LaunchAgents/com.evil.plist",
    "/Users/user/.alpi/skills/system/persist/secrets/key.txt",
])
def test_persistence_and_credential_files_are_refused(path: str) -> None:
    with pytest.raises(ValueError, match="sensitive"):
        resolve_path(path)


@pytest.mark.parametrize("path", [
    "/Users/user/projects/myapp/.env",
    "/Users/user/projects/myapp/.env.local",
    "/Users/user/projects/myapp/.env.production",
    "/Users/user/projects/myapp/.env.production.local",
    "/Users/user/projects/myapp/.envrc",
    "/Users/user/projects/myapp/.envrc.local",
    "/Users/user/projects/myapp/.envrc.example",
    "/tmp/.env",
])
def test_project_env_files_are_refused(path: str) -> None:
    with pytest.raises(ValueError, match="sensitive"):
        resolve_path(path)


@pytest.mark.parametrize("path", [
    "/Users/user/projects/myapp/.env.example",
    "/Users/user/projects/myapp/.env.sample",
    "/Users/user/projects/myapp/.env.template",
    "/Users/user/projects/myapp/.env.dist",
    "/Users/user/work/server/config.yaml",
    "/Users/user/.alpi/sessions/abc.json",
    "/Users/user/.alpi/profiles/mirai/sessions/x.json",
    "/Users/user/.alpi/logs/agent.log",
])
def test_readable_paths_pass(path: str) -> None:
    try:
        resolve_path(path)
    except ValueError as e:
        assert "sensitive" not in str(e), f"unexpectedly blocked {path!r}: {e}"


CREDENTIAL_FILES = [
    ".git-credentials",
    ".docker/config.json",
    ".kube/config",
    ".bash_history",
    ".zsh_history",
    ".python_history",
    ".psql_history",
    ".config/glab-cli/config.yml",
    ".config/hub",
    ".config/op/config",
    ".config/doctl/config.yaml",
    ".config/rclone/rclone.conf",
    ".config/stripe/config.toml",
    ".azure/accessTokens.json",
    ".terraform.d/credentials.tfrc.json",
    ".cargo/credentials.toml",
    ".gem/credentials",
    ".config/git/credentials",
    ".vault-token",
    ".zsh_sessions/ABC.history",
    ".local/share/fish/fish_history",
    ".azure/msal_token_cache.json",
]


@pytest.mark.parametrize("name", CREDENTIAL_FILES)
def test_the_credential_file_of_a_common_tool_is_not_read_or_found(name: str, tmp_path, monkeypatch) -> None:
    from alpi import tools

    home = tmp_path / "user"
    target = home / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("token=needle-in-the-file\n")
    (home / "notes.txt").write_text("needle-in-the-file too\n")
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "alpi-home"))

    read = tools.execute("read_file", {"path": str(target)})
    found = tools.execute("search", {"pattern": "needle-in-the-file", "path": str(home)})
    listed = tools.execute("search", {"pattern": "*", "target": "files", "path": str(home)})

    assert not read.ok and "token=" not in read.output + read.error
    assert found.ok and "notes.txt" in found.output and "token=" not in found.output
    assert listed.ok and target.name not in [line.rsplit("/", 1)[-1] for line in listed.output.splitlines()]


@pytest.mark.parametrize("name", [".config/app/settings.json", ".config/git/config", ".azure/dev/config.json", ".docker/daemon.json", ".kube/cache/x", "history.md", ".cargo/config.toml", "docs/.git-credentials.md"])
def test_files_beside_the_credential_files_stay_readable(name: str, tmp_path, monkeypatch) -> None:
    from alpi import tools

    target = tmp_path / "user" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("plain\n")
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "alpi-home"))

    assert "plain" in tools.execute("read_file", {"path": str(target)}).output


@pytest.mark.parametrize("name", CREDENTIAL_FILES)
def test_a_shell_command_that_names_one_of_those_files_is_refused_too(name: str, tmp_path, monkeypatch) -> None:
    from alpi.tools import _approval

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "alpi-home"))
    target = tmp_path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("token\n")

    for command in (f"cat {target}", f"cat ~/{name}", f"cp ~/{name} /tmp/x", f"grep token {target}"):
        assert _approval.classify(command, str(tmp_path)) == (_approval.Severity.DANGEROUS, "credential path"), command


@pytest.mark.parametrize("command", [
    "cat ~/.config/app/settings.json", "cat ~/.docker/daemon.json", "ls ~/.kube/cache", "cat ~/.cargo/config.toml",
    "cat ~/.config/git/config", "ls ~/.azure/dev", "history | tail",
])
def test_a_shell_command_beside_those_files_stays_safe(command: str, tmp_path, monkeypatch) -> None:
    from alpi.tools import _approval

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "alpi-home"))

    assert _approval.classify(command, str(tmp_path))[0] == _approval.Severity.SAFE, command


@pytest.mark.parametrize("command", ["cp -r ~/.kube /tmp/k", "tar czf - ~/.docker", "grep -r token ~/.azure", "cp -r ~/.config/op /tmp/x"])
def test_a_shell_command_that_takes_a_credential_folder_whole_is_refused(command: str, tmp_path, monkeypatch) -> None:
    from alpi.tools import _approval

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "alpi-home"))
    for folder in (".kube", ".docker", ".azure", ".config/op"):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)

    assert _approval.classify(command, str(tmp_path)) == (_approval.Severity.DANGEROUS, "credential path"), command
