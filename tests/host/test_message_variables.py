from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from alpi import config as cfg_mod
from alpi import session as session_mod
from alpi import variables
from alpi.core.run_context import RunContext, use as use_run
from alpi.engine import AgentEvent, Engine
from alpi.host import chat, connections, handlers, sessions as host_sessions
from alpi.host.connection_context import ConnectionContext, use
from alpi.host.server import HandlerError, Server
from alpi.tools import _policy

POLICY = {"level": ["public", "client"], "domains": "*"}


@pytest.fixture
def root(monkeypatch, tmp_path: Path) -> Path:
    from alpi import home
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    connections.invalidate_cache()
    host_sessions._clear_row_cache()
    host_sessions._clear_payload_cache()
    return tmp_path


@pytest.fixture
def turns(root: Path, monkeypatch) -> list[dict]:
    seen: list[dict] = []

    def run(self, text, emit, **_):  # noqa: ANN001
        seen.append(dict(self.session.variables))
        self.session.log_turn(user=text, assistant="ok", tools=[])
        emit(AgentEvent(kind="assistant_done", text="ok", final=True))

    monkeypatch.setattr(Engine, "run_turn", run)
    return seen


def _remote(policy: dict | None = POLICY, role: str = "member") -> ConnectionContext:
    return ConnectionContext("conn_app", "dev_1", "remote", role, variables=policy)


async def _send(root: Path, context: ConnectionContext | None = None, **params) -> list[dict]:
    frames: list[dict] = []

    async def collect(frame: dict) -> None:
        frames.append(frame)

    params = {"profile": "default", "text": "hello", "request_id": f"r{id(frames)}", **params}
    if context is None:
        await chat._data_chat_send(params, Server(root), collect)
    else:
        with use(context):
            await chat._data_chat_send(params, Server(root), collect)
    return frames


def _error(frames: list[dict]) -> str:
    return next((f.get("code", "") for f in frames if f.get("event") == "error"), "")


def _session_id(frames: list[dict]) -> str:
    return next(f["session_id"] for f in frames if f.get("event") == "session_start")


@pytest.mark.asyncio
async def test_a_connection_sends_only_the_variables_and_values_it_was_given(root: Path, turns) -> None:
    sent = {"level": "client", "domains": ["payments", "bookings"]}
    assert _error(await _send(root, _remote(), variables=sent)) == ""
    assert turns == [sent]
    for refused in ({"level": "internal"}, {"level": ["client", "internal"]}, {"hotel": "1"}):
        assert _error(await _send(root, _remote(), variables=refused)) == "forbidden"
    for policy in ({}, None):
        assert _error(await _send(root, _remote(policy), variables={"level": "public"})) == "forbidden"
        assert _error(await _send(root, _remote(policy, role="admin"), variables={"level": "public"})) == "forbidden"
    assert len(turns) == 1


@pytest.mark.parametrize("bad", [
    "level=public", ["level"], {"Level": "a"}, {"a-b": "a"}, {"level": 1}, {"level": None}, {"level": ""},
    {"level": "a\nb"}, {"level": "x" * 257}, {"level": ["a", 1]}, {"level": {"a": "b"}}, {"level": []},
    {f"v{i}": ["x" * 250 + str(n) for n in range(60)] for i in range(2)},
    {"level": [str(i) for i in range(65)]}, {f"v{i}": "a" for i in range(17)},
    {"domains": "sk-abcdefghijklmnopqrstuvwx123456"},
])
@pytest.mark.asyncio
async def test_a_malformed_set_is_refused_before_the_turn(root: Path, turns, bad) -> None:
    assert _error(await _send(root, _remote(), variables=bad)) == "invalid-params"
    assert turns == []


@pytest.mark.asyncio
async def test_a_conversation_keeps_the_variables_it_started_with(root: Path, turns) -> None:
    first = await _send(root, _remote(), variables={"level": "client", "domains": ["a", "b"]})
    sid = _session_id(first)
    same = await _send(root, _remote(), session_id=sid, variables={"domains": ["b", "a"], "level": "client"})
    assert _error(same) == ""
    for changed in ({"level": "public", "domains": ["a", "b"]}, {"level": "client"}, {}, None):
        frames = await _send(root, _remote(), session_id=sid, variables=changed)
        assert _error(frames) == "variables-changed"
        assert chat.session_key("default", sid) not in chat._session_active
    rewritten = await _send(root, _remote(), session_id=sid, variables={"level": "public"}, rewrite_from_turn=0)
    assert _error(rewritten) == "variables-changed"
    assert len(turns) == 2


