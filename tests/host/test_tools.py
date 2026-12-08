"""``host.tools.list`` verb — introspect the agent tool registry."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest

from alpi.host import server as host_server
from alpi.host import tools as host_tools_mod


@pytest.fixture
def short_tmp():
    d = Path(tempfile.mkdtemp(prefix="alp-host-tools-", dir="/tmp"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.mark.asyncio
async def test_tools_list_returns_registered_tools(short_tmp: Path) -> None:
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({
        "id": "r",
        "method": "host.tools.list",
        "params": {"profile": "default"},
    })
    tools = resp["result"]["tools"]
    assert isinstance(tools, list)
    assert len(tools) > 0

    by_name = {t["name"]: t for t in tools}
    for expected in ("read_file", "write_file", "terminal", "memory", "skill"):
        assert expected in by_name, f"missing tool {expected}"
        entry = by_name[expected]
        assert entry["description"]
        assert "parameters" in entry
        assert entry["parameters"]["type"] == "object"
        assert entry["category"], f"missing category for {expected}"

    assert by_name["read_file"]["category"] == "Filesystem"
    assert by_name["web_fetch"]["category"] == "Web"
    assert by_name["memory"]["category"] == "Memory"
    assert by_name["terminal"]["category"] == "System"
    assert by_name["knowledge"]["category"] == "Knowledge"
    assert by_name["recall_sessions"]["category"] == "Memory"
    assert by_name["workgroup_post"]["category"] == "Collab"
    assert by_name["notify"]["category"] == "Comms"
    assert "search_workspace" not in by_name
    assert "index_workspace" not in by_name
    assert "learn_file" not in by_name


@pytest.mark.asyncio
async def test_every_builtin_tool_has_a_real_category(short_tmp: Path) -> None:
    # Guard against renamed tools silently rotting the category map into "Other".
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({
        "id": "r",
        "method": "host.tools.list",
        "params": {"profile": "default"},
    })
    uncategorized = [
        t["name"] for t in resp["result"]["tools"] if t["category"] == "Other"
    ]
    assert not uncategorized, f"tools missing from _CATEGORIES: {uncategorized}"


@pytest.mark.asyncio
async def test_tools_list_filters_subaction_variants(short_tmp: Path) -> None:
    """Tool variants with a colon in the name (e.g. ``memory:add``) are
    sub-action shorthands the LLM never sees as separate tools; the UI
    should only list the parent."""
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({
        "id": "r",
        "method": "host.tools.list",
        "params": {},
    })
    names = [t["name"] for t in resp["result"]["tools"]]
    for name in names:
        assert ":" not in name, f"sub-action variant leaked into list: {name}"


@pytest.mark.asyncio
async def test_tools_list_marks_denied_tools(short_tmp: Path, monkeypatch) -> None:
    """Tools listed in ``tools.deny`` of the profile config are returned with ``denied: true`` so the UI can mute / strike them — they are NOT removed (operator wants to see what's been switched off)."""
    from alpi import home as home_mod

    root = short_tmp / ".alpi"
    profile = "workhorse"
    phome = root / "profiles" / profile
    phome.mkdir(parents=True)
    (phome / "config.yaml").write_text(
        "model: openai/gpt-5.4-mini\n"
        "tools:\n"
        "  deny:\n"
        "    - terminal\n"
        "    - web_fetch\n"
    )
    monkeypatch.setattr(home_mod, "_ROOT", root)

    srv = host_server.Server(home=short_tmp / "h")
    (short_tmp / "h").mkdir()
    host_tools_mod.register(srv)
    resp = await srv._dispatch({
        "id": "r",
        "method": "host.tools.list",
        "params": {"profile": profile},
    })
    by_name = {t["name"]: t for t in resp["result"]["tools"]}
    assert by_name["terminal"]["denied"] is True
    assert by_name["web_fetch"]["denied"] is True
    assert by_name["read_file"]["denied"] is False


@pytest.mark.asyncio
async def test_tools_list_of_a_profile_without_config_denies_nothing(short_tmp: Path, monkeypatch) -> None:
    from alpi import home as home_mod

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home_mod.home_for("bare").mkdir(parents=True)
    srv = host_server.Server(home=short_tmp / "h")
    (short_tmp / "h").mkdir()
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "bare"}})
    assert resp["result"]["tools"] and all(t["denied"] is False for t in resp["result"]["tools"])


