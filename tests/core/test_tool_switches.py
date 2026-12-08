from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from alpi import tool_switches


def _home(tmp_path: Path, config: str) -> Path:
    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text(config)
    return home


def test_a_switch_adds_and_removes_only_its_exact_entry(tmp_path: Path) -> None:
    home = _home(tmp_path, "model: openrouter/x\ntools:\n  deny: [web_*]\n  call_timeout_s: 30\n")

    assert tool_switches.set_tool_denied(home, "terminal", True) == ["web_*", "terminal"]
    assert tool_switches.set_tool_denied(home, "terminal", True) == ["web_*", "terminal"]
    assert tool_switches.set_tool_denied(home, "terminal", False) == ["web_*"]

    saved = yaml.safe_load((home / "config.yaml").read_text())
    assert saved == {"model": "openrouter/x", "tools": {"deny": ["web_*"], "call_timeout_s": 30}}


def test_turning_on_a_tool_a_pattern_still_denies_is_refused_naming_the_entry(tmp_path: Path) -> None:
    home = _home(tmp_path, "tools:\n  deny: [web_*, write_file]\n")

    with pytest.raises(tool_switches.SwitchRefused, match="still denied by web_\\*"):
        tool_switches.set_tool_denied(home, "web_fetch", False)
    with pytest.raises(tool_switches.SwitchRefused, match="still denied by write_file"):
        tool_switches.set_tool_denied(home, "pdf", False)
    assert yaml.safe_load((home / "config.yaml").read_text())["tools"]["deny"] == ["web_*", "write_file"]


def test_an_unknown_tool_and_a_pattern_are_not_switches(tmp_path: Path) -> None:
    home = _home(tmp_path, "model: openrouter/x\n")
    for name in ("nosuchtool", "web_*", "skill:run"):
        with pytest.raises(tool_switches.SwitchRefused):
            tool_switches.set_tool_denied(home, name, True)


def test_switchable_means_on_or_denied_only_by_its_own_entry() -> None:
    entries = ["terminal", "web_*"]
    assert tool_switches.is_switchable("read_file", entries)
    assert tool_switches.is_switchable("terminal", entries)
    assert not tool_switches.is_switchable("web_fetch", entries)
    assert tool_switches.denied_by("web_fetch", entries) == ["web_*"]


def test_switching_the_last_denied_tool_on_removes_the_empty_tools_section(tmp_path: Path) -> None:
    home = _home(tmp_path, "tools:\n  deny: [terminal]\n")
    tool_switches.set_tool_denied(home, "terminal", False)
    assert "tools" not in (yaml.safe_load((home / "config.yaml").read_text()) or {})


def test_the_cli_turns_a_tool_off_and_lists_it_and_asks_before_a_risky_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.cli import main

    home = _home(tmp_path, "model: openrouter/x\ntools:\n  deny: [web_*]\n")
    monkeypatch.setenv("ALPI_HOME", str(home))
    runner = CliRunner()

    assert runner.invoke(main, ["tools", "set", "browser", "off"]).exit_code == 0
    listing = runner.invoke(main, ["tools", "list"]).output
    assert "browser" in listing and "off" in listing.split("browser", 1)[1].splitlines()[0]
    assert "denied by web_*" in listing

    declined = runner.invoke(main, ["tools", "set", "ask_user", "off"], input="n\n")
    assert declined.exit_code != 0
    assert "ask_user" not in yaml.safe_load((home / "config.yaml").read_text())["tools"]["deny"]
    assert runner.invoke(main, ["tools", "set", "ask_user", "off", "--yes"]).exit_code == 0
    refused = runner.invoke(main, ["tools", "set", "web_fetch", "on"])
    assert refused.exit_code != 0 and "web_*" in refused.output


def test_an_agent_shell_cannot_switch_a_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.cli import main

    home = _home(tmp_path, "tools:\n  deny: [email]\n")
    monkeypatch.setenv("ALPI_HOME", str(home))
    monkeypatch.setenv("ALPI_AGENT_SHELL", "1")

    result = CliRunner().invoke(main, ["tools", "set", "email", "on", "--yes"])

    assert result.exit_code == 1 and "cannot turn a tool on or off" in result.output
    assert yaml.safe_load((home / "config.yaml").read_text())["tools"]["deny"] == ["email"]


def test_padded_entries_are_matched_the_way_the_engine_reads_them(tmp_path: Path) -> None:
    home = _home(tmp_path, 'tools:\n  deny: ["terminal ", "web_* "]\n')

    assert tool_switches.set_tool_denied(home, "terminal", False) == ["web_*"]
    with pytest.raises(tool_switches.SwitchRefused, match="web_\\*"):
        tool_switches.set_tool_denied(home, "web_fetch", False)


def test_action_denies_and_shortcuts_are_named_not_hidden(tmp_path: Path) -> None:
    assert tool_switches.denied_actions("skill", ["skill:run"]) == ["run"]
    assert tool_switches.denied_actions("skill", ["skill_run"]) == ["run"]
    assert tool_switches.denied_actions("knowledge", ["knowledge:*"]) == ["*"]
    assert tool_switches.denied_by("knowledge", ["knowledge:*"]) == ["knowledge:*"]
    assert not tool_switches.is_switchable("knowledge", ["knowledge:*"])
    assert "create" in tool_switches.denied_actions("skill", ["terminal"])
    home = _home(tmp_path, "model: openrouter/x\n")
    with pytest.raises(tool_switches.SwitchRefused, match="shortcut for skill:run"):
        tool_switches.set_tool_denied(home, "skill_run", True)


def test_an_unreadable_config_is_a_refusal_not_a_crash(tmp_path: Path) -> None:
    home = _home(tmp_path, "tools: [unclosed\n")
    with pytest.raises(tool_switches.SwitchRefused, match="could not be read"):
        tool_switches.set_tool_denied(home, "terminal", True)


def test_a_busy_config_is_refused_without_naming_the_home_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import contextlib

    from alpi import config as cfg_mod

    home = _home(tmp_path, "model: openrouter/x\n")

    @contextlib.contextmanager
    def busy(h):
        raise TimeoutError(f"config.yaml is busy: another writer has held {h / '.config.lock'} for 5s")
        yield

    monkeypatch.setattr(cfg_mod, "config_lock", busy)
    with pytest.raises(tool_switches.SwitchRefused) as refused:
        tool_switches.set_tool_denied(home, "terminal", True)
    assert "busy" in str(refused.value) and str(tmp_path) not in str(refused.value)


def test_the_cli_list_names_the_actions_a_tool_has_lost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.cli import main

    home = _home(tmp_path, "model: openrouter/x\ntools:\n  deny: [skill_run]\n")
    monkeypatch.setenv("ALPI_HOME", str(home))
    listing = CliRunner().invoke(main, ["tools", "list"]).output
    skill_line = next(line for line in listing.splitlines() if line.startswith("skill "))
    assert "actions denied: run" in skill_line