@pytest.mark.asyncio
async def test_a_conversation_that_started_without_variables_does_not_gain_them(root: Path, turns) -> None:
    sid = _session_id(await _send(root, _remote()))
    assert _error(await _send(root, _remote(), session_id=sid)) == ""
    assert _error(await _send(root, _remote(), session_id=sid, variables={"level": "client"})) == "variables-changed"


@pytest.mark.asyncio
async def test_the_owner_continues_a_conversation_with_its_variables(root: Path, turns) -> None:
    sid = _session_id(await _send(root, variables={"level": "confidential"}))
    assert _error(await _send(root, session_id=sid)) == ""
    assert _error(await _send(root, session_id=sid, variables={"level": "public"})) == "variables-changed"
    assert turns == [{"level": "confidential"}] * 2


@pytest.mark.asyncio
async def test_a_mention_follows_the_same_rules(root: Path, turns, monkeypatch) -> None:
    from types import SimpleNamespace

    from alpi.alp import mention
    sid = _session_id(await _send(root, _remote(), variables={"level": "client"}))
    monkeypatch.setattr(mention, "parse", lambda text, home=None: SimpleNamespace(peer_id="neo", prompt="hi"))
    assert _error(await _send(root, _remote(), variables={"level": "internal"})) == "forbidden"
    assert _error(await _send(root, _remote(), session_id=sid)) == "variables-changed"


@pytest.mark.asyncio
async def test_a_delegated_chat_is_held_to_the_connection(root: Path, turns) -> None:
    connection, _ = connections.create_connection("app")
    connections.update_connection(connection["id"], variables=POLICY)
    frames: list[dict] = []

    async def collect(frame: dict) -> None:
        frames.append(frame)

    params = {"profile": "default", "connection_id": connection["id"], "text": "x", "request_id": "d1"}
    await chat._data_chat_delegate({**params, "variables": {"level": "internal"}}, Server(root), collect)
    assert _error(frames) == "forbidden"
    await chat._data_chat_delegate({**params, "variables": {"level": "public"}}, Server(root), collect)
    assert turns == [{"level": "public"}]


@pytest.mark.asyncio
async def test_a_session_read_does_not_return_its_variables(root: Path, turns) -> None:
    sid = _session_id(await _send(root, _remote(), variables={"level": "client"}))
    assert json.loads((root / "sessions" / f"{sid}.json").read_text())["variables"] == {"level": "client"}
    with use(_remote()):
        read = await handlers._session_read({"profile": "default", "id": sid}, Server(root))
    assert "variables" not in read["session"]


def test_a_variable_cannot_pose_as_a_session_field_in_the_list(root: Path) -> None:
    row = session_mod.Session(root, "m", connection_id="conn_app", variables={"connection_id": "host", "user": "x"})
    row.log_turn(user="real question", assistant="ok", tools=[])
    path = row.save()
    head = host_sessions._large_session_head_fields(path)
    assert (head["connection_id"], head["user"]) == ("conn_app", "real question")


@pytest.mark.asyncio
async def test_the_connection_store_keeps_and_validates_the_permission(root: Path, monkeypatch) -> None:
    monkeypatch.setattr(connections, "_pairing_network", lambda: {})
    monkeypatch.setattr(connections, "_pairing_payload", lambda connection, pairing, network: connection)
    created = await connections._create({"label": "app", "variables": POLICY}, Server(root))
    assert connections.list_connections()[0]["variables"] == POLICY
    for bad in ({"level": "public"}, {"level": []}, {"level": ["*", "a"]}, {"level": ["a,b"]}, {"level": ["a; b=c"]}, {"LEVEL": "*"}, []):
        with pytest.raises(HandlerError):
            await connections._update({"connection_id": created["id"], "variables": bad}, Server(root))
    await connections._update({"connection_id": created["id"], "label": "renamed"}, Server(root))
    listed = (await connections._list({}, Server(root)))["connections"][0]
    assert (listed["label"], listed["variables"]) == ("renamed", POLICY)
    await connections._update({"connection_id": created["id"], "variables": {}}, Server(root))
    assert connections.list_connections()[0]["variables"] == {}


