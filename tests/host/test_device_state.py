"""Device-facing host-plane state verbs."""

from __future__ import annotations

import importlib
import json
import asyncio
from pathlib import Path

import pytest
import yaml

from alpi import __version__ as alpi_version
from alpi import config as cfg_mod
from alpi.alp.keys import load_or_generate
from alpi.host import device_state as host_device_state
from alpi.host import handlers as host_handlers
from alpi.host import server as host_server


def _bootstrap(home: Path) -> Path:
    home.mkdir(parents=True)
    cfg = cfg_mod.Config(home=home, model="openai/gpt-5.4-mini")
    cfg.workspace = "/tmp/work"
    cfg.public_bio = "desktop test profile"
    cfg.providers = {
        "ollama": [{"name": "local", "url": "http://127.0.0.1:11434"}],
        "openrouter": {"models": ["openai/gpt-5.4-mini"]},
    }
    cfg_mod.save(cfg)
    (home / ".env").write_text("OPENAI_API_KEY=sk-test\n")
    from alpi.mail import accounts as accounts_mod
    accounts_mod.add_imap(
        home, address="me@x.com", password="pw-secret",
        imap_host="imap.x.com", smtp_host="smtp.x.com",
    )
    (home / "memories").mkdir()
    (home / "memories" / "USER.md").write_text("hello\n")
    (home / "sessions").mkdir()
    (home / "sessions" / "abc.json").write_text(json.dumps({
        "started_at": 1.0,
        "model": "openai/gpt-5.4-mini",
        "turns": [{"user": "hi"}],
        "input_tokens": 10,
        "output_tokens": 20,
        "cost_usd": 0.03,
    }))
    (home / "sessions" / "zzz.json").write_text(json.dumps({
        "started_at": 2.0,
        "model": "openai/gpt-5.4-mini",
        "turns": [{"user": "[workgroup-poller] keep going"}],
    }))
    (home / "skills" / "demo").mkdir(parents=True)
    (home / "skills" / "demo" / "SKILL.md").write_text(
        "---\ndescription: Demo skill\n---\n",
    )
    load_or_generate(home)
    return home


@pytest.mark.asyncio
async def test_host_version_returns_alpi_runtime(tmp_path: Path) -> None:
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "v",
        "method": "host.version",
        "params": {},
    })
    assert resp["result"]["agent_name"] == "alpi"
    assert resp["result"]["version"] == alpi_version
    assert "device_name" in resp["result"]
    assert "device_id" in resp["result"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("kind", "self_update"), [
    ("uv", True), ("pipx", True), ("docker", False), ("source", False),
])
async def test_host_version_says_how_the_daemon_is_installed(
    monkeypatch, tmp_path: Path, kind: str, self_update: bool,
) -> None:
    from alpi import updater

    monkeypatch.setattr(updater, "_installer_memo", kind)
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    resp = await srv._dispatch({"id": "v", "method": "host.version", "params": {}})

    assert resp["result"]["installer"] == kind
    assert resp["result"]["self_update"] is self_update


@pytest.mark.asyncio
async def test_host_version_reports_member_for_an_invalid_presented_token(
    monkeypatch, tmp_path: Path,
) -> None:
    from alpi.host import connections

    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", tmp_path)
    connections.invalidate_cache()
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "v",
        "method": "host.version",
        "params": {"auth_token": "invalid-token"},
    })

    assert resp["result"]["role"] == "member"


@pytest.mark.asyncio
async def test_host_version_device_id_is_stable_across_calls(tmp_path: Path) -> None:
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    first = await srv._dispatch({"id": "v1", "method": "host.version", "params": {}})
    second = await srv._dispatch({"id": "v2", "method": "host.version", "params": {}})

    assert first["result"]["device_id"]
    assert first["result"]["device_id"] == second["result"]["device_id"]
    persisted = (tmp_path / "host" / "device_id").read_text(encoding="utf-8").strip()
    assert persisted == first["result"]["device_id"]


@pytest.mark.asyncio
async def test_host_version_device_id_survives_restart(tmp_path: Path) -> None:
    (tmp_path / "host").mkdir(parents=True, exist_ok=True)
    (tmp_path / "host" / "device_id").write_text("preexisting-id-42", encoding="utf-8")

    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)
    resp = await srv._dispatch({"id": "v", "method": "host.version", "params": {}})

    assert resp["result"]["device_id"] == "preexisting-id-42"


@pytest.mark.asyncio
async def test_host_version_device_id_is_atomic_under_concurrent_first_call(tmp_path: Path) -> None:
    """Two clients hitting host.version at the same first-call moment must agree on one device_id. O_EXCL create means the loser's open raises FileExistsError and it re-reads the winner's value, instead of overwriting it."""
    import asyncio

    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    results = await asyncio.gather(*[
        srv._dispatch({"id": f"v{i}", "method": "host.version", "params": {}})
        for i in range(8)
    ])
    ids = {r["result"]["device_id"] for r in results}
    assert len(ids) == 1, f"concurrent first-call minted {len(ids)} distinct ids: {ids}"
    persisted = (tmp_path / "host" / "device_id").read_text(encoding="utf-8").strip()
    assert persisted == next(iter(ids))


@pytest.mark.asyncio
async def test_host_version_device_id_is_per_home_so_two_daemons_get_distinct_ids(tmp_path: Path) -> None:
    home_a = tmp_path / "a"
    home_b = tmp_path / "b"
    home_a.mkdir()
    home_b.mkdir()

    srv_a = host_server.Server(home=home_a)
    host_device_state.register(srv_a)
    srv_b = host_server.Server(home=home_b)
    host_device_state.register(srv_b)

    a = await srv_a._dispatch({"id": "va", "method": "host.version", "params": {}})
    b = await srv_b._dispatch({"id": "vb", "method": "host.version", "params": {}})

    assert a["result"]["device_id"]
    assert b["result"]["device_id"]
    assert a["result"]["device_id"] != b["result"]["device_id"]


@pytest.mark.asyncio
async def test_host_version_surfaces_device_name_from_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text(
        "host:\n  device_name: Macbook.Pro\n  tcp_host: 100.64.0.1\n",
    )
    monkeypatch.setattr("alpi.home.get_home", lambda: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "v",
        "method": "host.version",
        "params": {},
    })
    assert resp["result"]["device_name"] == "Macbook.Pro"


@pytest.mark.asyncio
async def test_host_version_blank_device_name_when_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text("host:\n  tcp_host: 100.64.0.1\n")
    monkeypatch.setattr("alpi.home.get_home", lambda: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "v",
        "method": "host.version",
        "params": {},
    })
    assert resp["result"]["device_name"] == ""


@pytest.mark.asyncio
async def test_device_profile_summaries_are_served_by_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)

    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "r",
        "method": "host.profile.summaries",
        "params": {},
    })

    profile = resp["result"]["profiles"][0]
    assert profile["name"] == "default"
    assert profile["model"] == "openai/gpt-5.4-mini"
    assert profile["latest_session"]["id"] == "abc"
    assert profile["latest_session"]["kind"] == "chat"
    assert profile["counts"]["sessions"] == 2
    assert profile["counts"]["skills"] == 1
    assert profile["pubkey_b64"]
    # The lightweight summary must NOT carry the heavy fields anymore — those moved to host.profile.detail.
    assert "provider_keys" not in profile
    assert "peers" not in profile
    assert "models" not in profile
    assert "mcps" not in profile
    assert "subsystems" not in profile

    detail = await srv._dispatch({
        "id": "d",
        "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    detail_payload = detail["result"]
    assert "voice_id" in profile
    assert profile["voice_id"] == detail_payload["voice_id"]
    assert detail_payload["workspace"] == "/tmp/work"
    assert detail_payload["provider_keys"][0]["env"] == "OPENAI_API_KEY"
    assert "peers" in detail_payload
    assert "mcps" in detail_payload
    assert "models" in detail_payload


def test_daemon_running_uses_os_signal_not_external_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    home = tmp_path / "h"
    home.mkdir()
    (home / "service.pid").write_text("123\n")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    calls = []

    def fake_kill(pid: int, sig: int) -> None:
        calls.append((pid, sig))

    monkeypatch.setattr(host_device_state.os, "kill", fake_kill)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: pytest.fail("subprocess.run should not be used"),
    )

    assert host_device_state._daemon_running() is True
    assert calls == [(123, 0)]


def test_daemon_running_reads_new_pidfile_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pidfile is "<pid> <starttime>" — int(strip()) would choke on the space.
    from alpi import service
    home = tmp_path / "h"
    home.mkdir()
    (home / "service.pid").write_text("123 99999999\n")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_device_state.os, "kill", lambda *_a, **_k: None)
    monkeypatch.setattr(service, "_proc_starttime", lambda pid: "99999999")
    assert host_device_state._daemon_pid() == 123
    assert host_device_state._daemon_running() is True


