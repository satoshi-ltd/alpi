"""TL.1 — tool availability probe layer.

Each `Tool` subclass can override `check() -> (available, reason)`. The
registry filters unavailable tools out of `schemas()` (so the LLM never
sees them) and exposes `availability_report()` for `alpi doctor`."""

from __future__ import annotations

import importlib

import pytest

from alpi import tools
from alpi.tools._availability import (
    invalidate,
    is_available,
)
from alpi.tools.base import Tool, ToolResult


@pytest.fixture(autouse=True)
def _clear_cache_each_test():
    invalidate()
    yield
    invalidate()


class _Dummy(Tool):
    name = "dummy_tool"
    description = "test fixture"
    parameters = {"type": "object", "properties": {}}

    def run(self, **_kwargs) -> ToolResult:  # noqa: D401
        return ToolResult(ok=True, output="ran")


def test_default_check_reports_available() -> None:
    ok, reason = _Dummy.check()
    assert ok is True
    assert reason == ""


def test_override_reporting_unavailable_propagates() -> None:
    class _NotInstalled(_Dummy):
        name = "missing"

        @classmethod
        def check(cls):
            return False, "fake-dep not installed"

    ok, reason = is_available(_NotInstalled)
    assert ok is False
    assert reason == "fake-dep not installed"


def test_is_available_caches_within_ttl(monkeypatch) -> None:
    calls = {"n": 0}

    class _Probed(_Dummy):
        name = "probed"

        @classmethod
        def check(cls):
            calls["n"] += 1
            return True, ""

    is_available(_Probed)
    is_available(_Probed)
    is_available(_Probed)
    assert calls["n"] == 1


def test_invalidate_forces_refresh() -> None:
    calls = {"n": 0}

    class _Refresh(_Dummy):
        name = "refresh"

        @classmethod
        def check(cls):
            calls["n"] += 1
            return True, ""

    is_available(_Refresh)
    invalidate()
    is_available(_Refresh)
    assert calls["n"] == 2


def test_check_raising_yields_unavailable_with_reason() -> None:
    class _Bad(_Dummy):
        name = "bad"

        @classmethod
        def check(cls):
            raise RuntimeError("boom")

    ok, reason = is_available(_Bad)
    assert ok is False
    assert "boom" in reason


def test_schemas_filters_unavailable_tools(monkeypatch) -> None:
    """schemas() is what the LLM sees — a tool reporting unavailable must
    NOT appear there. Patch one real tool's check to flip False, confirm it
    drops out of the schema list, then restore."""
    from alpi.tools import browser as browser_mod

    original = browser_mod.Browser.check
    try:
        browser_mod.Browser.check = classmethod(
            lambda _cls: (False, "fake: playwright missing")
        )
        invalidate()
        names = [s["function"]["name"] for s in tools.schemas()]
        assert "browser" not in names
    finally:
        browser_mod.Browser.check = original
        invalidate()


def test_schemas_includes_available_tools() -> None:
    names = [s["function"]["name"] for s in tools.schemas()]
    assert "memory" in names
    assert "read_file" in names
    assert "knowledge" in names
    assert "search_workspace" not in names
    assert "index_workspace" not in names
    assert "learn_file" not in names


def test_availability_report_lists_every_registered_tool() -> None:
    """`alpi doctor` calls this — it must enumerate ALL registered tools,
    available or not, with their reasons. The cache is bypassed so the
    operator always sees fresh state."""
    report = tools.availability_report()
    names = [name for name, _ok, _reason in report]
    assert "memory" in names
    assert "browser" in names
    assert "stt" in names
    assert "tts" in names
    assert len(names) == len(set(names))


def test_availability_report_shape() -> None:
    """Every row is `(str, bool, str)` — that's the contract doctor and any
    future status surface relies on."""
    for entry in tools.availability_report():
        assert isinstance(entry, tuple) and len(entry) == 3
        name, ok, reason = entry
        assert isinstance(name, str) and name
        assert isinstance(ok, bool)
        assert isinstance(reason, str)


@pytest.mark.parametrize("tool_name, pkg", [
    ("browser", "playwright"),
    ("stt",     "faster_whisper"),
    ("tts",     "edge_tts"),
])
def test_heavy_dep_tools_report_missing_when_package_unimportable(
    monkeypatch, tool_name: str, pkg: str,
) -> None:
    """If the underlying package is missing, the tool's check() must report
    that — and use the package's display name in the reason so `alpi doctor`
    text is actionable."""
    cls = tools.get(tool_name)
    assert cls is not None
    real_find_spec = importlib.util.find_spec

    def _stub_find_spec(name, *a, **kw):
        if name == pkg:
            return None
        return real_find_spec(name, *a, **kw)

    monkeypatch.setattr(importlib.util, "find_spec", _stub_find_spec)
    ok, reason = cls.check()
    assert ok is False
    assert pkg.replace("_", "-") in reason


