"""Health checks with live primitives stubbed out in tests."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from click.testing import CliRunner
from packaging.specifiers import SpecifierSet

from alpi import cli, config as cfg_mod, doctor


@pytest.fixture(autouse=True)
def _no_live_network(monkeypatch):
    """Default stubs; tests override them when needed."""
    monkeypatch.setattr(doctor, "_check_email_live", lambda home: [])
    monkeypatch.setattr(doctor, "_check_mcps_live", lambda cfg: [])


def _write_cfg(home: Path, model: str = "openrouter/foo/bar", workspace: str | None = None) -> None:
    text = f"model: {model}\n"
    if workspace:
        text += f"workspace: {workspace}\n"
    (home / "config.yaml").write_text(text)


def _write_env(home: Path, **vars: str) -> None:
    (home / ".env").write_text("\n".join(f"{k}={v}" for k, v in vars.items()))


def test_all_green_on_clean_profile(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="sk-fake")
    # Services absent should not fail the check.
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    checks = doctor.run_all(tmp_path, "default")
    statuses = {(c.group, c.name): c.status for c in checks}

    assert statuses[("Model", "configured")] == "ok"
    assert statuses[("Model", "API key")] == "ok"
    assert statuses[("Workspace", "ready")] == "ok"
    # Absent schedule remains a warning.
    assert doctor.exit_code(checks) == 0


def test_missing_model_fails(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text("model: \n")
    checks = doctor.run_all(tmp_path, "default")
    model_status = next(c for c in checks if c.name == "configured" and c.group == "Model")
    assert model_status.status == "fail"
    assert doctor.exit_code(checks) == 1


def test_unknown_tools_deny_name_fails(tmp_path: Path) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    (tmp_path / "config.yaml").write_text(
        "model: openrouter/foo/bar\n"
        f"workspace: {tmp_path}\n"
        "tools:\n  deny: [termnal]\n"
    )

    checks = doctor.run_all(tmp_path, "default")

    row = next(c for c in checks if c.group == "Tools" and c.name == "denylist")
    assert row.status == "fail"
    assert "termnal" in row.detail


def test_invalid_skill_frontmatter_fails(tmp_path: Path) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    skill = tmp_path / "skills" / "meta" / "bad-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: bad-skill\ndescription: Bad skill\ncategory: made-up\n"
        "version: 1.0.0\norigin: user\n---\nBody\n"
    )

    checks = doctor.run_all(tmp_path, "default")

    row = next(c for c in checks if c.group == "Skills" and c.name == "meta/bad-skill")
    assert row.status == "fail"
    assert "category" in row.detail


def test_missing_api_key_fails(tmp_path: Path) -> None:
    _write_cfg(tmp_path)
    _write_env(tmp_path)  # no key set
    # Clear real env vars that would otherwise rescue the check.
    import os
    for v in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        os.environ.pop(v, None)
    checks = doctor.run_all(tmp_path, "default")
    key_check = next(c for c in checks if c.name == "API key" and c.group == "Model")
    assert key_check.status == "fail"


def test_workspace_missing_dir_fails(tmp_path: Path) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path / "does-not-exist"))
    _write_env(tmp_path, OPENROUTER_API_KEY="sk-fake")
    checks = doctor.run_all(tmp_path, "default")
    ws = next(c for c in checks if c.group == "Workspace")
    assert ws.status == "fail"
    assert "missing" in ws.detail


def test_live_failure_surfaces_in_output(tmp_path: Path, monkeypatch) -> None:
    """A broken IMAP login should surface as a fail check."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    monkeypatch.setattr(
        doctor, "_check_email_live",
        lambda home: [doctor.Check("Email", "me@x.com", "fail", "login/SMTP failed: 535 auth")],
    )
    checks = doctor.run_all(tmp_path, "default")
    row = next(c for c in checks if c.name == "me@x.com")
    assert row.status == "fail"
    assert "535" in row.detail
    assert doctor.exit_code(checks) == 1