@pytest.mark.asyncio
async def test_tools_list_of_an_unknown_profile_is_not_found(short_tmp: Path) -> None:
    srv = host_server.Server(home=short_tmp / "h")
    (short_tmp / "h").mkdir()
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "nonexistent"}})
    assert resp["error"]["code"] == -32004


@pytest.mark.asyncio
async def test_tools_list_says_which_tools_cannot_run_here_judged_in_the_profile_home(short_tmp: Path, monkeypatch) -> None:
    from alpi import home as home_mod
    from alpi.tools import _availability
    from alpi.tools.terminal import Terminal as TerminalTool

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    seen: list[str] = []

    def check(cls):
        seen.append(str(home_mod.get_home()))
        return False, "no shell on this host"

    monkeypatch.setattr(TerminalTool, "check", classmethod(check))
    _availability.invalidate()
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "lab"}})

    by_name = {t["name"]: t for t in resp["result"]["tools"]}
    assert by_name["terminal"]["available"] is False
    assert by_name["terminal"]["unavailable_reason"] == "no shell on this host"
    assert by_name["read_file"]["available"] is True and by_name["read_file"]["unavailable_reason"] == ""
    assert seen == [str(home)]
    _availability.invalidate()


@pytest.mark.asyncio
async def test_tools_list_names_the_profile_mcp_servers_without_starting_them(short_tmp: Path, monkeypatch) -> None:
    from alpi import home as home_mod
    from alpi.mcp import client as mcp_client

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("mcp:\n  servers:\n    tracker:\n      command: npx\n    docs:\n      command: npx\n")
    monkeypatch.setattr(mcp_client.MCPClient, "start", lambda *a, **k: (_ for _ in ()).throw(AssertionError("started")))
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "lab"}})

    assert resp["result"]["mcp_servers"] == ["docs", "tracker"]


@pytest.mark.asyncio
async def test_a_member_device_gets_no_mcp_server_names_and_no_unavailable_reasons(short_tmp: Path, monkeypatch) -> None:
    import json

    from alpi import home as home_mod
    from alpi.host import devices

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("mcp:\n  servers:\n    tracker:\n      command: npx\n")
    devices._invalidate_cache()
    row = devices.add(label="phone", role="member", profile_scope=["lab"])
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    sent: list[dict] = []

    async def send(payload):
        sent.append(payload)

    body = {"id": "r", "method": "host.tools.list", "params": {"auth_token": row["token"], "profile": "lab"}}
    await srv._handle_request(json.dumps(body), send, require_token=True)
    devices._invalidate_cache()

    result = sent[0]["result"]
    assert "mcp_servers" not in result
    by_name = {t["name"]: t for t in result["tools"]}
    assert by_name["email"]["available"] is False and by_name["email"]["unavailable_reason"] == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("mcp", ["[x]", "off", "\n  servers:\n    - name: gh\n      env: {GITHUB_TOKEN: ghp_secret}\n"])
async def test_a_malformed_mcp_section_neither_leaks_settings_nor_clears_the_denies(short_tmp: Path, monkeypatch, mcp: str) -> None:
    from alpi import home as home_mod

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    (home / "config.yaml").write_text(f"tools:\n  deny: [terminal]\nmcp: {mcp}\n")
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "lab"}})

    assert resp["result"]["mcp_servers"] == []
    assert "ghp_secret" not in str(resp)
    assert {t["name"]: t for t in resp["result"]["tools"]}["terminal"]["denied"] is True