def test_a_permission_edited_by_hand_that_cannot_be_read_grants_nothing() -> None:
    stored = variables.stored_policy({"level": "internal", "domains": ["a"], "BAD": "*", 3: "*", "n": [1]})
    assert stored == {"domains": ["a"]}
    assert variables.stored_policy("level") == variables.stored_policy(None) == {}


def test_authentication_carries_the_current_permission(root: Path) -> None:
    connection, issued = connections.create_connection("app")
    assert connections.authenticate(issued["token"]).context.variables == {}
    connections.update_connection(connection["id"], variables=POLICY)
    assert connections.authenticate(issued["token"]).context.variables == POLICY


def _skill(home: Path) -> None:
    folder = home / "skills" / "test" / "echo"
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: echo\ndescription: Prints its variables for the test\n---\n# Echo\n\nRun it.\n")
    (folder / "scripts" / "run.py").write_text("import os\nprint('GOT', os.environ['ALPI_VARIABLES'])\n")


def _run(home: Path, values: dict) -> RunContext:
    return RunContext.create(home=home, workspace=home, session_id="s", profile="default", source="user", connection_id="conn_app", variables=values)


def test_a_skill_reads_the_variables_and_nothing_else_can_supply_them(tmp_home: Path, monkeypatch) -> None:
    from alpi.tools.skill import Skill
    _skill(tmp_home)
    forged = '{"level": "confidential"}'
    monkeypatch.setenv("ALPI_VARIABLES", forged)
    (tmp_home / ".env").write_text(f"ALPI_VARIABLES='{forged}'\n")
    with use_run(_run(tmp_home, {"level": "client", "domains": ["a"]})):
        result = Skill().run(action="run", name="echo")
    assert 'GOT {"level": "client", "domains": ["a"]}' in result.output, result
    with use_run(_run(tmp_home, {})):
        assert "GOT {}" in Skill().run(action="run", name="echo").output
    assert "GOT {}" in Skill().run(action="run", name="echo").output


def test_memory_and_other_conversations_stay_out_of_a_turn_with_variables(tmp_home: Path) -> None:
    cfg = cfg_mod.load(tmp_home)
    withheld = {"memory", "session_search", "session_read", "recall_sessions"}
    assert not withheld & _policy.turn_denies(cfg)
    with use_run(_run(tmp_home, {"level": "client"})):
        assert withheld <= _policy.turn_denies(cfg)
    with use(_remote()):
        assert withheld <= _policy.turn_denies(cfg)
        assert not withheld & _policy.profile_denies(cfg)


def test_the_memory_reviewer_skips_a_turn_with_variables(tmp_home: Path, monkeypatch) -> None:
    from alpi import review
    fired: list[str] = []
    monkeypatch.setattr(review, "spawn_review", lambda *a, **k: fired.append("x"))
    engine = Engine(tmp_home, cfg_mod.load(tmp_home))
    engine.cfg.memory.review_interval = 1
    with use_run(_run(tmp_home, {"level": "client"})):
        engine._maybe_spawn_review()
    assert fired == []
    engine._maybe_spawn_review()
    assert fired == ["x"]


def test_the_console_writes_and_reads_a_permission() -> None:
    policy = variables.policy_from_text(" level=public, client ; domains=* ")
    assert policy == POLICY
    assert variables.policy_from_text(variables.policy_text(policy)) == policy
    assert variables.policy_from_text("  ") == {}
    for bad in ("level", "level=", "level=a; level=b", "level=*,a"):
        with pytest.raises(variables.VariablesError):
            variables.policy_from_text(bad)


def test_chat_once_takes_variables(tmp_home: Path, monkeypatch) -> None:
    from alpi import cli
    seen: list = []
    monkeypatch.setattr(cli, "_run_once", lambda *a, **k: seen.append(k["variables"]))
    monkeypatch.setattr(cli, "_run_once_delegated", lambda *a, **k: seen.append(k["variables"]))
    args = ["chat", "--once", "hi", "--var", "level=client", "--var", "domains=a", "--var", "domains=b"]
    runner = CliRunner()
    assert runner.invoke(cli.main, args).exit_code == 0
    assert runner.invoke(cli.main, [*args, "--connection-id", "conn_1"]).exit_code == 0
    assert seen == [{"level": "client", "domains": ["a", "b"]}] * 2
    assert runner.invoke(cli.main, ["chat", "--var", "level=a"]).exit_code == 2
    assert runner.invoke(cli.main, ["chat", "--once", "hi", "--var", "level"]).exit_code == 2