def test_models_hides_entries_of_providers_without_keys(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    cfg = cfg_mod.Config(home=home, model="anthropic/claude-sonnet-4-6")
    cfg.providers = {"openrouter": {"models": ["meta/llama-3"]}}
    (home / ".env").write_text("OPENAI_API_KEY=sk-test\n")

    models = host_device_state._models(cfg, home)
    assert "anthropic/claude-sonnet-4-6" not in models
    assert "openrouter/meta/llama-3" not in models
    assert any(m.startswith("openai/") for m in models)


def test_models_lists_entries_when_provider_keys_present(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    cfg = cfg_mod.Config(home=home, model="anthropic/claude-sonnet-4-6")
    cfg.providers = {"openrouter": {"models": ["meta/llama-3"]}}
    (home / ".env").write_text(
        "ANTHROPIC_API_KEY=sk-a\nOPENROUTER_API_KEY=sk-or\n",
    )

    models = host_device_state._models(cfg, home)
    assert models[0] == "anthropic/claude-sonnet-4-6"
    assert "openrouter/meta/llama-3" in models


def test_models_keeps_ollama_selected_model_without_any_key(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    cfg = cfg_mod.Config(home=home, model="local/llama3:8b")
    assert host_device_state._models(cfg, home) == ["local/llama3:8b"]


@pytest.mark.asyncio
async def test_device_read_file_rejects_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    ok = await srv._dispatch({
        "id": "ok",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "memories/USER.md"},
    })
    assert ok["result"]["text"] == "hello\n"

    bad = await srv._dispatch({
        "id": "bad",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "../outside.txt"},
    })
    assert bad["error"]["code"] == -32001


@pytest.mark.asyncio
async def test_device_read_file_reads_only_the_cap_of_a_large_file_off_the_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io
    import threading

    home = _bootstrap(tmp_path / "h")
    big = home / "knowledge.sqlite"
    with big.open("wb") as handle:
        handle.truncate(50 * 1024 * 1024)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    read: list[int] = []
    threads: list[int] = []
    real_read = io.BufferedReader.read

    class CountingReader(io.BufferedReader):
        def read(self, size=-1):
            data = real_read(self, size)
            read.append(len(data))
            threads.append(threading.get_ident())
            return data

    real_fdopen = host_device_state.os.fdopen

    def counting_fdopen(fd, mode="r", *args, **kwargs):
        handle = real_fdopen(fd, mode, *args, **kwargs)
        return CountingReader(handle.detach()) if "b" in mode else handle

    monkeypatch.setattr(host_device_state.os, "fdopen", counting_fdopen)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "big",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "knowledge.sqlite"},
    })

    assert resp["result"]["text"].endswith("...(truncated)\n")
    assert sum(read) == host_device_state.READ_MAX_BYTES + 1
    assert threads and threading.get_ident() not in threads


@pytest.mark.asyncio
async def test_device_read_file_refuses_a_fifo_instead_of_blocking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    home = _bootstrap(tmp_path / "h")
    os.mkfifo(home / "pipe")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await asyncio.wait_for(srv._dispatch({
        "id": "fifo",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "pipe"},
    }), timeout=5)

    assert resp["error"]["code"] == -32602


@pytest.mark.asyncio
@pytest.mark.parametrize("rel_path", ["", "memories"])
async def test_device_read_file_refuses_a_directory_as_invalid_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rel_path: str,
) -> None:
    import os

    home = _bootstrap(tmp_path / "h")
    (home / "memories").mkdir(exist_ok=True)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    opened, closed = [], []
    real_open, real_close = os.open, os.close
    monkeypatch.setattr(host_device_state.os, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1])
    monkeypatch.setattr(host_device_state.os, "close", lambda fd: (closed.append(fd), real_close(fd))[1])
    resp = await srv._dispatch({
        "id": "dir",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": rel_path},
    })

    assert resp["error"]["code"] == -32602
    assert resp["error"]["data"]["detail"] == "not a regular file"
    assert opened and opened == closed


@pytest.mark.asyncio
async def test_device_read_file_refuses_a_hard_link_to_a_denied_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    home = _bootstrap(tmp_path / "h")
    (home / "alp").mkdir(exist_ok=True)
    os.link(home / ".env", home / "alp" / "notes.txt")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "hl",
        "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "alp/notes.txt"},
    })

    assert resp["error"]["code"] == -32001
    assert "sk-test" not in json.dumps(resp)


def test_device_read_file_refuses_a_file_swapped_after_the_checks(tmp_path: Path) -> None:
    checked = tmp_path / "notes.md"
    checked.write_text("mine\n")
    st = checked.stat()
    swapped = tmp_path / "other.md"
    swapped.write_text("secret\n")
    swapped.replace(checked)

    with pytest.raises(host_server.HandlerError) as error:
        host_device_state._read_capped(checked, (st.st_dev, st.st_ino))
    assert error.value.code == -32004


@pytest.mark.asyncio
async def test_device_config_field_mutations_go_through_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    set_resp = await srv._dispatch({
        "id": "set",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "alp.tcp_port", "value": "4242"},
    })
    assert set_resp["result"]["ok"] is True
    assert cfg_mod.load(home).alp["tcp_port"] == 4242

    unset_resp = await srv._dispatch({
        "id": "unset",
        "method": "host.config.unset_field",
        "params": {"profile": "default", "key": "alp.tcp_port"},
    })
    assert unset_resp["result"]["ok"] is True
    assert "tcp_port" not in cfg_mod.load(home).alp

    host_set = await srv._dispatch({
        "id": "host-set",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "host.tcp_port", "value": "49200"},
    })
    assert host_set["result"]["ok"] is True
    assert cfg_mod.load(home).host["tcp_port"] == 49200

    limit_set = await srv._dispatch({
        "id": "limit-set",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "alp.max_active_workgroups", "value": "4"},
    })
    assert limit_set["result"]["ok"] is True
    assert cfg_mod.load(home).alp["max_active_workgroups"] == 4

    for bad in ("-1", "abc", None):
        rejected = await srv._dispatch({
            "id": f"limit-bad-{bad}",
            "method": "host.config.set_field",
            "params": {"profile": "default", "key": "alp.max_active_workgroups", "value": bad},
        })
        assert rejected.get("error", {}).get("code") == -32602, bad
    assert cfg_mod.load(home).alp["max_active_workgroups"] == 4

    # No half-written tmp left behind by the atomic writer.
    cfg_path = home / "config.yaml"
    assert not cfg_path.with_suffix(cfg_path.suffix + ".tmp").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "key"),
    [
        ("host.config.set_field", "service.schedule"),
        ("host.config.unset_field", "service"),
    ],
)
async def test_config_verbs_reject_removed_service_switches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str, key: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    response = await srv._dispatch({
        "id": "removed",
        "method": method,
        "params": {"profile": "default", "key": key, "value": "false"},
    })

    assert response["error"]["code"] == -32602
    assert "always available" in response["error"]["data"]["detail"]
    assert "service" not in cfg_mod.load(home).raw


@pytest.mark.asyncio
async def test_config_set_rejects_host_endpoints_but_unset_can_repair_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.host = {"endpoints": "wss://client.example.com"}
    cfg_mod.save(cfg)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    rejected = await srv._dispatch({
        "id": "set",
        "method": "host.config.set_field",
        "params": {
            "profile": "default",
            "key": "host.endpoints",
            "value": "[]",
        },
    })
    assert rejected["error"]["code"] == -32602
    assert "host.network.set_advertised" in rejected["error"]["data"]["detail"]

    repaired = await srv._dispatch({
        "id": "unset",
        "method": "host.config.unset_field",
        "params": {"profile": "default", "key": "host.endpoints"},
    })
    assert repaired["result"]["ok"] is True
    assert "endpoints" not in cfg_mod.load(home).host


@pytest.mark.asyncio
async def test_reasoning_effort_set_and_auto_clear_on_model_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """host.config.set_field model_reasoning.effort validates + persists; switching `model` to an unsupported one auto-clears the effort so a stale value can't survive."""
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    # Land on a reasoning model first.
    await srv._dispatch({
        "id": "set-model",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "openai/o3-mini"},
    })
    set_effort = await srv._dispatch({
        "id": "set-eff",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model_reasoning.effort", "value": "high"},
    })
    assert set_effort["result"]["ok"] is True
    assert cfg_mod.load(home).model_reasoning.effort == "high"

    # Invalid effort is dropped, not stored as garbage.
    await srv._dispatch({
        "id": "bad-eff",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model_reasoning.effort", "value": "wibble"},
    })
    assert cfg_mod.load(home).model_reasoning.effort == ""

    # Set effort again, then switch to a non-reasoning model — effort must auto-clear.
    await srv._dispatch({
        "id": "set-eff-2",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model_reasoning.effort", "value": "medium"},
    })
    assert cfg_mod.load(home).model_reasoning.effort == "medium"

    await srv._dispatch({
        "id": "swap-model",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "openai/gpt-4o"},
    })
    reloaded = cfg_mod.load(home)
    assert reloaded.model == "openai/gpt-4o"
    assert reloaded.model_reasoning.effort == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("effort", ["xhigh", "max"])
async def test_reasoning_effort_accepts_xhigh_and_max(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, effort: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    await srv._dispatch({
        "id": "set-model",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "openrouter/deepseek/deepseek-v4.1-flash-1017"},
    })
    await srv._dispatch({
        "id": "set-tier",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tiers.deep.model", "value": "openrouter/x/y"},
    })
    for key in ("model_reasoning.effort", "tiers.deep.effort"):
        reply = await srv._dispatch({
            "id": key,
            "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": effort},
        })
        assert reply["result"]["ok"] is True
    cfg = cfg_mod.load(home)
    assert cfg.model_reasoning.effort == effort
    assert cfg.tiers.deep.effort == effort


@pytest.mark.asyncio
async def test_reasoning_effort_rejected_when_current_model_unsupported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """profile.detail would report effort=high + supported=false otherwise; the host RPC refuses to persist effort on a model that can't use it."""
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    # Land on a model that genuinely doesn't support reasoning (gpt-4o-mini stays out of the catalog and out of the regex fallback).
    await srv._dispatch({
        "id": "to-nonreasoning",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "openai/gpt-4o-mini"},
    })

    resp = await srv._dispatch({
        "id": "set-eff",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model_reasoning.effort", "value": "high"},
    })
    assert resp["result"]["ok"] is True
    assert cfg_mod.load(home).model_reasoning.effort == ""

    # Now switch to a reasoning model, then setting effort works.
    await srv._dispatch({
        "id": "swap-model",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "openai/o3-mini"},
    })
    await srv._dispatch({
        "id": "set-eff-2",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model_reasoning.effort", "value": "high"},
    })
    assert cfg_mod.load(home).model_reasoning.effort == "high"