def test_execute_refuses_unavailable_tool(monkeypatch) -> None:
    """`execute()` is the runtime side of the same gate as `schemas()`. Stale
    sessions or sub-agents may try to call a tool whose check() now says
    unavailable; execute() must refuse cleanly instead of calling .run()."""
    from alpi.tools import browser as browser_mod

    original = browser_mod.Browser.check
    try:
        browser_mod.Browser.check = classmethod(
            lambda _cls: (False, "fake: playwright missing"),
        )
        invalidate()
        result = tools.execute("browser", {"action": "snapshot"})
        assert result.ok is False
        assert "unavailable" in (result.error or "")
        assert "playwright missing" in (result.error or "")
    finally:
        browser_mod.Browser.check = original
        invalidate()


@pytest.mark.parametrize("tool_name", ["browser", "stt", "tts"])
def test_heavy_dep_tools_report_available_on_full_install(tool_name: str) -> None:
    """All three are declared in `pyproject.toml` `dependencies`, so a
    normal install must report them available."""
    cls = tools.get(tool_name)
    assert cls is not None
    ok, _ = cls.check()
    assert ok is True


_WORKGROUP_TOOLS = {"workgroup_post", "workgroup_file", "workgroup_search", "index_workgroups"}


def _offered() -> set[str]:
    invalidate()
    return {schema["function"]["name"] for schema in tools.schemas()}


def test_a_bare_profile_is_not_offered_email_peer_or_the_workgroup_tools(tmp_home, monkeypatch) -> None:
    monkeypatch.delenv("ALPI_WORKGROUP_DISPATCH", raising=False)
    monkeypatch.delenv("ALPI_WORKGROUP_MEMBER_TURN", raising=False)

    offered = _offered()

    assert not offered & ({"email", "peer"} | _WORKGROUP_TOOLS)
    assert {"read_file", "terminal", "knowledge"} <= offered
    refused = tools.execute("email", {"action": "list"})
    assert not refused.ok and refused.error == "tool unavailable: email (no email account configured)"


def test_email_is_offered_once_an_account_is_configured(tmp_home, monkeypatch) -> None:
    from alpi.mail import accounts

    monkeypatch.setattr(accounts, "list_accounts", lambda home: [{"id": "work", "configured": False}])
    assert "email" not in _offered()
    monkeypatch.setattr(accounts, "list_accounts", lambda home: [{"id": "work", "configured": True}])
    assert "email" in _offered()


def test_peer_is_offered_once_a_peer_is_pinned(tmp_home) -> None:
    from alpi.alp import peers

    assert "peer" not in _offered()
    peers.save(tmp_home, [peers.Peer(id="agora", pubkey="cGlubmVk")])
    assert "peer" in {schema["function"]["name"] for schema in tools.schemas()}


@pytest.mark.parametrize("membership", ["hosts", "subscribed", "dispatched", "member_turn"])
def test_the_workgroup_tools_are_offered_inside_a_workgroup(tmp_home, monkeypatch, membership) -> None:
    from alpi.alp import subscription

    monkeypatch.delenv("ALPI_WORKGROUP_DISPATCH", raising=False)
    monkeypatch.delenv("ALPI_WORKGROUP_MEMBER_TURN", raising=False)
    assert not _offered() & _WORKGROUP_TOOLS
    if membership == "hosts":
        (tmp_home / "alp" / "workgroups" / "wg_1").mkdir(parents=True)
        (tmp_home / "alp" / "workgroups" / "wg_1" / "meta.yaml").write_text("id: wg_1\n")
    elif membership == "subscribed":
        monkeypatch.setattr(subscription, "load", lambda home: [object()])
    elif membership == "dispatched":
        monkeypatch.setenv("ALPI_WORKGROUP_DISPATCH", "wg_1")
    else:
        monkeypatch.setenv("ALPI_WORKGROUP_MEMBER_TURN", "1")

    assert _WORKGROUP_TOOLS <= _offered()


def test_one_profile_never_inherits_the_answer_of_another(tmp_path, monkeypatch) -> None:
    from alpi.alp import peers
    from alpi.home import reset_active_home, set_active_home

    with_peer, bare = tmp_path / "a", tmp_path / "b"
    with_peer.mkdir()
    bare.mkdir()
    peers.save(with_peer, [peers.Peer(id="agora", pubkey="cGlubmVk")])
    invalidate()

    seen = []
    for home in (with_peer, bare, with_peer):
        token = set_active_home(home)
        try:
            seen.append("peer" in {schema["function"]["name"] for schema in tools.schemas()})
        finally:
            reset_active_home(token)

    assert seen == [True, False, True]