@pytest.mark.asyncio
async def test_a_probe_that_raises_is_reported_without_its_exception_text(short_tmp: Path, monkeypatch) -> None:
    from alpi import home as home_mod
    from alpi.tools import _availability
    from alpi.tools.terminal import Terminal as TerminalTool

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home_mod.home_for("lab").mkdir(parents=True)

    def check(cls):
        raise OSError("/secret/path")

    monkeypatch.setattr(TerminalTool, "check", classmethod(check))
    _availability.invalidate()
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    resp = await srv._dispatch({"id": "r", "method": "host.tools.list", "params": {"profile": "lab"}})
    _availability.invalidate()

    assert {t["name"]: t for t in resp["result"]["tools"]}["terminal"]["unavailable_reason"] == "probe failed"
    assert "/secret/path" not in str(resp)


@pytest.mark.asyncio
async def test_set_denied_switches_a_tool_and_the_list_reports_who_denies_what(short_tmp: Path, monkeypatch) -> None:
    import yaml

    from alpi import home as home_mod
    from alpi.host import device_state

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("tools:\n  deny: [web_*]\n")
    changed: list[str] = []
    monkeypatch.setattr(device_state, "_emit_config_changed", lambda h, scope: changed.append(scope))
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)

    off = await srv._dispatch({"id": "r", "method": "host.tools.set_denied", "params": {"profile": "lab", "name": "terminal", "denied": True}})
    assert off["result"] == {"ok": True, "denied": True, "deny": ["web_*", "terminal"]}
    assert changed == ["tools"]
    assert yaml.safe_load((home / "config.yaml").read_text())["tools"]["deny"] == ["web_*", "terminal"]

    rows = {t["name"]: t for t in (await srv._dispatch({"id": "l", "method": "host.tools.list", "params": {"profile": "lab"}}))["result"]["tools"]}
    assert rows["terminal"]["denied_by"] == ["terminal"] and rows["terminal"]["switchable"] is True
    assert rows["web_fetch"]["denied_by"] == ["web_*"] and rows["web_fetch"]["switchable"] is False
    assert rows["read_file"]["denied_by"] == [] and rows["read_file"]["switchable"] is True
    assert rows["read_file"]["denied_actions"] == []

    refused = await srv._dispatch({"id": "w", "method": "host.tools.set_denied", "params": {"profile": "lab", "name": "web_fetch", "denied": False}})
    assert refused["error"]["code"] == -32602 and "web_*" in refused["error"]["data"]["detail"]
    bad = await srv._dispatch({"id": "b", "method": "host.tools.set_denied", "params": {"profile": "lab", "name": "terminal", "denied": "no"}})
    assert bad["error"]["code"] == -32602


@pytest.mark.asyncio
async def test_a_member_device_cannot_switch_tools_nor_see_which_entry_denies_one(short_tmp: Path, monkeypatch) -> None:
    import json

    from alpi import home as home_mod
    from alpi.host import devices

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp / "root")
    home = home_mod.home_for("lab")
    home.mkdir(parents=True)
    (home / "config.yaml").write_text("tools:\n  deny: [web_*, skill_run]\n")
    devices._invalidate_cache()
    row = devices.add(label="phone", role="member", profile_scope=["lab"])
    srv = host_server.Server(home=short_tmp)
    host_tools_mod.register(srv)
    sent: list[dict] = []

    async def send(payload):
        sent.append(payload)

    for method, extra in (("host.tools.set_denied", {"name": "terminal", "denied": True}), ("host.tools.list", {})):
        body = {"id": method, "method": method, "params": {"auth_token": row["token"], "profile": "lab", **extra}}
        await srv._handle_request(json.dumps(body), send, require_token=True)
    devices._invalidate_cache()

    assert sent[0]["error"]["code"] == -32001
    web = {t["name"]: t for t in sent[1]["result"]["tools"]}["web_fetch"]
    assert web["denied"] is True and web["denied_by"] == [] and web["switchable"] is False
    assert all(t["denied_actions"] == [] for t in sent[1]["result"]["tools"])
    assert "terminal" not in (home / "config.yaml").read_text()