@pytest.mark.asyncio
async def test_profile_detail_exposes_reasoning_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"
    cfg_mod.save(cfg)

    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "detail",
        "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    detail = resp["result"]
    assert detail["model_reasoning_effort"] == "high"
    assert detail["model_reasoning_supported"] is True
    assert detail["reasoning_efforts"] == ["low", "medium", "high", "xhigh", "max"]


@pytest.mark.asyncio
async def test_profile_detail_reports_unsupported_for_non_reasoning_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.model = "openai/gpt-4o"
    cfg_mod.save(cfg)

    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "detail",
        "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    detail = resp["result"]
    assert detail["model_reasoning_supported"] is False
    assert detail["model_reasoning_effort"] == ""


@pytest.mark.asyncio
async def test_profile_detail_reports_reasoning_support_for_an_ollama_thinking_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ollama_mod = importlib.import_module("alpi.providers.ollama")

    monkeypatch.setattr(ollama_mod, "supports_thinking", lambda url, model: model == "gpt-oss:20b")
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.model = "local/gpt-oss:20b"
    cfg.model_reasoning.effort = "low"
    cfg.tiers.fast.model = "local/llama3:8b"
    cfg_mod.save(cfg)

    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "detail",
        "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    detail = resp["result"]
    assert detail["model_reasoning_supported"] is True
    assert detail["model_reasoning_effort"] == "low"
    assert detail["tiers"]["fast"]["reasoning_supported"] is False


@pytest.mark.asyncio
async def test_reasoning_effort_persists_for_an_ollama_thinking_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ollama_mod = importlib.import_module("alpi.providers.ollama")

    monkeypatch.setattr(ollama_mod, "supports_thinking", lambda url, model: model == "gpt-oss:20b")
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    for key, value in (("model", "local/gpt-oss:20b"), ("model_reasoning.effort", "medium")):
        await srv._dispatch({
            "id": key,
            "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": value},
        })
    assert cfg_mod.load(home).model_reasoning.effort == "medium"

    await srv._dispatch({
        "id": "swap",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "model", "value": "local/llama3:8b"},
    })
    assert cfg_mod.load(home).model_reasoning.effort == ""


@pytest.mark.asyncio
async def test_config_set_field_emits_config_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an emit, desktop/mobile would never know a dotted-key edit landed and the UI would lag behind reality until the next manual reload."""
    from alpi.host import events as host_events

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    captured: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        host_events, "emit",
        lambda kind, data=None: captured.append((kind, data or {})),
    )

    await srv._dispatch({
        "id": "set",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "alp.tcp_port", "value": "4242"},
    })
    await srv._dispatch({
        "id": "unset",
        "method": "host.config.unset_field",
        "params": {"profile": "default", "key": "alp.tcp_port"},
    })

    kinds = [k for k, _ in captured]
    assert kinds.count("config_changed") == 2
    assert {d["scope"] for k, d in captured if k == "config_changed"} == {"alp"}


@pytest.mark.asyncio
async def test_device_gateway_and_skills_views(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    status = await srv._dispatch({
        "id": "accounts",
        "method": "host.email.status",
        "params": {"profile": "default"},
    })
    assert {"id": "me_x_com", "type": "imap", "address": "me@x.com",
            "configured": True} in status["result"]["accounts"]

    config = await srv._dispatch({
        "id": "email-config",
        "method": "host.email.config",
        "params": {"profile": "default", "id": "me_x_com"},
    })
    assert config["result"]["config"]["address"] == "me@x.com"
    assert config["result"]["config"]["imap_host"] == "imap.x.com"
    assert config["result"]["config"]["password_set"] is True

    skills = await srv._dispatch({
        "id": "skills",
        "method": "host.skills.list",
        "params": {"profile": "default"},
    })
    rows = skills["result"]["skills"]
    assert len(rows) == 1
    row = rows[0]
    assert row["category"] is None
    assert row["name"] == "demo"
    assert row["description"] == "Demo skill"
    assert "path" in row
    # Default listing must NOT carry the SKILL.md body — saves ~32KB/skill on the wire.
    assert "body" not in row

    # Detail path returns the body on demand (empty here — fixture has only frontmatter).
    detail = await srv._dispatch({
        "id": "skill-read",
        "method": "host.skill.read",
        "params": {"profile": "default", "name": "demo"},
    })
    assert "body" in detail["result"]["skill"]
    assert detail["result"]["skill"]["description"] == "Demo skill"

    # Opt-in legacy: clients that explicitly request bodies still get them.
    legacy = await srv._dispatch({
        "id": "skills-with-body",
        "method": "host.skills.list",
        "params": {"profile": "default", "include_body": True},
    })
    assert "body" in legacy["result"]["skills"][0]


@pytest.mark.asyncio
async def test_profile_summaries_does_not_block_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A slow _profile_summary (e.g. a profile whose ledger.json is on a stale NFS mount) must not freeze every other coroutine on the host loop. Same root cause as scheduler.serve()'s old inline tick."""
    import asyncio
    import time as _time

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    block_s = 0.4

    def slow_summary(row):
        _time.sleep(block_s)
        return {**row, "blocked": True}

    monkeypatch.setattr(host_device_state, "_profile_summary", slow_summary)

    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    counter = {"wakes": 0}

    async def heartbeat(stop: asyncio.Event) -> None:
        while not stop.is_set():
            await asyncio.sleep(0.05)
            counter["wakes"] += 1

    stop = asyncio.Event()
    hb_task = asyncio.create_task(heartbeat(stop))

    dispatch_task = asyncio.create_task(srv._dispatch({
        "id": "r", "method": "host.profile.summaries", "params": {},
    }))
    resp = await asyncio.wait_for(dispatch_task, timeout=block_s + 2.0)
    stop.set()
    try:
        await hb_task
    except (asyncio.CancelledError, Exception):  # noqa: BLE001
        pass

    assert resp["result"]["profiles"][0]["blocked"] is True
    assert counter["wakes"] >= 3, (
        f"host loop starved during host.profile.summaries — only {counter['wakes']} "
        "heartbeats fired while _profile_summary blocked; handler must run it in a thread"
    )


@pytest.mark.asyncio
async def test_profile_summaries_cache_collapses_repeat_polls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()

    calls = {"n": 0}
    real = host_device_state._profile_summary

    def counting(row):
        calls["n"] += 1
        return real(row)

    monkeypatch.setattr(host_device_state, "_profile_summary", counting)

    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def summaries():
        return await srv._dispatch(
            {"id": "s", "method": "host.profile.summaries", "params": {}},
        )

    r1 = await summaries()
    n_profiles = len(r1["result"]["profiles"])
    assert n_profiles >= 1
    r2 = await summaries()
    assert calls["n"] == n_profiles, "second poll re-walked profiles instead of serving cache"
    assert r2["result"]["profiles"] == r1["result"]["profiles"]

    host_device_state.invalidate_summary()
    await summaries()
    assert calls["n"] == 2 * n_profiles, "clearing the cache must force a fresh walk"


@pytest.mark.asyncio
async def test_profile_storage_lists_all_known_categories(
    tmp_path: Path, monkeypatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    # Seed a representative file under each storage scope so file_count > 0 and the row is non-trivial.
    (home / "knowledge.sqlite").write_bytes(b"\x00" * 16)
    (home / "outputs").mkdir(parents=True)
    (home / "outputs" / "outputs.jsonl").write_text("{}\n")
    (home / "logs").mkdir(parents=True)
    (home / "logs" / "service.log").write_text("seed\n")
    (home / "runs").mkdir(parents=True)
    (home / "runs" / "abc.jsonl").write_text("{}\n")
    (home / "cache" / "tts").mkdir(parents=True)
    (home / "cache" / "tts" / "blob.bin").write_bytes(b"abc")
    (home / "schedule" / "output").mkdir(parents=True)
    (home / "schedule" / "output" / "job.log").write_text("ok\n")
    (home / "alp" / "workgroups").mkdir(parents=True)
    (home / "alp" / "secrets" / "subscriptions.removed.d").mkdir(parents=True)
    (home / "alp" / "secrets" / "subscriptions.removed.d" / "wg_gone").touch()
    (home / "mentions").mkdir(parents=True)
    (home / "mentions" / "peer-a.json").write_text("{}")
    (home / "out").mkdir(parents=True, exist_ok=True)
    (home / "out" / "chart.png").write_bytes(b"\x89PNG generated")
    stage = home / "host" / "attachments" / "tmp" / "abc"
    stage.mkdir(parents=True)
    (stage / "scan.pdf").write_bytes(b"%PDF staged")

    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "r", "method": "host.profile.storage",
        "params": {"profile": "default"},
    })
    keys = {row["key"] for row in resp["result"]["storage"]}
    assert keys == {
        "sessions", "skills", "memories", "knowledge", "outputs", "generated",
        "audio", "logs", "runs", "schedule", "workgroups", "tombstones", "mentions",
        "attachments",
    }
    by_key = {row["key"]: row for row in resp["result"]["storage"]}
    assert by_key["skills"]["file_count"] > 0, "skills row should pick up SKILL.md"
    assert by_key["memories"]["file_count"] > 0, "memories row should pick up USER.md"
    assert by_key["knowledge"]["file_count"] > 0, "knowledge row should pick up knowledge.sqlite"
    assert by_key["outputs"]["file_count"] > 0, "outputs row should pick up outputs.jsonl"
    assert by_key["generated"]["file_count"] > 0, "generated row should pick up out/ files"
    assert by_key["attachments"]["file_count"] > 0, "attachments row should pick up staged uploads"
    assert (by_key["tombstones"]["file_count"], by_key["tombstones"]["size_bytes"]) == (1, 0)
    assert by_key["runs"]["file_count"] == 1, "runs row should pick up run journals"

@pytest.fixture(autouse=True)
def _fresh_storage_cache():
    host_device_state._clear_storage_cache()
    yield
    host_device_state._clear_storage_cache()