def test_doctor_does_not_warn_about_a_tool_that_only_lacks_setup(tmp_home, monkeypatch) -> None:
    from alpi import doctor

    monkeypatch.setattr(
        tools, "availability_report",
        lambda: [("email", False, "no email account configured"), ("browser", False, "playwright not installed")],
    )

    status = {check.name: check.status for check in doctor._check_tools()}

    assert status["email"] == "info" and status["browser"] == "warn"
    assert tools.setup_gated() == {"email", "peer"} | _WORKGROUP_TOOLS


def test_an_unreadable_workgroup_does_not_hide_the_tools_from_the_others(tmp_home, monkeypatch) -> None:
    from alpi.alp import subscription, workgroup

    monkeypatch.delenv("ALPI_WORKGROUP_DISPATCH", raising=False)
    monkeypatch.delenv("ALPI_WORKGROUP_MEMBER_TURN", raising=False)
    broken = tmp_home / "alp" / "workgroups" / "wg_broken"
    broken.mkdir(parents=True)
    (broken / "meta.yaml").write_text("id: [unclosed\n")
    with pytest.raises(Exception):
        workgroup.list_workgroups(tmp_home)

    assert _WORKGROUP_TOOLS <= _offered()

    (broken / "meta.yaml").unlink()
    monkeypatch.setattr(subscription, "load", lambda home: (_ for _ in ()).throw(ValueError("bad file")))
    assert not _offered() & _WORKGROUP_TOOLS


def test_the_system_prompt_is_built_against_the_home_of_its_engine(tmp_path, monkeypatch) -> None:
    from alpi import config as config_mod
    from alpi.engine import Engine
    from alpi.home import get_home

    home = tmp_path / "profile"
    home.mkdir()
    (home / "config.yaml").write_text("model: gpt-5.4-mini\n")
    monkeypatch.setenv("ALPI_HOME", str(tmp_path / "daemon"))
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    seen = []
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: seen.append(get_home()) or "prompt")

    Engine(home=home, cfg=config_mod.load(home))

    assert seen == [home] and get_home() != home


def test_workflow_is_gone_from_every_schema_and_answers_unknown_tool() -> None:
    assert "workflow" not in {s["function"]["name"] for s in tools.schemas()}
    assert "workflow" not in {cls.name for cls in tools.all_tools()}

    result = tools.execute("workflow", {"steps": [{"id": "a", "tool": "read_file", "arguments": {"path": "x"}}]})

    assert not result.ok and (result.error or "").startswith("unknown tool: workflow")


def test_the_unknown_tool_error_never_names_a_denied_tool() -> None:
    result = tools.execute("bash", {"command": "ls"}, deny=frozenset({"terminal", "write_file"}))

    listed = (result.error or "").split("Available tools: ", 1)[1].split(", ")
    assert "terminal" not in listed and "write_file" not in listed
    assert "read_file" in listed
    assert "decline" not in listed


def test_the_unknown_tool_error_lists_only_what_a_tool_list_leaves_in_view() -> None:
    from alpi.tools import _policy

    with _policy.use(frozenset({"read_file"}), "listed"):
        result = tools.execute("bash", {"command": "ls"})

    listed = (result.error or "").split("Available tools: ", 1)[1].split(", ")
    assert "read_file" in listed
    assert "terminal" not in listed and "write_file" not in listed


def test_doctor_accepts_a_deny_that_names_the_retired_workflow_tool() -> None:
    from types import SimpleNamespace

    from alpi import doctor

    cfg = SimpleNamespace(tools=SimpleNamespace(deny=["workflow", "nosuchtool"]))
    found = [str(c) for c in doctor._check_tools(cfg) if "unknown tool name" in str(c)]

    assert len(found) == 1 and "nosuchtool" in found[0] and "workflow" not in found[0]


def test_a_saved_config_drops_the_retired_tools_enable_key(tmp_path) -> None:
    import yaml

    from alpi import config as cfg_mod

    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text("model: openrouter/x\ntools:\n  enable: [workflow]\n  deny: [browser]\n")
    cfg_mod.save(cfg_mod.load(home))

    saved = yaml.safe_load((home / "config.yaml").read_text())
    assert "enable" not in (saved.get("tools") or {})
    assert saved["tools"]["deny"] == ["browser"]