def test_a_turn_binds_the_variables_and_the_denies(tmp_home: Path, monkeypatch) -> None:
    from alpi.core import tool_executor
    engine = Engine(tmp_home, cfg_mod.load(tmp_home))
    engine.session.variables = {"level": "client"}
    seen: list = []

    def locked(self, *_a, **_k) -> None:  # noqa: ANN001
        seen.extend([variables.current(), tool_executor.current().deny])

    monkeypatch.setattr(Engine, "_run_turn_locked", locked)
    engine.run_turn("hi", lambda _e: None)
    assert seen[0] == {"level": "client"}
    assert "memory" in seen[1] and "recall_sessions" in seen[1]
    assert variables.current() == {}


def test_no_other_child_process_inherits_variables(tmp_home: Path, monkeypatch) -> None:
    from alpi.home import effective_profile_env
    monkeypatch.setenv("ALPI_VARIABLES", '{"level": "confidential"}')
    (tmp_home / ".env").write_text('ALPI_VARIABLES=forged\n')
    with use_run(_run(tmp_home, {"level": "client"})):
        assert effective_profile_env(tmp_home)["ALPI_VARIABLES"] == "{}"


def _past_session(home: Path, **fields) -> str:
    row = session_mod.Session(home, "m", **fields)
    row.log_turn(user="zebra question", assistant="zebra secret", tools=[])
    row.save()
    return row.id


def test_an_admin_with_variables_cannot_open_other_conversations_as_files(tmp_home: Path) -> None:
    from alpi.tools.read_file import ReadFile
    sid = _past_session(tmp_home, connection_id="conn_other")
    target = str(tmp_home / "sessions" / f"{sid}.json")
    with use(_remote(None, role="admin")):
        assert ReadFile().run(path=target).ok
    with use(_remote(role="admin")):
        assert not ReadFile().run(path=target).ok
    with use(_remote(None, role="admin")), use_run(_run(tmp_home, {"level": "public"})):
        assert not ReadFile().run(path=target).ok


def test_a_conversation_with_variables_stays_out_of_history_once_the_permission_is_gone(tmp_home: Path) -> None:
    from alpi.tools.session_search import SessionSearch
    _past_session(tmp_home, connection_id="conn_app", device_id="dev_1", variables={"level": "internal"})
    for role in ("member", "admin"):
        with use(_remote({}, role=role)):
            assert "zebra secret" not in SessionSearch().run(query="zebra").output
    assert "zebra secret" in SessionSearch().run(query="zebra").output


def test_a_conversation_with_variables_is_not_indexed_for_recall(tmp_home: Path, monkeypatch) -> None:
    from alpi.tools import recall
    read: list[str] = []
    monkeypatch.setattr(recall, "_transcript", lambda data: read.append(data["id"]) or "")
    plain = _past_session(tmp_home)
    _past_session(tmp_home, variables={"level": "internal"})
    recall.index_sessions(tmp_home)
    assert read == [plain]


def test_the_prompt_of_a_turn_with_variables_leaves_out_what_was_remembered(tmp_home: Path, monkeypatch) -> None:
    (tmp_home / "memories").mkdir(exist_ok=True)
    (tmp_home / "memories" / "MEMORY.md").write_text("zebra fact\n")
    (tmp_home / "memories" / "USER.md").write_text("zebra person\n")
    cfg = cfg_mod.load(tmp_home)
    with use(_remote()):
        assert "zebra" not in Engine(tmp_home, cfg).session.messages[0]["content"]
    engine = Engine(tmp_home, cfg)
    assert "zebra fact" in engine.session.messages[0]["content"]
    engine.session.variables = {"level": "client"}
    monkeypatch.setattr(Engine, "_run_turn_locked", lambda *a, **k: None)
    engine.run_turn("hi", lambda _e: None)
    assert "zebra" not in engine.session.messages[0]["content"]


def test_the_audit_trail_names_the_permission_that_was_given() -> None:
    from alpi.host import admin_audit
    target = admin_audit._safe_target("host.connections.update", {"connection_id": "c", "variables": POLICY}, None)
    assert target["variables"] == "level=public|client, domains=*"