@pytest.mark.asyncio
async def test_profile_storage_serves_cached_rows_within_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    calls = {"n": 0}
    real_rows = host_device_state._storage_rows

    def counting(home_arg):
        calls["n"] += 1
        return real_rows(home_arg)

    monkeypatch.setattr(host_device_state, "_storage_rows", counting)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    body = {"id": "s", "method": "host.profile.storage", "params": {"profile": "default"}}
    first = await srv._dispatch(dict(body))
    second = await srv._dispatch(dict(body))
    assert calls["n"] == 1
    assert first["result"] == second["result"]


def test_subscription_activity_is_scoped_to_its_own_posts() -> None:
    import types

    first_sub = types.SimpleNamespace(
        recent_posts=[{"ts": "2026-08-10T10:00:00Z"}],
        joined_at="2026-01-01T00:00:00Z",
    )
    second_sub = types.SimpleNamespace(
        recent_posts=[{"ts": "2026-08-09T10:00:00Z"}],
        joined_at="2026-01-01T00:00:00Z",
    )

    first_mtime = host_device_state._subscription_mtime(first_sub, 0)
    second_mtime = host_device_state._subscription_mtime(second_sub, 0)

    assert first_mtime - second_mtime == 24 * 60 * 60


@pytest.mark.asyncio
async def test_cleanup_apply_invalidates_storage_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / "cache" / "tts").mkdir(parents=True)
    (home / "cache" / "tts" / "blob.mp3").write_bytes(b"x" * 128)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    await srv._dispatch({"id": "1", "method": "host.profile.storage", "params": {"profile": "default"}})
    assert host_device_state._storage_cache

    resp = await srv._dispatch({
        "id": "2", "method": "host.cleanup.apply",
        "params": {"profile": "default", "keys": ["tts"]},
    })
    assert any(r["removed"] for r in resp["result"]["results"])
    assert host_device_state._storage_cache == {}


@pytest.mark.asyncio
async def test_profile_storage_cache_expires_after_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    monkeypatch.setattr(host_device_state, "_STORAGE_TTL_S", 0.0)
    calls = {"n": 0}
    real_rows = host_device_state._storage_rows

    def counting(home_arg):
        calls["n"] += 1
        return real_rows(home_arg)

    monkeypatch.setattr(host_device_state, "_storage_rows", counting)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    body = {"id": "s", "method": "host.profile.storage", "params": {"profile": "default"}}
    await srv._dispatch(dict(body))
    await srv._dispatch(dict(body))
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_profile_storage_cached_rows_are_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    body = {"id": "s", "method": "host.profile.storage", "params": {"profile": "default"}}
    first = await srv._dispatch(dict(body))
    first["result"]["storage"][0]["size_bytes"] = -999
    second = await srv._dispatch(dict(body))
    assert second["result"]["storage"][0]["size_bytes"] != -999


@pytest.mark.asyncio
async def test_ollama_models_runs_off_the_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio as _asyncio
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda p: home)
    monkeypatch.setattr(
        host_device_state, "_poll_ollama_models",
        lambda h: {"models": [], "errors": []},
    )
    seen: list[str] = []
    real = _asyncio.to_thread

    async def spy(fn, *args, **kwargs):
        seen.append(getattr(fn, "__name__", ""))
        return await real(fn, *args, **kwargs)

    monkeypatch.setattr(host_device_state.asyncio, "to_thread", spy)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "om", "method": "host.providers.ollama_models",
        "params": {"profile": "default"},
    })
    assert resp["result"] == {"models": [], "errors": []}
    assert "<lambda>" in seen


@pytest.mark.asyncio
async def test_tier_config_set_field_validates_and_prunes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def _set(key, value):
        resp = await srv._dispatch({
            "id": f"t-{key}-{value}",
            "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": value},
        })
        assert resp["result"]["ok"] is True

    await _set("tiers.fast.model", "openai/o3-mini")
    await _set("tiers.fast.effort", "low")
    cfg = cfg_mod.load(home)
    assert cfg.tiers.fast.model == "openai/o3-mini"
    assert cfg.tiers.fast.effort == "low"

    # Effort on a tier whose model can't reason is dropped, not stored.
    await _set("tiers.deep.model", "openai/gpt-4o-mini")
    await _set("tiers.deep.effort", "high")
    assert cfg_mod.load(home).tiers.deep.effort == ""

    # Swapping the tier model to a non-reasoning one auto-clears its effort.
    await _set("tiers.fast.model", "openai/gpt-4o-mini")
    cfg = cfg_mod.load(home)
    assert cfg.tiers.fast.model == "openai/gpt-4o-mini"
    assert cfg.tiers.fast.effort == ""

    # Empty model clears the whole tier; clearing both prunes the tiers block.
    await _set("tiers.fast.model", "")
    await _set("tiers.deep.model", "")
    cfg = cfg_mod.load(home)
    assert cfg.tiers.fast.model == "" and cfg.tiers.deep.model == ""
    import yaml as _yaml
    raw = _yaml.safe_load((home / "config.yaml").read_text()) or {}
    assert "tiers" not in raw


@pytest.mark.asyncio
async def test_profile_detail_exposes_tiers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.tiers.fast = cfg_mod.TierConfig(model="openai/o3-mini", effort="low")
    cfg_mod.save(cfg)

    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "detail",
        "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    tiers = resp["result"]["tiers"]
    assert tiers["fast"] == {
        "model": "openai/o3-mini", "effort": "low", "reasoning_supported": True,
    }
    assert tiers["deep"] == {"model": "", "effort": "", "reasoning_supported": False}


@pytest.mark.asyncio
async def test_vision_model_round_trips_and_empty_value_prunes_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    await srv._dispatch({
        "id": "set", "method": "host.config.set_field",
        "params": {
            "profile": "default",
            "key": "tools.read_image.model",
            "value": "openrouter/deepseek/deepseek-v4-flash-vision-exp",
        },
    })
    detail = await srv._dispatch({
        "id": "detail", "method": "host.profile.detail",
        "params": {"profile": "default"},
    })
    assert detail["result"]["vision_model"] == (
        "openrouter/deepseek/deepseek-v4-flash-vision-exp"
    )

    await srv._dispatch({
        "id": "clear", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tools.read_image.model", "value": ""},
    })
    assert cfg_mod.load(home).tools.read_image.model == ""
    import yaml as _yaml
    raw = _yaml.safe_load((home / "config.yaml").read_text()) or {}
    assert "tools" not in raw


def test_openrouter_curated_models_are_available_when_key_is_set(tmp_path: Path) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / ".env").write_text("OPENROUTER_API_KEY=or-test\n")
    models = host_device_state._models(cfg_mod.load(home), home)
    assert "openrouter/deepseek/deepseek-v4-flash-vision-exp" in models


@pytest.mark.asyncio
async def test_unset_field_clears_tier_and_prunes_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    await srv._dispatch({
        "id": "set", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tiers.fast.model", "value": "openai/o3-mini"},
    })
    resp = await srv._dispatch({
        "id": "unset", "method": "host.config.unset_field",
        "params": {"profile": "default", "key": "tiers.fast"},
    })
    assert resp["result"]["ok"] is True
    assert cfg_mod.load(home).tiers.fast.model == ""
    import yaml as _yaml
    raw = _yaml.safe_load((home / "config.yaml").read_text()) or {}
    assert "tiers" not in raw


@pytest.mark.asyncio
async def test_cleanup_plan_and_apply_rpc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / "cache/tts").mkdir(parents=True)
    (home / "cache/tts/a.mp3").write_bytes(b"x" * 64)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "plan", "method": "host.cleanup.plan",
        "params": {"profile": "default"},
    })
    cats = resp["result"]["categories"]
    tts = next(c for c in cats if c["key"] == "tts")
    assert tts["size"] == 64 and tts["count"] == 1

    resp = await srv._dispatch({
        "id": "apply", "method": "host.cleanup.apply",
        "params": {"profile": "default", "keys": ["tts"]},
    })
    results = resp["result"]["results"]
    assert results[0]["ok"] and results[0]["removed"] == 1
    assert not (home / "cache/tts/a.mp3").exists()

    resp = await srv._dispatch({
        "id": "bad", "method": "host.cleanup.apply",
        "params": {"profile": "default"},
    })
    assert resp.get("error")


def test_cleanup_verbs_are_admin_gated() -> None:
    assert "host.cleanup.plan" in host_server._ADMIN_METHODS
    assert "host.cleanup.apply" in host_server._ADMIN_METHODS


@pytest.mark.asyncio
async def test_profile_memory_usage_reports_pct_for_all_three(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import memory as mem_mod

    home = tmp_path / "h"
    (home / "memories").mkdir(parents=True)
    (home / "memories" / "USER.md").write_text("x" * 300)
    (home / "memories" / "MEMORY.md").write_text("")
    (home / "memories" / "AGENT.md").write_text("y" * 4000)
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "m", "method": "host.profile.memory_usage",
        "params": {"profile": "default"},
    })
    files = resp["result"]["files"]
    assert set(files) == {"AGENT.md", "USER.md", "MEMORY.md"}
    assert files["USER.md"]["limit"] == mem_mod.USER_CHAR_LIMIT
    assert files["USER.md"]["pct"] == round(300 / mem_mod.USER_CHAR_LIMIT * 100)
    assert files["AGENT.md"]["limit"] == mem_mod.AGENT_CHAR_LIMIT
    assert files["AGENT.md"]["pct"] == round(4000 / mem_mod.AGENT_CHAR_LIMIT * 100)
    assert isinstance(files["USER.md"]["updated_at"], (int, float))


