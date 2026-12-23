from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from alpi.cli import main
from alpi.tui import host_client


@pytest.fixture
def home(tmp_home: Path) -> Path:
    (tmp_home / "config.yaml").write_text(
        "model: x\ntools:\n  terminal:\n    approval:\n      allowlist: [sudo, 'git push --force origin mine']\n"
    )
    return tmp_home


def _saved(home: Path) -> list[str]:
    return yaml.safe_load((home / "config.yaml").read_text())["tools"]["terminal"]["approval"]["allowlist"]


def test_without_a_daemon_the_list_and_the_removal_use_the_config(home: Path) -> None:
    listing = CliRunner().invoke(main, ["approvals", "list"])
    assert listing.exit_code == 0
    kind, command = listing.output.splitlines()
    assert kind.startswith("sudo") and "any command of this kind · from now on" in kind
    assert command.startswith("git push --force origin mine") and "commands that match" in command

    assert CliRunner().invoke(main, ["approvals", "remove", "sudo"]).exit_code == 0
    assert _saved(home) == ["git push --force origin mine"]
    missing = CliRunner().invoke(main, ["approvals", "remove", "sudo"])
    assert missing.exit_code != 0 and "not in the list" in missing.output


def test_with_a_daemon_the_session_grants_it_holds_are_listed_and_removed_there(home: Path, monkeypatch) -> None:
    calls: list[tuple[str, dict]] = []

    async def fake(method, params=None, *, timeout=5.0):
        calls.append((method, params))
        if method == "host.approval.allowlist":
            return {"entries": [{"entry": "recursive rm", "covers": "kind", "until_restart": True}]}
        return {"ok": True, "removed": True}

    monkeypatch.setattr(host_client, "daemon_present", lambda: True)
    monkeypatch.setattr(host_client, "acall", fake)
    assert "until alpi restarts" in CliRunner().invoke(main, ["approvals", "list"]).output
    assert CliRunner().invoke(main, ["approvals", "remove", "recursive rm"]).exit_code == 0
    assert calls == [
        ("host.approval.allowlist", {"profile": "default"}),
        ("host.approval.ask_again", {"profile": "default", "entry": "recursive rm"}),
    ]


def test_an_older_daemon_falls_back_to_the_config_and_says_so(home: Path, monkeypatch) -> None:
    async def fake(method, params=None, *, timeout=5.0):
        raise host_client.HostError(host_client.METHOD_NOT_FOUND, "method-not-found")

    monkeypatch.setattr(host_client, "daemon_present", lambda: True)
    monkeypatch.setattr(host_client, "acall", fake)
    result = CliRunner().invoke(main, ["approvals", "list"])
    assert result.exit_code == 0 and "sudo" in result.output and "did not answer" in result.output


def test_an_agent_shell_cannot_take_an_approval_back(home: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_AGENT_SHELL", "1")
    result = CliRunner().invoke(main, ["approvals", "remove", "sudo"])
    assert result.exit_code == 1 and "cannot change what runs without asking" in result.output
    assert "sudo" in _saved(home)