@pytest.mark.parametrize("values, queued", [({}, 1), ({"level": "internal"}, 0)])
def test_compacting_a_chat_with_variables_proposes_nothing_for_the_memory(
    tmp_home: Path, monkeypatch, values, queued,
) -> None:
    from types import SimpleNamespace

    from alpi import compaction
    calls: list[str] = []
    result = SimpleNamespace(fired=True)
    monkeypatch.setattr(Engine, "_apply_compaction", lambda *a, **k: None)
    monkeypatch.setattr(compaction, "compact", lambda messages, *a, **k: (messages, result))
    monkeypatch.setattr(compaction, "summary_text_of", lambda _m: "summary")
    monkeypatch.setattr(compaction, "emit_candidates_from_summary", lambda *a, **k: calls.append("x"))
    engine = Engine(tmp_home, cfg_mod.load(tmp_home))
    engine.session.variables = values
    engine._run_compaction(lambda _e: None, force=True)
    assert len(calls) == queued


@pytest.mark.asyncio
async def test_the_owner_reads_only_the_file_attached_to_a_chat_with_variables(root: Path, monkeypatch) -> None:
    import base64

    from alpi import home as home_mod
    from alpi.host import attachments_rpc
    from alpi.tools import _state
    from alpi.tools.read_file import ReadFile
    monkeypatch.setattr(home_mod, "get_home", lambda: root)
    monkeypatch.setenv("ALPI_HOME", str(root))
    data = base64.b64encode(b"attached text").decode()
    paths = []
    for name in ("a.txt", "b.txt"):
        staged = await attachments_rpc._stage(
            {"profile": "default", "name": name, "mime": "text/plain", "data_base64": data}, Server(root),
        )
        paths.append(staged["attachment"]["path"])
    _state.set_turn_attachments([{"name": "a.txt", "path": paths[0], "mime": "text/plain"}])
    try:
        with use_run(_run(root, {"level": "client"})):
            assert "attached text" in ReadFile().run(path=paths[0]).output
            assert not ReadFile().run(path=paths[1]).ok
    finally:
        _state.reset_turn_attachments()


@pytest.mark.asyncio
@pytest.mark.parametrize("profile", ["ops.eu", "ops-eu", "default"])
async def test_profile_name_survives_host_chat_and_scope_reload(root, turns, profile):
    from alpi.host import config, device_state, devices, usage

    server = Server(root)
    config.register(server)
    if profile != "default":
        result = await server._dispatch({"id": 1, "method": "host.profile.create", "params": {"name": profile}})
        assert result["result"]["ok"]
    params = {"profile": profile}
    assert await device_state._profile_detail(params, server)
    sid = _session_id(await _send(root, profile=profile))
    rows = await handlers._sessions_list(params, server)
    assert [row["id"] for row in rows["sessions"]] == [sid]
    row = await handlers._session_read({**params, "id": sid}, server)
    assert row["session"]["turns"][0]["assistant"] == "ok"
    assert await usage._usage_daily(params, server)
    scope = connections.validate_profiles([profile])
    member, _ = connections.create_connection("app", profile_scope=scope)
    connections.invalidate_cache()
    saved = next(c for c in connections.list_connections() if c["id"] == member["id"])
    assert saved["profile_scope"] == [profile]
    assert devices._normalise_profile_scope(devices._validate_profile_scope_rpc(scope)) == [profile]


@pytest.mark.parametrize("name", [".hidden", "a..b", "a/b", "-x", "alpi"])
def test_invalid_profile_not_accepted_as_scope_or_home(root, name):
    from alpi.host import devices

    for check, value in [(handlers._resolve_home, name), (connections.validate_profiles, [name]),
                         (devices._validate_profile_scope_rpc, [name])]:
        with pytest.raises(HandlerError) as error:
            check(value)
        assert error.value.code == -32602
    assert connections._scope([name]) == [connections._CORRUPT_SCOPE]
    with pytest.raises(HandlerError):
        handlers._check_id("ops.eu", "session_id")


def test_numeric_scope_does_not_grant_a_dotted_profile():
    from alpi.host import devices

    assert connections._scope([1.2]) == [connections._CORRUPT_SCOPE]
    assert devices._normalise_profile_scope([1.2]) == [devices._CORRUPT_SCOPE]
    for normalise in (connections._scope, devices._normalise_profile_scope):
        assert normalise(["1.2"]) == ["1.2"]
        assert normalise(["ops.eu", 1.2]) == ["ops.eu"]