@pytest.mark.asyncio
async def test_profile_memory_write_persists_and_rejects_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "h"
    (home / "memories").mkdir(parents=True)
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    read = await srv._dispatch({
        "id": "r", "method": "host.profile.memory_read",
        "params": {"profile": "default", "name": "AGENT.md"},
    })
    rev0 = read["result"]["rev"]
    ok = await srv._dispatch({
        "id": "w", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "AGENT.md", "text": "I am helpful.", "rev": rev0},
    })
    assert ok["result"]["ok"] is True
    assert (home / "memories" / "AGENT.md").read_text() == "I am helpful."

    missing = await srv._dispatch({
        "id": "w2", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "USER.md", "text": "hi"},
    })
    assert missing["error"]["code"] == -32602

    bad = await srv._dispatch({
        "id": "w3", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "../.env", "text": "x", "rev": "abc"},
    })
    assert bad["error"]["code"] == -32602


@pytest.mark.asyncio
async def test_profile_memory_read_returns_full_text_and_rev(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "h"
    (home / "memories").mkdir(parents=True)
    (home / "memories" / "AGENT.md").write_text("full body here")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "r", "method": "host.profile.memory_read",
        "params": {"profile": "default", "name": "AGENT.md"},
    })
    assert resp["result"]["text"] == "full body here"
    assert resp["result"]["rev"]


@pytest.mark.asyncio
async def test_profile_memory_write_conflicts_on_stale_rev(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "h"
    (home / "memories").mkdir(parents=True)
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    r0 = await srv._dispatch({
        "id": "r0", "method": "host.profile.memory_read",
        "params": {"profile": "default", "name": "AGENT.md"},
    })
    first = await srv._dispatch({
        "id": "w1", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "AGENT.md", "text": "v1", "rev": r0["result"]["rev"]},
    })
    stale = first["result"]["rev"]
    await srv._dispatch({
        "id": "w2", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "AGENT.md", "text": "v2", "rev": stale},
    })
    conflict = await srv._dispatch({
        "id": "w3", "method": "host.profile.memory_write",
        "params": {"profile": "default", "name": "AGENT.md", "text": "v3", "rev": stale},
    })
    assert conflict["error"]["code"] == -32009
    assert (home / "memories" / "AGENT.md").read_text() == "v2"


@pytest.mark.asyncio
async def test_memory_usage_over_flag_at_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import memory as mem_mod
    home = tmp_path / "h"
    (home / "memories").mkdir(parents=True)
    (home / "memories" / "AGENT.md").write_text("z" * (mem_mod.AGENT_CHAR_LIMIT + 1))
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    resp = await srv._dispatch({
        "id": "u", "method": "host.profile.memory_usage",
        "params": {"profile": "default"},
    })
    ag = resp["result"]["files"]["AGENT.md"]
    assert ag["over"] is True


@pytest.mark.asyncio
async def test_summaries_burst_collapses_and_frees_the_executor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import time as _time

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()

    calls = {"n": 0}
    real = host_device_state._profile_summary

    def slow(row):
        calls["n"] += 1
        _time.sleep(0.25)
        return real(row)

    monkeypatch.setattr(host_device_state, "_profile_summary", slow)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def summaries():
        return await srv._dispatch(
            {"id": "s", "method": "host.profile.summaries", "params": {}},
        )

    burst = [asyncio.create_task(summaries()) for _ in range(40)]
    await asyncio.sleep(0.05)

    started = _time.monotonic()
    await asyncio.wait_for(asyncio.to_thread(lambda: None), timeout=2.0)
    unrelated_latency = _time.monotonic() - started

    results = await asyncio.gather(*burst)
    n_profiles = len(results[0]["result"]["profiles"])

    assert calls["n"] == n_profiles, (
        f"burst of 40 polls walked {calls['n']} times for {n_profiles} profile(s) — "
        "the single-flight is not collapsing them"
    )
    assert unrelated_latency < 0.15, (
        f"an unrelated to_thread waited {unrelated_latency*1000:.0f}ms — the burst is "
        "parking executor threads, which is what starves every other host call"
    )


@pytest.mark.asyncio
async def test_config_change_invalidates_the_summary_before_emitting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.host import config as host_config

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()

    calls = {"n": 0}
    real = host_device_state._profile_summary

    def counting(row):
        calls["n"] += 1
        return real(row)

    monkeypatch.setattr(host_device_state, "_profile_summary", counting)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def summaries():
        return await srv._dispatch(
            {"id": "s", "method": "host.profile.summaries", "params": {}},
        )

    r1 = await summaries()
    n_profiles = len(r1["result"]["profiles"])
    await summaries()
    assert calls["n"] == n_profiles, "cache did not warm"

    host_config._emit_config_changed(home, scope="providers")

    await summaries()
    assert calls["n"] == 2 * n_profiles, (
        "a config mutation left the sidebar serving the cached summary — the "
        "desktop's reload would show stale state until the TTL expired"
    )


@pytest.mark.asyncio
async def test_invalidation_during_a_walk_is_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import threading as _threading

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()

    entered = _threading.Event()
    release = _threading.Event()
    state = {"value": "old"}

    def gated(row):
        snapshot = state["value"]
        entered.set()
        release.wait(timeout=5)
        return {**row, "marker": snapshot}

    monkeypatch.setattr(host_device_state, "_profile_summary", gated)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def summaries():
        return await srv._dispatch(
            {"id": "s", "method": "host.profile.summaries", "params": {}},
        )

    inflight = asyncio.create_task(summaries())
    await asyncio.to_thread(entered.wait, 5)

    state["value"] = "new"
    host_device_state.invalidate_summary("default")
    release.set()
    await inflight

    monkeypatch.setattr(
        host_device_state, "_profile_summary", lambda row: {**row, "marker": state["value"]},
    )
    reload_resp = await summaries()
    markers = [p["marker"] for p in reload_resp["result"]["profiles"]]
    assert "old" not in markers, (
        "the in-flight walk re-cached the pre-mutation summary, so the reload the "
        f"event triggered still served it: {markers}"
    )


@pytest.mark.asyncio
async def test_set_field_rpc_refreshes_the_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    host_device_state.invalidate_summary()

    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def summaries():
        return await srv._dispatch(
            {"id": "s", "method": "host.profile.summaries", "params": {}},
        )

    before = await summaries()
    assert before["result"]["profiles"][0]["paused"] is not True

    await srv._dispatch({
        "id": "f", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "paused", "value": True},
    })

    after = await summaries()
    assert after["result"]["profiles"][0]["paused"] is True, (
        "host.config.set_field emitted its event without dropping the cached "
        "summary — the desktop's reload would show the pre-edit value"
    )


@pytest.mark.asyncio
async def test_changing_the_default_cap_invalidates_every_inheriting_hub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.host import events as host_events

    home = _bootstrap(tmp_path / "h")
    (home / "profiles" / "mira").mkdir(parents=True)
    (home / "profiles" / "scout").mkdir(parents=True)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    captured: list[tuple[str, dict]] = []
    monkeypatch.setattr(host_events, "emit", lambda kind, data=None: captured.append((kind, data or {})))

    await srv._dispatch({
        "id": "cap",
        "method": "host.config.set_field",
        "params": {"profile": "default", "key": "alp.max_active_workgroups", "value": "2"},
    })

    changed = sorted(d["profile"] for k, d in captured if k == "config_changed")
    assert changed == sorted(["default", "mira", "scout"])


def test_provider_catalog_counts_curated_models_per_key() -> None:
    """The picker shows these before a key exists, so they are keyed by env var: the daemon says google where clients say gemini."""
    catalog = host_device_state._provider_catalog()
    assert catalog["OPENROUTER_API_KEY"] == len(
        host_device_state._curated_ids_for("openrouter"),
    )
    assert catalog["ANTHROPIC_API_KEY"] == len(
        host_device_state._curated_ids_for("anthropic"),
    )
    assert all(isinstance(v, int) and v >= 0 for v in catalog.values())
    assert all(k.endswith("_API_KEY") for k in catalog)


def test_every_key_delivers_the_models_the_catalog_promises_under_the_id_litellm_routes(tmp_path: Path) -> None:
    from alpi import providers

    catalog = host_device_state._provider_catalog()
    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.model = ""
    for provider in providers.builtin():
        if not provider.api_key_env:
            continue
        (home / ".env").write_text(f"{provider.api_key_env}=test\n")
        offered = host_device_state._models(cfg, home)
        curated = host_device_state._curated_ids_for(provider.name)
        assert len(curated) == catalog[provider.api_key_env] > 0, provider.name
        assert [m for m in offered if m in curated] == curated, provider.name
        if provider.name != "openrouter":
            assert offered == [m.id for m in provider.list_models()], provider.name
    assert host_device_state._curated_ids_for("google")[0] == "gemini/gemini-4-carbon"


@pytest.mark.asyncio
async def test_profile_summaries_cache_never_serves_a_sibling_device_its_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi.host.connection_context import ConnectionContext, use
    from alpi.session import Session, Turn

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()
    session = Session(home, "m", connection_id="conn", device_id="dev_a")
    session.turns.append(Turn(1, "A-private question", [], "A-private answer"))
    session.save()

    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    dev_a = ConnectionContext("conn", "dev_a", "remote", "member", session_scope="device")
    dev_b = ConnectionContext("conn", "dev_b", "remote", "member", session_scope="device")

    async def latest(ctx):
        with use(ctx):
            r = await srv._dispatch({"id": "s", "method": "host.profile.summaries", "params": {}})
        return [p.get("latest_session") for p in r["result"]["profiles"]]

    seen_a = await latest(dev_a)
    assert any(row and "A-private" in json.dumps(row) for row in seen_a)
    seen_b = await latest(dev_b)
    assert not any(row and "A-private" in json.dumps(row) for row in seen_b)
    assert await latest(dev_a) == seen_a

    host_device_state.invalidate_summary("default")
    assert not host_device_state._summary_cache