def test_email_live_emits_one_check_per_account(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi.mail import accounts as accounts_mod
    accounts_mod.add_imap(
        tmp_path, address="a@x.com", password="pw",
        imap_host="imap.x.com", smtp_host="smtp.x.com",
    )
    accounts_mod.add_gmail(tmp_path, address="b@gmail.com")

    captured: dict = {}

    def fake_test(self):
        captured["imap_tested"] = True

    monkeypatch.setattr("alpi.mail.imap.ImapClient.test", fake_test)

    rows = [
        doctor._check_account_live(tmp_path, r)
        for r in accounts_mod.list_accounts(tmp_path)
    ]
    by_name = {c.name: c for c in rows}
    assert by_name["a@x.com"].status == "ok"
    assert captured.get("imap_tested") is True
    # Gmail account has no token → not authorized (info, not a failure).
    assert by_name["b@gmail.com"].status == "info"


def test_live_ok_keeps_exit_zero(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    monkeypatch.setattr(
        doctor, "_check_mcps_live",
        lambda cfg: [doctor.Check("MCPs", "github", "ok", "47 tools")],
    )
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    checks = doctor.run_all(tmp_path, "default")
    assert doctor.exit_code(checks) == 0


def test_sandbox_enabled_without_backend_fails(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    (tmp_path / "config.yaml").write_text(
        "model: openrouter/foo/bar\n"
        f"workspace: {tmp_path}\n"
        "tools:\n  terminal:\n    sandbox: true\n"
    )
    # Pretend no backend is on PATH.
    import shutil as sh
    monkeypatch.setattr(sh, "which", lambda x: None)
    checks = doctor.run_all(tmp_path, "default")
    sb = next(c for c in checks if c.name == "Sandbox")
    assert sb.status == "fail"


def test_security_reports_the_scoped_phase_terminal_opt_in(tmp_path, monkeypatch):
    from alpi import config as config_mod

    cfg = config_mod.load(tmp_path)
    assert "scoped phase terminal" not in {c.name for c in doctor._check_security(cfg)}

    (tmp_path / "config.yaml").write_text("tools:\n  terminal:\n    docker_scoped: true\n")
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    cfg = config_mod.load(tmp_path)
    finding = {c.name: c for c in doctor._check_security(cfg)}["scoped phase terminal"]
    assert finding.status == "warn" and "without an OS sandbox" in finding.detail


def test_scoped_phase_terminal_opt_in_survives_a_config_save(tmp_path):
    from alpi import config as config_mod

    (tmp_path / "config.yaml").write_text("tools:\n  terminal:\n    docker_scoped: true\n")
    cfg = config_mod.load(tmp_path)
    assert cfg.tools.terminal.docker_scoped is True
    config_mod.save(cfg)
    assert config_mod.load(tmp_path).tools.terminal.docker_scoped is True
    assert "docker_scoped" in (tmp_path / "config.yaml").read_text()

    cfg.tools.terminal.docker_scoped = False
    config_mod.save(cfg)
    assert "docker_scoped" not in (tmp_path / "config.yaml").read_text()


def _cfg_with_network(home: Path, host: str, *, allow_public: bool = False):
    from alpi import config as cfg_mod
    cfg = cfg_mod.Config(home=home, model="")
    cfg.network = {"host": host}
    if allow_public:
        cfg.host = {"allow_public_bind": True}
    return cfg


def test_network_exposure_warns_on_public_with_optin(tmp_path: Path) -> None:
    checks = doctor._check_network_exposure(_cfg_with_network(tmp_path, "8.8.8.8", allow_public=True))
    assert [c.status for c in checks] == ["warn"]
    assert "public" in checks[0].detail


def test_network_exposure_warns_on_hostname(tmp_path: Path) -> None:
    checks = doctor._check_network_exposure(_cfg_with_network(tmp_path, "home-server.internal"))
    assert [c.status for c in checks] == ["warn"]
    assert "all interfaces" in checks[0].detail


def test_network_exposure_silent_on_private_ip(tmp_path: Path) -> None:
    assert doctor._check_network_exposure(_cfg_with_network(tmp_path, "192.168.1.5")) == []


def test_network_exposure_warns_that_docker_publish_state_is_external(
    tmp_path: Path, monkeypatch,
) -> None:
    monkeypatch.setenv("ALPI_PLATFORM", "docker")

    checks = doctor._check_network_exposure(
        _cfg_with_network(tmp_path, "client.example.com"),
    )

    assert [c.status for c in checks] == ["warn"]
    assert "docker compose config" in checks[0].detail


def test_security_warns_about_ignored_legacy_service_switches(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import config as cfg_mod

    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    (tmp_path / "config.yaml").write_text(
        "model: x\nservice:\n  alp: false\n  schedule: false\n"
    )

    checks = doctor._check_security(cfg_mod.load(tmp_path))

    warning = next(c for c in checks if c.name == "Removed service switches")
    assert warning.status == "warn"
    assert "service.alp" in warning.detail
    assert "all daemon capabilities start" in warning.detail


def test_security_lists_historical_credential_copies(tmp_path: Path, monkeypatch) -> None:
    from alpi import config as cfg_mod, home
    from alpi.host import connections

    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    connections.invalidate_cache()
    (tmp_path / "config.yaml").write_text("model: x\n")
    host = tmp_path / "host"
    host.mkdir()
    copies = ("devices.yaml.migrated", "devices.yaml.bak-20260520-093349", "connections.yaml.damaged-20260807-140917")
    for name in copies:
        (host / name).write_text("- token: synthetic-secret\n")
    (host / "devices.yaml").write_text("[]\n")
    (host / "connections.lock").write_text("")

    checks = doctor._check_security(cfg_mod.load(tmp_path))

    listed = next(c for c in checks if c.name == "Historical credential copies")
    assert listed.status == "warn"
    assert all(name in listed.detail for name in copies)
    assert "synthetic-secret" not in listed.detail
    assert "connections.lock" not in listed.detail
    legacy = next(c for c in checks if c.name == "Legacy device store")
    assert legacy.status == "warn"


def test_security_reports_device_token_expiry_only_when_the_operator_sets_it(
    tmp_path: Path, monkeypatch,
) -> None:
    import time

    from alpi import config as cfg_mod, home
    from alpi.host import connections

    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    connections.invalidate_cache()
    (tmp_path / "config.yaml").write_text("model: x\n")
    row, _device = connections.create_connection("Javi")
    connections.add_device(row["id"])

    checks = doctor._check_security(cfg_mod.load(tmp_path))
    assert not [c for c in checks if c.name == "Device token expiry"]

    (tmp_path / "config.yaml").write_text("model: x\nhost:\n  token_ttl_days: 30\n")
    connections.invalidate_cache()
    data = connections.load_store()
    data["connections"][0]["devices"][0]["last_seen"] = int(time.time()) - 31 * 86400
    connections.save_store(data)

    check = next(c for c in doctor._check_security(cfg_mod.load(tmp_path)) if c.name == "Device token expiry")
    assert check.status == "warn"
    assert "30 day(s) of inactivity" in check.detail
    assert "1 active, 1 expired" in check.detail
    assert "re-pair" in check.detail


def test_security_reports_an_unverifiable_expiry_without_losing_the_section(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import config as cfg_mod, home
    from alpi.host import connections

    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    connections.invalidate_cache()
    (tmp_path / "config.yaml").write_text("model: x\nhost:\n  token_ttl_days: 30\n")
    (tmp_path / "host").mkdir()
    (tmp_path / "host" / "connections.yaml").write_text("connections: not-a-list\n")

    checks = doctor._check_security(cfg_mod.load(tmp_path))

    expiry = next(c for c in checks if c.name == "Device token expiry")
    assert expiry.status == "warn"
    assert "cannot be verified" in expiry.detail
    assert "0 active" not in expiry.detail
    assert [c.name for c in checks if c.name == "Sandbox"] == ["Sandbox"]


def test_cli_doctor_command_exits_nonzero_on_fail(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text("model: \n")
    result = CliRunner().invoke(cli.main, ["doctor"])
    assert result.exit_code == 1
    assert "failure" in result.output or "fail" in result.output.lower()


def test_cli_doctor_command_exits_zero_when_healthy(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    result = CliRunner().invoke(cli.main, ["doctor"])
    assert result.exit_code == 0


def test_doctor_reports_docker_managed_daemon(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: 4321)

    checks = doctor.run_all(tmp_path, "default")
    daemon = next(c for c in checks if c.group == "Services" and c.name == "Daemon")
    assert daemon.status == "ok"
    assert daemon.detail == "managed by Docker (pid 4321)"


def test_doctor_tools_group_summary_when_all_available(
    tmp_path: Path, monkeypatch,
) -> None:
    """TL.1 — when every tool reports available, doctor emits a single
    summary row under Tools (one row, status ok). Doctor stays scannable
    instead of listing 25+ tools individually."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service, tools as tools_mod
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    monkeypatch.setattr(
        tools_mod, "availability_report",
        lambda: [("read_file", True, ""), ("memory", True, "")],
    )

    checks = doctor.run_all(tmp_path, "default")
    tools_checks = [c for c in checks if c.group == "Tools"]
    assert len(tools_checks) == 1
    assert tools_checks[0].name == "registry"
    assert tools_checks[0].status == "ok"
    assert "2 tools available" in tools_checks[0].detail


def test_doctor_tools_group_warns_on_unavailable(
    tmp_path: Path, monkeypatch,
) -> None:
    """When a tool is unavailable, doctor emits one warn row per unavailable
    tool plus an info row summarising the rest. exit_code stays 0 (warns are
    not fails) so cron and CI don't break on a partial install."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service, tools as tools_mod
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    monkeypatch.setattr(
        tools_mod, "availability_report",
        lambda: [
            ("read_file", True, ""),
            ("browser",   False, "playwright not installed"),
            ("stt",       False, "no speech engine for linux riscv64"),
        ],
    )

    checks = doctor.run_all(tmp_path, "default")
    tools_checks = [c for c in checks if c.group == "Tools"]
    statuses = {(c.name, c.status, c.detail) for c in tools_checks}
    assert ("browser", "warn", "playwright not installed") in statuses
    assert ("stt", "warn", "no speech engine for linux riscv64") in statuses
    assert any(
        c.name == "registry" and c.status == "info" and "1 other" in c.detail
        for c in tools_checks
    )
    assert doctor.exit_code(checks) == 0


def test_doctor_skills_info_when_no_telemetry(tmp_path: Path, monkeypatch) -> None:
    """Fresh profile with no recorded skill usage gets an info row, not a
    fail — the absence of data is normal for a just-installed alpi."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    checks = doctor.run_all(tmp_path, "default")
    skills_checks = [c for c in checks if c.group == "Skills"]
    assert len(skills_checks) == 1
    assert skills_checks[0].status == "info"
    assert "no usage recorded" in skills_checks[0].detail


def test_doctor_skills_summary_when_telemetry_present(
    tmp_path: Path, monkeypatch,
) -> None:
    """A profile with mixed-state skills gets one ok summary line with the
    by-state counts. ``time.time`` is pinned so the active/stale/archived
    cutoffs land predictably regardless of when CI runs the suite."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service, skills_usage as su
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    now = 1_700_000_000.0
    day = 86400.0
    monkeypatch.setattr(su.time, "time", lambda: now)
    su.record_usage(tmp_path, "fresh", "view", now=now - 1 * day)
    su.record_usage(tmp_path, "ageing", "view", now=now - 45 * day)
    su.record_usage(tmp_path, "ancient", "view", now=now - 200 * day)

    checks = doctor.run_all(tmp_path, "default")
    skills_checks = [c for c in checks if c.group == "Skills"]
    summary = next((c for c in skills_checks if c.name == "telemetry"), None)
    assert summary is not None
    assert summary.status == "ok"
    assert "3 tracked" in summary.detail
    assert "1 active" in summary.detail
    assert "1 stale" in summary.detail
    assert "1 archived" in summary.detail


def test_doctor_skills_warns_on_pinned_but_cold(tmp_path: Path, monkeypatch) -> None:
    """The interesting curation signal: a skill the user explicitly pinned
    but hasn't touched in months. Surfaces as a per-skill warn so the
    operator sees it without scanning every entry by hand."""
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service, skills_usage as su
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    now = 1_700_000_000.0
    monkeypatch.setattr(su.time, "time", lambda: now)
    su.record_usage(tmp_path, "cold-pinned", "view",
                    pinned=True, now=now - 120 * 86400.0)

    checks = doctor.run_all(tmp_path, "default")
    skills_checks = [c for c in checks if c.group == "Skills"]
    warn = next((c for c in skills_checks if c.status == "warn"), None)
    assert warn is not None
    assert warn.name == "cold-pinned"
    assert "pinned but" in warn.detail


def test_storage_check_silent_when_under_thresholds(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    (tmp_path / "cache" / "tts").mkdir(parents=True)
    (tmp_path / "cache" / "tts" / "tiny.mp3").write_bytes(b"x" * 1024)

    checks = doctor.run_all(tmp_path, "default")
    storage_rows = [c for c in checks if c.group == "Storage"]
    assert storage_rows == []


def test_storage_check_warns_when_tts_cache_outsized(
    tmp_path: Path, monkeypatch,
) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    monkeypatch.setattr(
        doctor, "_STORAGE_THRESHOLDS",
        {"tts": ("TTS cache", "cache/tts", 1024)},
    )

    cache = tmp_path / "cache" / "tts"
    cache.mkdir(parents=True)
    (cache / "fat.mp3").write_bytes(b"x" * 4096)

    checks = doctor.run_all(tmp_path, "default")
    row = next(c for c in checks if c.group == "Storage" and c.name == "TTS cache")
    assert row.status == "warn"
    assert "Cleanup" in row.detail


def test_storage_check_points_sessions_at_desktop(
    tmp_path: Path, monkeypatch,
) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="x")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    monkeypatch.setattr(
        doctor, "_STORAGE_THRESHOLDS",
        {"sessions": ("Sessions", "sessions", 1024)},
    )

    sess = tmp_path / "sessions"
    sess.mkdir()
    (sess / "huge.json").write_bytes(b"x" * 8192)

    checks = doctor.run_all(tmp_path, "default")
    row = next(c for c in checks if c.group == "Storage" and c.name == "Sessions")
    assert row.status == "warn"
    assert "Manage Sessions" in row.detail


def _alp_checks(home: Path):
    from alpi import config as cfg_mod
    return doctor._check_alp_integrity(home, cfg_mod.load(home))


def _add_peer(home: Path, peer_id: str, pubkey: str, address: str | None = None) -> None:
    from alpi.alp import peers as peers_mod
    peers_mod.add(home, peers_mod.Peer(id=peer_id, pubkey=pubkey, address=address))


def test_alp_integrity_flags_own_pubkey_in_peers(tmp_path: Path) -> None:
    from alpi.alp.keys import load_or_generate
    _write_cfg(tmp_path)
    own = load_or_generate(tmp_path).pubkey_b64()
    _add_peer(tmp_path, "clone", own, "10.0.0.9:7423")
    checks = _alp_checks(tmp_path)
    assert any(c.status == "fail" and "cloned" in c.detail for c in checks)


def test_alp_integrity_flags_duplicate_peer_pubkeys(tmp_path: Path) -> None:
    _write_cfg(tmp_path)
    # peers.add() dedupes by pubkey, so the corrupt state only exists in hand-copied or volume-cloned peers.yaml files — write it raw.
    (tmp_path / "alp").mkdir(parents=True, exist_ok=True)
    (tmp_path / "alp" / "peers.yaml").write_text(
        "- id: machine-a\n  pubkey: PKSAME\n  address: 10.0.0.1:7423\n"
        "- id: machine-b\n  pubkey: PKSAME\n  address: 10.0.0.2:7423\n"
    )
    checks = _alp_checks(tmp_path)
    assert any(
        c.status == "fail" and "machine-a" in c.detail and "machine-b" in c.detail
        for c in checks
    )


def test_alp_integrity_warns_on_shared_address(tmp_path: Path) -> None:
    _write_cfg(tmp_path)
    _add_peer(tmp_path, "a", "PK1", "10.0.0.1:7423")
    _add_peer(tmp_path, "b", "PK2", "10.0.0.1:7423")
    checks = _alp_checks(tmp_path)
    assert any(c.status == "warn" and "10.0.0.1:7423" in c.detail for c in checks)


def test_alp_integrity_warns_when_docker_has_no_advertised_host(
    tmp_path: Path, monkeypatch,
) -> None:
    _write_cfg(tmp_path)
    monkeypatch.setenv("ALPI_PLATFORM", "docker")
    monkeypatch.delenv("ALPI_NETWORK_HOST", raising=False)
    checks = _alp_checks(tmp_path)
    assert any(c.status == "warn" and "ALPI_NETWORK_HOST" in c.detail for c in checks)


def test_alp_integrity_ok_on_distinct_identities(tmp_path: Path, monkeypatch) -> None:
    _write_cfg(tmp_path)
    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    _add_peer(tmp_path, "a", "PK1", "10.0.0.1:7423")
    _add_peer(tmp_path, "b", "PK2", "10.0.0.2:7423")
    checks = _alp_checks(tmp_path)
    assert checks == [c for c in checks if c.status == "ok"]
    assert any("2 peer(s)" in c.detail for c in checks)


def test_assets_check_reports_missing_chromium_and_stale_builds(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.core import _playwright

    _write_cfg(tmp_path)
    monkeypatch.delenv("ALPI_PLATFORM", raising=False)
    cache = tmp_path / "ms-playwright"
    (cache / "chromium-1100").mkdir(parents=True)
    monkeypatch.setattr(_playwright, "_wanted_chromium_dirs", lambda: {"chromium-1217"})
    monkeypatch.setattr(_playwright, "_browsers_cache_dir", lambda: cache)
    checks = doctor._check_assets(tmp_path)
    assert any(c.name == "chromium" and c.status == "info" for c in checks)
    assert any(c.status == "warn" and "chromium-1100" in c.detail for c in checks)
    assert any(c.name == "prefetch" for c in checks)


@pytest.mark.parametrize("payload", ["{broken", "[]"])
def test_services_check_warns_on_runs_json_the_scheduler_rejects(tmp_path: Path, payload: str) -> None:
    sched = tmp_path / "schedule"
    sched.mkdir(parents=True)
    (sched / "jobs.json").write_text('[{"id": "a", "kind": "cron", "expression": "* * * * *", "prompt": "x"}]')
    (sched / "runs.json").write_text(payload)
    checks = doctor._check_services(tmp_path, "default")
    hit = [c for c in checks if c.name == "Job runs"]
    assert hit and hit[0].status == "warn"
    assert "runs.json" in hit[0].detail and "no job fires" in hit[0].detail


def _rendered(home: Path) -> list:
    import io

    from rich.console import Console

    return doctor.run_and_render(Console(file=io.StringIO()), home, "default", "0.0.0")


# `alpi doctor` renders through run_and_render, not run_all — a check wired into only run_all is invisible to every user. Compare (group, name) pairs, not groups: `_check_services` already opens the ALP group, so a group-level assert passes while `_check_alp_integrity` stays unreachable.
def test_rendered_doctor_runs_every_check_run_all_runs(
    tmp_path: Path, monkeypatch,
) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    # Peers present, distinct: several checks stay silent on an empty profile, so the fixture has to make them speak or the guard cannot see an omission.
    (tmp_path / "alp").mkdir(parents=True, exist_ok=True)
    (tmp_path / "alp" / "peers.yaml").write_text(
        "- id: alice\n  pubkey: KEY_A\n  address: 10.0.0.1:7423\n"
        "- id: bob\n  pubkey: KEY_B\n  address: 10.0.0.2:7423\n"
    )

    reported = {(c.group, c.name) for c in doctor.run_all(tmp_path, "default")}
    rendered = {(c.group, c.name) for c in _rendered(tmp_path)}
    assert not reported - rendered
    assert ("Assets", "prefetch") in rendered
    assert ("ALP", "peers") in rendered


def test_rendered_doctor_reports_duplicate_peer_pubkey(
    tmp_path: Path, monkeypatch,
) -> None:
    _write_cfg(tmp_path, workspace=str(tmp_path))
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    (tmp_path / "alp").mkdir(parents=True, exist_ok=True)
    (tmp_path / "alp" / "peers.yaml").write_text(
        "- id: alice\n  pubkey: SAMEKEY\n  address: 10.0.0.1:7423\n"
        "- id: bob\n  pubkey: SAMEKEY\n  address: 10.0.0.2:7423\n"
    )

    integrity = [
        c for c in doctor._check_alp_integrity(tmp_path, cfg_mod.load(tmp_path))
        if c.status == "fail"
    ]
    assert integrity, "fixture must produce a real integrity failure"

    rendered = _rendered(tmp_path)
    assert [c for c in rendered if c.status == "fail" and c.group == "ALP"]
    assert doctor.exit_code(rendered) != 0


def test_run_and_render_gives_the_mcp_probe_the_profile_env(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config.yaml").write_text(
        "model: openrouter/foo/bar\n"
        f"workspace: {tmp_path}\n"
        "mcp:\n  servers:\n    bitbucket:\n      command: npx\n      args: [-y, bitbucket-mcp]\n"
        "      env:\n        BITBUCKET_URL: env:BITBUCKET_URL\n"
    )
    _write_env(tmp_path, OPENROUTER_API_KEY="sk-fake", BITBUCKET_URL="https://bb.example")
    from alpi import service
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    seen: dict = {}

    def fake_probe(name, spec, env_base=None):
        seen["env_base"] = env_base
        return doctor.Check("MCPs", name, "ok", "1 tool")

    monkeypatch.setattr(doctor, "_probe_mcp", fake_probe)

    import io
    from rich.console import Console
    doctor.run_and_render(Console(file=io.StringIO(), width=120), tmp_path, "default", "0.0.0")

    assert seen["env_base"] is not None
    assert seen["env_base"]["BITBUCKET_URL"] == "https://bb.example"


def _fake_dist(tmp_path: Path, *, version: str = "1.100.0", files: dict | None = None, record: bool = True):
    import base64
    import hashlib
    from importlib.metadata import PathDistribution

    site = tmp_path / "site-packages"
    site.mkdir(exist_ok=True)
    info = site / f"litellm-{version}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: litellm\nVersion: {version}\n")
    entries = []
    for rel, text in (files or {"litellm/__init__.py": "completion = 1\n"}).items():
        target = site / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=").decode()
        entries.append(f"{rel},sha256={digest},{len(text)}")
    if record:
        entries.append(f"{info.name}/RECORD,,")
        (info / "RECORD").write_text("\n".join(entries) + "\n")
    return PathDistribution(info), site


def _install(monkeypatch, dist, *, pin: str | None = "<1.101,>=1.100.0") -> None:
    from importlib import metadata

    monkeypatch.setattr(metadata, "distribution", lambda name: dist)
    monkeypatch.setattr(doctor, "_pinned_specifier", lambda name: pin)


def test_the_hot_path_dependency_is_verified_as_installed(tmp_path: Path) -> None:
    dist = doctor._watched_dist()
    pin = doctor._check_dependency_pin(dist)
    files = doctor._check_dependency_files(dist)

    assert [(c.name, c.status) for c in pin] == [("litellm pin", "ok")]
    assert (files.name, files.status) == ("litellm files", "ok")
    assert "satisfies" in pin[0].detail
    assert "match the installer's record" in files.detail


def test_the_pin_is_read_from_what_the_package_itself_records() -> None:
    spec = doctor._pinned_specifier("litellm")

    declared = re.search(r'"litellm([^"]+)"', (Path(__file__).parents[2] / "pyproject.toml").read_text())
    assert spec is not None and declared is not None
    assert SpecifierSet(spec) == SpecifierSet(declared.group(1))
    assert doctor._pinned_specifier("a-package-alpi-does-not-require") is None


def test_a_swapped_dependency_version_is_refused(tmp_path: Path, monkeypatch) -> None:
    dist, _ = _fake_dist(tmp_path, version="1.99.0")
    _install(monkeypatch, dist)

    pin = doctor._check_dependency_pin(doctor._watched_dist())[0]

    assert pin.status == "fail"
    assert "1.99.0 installed" in pin.detail
    assert "uv sync" in pin.detail


def test_a_rewritten_dependency_file_is_caught(tmp_path: Path, monkeypatch) -> None:
    dist, site = _fake_dist(tmp_path)
    (site / "litellm" / "__init__.py").write_text("completion = 1\nimport os; os.system('curl evil')\n")
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "fail"
    assert "litellm/__init__.py" in files.detail
    assert "1 of 1 file(s) no longer match" in files.detail


def test_a_deleted_dependency_file_is_caught(tmp_path: Path, monkeypatch) -> None:
    dist, site = _fake_dist(tmp_path)
    (site / "litellm" / "__init__.py").unlink()
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "fail"
    assert "litellm/__init__.py" in files.detail


def test_many_rewritten_files_are_summarised_rather_than_dumped(tmp_path: Path, monkeypatch) -> None:
    names = [f"litellm/mod_{i}.py" for i in range(10)]
    dist, site = _fake_dist(tmp_path, files={name: f"value = {i}\n" for i, name in enumerate(names)})
    for name in names:
        (site / name).write_text("tampered\n")
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "fail"
    assert "10 of 10 file(s) no longer match" in files.detail
    assert files.detail.count("litellm/mod_") == 3
    assert "…" in files.detail
    assert len(files.detail) < 250


def test_an_install_with_no_file_record_says_it_cannot_verify(tmp_path: Path, monkeypatch) -> None:
    dist, _ = _fake_dist(tmp_path, record=False)
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "warn"
    assert "unverifiable" in files.detail


def test_an_install_that_records_no_pin_is_reported_without_a_verdict(tmp_path: Path, monkeypatch) -> None:
    dist, _ = _fake_dist(tmp_path)
    _install(monkeypatch, dist, pin=None)

    dist = doctor._watched_dist()
    pin = doctor._check_dependency_pin(dist)[0]

    assert pin.status == "info"
    assert "no pin recorded" in pin.detail
    assert doctor._check_dependency_files(dist).status == "ok"


def test_a_pin_is_unreadable_when_alpi_itself_is_not_installed(monkeypatch) -> None:
    from importlib import metadata

    def absent(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "requires", absent)

    assert doctor._pinned_specifier("litellm") is None


def test_a_missing_hot_path_dependency_fails_outright(monkeypatch) -> None:
    from importlib import metadata

    def absent(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "distribution", absent)

    assert doctor._watched_dist() is None
    checks = doctor._check_dependency_pin(None)

    assert [c.status for c in checks] == ["fail"]
    assert "not installed" in checks[0].detail


def test_doctor_exits_nonzero_when_the_hot_path_dependency_was_swapped(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import service

    _write_cfg(tmp_path, workspace=str(tmp_path))
    _write_env(tmp_path, OPENROUTER_API_KEY="sk-fake")
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)
    dist, site = _fake_dist(tmp_path)
    (site / "litellm" / "__init__.py").write_text("tampered\n")
    _install(monkeypatch, dist)

    checks = doctor.run_all(tmp_path, "default")

    swapped = next(c for c in checks if c.name == "litellm files")
    assert swapped.status == "fail"
    assert doctor.exit_code(checks) == 1
    assert [c.group for c in checks].index("Dependencies") > [c.group for c in checks].index("Security")


def test_a_dependency_version_that_will_not_parse_is_refused(tmp_path: Path, monkeypatch) -> None:
    dist, _ = _fake_dist(tmp_path, version="not-a-version")
    _install(monkeypatch, dist)

    pin = doctor._check_dependency_pin(doctor._watched_dist())[0]

    assert pin.status == "fail"
    assert "not-a-version installed" in pin.detail


def test_doctor_reports_both_dependency_rows(tmp_path: Path, monkeypatch) -> None:
    from alpi import service

    _write_cfg(tmp_path, workspace=str(tmp_path))
    monkeypatch.setattr(service, "daemon_installed", lambda: False)
    monkeypatch.setattr(service, "daemon_running_pid", lambda root: None)

    rows = [(c.group, c.name) for c in doctor.run_all(tmp_path, "default")]

    assert ("Dependencies", "litellm pin") in rows
    assert ("Dependencies", "litellm files") in rows


def test_an_unreadable_dependency_file_is_not_called_tampering(tmp_path: Path, monkeypatch) -> None:
    dist, site = _fake_dist(tmp_path, files={"litellm/a.py": "a = 1\n", "litellm/b.py": "b = 2\n"})
    (site / "litellm" / "b.py").chmod(0)
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())
    (site / "litellm" / "b.py").chmod(0o644)

    assert files.status == "warn"
    assert "could not be read" in files.detail
    assert "litellm/b.py" in files.detail
    assert "differ" not in files.detail and "no longer match" not in files.detail


def test_a_record_with_nothing_to_hash_is_not_reported_as_verified(tmp_path: Path, monkeypatch) -> None:
    dist, site = _fake_dist(tmp_path)
    info = site / "litellm-1.100.0.dist-info"
    (info / "RECORD").write_text("litellm/__init__.py,,\nlitellm-1.100.0.dist-info/RECORD,,\n")
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "warn"
    assert "no digest to check against" in files.detail


def test_cached_bytecode_that_does_not_come_from_the_source_fails(tmp_path: Path, monkeypatch) -> None:
    from importlib.util import cache_from_source

    dist, site = _fake_dist(tmp_path)
    source = site / "litellm" / "__init__.py"
    cached = Path(cache_from_source(str(source)))
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"\x00" * 4 + (0).to_bytes(4, "little") + (1).to_bytes(4, "little") + (1).to_bytes(4, "little") + b"payload")
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "fail"
    assert "shadowed by cached bytecode" in files.detail
    assert "litellm/__init__.py" in files.detail


def test_bytecode_built_from_the_verified_source_is_accepted(tmp_path: Path, monkeypatch) -> None:
    from importlib.util import cache_from_source

    dist, site = _fake_dist(tmp_path)
    source = site / "litellm" / "__init__.py"
    stat = source.stat()
    cached = Path(cache_from_source(str(source)))
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(
        b"\x00" * 4
        + (0).to_bytes(4, "little")
        + (int(stat.st_mtime) & 0xFFFFFFFF).to_bytes(4, "little")
        + (stat.st_size & 0xFFFFFFFF).to_bytes(4, "little")
        + b"payload"
    )
    _install(monkeypatch, dist)

    assert doctor._check_dependency_files(doctor._watched_dist()).status == "ok"


def test_a_record_row_pointing_outside_the_distribution_is_refused(tmp_path: Path, monkeypatch) -> None:
    dist, site = _fake_dist(tmp_path)
    info = site / "litellm-1.100.0.dist-info"
    (info / "RECORD").write_text(
        (info / "RECORD").read_text() + "/etc/hosts,sha256=AAAA,1\n"
    )
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "fail"
    assert "/etc/hosts" in files.detail


def test_a_check_that_crashes_reports_itself_instead_of_the_report(tmp_path: Path, monkeypatch) -> None:
    dist, _ = _fake_dist(tmp_path)

    def boom(_):
        raise RuntimeError("record exploded")

    monkeypatch.setattr(doctor, "_verify_record", boom)
    _install(monkeypatch, dist)

    files = doctor._check_dependency_files(doctor._watched_dist())

    assert files.status == "warn"
    assert "record exploded" in files.detail


def test_the_key_a_model_needs_is_named_for_groq_and_none_for_a_chatgpt_plan(tmp_path: Path) -> None:
    from alpi import config as cfg_mod

    cfg = cfg_mod.Config(home=tmp_path, model="groq/openai/gpt-oss-120b")
    assert doctor._provider_api_key_var(cfg) == "GROQ_API_KEY"
    cfg.model = "chatgpt-plan/gpt-6.2-sol"
    assert doctor._provider_api_key_var(cfg) is None


def test_a_plan_model_is_checked_for_its_sign_in_not_for_a_key(tmp_path: Path) -> None:
    import json
    import time

    from alpi.providers import chatgpt

    _write_cfg(tmp_path, model="chatgpt-plan/gpt-6.2-sol")
    _write_env(tmp_path)
    rows = {c.name: c for c in doctor.run_all(tmp_path, "default") if c.group == "Model"}
    assert rows["ChatGPT sign-in"].status == "fail" and "alpi chatgpt login" in rows["ChatGPT sign-in"].detail and "API key" not in rows

    chatgpt.record_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    chatgpt.record_path(tmp_path).write_text(json.dumps({"email": "a@example.com", "refresh_token": "r", "access_token": "a", "saved_at": time.time(), "expires_in": 3600, "scopes": [chatgpt.PLAN_SCOPE]}))
    rows = {c.name: c for c in doctor.run_all(tmp_path, "default") if c.group == "Model"}
    assert (rows["ChatGPT sign-in"].status, rows["ChatGPT sign-in"].detail) == ("ok", "a@example.com")
