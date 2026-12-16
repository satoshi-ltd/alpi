"""One admission path for MCP servers: the malware lookup and literal env values kept out of config.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from alpi import cli, config as cfg_mod
from alpi.home import read_profile_env
from alpi.mcp import admission, registry
from alpi.mcp.admission import secret_name
from alpi.tools import _osv


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    h = tmp_path / "h"
    h.mkdir()
    cfg_mod.save(cfg_mod.Config(home=h, model="x"))
    monkeypatch.setenv("ALPI_HOME", str(h))
    monkeypatch.setenv("HOME", str(tmp_path))
    return h


def _servers(home: Path) -> dict:
    return cfg_mod.load(home).raw.get("mcp", {}).get("servers") or {}


def _env_text(home: Path) -> str:
    return (home / ".env").read_text() if (home / ".env").exists() else ""


def test_only_npm_runners_are_looked_up_and_a_malicious_package_blocks(monkeypatch) -> None:
    calls: list[list[str]] = []

    def lookup(ecosystem, names):
        calls.append(list(names))
        return [f"✗ {n} (npm): MAL-1 — bad" for n in names if n == "evil"] + ["⚠ OSV unreachable; could not verify x (npm)"]

    monkeypatch.setattr(_osv, "check", lookup)
    assert admission.check_packages("uvx", ["mcp-server-fs"]) == []
    assert calls == []
    assert admission.check_packages("/usr/local/bin/npx", ["-y", "@scope/ok"]) == ["⚠ OSV unreachable; could not verify x (npm)"]
    assert admission.check_packages("npx.cmd", ["-y", "ok"]) == ["⚠ OSV unreachable; could not verify x (npm)"]
    for form in ("evil", "evil@latest", "--package=evil"):
        with pytest.raises(admission.ServerBlocked) as blocked:
            admission.check_packages("npx", ["-y", form])
        assert blocked.value.advisories == ["✗ evil (npm): MAL-1 — bad"]
    admission.check_packages("npx", ["-y", "zzz-mcp"] + [f"arg{i}" for i in range(30)])
    assert calls[:2] == [["@scope/ok"], ["ok"]]
    assert len(calls[-1]) == 8 and calls[-1][0] == "zzz-mcp"


def test_a_literal_value_goes_to_env_under_a_name_scoped_to_the_server(home: Path) -> None:
    (home / ".env").write_text("OPENROUTER_API_KEY=keep\n")
    admission.save_server(home, "git-hub", "uvx", ["srv"], {"GITHUB_TOKEN": "ghp_1", "REF": "env:SHARED", "EMPTY": "", "PATH": "/x", "NONE": None})
    token, path = secret_name("git-hub", "GITHUB_TOKEN"), secret_name("git-hub", "PATH")
    assert _servers(home)["git-hub"] == {"command": "uvx", "args": ["srv"], "env": {"GITHUB_TOKEN": f"env:{token}", "REF": "env:SHARED", "EMPTY": "", "PATH": f"env:{path}", "NONE": ""}}
    env = read_profile_env(home)
    assert env["OPENROUTER_API_KEY"] == "keep" and env[token] == "ghp_1" and env[path] == "/x" and "PATH" not in env
    assert "ghp_1" not in (home / "config.yaml").read_text()
    assert token.startswith("MCP_GIT_HUB__GITHUB_TOKEN_")

    admission.save_server(home, "git-hub", "uvx", ["srv"], {"GITHUB_TOKEN": "ghp_2"})
    env = read_profile_env(home)
    assert env[token] == "ghp_2" and path not in env
    assert _env_text(home).count(f"{token}=") == 1

    assert admission.remove_server(home, "git-hub") is True
    assert admission.remove_server(home, "git-hub") is False
    assert read_profile_env(home) == {"OPENROUTER_API_KEY": "keep"}


def test_names_that_sanitise_alike_keep_their_own_secret(home: Path) -> None:
    admission.save_server(home, "git-hub", "uvx", [], {"Token": "one", "TOKEN": "two", "A_B": "3", "A__B": "4"})
    admission.save_server(home, "git_hub", "uvx", [], {"TOKEN": "other"})
    env = read_profile_env(home)
    refs = {k: v[len("env:"):] for k, v in _servers(home)["git-hub"]["env"].items()}
    assert len(set(refs.values())) == 4
    assert [env[refs[k]] for k in ("Token", "TOKEN", "A_B", "A__B")] == ["one", "two", "3", "4"]
    assert env[secret_name("git_hub", "TOKEN")] == "other"
    admission.remove_server(home, "git_hub")
    assert read_profile_env(home)[refs["TOKEN"]] == "two"
    assert secret_name("a_b", "c") != secret_name("a", "b_c")


@pytest.mark.parametrize("value", ['"quoted"', "'single'", "  padded ", "has # hash", "a b $c \"d\""])
def test_a_value_reaches_the_server_exactly_as_typed(home: Path, value: str) -> None:
    admission.save_server(home, "srv", "uvx", [], {"V": value})
    assert read_profile_env(home)[secret_name("srv", "V")] == value


@pytest.mark.parametrize("env", [{"TOKEN": "s3cret", "BAD NAME": "x"}, {"TOKEN": "s3cret", "1X": "x"}, {"TOKEN": "s3cret", "OK": "line\nbreak"}, {"TOKEN": "s3cret", "OK": "a\x0cINJECTED=1"}, {"TOKEN": "s3cret", "OK": "a b"}, ["x"]])
def test_a_refused_env_writes_nothing(home: Path, env) -> None:
    with pytest.raises(ValueError):
        admission.save_server(home, "srv", "uvx", [], env)
    assert "s3cret" not in _env_text(home) and "srv" not in _servers(home)


def test_a_config_that_cannot_be_saved_takes_its_secret_back(home: Path, monkeypatch) -> None:
    def refuse(_cfg):
        raise TimeoutError("config.yaml is locked")

    monkeypatch.setattr(cfg_mod, "save", refuse)
    with pytest.raises(TimeoutError):
        admission.save_server(home, "srv", "uvx", [], {"TOKEN": "s3cret"})
    assert "s3cret" not in _env_text(home)


def test_a_failed_replacement_keeps_the_secret_the_server_already_had(home: Path, monkeypatch) -> None:
    from alpi import model_selector

    admission.save_server(home, "gh", "uvx", [], {"TOKEN": ' "old" '})
    ref = secret_name("gh", "TOKEN")

    def refuse(_cfg):
        raise TimeoutError("config.yaml is locked")

    with monkeypatch.context() as m:
        m.setattr(cfg_mod, "save", refuse)
        with pytest.raises(TimeoutError):
            admission.save_server(home, "gh", "uvx", [], {"TOKEN": "new", "EXTRA": "x"})
    assert read_profile_env(home) == {ref: ' "old" '}

    real = model_selector._append_env

    def fail_second(path, key, value):
        if key == secret_name("gh", "EXTRA"):
            raise OSError("disk full")
        real(path, key, value)

    with monkeypatch.context() as m:
        m.setattr(model_selector, "_append_env", fail_second)
        with pytest.raises(OSError):
            admission.save_server(home, "gh", "uvx", [], {"TOKEN": "new", "EXTRA": "x"})
    assert read_profile_env(home) == {ref: ' "old" '}
    assert _servers(home)["gh"]["env"] == {"TOKEN": f"env:{ref}"}


@pytest.mark.parametrize("mcp", [None, "junk", ["x"], {"servers": None}, {"servers": ["x"]}, {"servers": "x"}])
def test_a_malformed_mcp_block_is_replaced_on_add_and_reads_as_empty_on_remove(home: Path, mcp) -> None:
    cfg = cfg_mod.load(home)
    cfg.raw["mcp"] = mcp
    cfg_mod.save(cfg)
    assert admission.remove_server(home, "ghost") is False
    admission.save_server(home, "gh", "uvx", [], {})
    assert list(_servers(home)) == ["gh"]


def test_a_broken_env_file_does_not_break_the_signature(home: Path) -> None:
    admission.save_server(home, "gh", "uvx", [], {"TOKEN": "env:SHARED"})
    (home / ".env").write_bytes(b"SHARED=\xff\xfe\n")
    assert isinstance(registry._config_signature(_servers(home), home), str)


@pytest.mark.parametrize("spec", [{"env": ["x"]}, {"env": {"A": 1, "B": None}}, "junk", None, {"command": "uvx"}])
def test_a_malformed_server_can_still_be_removed(home: Path, spec) -> None:
    cfg = cfg_mod.load(home)
    cfg.raw.setdefault("mcp", {})["servers"] = {"odd": spec, "keep": {"command": "uvx", "args": [], "env": {}}}
    cfg_mod.save(cfg)
    assert admission.remove_server(home, "odd") is True
    assert list(_servers(home)) == ["keep"]


def test_a_rotated_secret_changes_the_signature_that_respawns_the_server(home: Path) -> None:
    admission.save_server(home, "gh", "uvx", [], {"TOKEN": "one", "PLAIN": "env:SHARED"})
    before = registry._config_signature(_servers(home), home)
    assert before == registry._config_signature(_servers(home), home)
    admission.save_server(home, "gh", "uvx", [], {"TOKEN": "two", "PLAIN": "env:SHARED"})
    after = registry._config_signature(_servers(home), home)
    assert after != before
    (home / ".env").write_text(_env_text(home) + "UNRELATED=1\n")
    assert registry._config_signature(_servers(home), home) == after
    (home / ".env").write_text(_env_text(home) + "SHARED=now\n")
    assert registry._config_signature(_servers(home), home) != after


def test_the_cli_runs_the_same_checks(home: Path, monkeypatch) -> None:
    monkeypatch.setattr(_osv, "check", lambda eco, names: ["✗ evil (npm): MAL-1 — bad"] if "evil" in names else [])
    blocked = CliRunner().invoke(cli.main, ["mcp", "add", "evil", "--command", "npx", "--args", "-y evil@latest", "--env", "TOKEN=s3cret"])
    assert blocked.exit_code != 0 and "MAL-1" in blocked.output
    assert not _servers(home) and "s3cret" not in _env_text(home)

    added = CliRunner().invoke(cli.main, ["mcp", "add", "gh", "--command", "npx", "--args", "-y ok", "--env", "TOKEN=s3cret", "--env", "OTHER=env:SHARED"])
    assert added.exit_code == 0, added.output
    ref = secret_name("gh", "TOKEN")
    assert _servers(home)["gh"]["env"] == {"TOKEN": f"env:{ref}", "OTHER": "env:SHARED"}
    assert "s3cret" not in (home / "config.yaml").read_text()
    assert read_profile_env(home)[ref] == "s3cret"

    removed = CliRunner().invoke(cli.main, ["mcp", "remove", "gh"])
    assert removed.exit_code == 0, removed.output
    assert ref not in _env_text(home)
    assert CliRunner().invoke(cli.main, ["mcp", "remove", "gh"]).exit_code != 0


def test_the_wizard_removal_drops_a_secret_an_app_stored(home: Path) -> None:
    from alpi.mcp import setup as mcp_setup

    admission.save_server(home, "gh", "uvx", [], {"TOKEN": "s3cret", "KEEP": "k"})
    keep = secret_name("gh", "KEEP")
    mcp_setup._persist(home, "gh", "uvx", [], {"__inline__:TOKEN": "typed", "TOKEN": "env:TOKEN", "KEEP": f"env:{keep}"})
    assert read_profile_env(home) == {"TOKEN": "typed", keep: "k"}
    mcp_setup._unpersist(home, "gh")
    assert "gh" not in _servers(home) and read_profile_env(home) == {"TOKEN": "typed"}