def test_session_view_key_never_merges_a_device_scoped_caller_with_the_connection_view() -> None:
    from alpi.host.connection_context import ConnectionContext, session_view_key, use

    views = {}
    for label, ctx in {
        "local": ConnectionContext(),
        "shared": ConnectionContext("conn", "dev_a", "remote", "member"),
        "no_device": ConnectionContext("conn", None, "remote", "member", session_scope="device"),
        "dev_a": ConnectionContext("conn", "dev_a", "remote", "member", session_scope="device"),
    }.items():
        with use(ctx):
            views[label] = session_view_key()
    assert views["shared"] == ("conn", "")
    assert views["no_device"] != views["shared"]
    assert len({views["no_device"], views["dev_a"], views["shared"]}) == 3
    assert views["local"] == ("host", "")


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["member", "admin"])
async def test_profile_session_counts_follow_ownership_across_cached_views(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str,
) -> None:
    from alpi.host.connection_context import ConnectionContext, use

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    host_device_state.invalidate_summary()
    for sid, connection, device in [
        ("a1", "conn_a", "dev_a"),
        ("a2", "conn_a", "dev_b"),
        ("a3", "conn_a", "dev_b"),
        ("a_legacy", "conn_a", None),
        ("b1", "conn_b", "dev_a"),
    ]:
        (home / "sessions" / f"{sid}.json").write_text(json.dumps({
            "connection_id": connection, "device_id": device,
            "turns": [{"user": sid}],
        }))
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    host_handlers.register(srv)
    views = [
        (ConnectionContext(), 2),
        (ConnectionContext("conn_a", "dev_a", "remote", role), 4),
        (ConnectionContext("conn_a", "dev_a", "remote", role, session_scope="device"), 2),
        (ConnectionContext("conn_a", "dev_b", "remote", role, session_scope="device"), 3),
        (ConnectionContext("conn_b", "dev_a", "remote", role, session_scope="device"), 1),
        (ConnectionContext("conn_a", None, "remote", role, session_scope="device"), 1),
        (ConnectionContext("unknown", "dev_a", "remote", role), 0),
    ]
    for context, expected in views + list(reversed(views)):
        with use(context):
            summary = await srv._dispatch({"id": "s", "method": "host.profile.summaries", "params": {}})
            listed = await srv._dispatch({"id": "l", "method": "host.sessions.list", "params": {"profile": "default"}})
        profile = next(p for p in summary["result"]["profiles"] if p["name"] == "default")
        assert profile["counts"]["sessions"] == expected
        assert len(listed["result"]["sessions"]) == expected


async def _fold_summary(srv: host_server.Server, name: str = "doc") -> dict:
    resp = await srv._dispatch({"id": "s", "method": "host.profile.summaries", "params": {}})
    return next(p for p in resp["result"]["profiles"] if p["name"] == name)


def _fold_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[host_server.Server, Path, Path]:
    root = _bootstrap(tmp_path / "root")
    profile = _bootstrap(root / "profiles" / "doc")
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", root)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda name: profile if name == "doc" else root)
    host_device_state.invalidate_summary()
    srv = host_server.Server(home=root)
    host_device_state.register(srv)
    return srv, root, profile


@pytest.mark.asyncio
async def test_a_profile_is_a_round_until_it_names_a_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)
    config_path = home / "config.yaml"
    before = config_path.read_bytes() if config_path.exists() else None

    profile = await _fold_summary(srv)
    assert profile["shape"] == "round" and "accent" in profile and "fold" not in profile
    assert (config_path.read_bytes() if config_path.exists() else None) == before

    async def _call(method: str, **params):
        return await srv._dispatch({"id": method, "method": method, "params": {"profile": "doc", **params}})

    assert (await _call("host.config.set_field", key="tui.shape", value="Bell"))["result"] == {"ok": True}
    assert (await _fold_summary(srv))["shape"] == "bell"
    assert cfg_mod.load(home).tui["shape"] == "bell"

    await _call("host.config.unset_field", key="tui.shape")
    assert (await _fold_summary(srv))["shape"] == "round"


@pytest.mark.asyncio
async def test_set_field_refuses_a_legacy_id_and_the_old_fold_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)
    (home / "config.yaml").write_text("tui:\n  shape: bell\n")
    before = (home / "config.yaml").read_text()

    async def _call(method: str, **params):
        return await srv._dispatch({"id": method, "method": method, "params": {"profile": "doc", **params}})

    for value in ("shield", "crown", "alpaca", "twin"):
        resp = await _call("host.config.set_field", key="tui.shape", value=value)
        assert resp["error"]["code"] == -32602 and "round" in resp["error"]["data"]["detail"]
    for value in ("Crown", "dome"):
        resp = await _call("host.config.set_field", key="tui.fold", value=value)
        assert resp["error"]["code"] == -32602 and "tui.shape" in resp["error"]["data"]["detail"]
    resp = await _call("host.config.unset_field", key="tui.fold")
    assert resp["error"]["code"] == -32602 and "tui.shape" in resp["error"]["data"]["detail"]
    assert (home / "config.yaml").read_text() == before
    assert (await _fold_summary(srv))["shape"] == "bell"


@pytest.mark.asyncio
async def test_an_unknown_shape_is_refused_and_a_hand_edited_one_reads_as_the_round(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)

    resp = await srv._dispatch({
        "id": "bad", "method": "host.config.set_field",
        "params": {"profile": "doc", "key": "tui.shape", "value": "pencil"},
    })
    assert resp["error"]["code"] == -32602 and "round" in resp["error"]["data"]["detail"]
    assert "shape" not in cfg_mod.load(home).tui

    (home / "config.yaml").write_text("tui:\n  shape: pencil\n")
    host_device_state.invalidate_summary()
    assert (await _fold_summary(srv))["shape"] == "round"


@pytest.mark.asyncio
async def test_a_legacy_fold_on_disk_reaches_the_apps_as_its_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)
    (home / "config.yaml").write_text("tui:\n  fold: plane\n  accent: '#df4b9d'\n")
    host_device_state.invalidate_summary()
    summary = await _fold_summary(srv)
    assert summary["shape"] == "drop" and summary["accent"] == "#df4b9d" and "fold" not in summary
    assert (home / "config.yaml").read_text() == "tui:\n  fold: plane\n  accent: '#df4b9d'\n"


@pytest.mark.asyncio
async def test_the_default_profile_always_reports_twin_and_no_accent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, root, _profile = _fold_server(tmp_path, monkeypatch)
    (root / "config.yaml").write_text("tui:\n  fold: shield\n  accent: '#3899e2'\n")
    host_device_state.invalidate_summary()

    default = await _fold_summary(srv, "default")
    assert default["shape"] == "twin" and default["accent"] is None and "fold" not in default
    assert (await _fold_summary(srv, "doc"))["shape"] == "round"

    for key, value in (
        ("tui.shape", "heart"), ("tui.fold", "heart"), ("tui.accent", "#f36a8a"), ("tui..shape", "heart"),
        ("tui.shape.", "heart"), ("tui", {"shape": "heart"}),
    ):
        resp = await srv._dispatch({
            "id": key, "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": value},
        })
        detail = resp["error"]["data"]["detail"]
        malformed = ".." in key or key.endswith(".")
        assert resp["error"]["code"] == -32602
        assert ("empty or padded" if malformed else "tui.shape" if key == "tui.fold" else "brand mark") in detail
    for key in ("tui.shape", "tui.fold"):
        unset = await srv._dispatch({
            "id": "u", "method": "host.config.unset_field", "params": {"profile": "default", "key": key},
        })
        assert unset["error"]["code"] == -32602
    assert cfg_mod.load(root).tui["shape"] == "twin"

    ok = await srv._dispatch({
        "id": "t", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tui.theme", "value": "light"},
    })
    assert ok["result"] == {"ok": True}


@pytest.mark.asyncio
async def test_saving_a_shape_over_a_stored_fold_drops_the_fold_and_keeps_every_other_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)
    (home / "config.yaml").write_text("model: x/y\ncustom_key: kept\ntui:\n  fold: box\n  theme: light\n")
    host_device_state.invalidate_summary()
    assert (await _fold_summary(srv))["shape"] == "squircle"

    resp = await srv._dispatch({
        "id": "pill", "method": "host.config.set_field",
        "params": {"profile": "doc", "key": "tui.shape", "value": "pill"},
    })
    assert resp["result"] == {"ok": True}
    host_device_state.invalidate_summary()
    summary = await _fold_summary(srv)
    assert summary["shape"] == "pill" and "fold" not in summary
    raw = yaml.safe_load((home / "config.yaml").read_text())
    assert raw == {"model": "x/y", "custom_key": "kept", "tui": {"theme": "light", "shape": "pill"}}

    (home / "config.yaml").write_text("tui:\n  fold: box\n  shape: pill\n")
    await srv._dispatch({
        "id": "u", "method": "host.config.unset_field", "params": {"profile": "doc", "key": "tui.shape"},
    })
    host_device_state.invalidate_summary()
    assert (yaml.safe_load((home / "config.yaml").read_text()) or {}).get("tui") in (None, {})
    assert (await _fold_summary(srv))["shape"] == "round"


@pytest.mark.asyncio
async def test_a_retired_grey_reaches_the_apps_as_its_colour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    srv, _root, home = _fold_server(tmp_path, monkeypatch)
    (home / "config.yaml").write_text("tui:\n  fold: box\n  accent: '#7e8792'\n")
    host_device_state.invalidate_summary()
    assert (await _fold_summary(srv))["accent"] == "#3ac9f3"


@pytest.mark.parametrize("method", ["host.profile.summaries", "host.workgroups.list"])
def test_roster_reads_bypass_saturated_default_executor_and_preserve_scope(monkeypatch, method):
    import asyncio
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from alpi.host.connection_context import ConnectionContext, current, use

    entered, release = threading.Event(), threading.Event()
    context = ConnectionContext(connection_id="member", source="remote", role="member", profile_scope=("doc",))
    seen = []

    def read(*args, **kwargs):
        seen.append(current())
        return []

    def busy():
        entered.set()
        release.wait(5)

    monkeypatch.setattr(host_device_state, "_summary_rows", read)
    monkeypatch.setattr(host_device_state, "_aggregate_workgroups", read)

    async def check():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        running = loop.run_in_executor(None, busy)
        while not entered.is_set():
            await asyncio.sleep(0)
        server = host_server.Server(home=Path("/unused"))
        host_device_state.register(server)
        try:
            with use(context):
                result = await asyncio.wait_for(server._dispatch({
                    "id": "roster", "method": method, "params": {},
                }), timeout=1)
            assert "result" in result
            assert seen == [context]
        finally:
            release.set()
            await running

    asyncio.run(check())


@pytest.mark.asyncio
async def test_set_field_stores_each_setting_with_its_schema_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import yaml

    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    async def _set(key, value):
        return await srv._dispatch({
            "id": f"t-{key}-{value!r}",
            "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": value},
        })

    def _stored(*path):
        node = yaml.safe_load((home / "config.yaml").read_text())
        for part in path:
            node = node[part]
        return node

    for value in (14, "14", " 14 "):
        assert (await _set("retention.runs_days", value))["result"]["ok"] is True
        assert _stored("retention", "runs_days") == 14
        assert cfg_mod.load(home).retention.runs_days == 14

    accepted = {
        ("tools", "max_steps_per_turn"): ("60", 60),
        ("tools", "call_timeout_s"): ("90.5", 90.5),
        ("tools", "db", "max_mb"): ("250", 250),
        ("tools", "terminal", "sandbox"): ("true", True),
        ("tools", "browser", "vision"): ("FALSE", False),
        ("runtime", "max_retries"): ("3", 3),
        ("alp", "working_after_s"): ("45", 45),
        ("tools", "deny"): ('["knowledge:ingest"]', ["knowledge:ingest"]),
        ("tools", "tts", "voice"): ("true", "true"),
        ("model",): ("1234", "1234"),
        ("host", "token_ttl_days"): ("30", 30),
        ("tools", "web_search", "max_result_chars"): ("8000", 8000),
        ("providers", "openrouter", "ignore"): ("together", ["together"]),
        ("tools", "terminal", "approval", "allowlist"): ('["git status"]', ["git status"]),
    }
    for path, (sent, expected) in accepted.items():
        assert (await _set(".".join(path), sent))["result"]["ok"] is True, path
        assert _stored(*path) == expected, path
        assert type(_stored(*path)) is type(expected), path

    refused = {
        "retention.runs_days": ["abc", "1.5", True, "", "-5", "1_000", "\u0661\u0664", "9" * 400],
        "tools.call_timeout_s": ["soon", "nan", "inf", "-3"],
        "tools.web_search.max_result_chars": ["abc"],
        "host.token_ttl_days": ["forever"],
        "paused": ["yes", "1"],
        "tools.deny": ["not json", '{"a": 1}', "[1, 2]"],
        "alp.tcp_port": ["port"],
        "budget.daily_usd": ["lots"],
    }
    before = (home / "config.yaml").read_text()
    for key, values in refused.items():
        for value in values:
            resp = await _set(key, value)
            assert resp["error"]["code"] == -32602, (key, value)
            assert resp["error"]["message"] == "invalid-params", (key, value)
            assert key in resp["error"]["data"]["detail"], (key, value)
    assert (home / "config.yaml").read_text() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["host.allow_public_bind.", ".network.host", "host..tcp_port", " model", "model ", ""])
@pytest.mark.parametrize("method", ["host.config.set_field", "host.config.unset_field"])
async def test_config_keys_with_empty_or_padded_parts_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str, key: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    before = (home / "config.yaml").read_text()
    resp = await srv._dispatch({
        "id": "k", "method": method,
        "params": {"profile": "default", "key": key, "value": "true"},
    })
    assert resp["error"]["message"] == "invalid-params"
    assert (home / "config.yaml").read_text() == before


@pytest.mark.asyncio
async def test_read_file_not_found_never_names_the_daemon_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    monkeypatch.setattr(host_device_state, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "f", "method": "host.profile.read_file",
        "params": {"profile": "default", "rel_path": "memories/NOPE.md"},
    })
    assert resp["error"]["message"] == "not-found"
    assert str(tmp_path) not in json.dumps(resp)



@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["network.host.x", "host.allow_public_bind.x", "host.tcp_port.x", "alp.tcp_port.x", "model.x"])
async def test_set_field_never_turns_a_scalar_into_a_mapping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / "config.yaml").write_text(
        "model: openrouter/deepseek/deepseek-v4.1-flash\nnetwork:\n  host: 100.64.0.5\n"
        "host:\n  tcp_port: 49200\n  allow_public_bind: false\nalp:\n  tcp_port: 7423\n"
    )
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    before = (home / "config.yaml").read_text()
    resp = await srv._dispatch({
        "id": "k", "method": "host.config.set_field",
        "params": {"profile": "default", "key": key, "value": "y"},
    })
    assert resp["error"]["code"] == -32602
    assert resp["error"]["message"] == "invalid-params"
    assert (home / "config.yaml").read_text() == before


def test_a_dotted_write_creates_missing_and_empty_parents_but_not_through_a_scalar() -> None:
    data: dict = {"tools": None, "reasoning": {}, "model": "m"}
    host_device_state._set_dotted(data, "tools.terminal.sandbox", True)
    host_device_state._set_dotted(data, "reasoning.effort", "low")
    host_device_state._set_dotted(data, "fresh.child.leaf", 1)
    assert data["tools"] == {"terminal": {"sandbox": True}}
    assert data["reasoning"] == {"effort": "low"}
    assert data["fresh"] == {"child": {"leaf": 1}}
    for key in ("model.x", "tools.terminal.sandbox.deeper"):
        with pytest.raises(host_server.HandlerError) as caught:
            host_device_state._set_dotted(data, key, "y")
        assert caught.value.message == "invalid-params"
    assert data["model"] == "m" and data["tools"]["terminal"]["sandbox"] is True


@pytest.mark.asyncio
async def test_the_local_socket_still_sets_the_real_network_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / "config.yaml").write_text("model: m\nhost:\n  tcp_port: 49200\nalp:\n  tcp_port: 7423\n")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    for key, value in (("host.tcp_port", "49300"), ("alp.tcp_port", "7500")):
        resp = await srv._dispatch({
            "id": "k", "method": "host.config.set_field",
            "params": {"profile": "default", "key": key, "value": value},
        })
        assert "error" not in resp, (key, resp)
    text = (home / "config.yaml").read_text()
    assert "49300" in text and "7500" in text


def test_a_hand_edited_scalar_tier_becomes_a_section_that_keeps_its_model() -> None:
    data: dict = {"tiers": {"fast": "openai/o3-mini", "deep": " ", "other": "x"}, "model": "m"}
    host_device_state._repair_scalar_tier(data, "fast")
    host_device_state._repair_scalar_tier(data, "deep")
    host_device_state._set_dotted(data, "tiers.fast.effort", "low")
    host_device_state._set_dotted(data, "tiers.deep.model", "openai/gpt-5")
    assert data["tiers"]["fast"] == {"model": "openai/o3-mini", "effort": "low"}
    assert data["tiers"]["deep"] == {"model": "openai/gpt-5"}
    for key in ("tiers.other.model", "model.x"):
        with pytest.raises(host_server.HandlerError) as caught:
            host_device_state._set_dotted(data, key, "y")
        assert caught.value.message == "invalid-params"
    assert data["tiers"]["other"] == "x"


@pytest.mark.asyncio
async def test_setting_a_tier_from_an_app_repairs_a_scalar_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    with open(home / "config.yaml", "a", encoding="utf-8") as fh:
        fh.write("tiers:\n  fast: openai/o3-mini\n")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "s", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tiers.fast.effort", "value": "low"},
    })
    assert resp.get("result", {}).get("ok") is True, resp
    tier = cfg_mod.load(home).tiers.fast
    assert (tier.model, tier.effort) == ("openai/o3-mini", "low")


@pytest.mark.asyncio
async def test_setting_a_tier_model_from_an_app_replaces_a_scalar_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    with open(home / "config.yaml", "a", encoding="utf-8") as fh:
        fh.write("tiers:\n  deep: openai/o3-mini\n")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "s", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tiers.deep.model", "value": "openai/gpt-5"},
    })
    assert resp.get("result", {}).get("ok") is True, resp
    assert cfg_mod.load(home).tiers.deep.model == "openai/gpt-5"


@pytest.mark.asyncio
@pytest.mark.parametrize("tiers_yaml", ["tiers:\n  fast: 5\n", "tiers:\n  fast: true\n", "tiers: hello\n"])
@pytest.mark.parametrize("key", ["tiers.fast.effort", "tiers.fast.model"])
async def test_a_tier_that_is_neither_a_section_nor_a_model_name_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tiers_yaml: str, key: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    with open(home / "config.yaml", "a", encoding="utf-8") as fh:
        fh.write(tiers_yaml)
    before = (home / "config.yaml").read_text()
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "s", "method": "host.config.set_field",
        "params": {"profile": "default", "key": key, "value": "low" if key.endswith("effort") else "openai/gpt-5"},
    })
    assert resp["error"]["message"] == "invalid-params", resp
    assert (home / "config.yaml").read_text() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["5", "true"])
async def test_clearing_a_broken_tier_model_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: str,
) -> None:
    home = _bootstrap(tmp_path / "h")
    with open(home / "config.yaml", "a", encoding="utf-8") as fh:
        fh.write(f"tiers:\n  fast: {bad}\n")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "s", "method": "host.config.set_field",
        "params": {"profile": "default", "key": "tiers.fast.model", "value": ""},
    })
    assert resp.get("result", {}).get("ok") is True, resp
    assert "tiers" not in (home / "config.yaml").read_text()


def test_a_groq_key_counts_as_a_provider_and_reaches_the_apps(tmp_path: Path) -> None:
    home = _bootstrap(tmp_path / "h")
    (home / ".env").write_text("GROQ_API_KEY=gsk_test_1234567890\n")
    cfg = cfg_mod.load(home)
    cfg.providers = {}
    cfg.model = ""

    assert [k["env"] for k in host_device_state._provider_keys(home)] == ["GROQ_API_KEY"]
    assert host_device_state._has_any_provider(home, cfg)
    assert host_device_state._models(cfg, home) == ["groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"]


def test_a_chatgpt_sign_in_counts_as_a_provider_and_lists_its_models(tmp_path: Path) -> None:
    import json
    import time

    from alpi.providers import chatgpt

    home = _bootstrap(tmp_path / "h")
    cfg = cfg_mod.load(home)
    cfg.providers = {}
    cfg.model = "chatgpt-plan/gpt-6.2-sol"
    (home / ".env").write_text("")
    assert host_device_state._models(cfg, home) == [] and not host_device_state._has_any_provider(home, cfg)

    chatgpt.record_path(home).parent.mkdir(parents=True, exist_ok=True)
    chatgpt.record_path(home).write_text(json.dumps({
        "client_id": "oaiapp_1", "refresh_token": "rt", "access_token": "at", "saved_at": time.time(), "expires_in": 3600,
        "scopes": ["chatgpt.tokens.use.direct"],
        "models": [{"slug": "gpt-6.2-sol", "display_name": "GPT-6.2 Sol"}, {"slug": "gpt-6-luna", "display_name": "GPT-6 Luna"}],
    }))

    assert host_device_state._models(cfg, home) == ["chatgpt-plan/gpt-6.2-sol", "chatgpt-plan/gpt-6-luna"]
    assert host_device_state._has_any_provider(home, cfg)
    assert "" not in host_device_state._provider_catalog()


def test_the_model_catalog_is_parsed_once_not_on_every_profile_detail(monkeypatch) -> None:
    from alpi.providers import curated

    curated._load_all.cache_clear()
    host_device_state._provider_catalog()

    def no_reparse(*_a, **_k):
        raise AssertionError("the curated catalog was parsed again")

    monkeypatch.setattr(curated.yaml, "safe_load", no_reparse)
    monkeypatch.setattr(host_device_state.yaml, "safe_load", no_reparse)
    assert host_device_state._provider_catalog()["OPENROUTER_API_KEY"] == len(host_device_state._curated_ids_for("openrouter"))
    assert host_device_state._curated_ids_for("anthropic")


@pytest.mark.asyncio
async def test_the_retired_fallback_key_is_refused_and_absent_from_profile_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = _bootstrap(tmp_path / "h")
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    (home / "config.yaml").write_text((home / "config.yaml").read_text() + "fallback_models:\n- a/b\n")
    resp = await srv._dispatch({"id": "x", "method": "host.config.set_field", "params": {"profile": "default", "key": "fallback_models", "value": ["a/b"]}})
    assert resp["error"]["code"] == -32602
    resp = await srv._dispatch({"id": "y", "method": "host.config.unset_field", "params": {"profile": "default", "key": "fallback_models"}})
    assert resp["result"]["ok"] is True
    assert "fallback_models" not in (home / "config.yaml").read_text()
    detail = await srv._dispatch({"id": "d", "method": "host.profile.detail", "params": {"profile": "default"}})
    assert "fallback_models" not in detail["result"]


def test_two_writers_of_one_profile_config_both_land(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading
    import time

    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text("model: openrouter/x\n")
    real_load = host_device_state._load_user_yaml

    def slow_load(h):
        data = real_load(h)
        time.sleep(0.3)
        return data

    monkeypatch.setattr(host_device_state, "_load_user_yaml", slow_load)
    writers = [
        threading.Thread(target=host_device_state._mutate_user_yaml, args=(home, lambda d, k=k: d.__setitem__(k, 1)))
        for k in ("first", "second")
    ]
    for w in writers:
        w.start()
    for w in writers:
        w.join()

    saved = yaml.safe_load((home / "config.yaml").read_text())
    assert saved["first"] == 1 and saved["second"] == 1 and saved["model"] == "openrouter/x"


@pytest.mark.asyncio
async def test_every_writer_of_config_yaml_takes_the_profile_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import contextlib

    from alpi import appearance, config as cfg_mod
    from alpi.home import set_active_home, reset_active_home
    from alpi.mail import pgp_setup
    from alpi.mcp import setup as mcp_setup
    from alpi.tools import _approval

    home = tmp_path / "profiles" / "lab"
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("model: openrouter/x\n")
    held: list[str] = []
    real = cfg_mod.config_lock

    @contextlib.contextmanager
    def spy(h):
        held.append(str(h))
        with real(h):
            yield

    monkeypatch.setattr(cfg_mod, "config_lock", spy)
    monkeypatch.setattr(host_handlers, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    host_device_state.register(srv)

    def took(write) -> bool:
        held.clear()
        write()
        return held == [str(home)]

    async def dispatch(method, params):
        held.clear()
        resp = await srv._dispatch({"id": "c", "method": method, "params": {"profile": "lab", **params}})
        assert "error" not in resp, resp
        return held == [str(home)]

    assert await dispatch("host.config.set_field", {"key": "alp.max_active_workgroups", "value": 3})
    assert await dispatch("host.config.unset_field", {"key": "alp.max_active_workgroups"})
    assert took(lambda: cfg_mod.save(cfg_mod.load(home)))
    assert took(lambda: appearance.apply(home, colour="#3fb37a"))
    assert took(lambda: pgp_setup._write_email_cfg(home, "", False))
    assert took(lambda: mcp_setup._persist(home, "docs", "npx", [], {}))
    assert took(lambda: mcp_setup._unpersist(home, "docs"))
    from alpi import tool_switches
    assert took(lambda: tool_switches.set_tool_denied(home, "terminal", True))
    skill_dir = home / "skills" / "personal" / "greet"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\nname: greet\ndescription: Greets.\ncategory: personal\n---\n")
    assert took(lambda: tool_switches.set_skill_disabled(home, "greet", True))
    token = set_active_home(home)
    try:
        assert took(lambda: _approval._persist_always("git status"))
    finally:
        reset_active_home(token)


def test_a_writer_that_cannot_take_the_config_lock_gives_up_instead_of_hanging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl
    import os
    import time

    from alpi import config as cfg_mod

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr(cfg_mod, "CONFIG_LOCK_WAIT_S", 0.3)
    holder = os.open(home / ".config.lock", os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(holder, fcntl.LOCK_EX)
    try:
        started = time.monotonic()
        with pytest.raises(TimeoutError, match="config.yaml is busy"):
            with cfg_mod.config_lock(home):
                pass
        assert time.monotonic() - started < 2
    finally:
        os.close(holder)
    with cfg_mod.config_lock(home):
        pass



@pytest.mark.asyncio
async def test_skills_set_disabled_turns_a_skill_off_for_an_admin_and_is_refused_for_a_member(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json as _json

    from alpi import home as home_mod
    from alpi.host import devices

    monkeypatch.setattr(home_mod, "_ROOT", tmp_path / "root")
    home = home_mod.home_for("lab")
    folder = home / "skills" / "personal" / "greet"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: greet\ndescription: Greets.\ncategory: personal\n---\n\n## When to use\nAlways.\n")
    (home / "config.yaml").write_text("model: openrouter/x\n")
    changed: list[str] = []
    monkeypatch.setattr(host_device_state, "_emit_config_changed", lambda h, scope: changed.append(scope))
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    off = await srv._dispatch({"id": "o", "method": "host.skills.set_disabled", "params": {"profile": "lab", "name": "greet", "disabled": True}})
    assert off["result"] == {"ok": True, "disabled": True, "skills_disabled": ["greet"]} and changed == ["skills"]
    row = (await srv._dispatch({"id": "l", "method": "host.skills.list", "params": {"profile": "lab"}}))["result"]["skills"][0]
    assert row["disabled"] is True and row["status"] == "inactive" and "skills.disabled" in row["reason"] and row["jobs"] == 0

    devices._invalidate_cache()
    member = devices.add(label="phone", role="member", profile_scope=["lab"])
    sent: list[dict] = []

    async def send(payload):
        sent.append(payload)

    body = {"id": "m", "method": "host.skills.set_disabled", "params": {"auth_token": member["token"], "profile": "lab", "name": "greet", "disabled": False}}
    await srv._handle_request(_json.dumps(body), send, require_token=True)
    devices._invalidate_cache()
    assert sent[0]["error"]["code"] == -32001
    assert "greet" in (home / "config.yaml").read_text()


@pytest.mark.asyncio
async def test_skills_list_offers_no_switch_for_skills_the_switch_cannot_reach(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi import home as home_mod

    monkeypatch.setattr(home_mod, "_ROOT", tmp_path / "root")
    home = home_mod.home_for("lab")
    for folder in (home / "skills" / "greet", home / "skills" / "@hub" / "foo", home / "skills" / "personal" / "bar"):
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {folder.name}\ndescription: Does it.\n---\n\n## When to use\nAlways.\n")
    (home / "config.yaml").write_text("model: openrouter/x\n")
    srv = host_server.Server(home=tmp_path)
    host_device_state.register(srv)

    rows = {r["name"]: r for r in (await srv._dispatch({"id": "l", "method": "host.skills.list", "params": {"profile": "lab"}}))["result"]["skills"]}
    assert "disabled" not in rows["greet"] and "disabled" not in rows["foo"]
    assert rows["bar"]["disabled"] is False and rows["bar"]["jobs"] == 0
