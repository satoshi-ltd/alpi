from __future__ import annotations

from alpi import tools as tools_mod
from alpi.tools import _policy


def _actions(name: str, deny) -> set[str]:
    from tests.offered import actions

    return actions(tools_mod.schemas(deny=frozenset(deny)), name)


def _schema(name: str, deny):
    return next((s for s in tools_mod.schemas(deny=frozenset(deny)) if s["function"]["name"] == name), None)


def test_denied_actions_leave_the_enum_and_the_tool_stays() -> None:
    full = _schema("knowledge", [])
    trimmed = _schema("knowledge", ["knowledge:ingest", "knowledge:maintain"])
    assert "ingest" in full["function"]["parameters"]["properties"]["action"]["enum"]
    enum = trimmed["function"]["parameters"]["properties"]["action"]["enum"]
    assert "ingest" not in enum and "maintain" not in enum
    assert _actions("knowledge", ["knowledge:ingest", "knowledge:maintain"]) == {"search", "lint", "index"}
    assert "action" in trimmed["function"]["parameters"]["required"]


def test_a_wildcard_action_deny_drops_the_whole_tool() -> None:
    assert _schema("knowledge", ["knowledge:*"]) is None


def test_whole_tool_denies_keep_their_meaning() -> None:
    assert _schema("knowledge", ["knowledge"]) is None
    assert _schema("read_file", ["knowledge:ingest"]) is not None


def test_a_call_to_a_denied_action_is_refused_and_names_the_allowed_ones() -> None:
    result = tools_mod._execute_registered(
        "knowledge", {"action": "ingest", "source_path": "x"}, deny=frozenset({"knowledge:ingest"}),
    )
    assert result.ok is False
    assert "knowledge:ingest" in result.error and "allowed: " in result.error and "search" in result.error


def test_an_allowed_action_passes_the_deny_gate() -> None:
    assert _policy.action_denied("knowledge", {"action": "search"}, ["knowledge:ingest"]) is None
    assert _policy.action_denied("memory", {"action": "add"}, ["knowledge:ingest"]) is None


def test_denied_actions_helper() -> None:
    assert _policy.denied_actions("knowledge", ["knowledge:ingest", "knowledge:maintain", "memory:remove"]) == frozenset({"ingest", "maintain"})
    assert _policy.denied_actions("github__issues", ["github__*:create"]) == frozenset({"create"})
    assert _policy.denied_actions("knowledge", ["knowledge"]) == frozenset()


def test_a_search_only_knowledge_profile_sees_only_the_search_parameters() -> None:
    denies = ["knowledge:ingest", "knowledge:maintain", "knowledge:lint", "knowledge:index"]
    assert _schema("knowledge", denies) is None
    assert sorted(_schema("knowledge_search", denies)["function"]["parameters"]["properties"]) == ["k", "path", "query"]


def test_a_denied_action_cannot_be_reached_by_case_or_spacing() -> None:
    for action in ("Ingest", " ingest", "INGEST "):
        result = tools_mod._execute_registered(
            "knowledge", {"action": action, "source_path": "x"}, deny=frozenset({"knowledge:ingest"}),
        )
        assert result.ok is False and "denied" in result.error, action
    assert _policy.action_denied("knowledge", {"action": "search"}, ["knowledge:ingest"], tools_mod.get("knowledge").schema()) is None


def test_denying_write_file_or_terminal_denies_skill_authoring_but_not_running() -> None:
    for guard in ("write_file", "terminal", "write_*", "term*", "*_file"):
        denies = _policy.effective_denies([guard])
        enum = _actions("skill", denies)
        assert not enum & _policy.SKILL_AUTHORING_ACTIONS, guard
        assert {"run", "view", "list", "validate", "test", "invoke"} <= enum, guard


def test_a_profile_without_those_denies_keeps_skill_authoring() -> None:
    enum = _schema("skill", _policy.effective_denies(["email"]))["function"]["parameters"]["properties"]["action"]["enum"]
    assert _policy.SKILL_AUTHORING_ACTIONS <= set(enum)


def test_skill_create_under_a_write_file_deny_is_refused_and_says_why(tmp_home_no_env) -> None:
    result = tools_mod._execute_registered(
        "skill",
        {"action": "create", "name": "pdf-report-builder", "category": "miscellaneous",
         "description": "d", "body": "b"},
        deny=_policy.effective_denies(["write_file"]),
    )
    assert result.ok is False
    assert "skill:create" in result.error and "write_file" in result.error and "operator" in result.error
    assert not (tmp_home_no_env / "skills" / "miscellaneous" / "pdf-report-builder").exists()


def test_an_explicit_skill_action_deny_keeps_the_generic_refusal() -> None:
    refusal = _policy.action_denied("skill", {"action": "create"}, ["skill:create"])
    assert refusal is not None and "operator" not in refusal


def test_a_workgroup_phase_scope_does_not_pose_as_a_config_deny(tmp_home_no_env, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_WORKGROUP_WRITE_SCOPE", '{"phase": "build", "paths": []}')
    denies = _policy.effective_denies([])
    assert "skill:create" not in denies
    result = tools_mod._execute_registered(
        "skill",
        {"action": "create", "name": "x", "category": "miscellaneous", "description": "d", "body": "b"},
        deny=denies,
    )
    assert result.ok is False
    assert "phase boundary" in result.error and "config.yaml" not in result.error


def test_a_profile_that_may_only_run_view_and_list_skills_sees_action_name_args_and_file() -> None:
    from alpi.tools.skill import Skill

    others = [f"skill:{a}" for a in Skill.action_parameters if a not in ("run", "view", "list")]
    trimmed = _schema("skill", others)["function"]["parameters"]

    assert trimmed["properties"]["action"]["enum"] == ["list", "view"]
    assert sorted(trimmed["properties"]) == ["action", "file", "name"]
    assert sorted(_schema("skill_run", others)["function"]["parameters"]["properties"]) == ["args", "name"]


def test_a_profile_that_may_only_run_skills_sees_action_name_and_args() -> None:
    from alpi.tools.skill import Skill

    others = [f"skill:{a}" for a in Skill.action_parameters if a != "run"]

    assert _schema("skill", others) is None
    run = _schema("skill_run", others)["function"]["parameters"]
    assert sorted(run["properties"]) == ["args", "name"] and run["required"] == ["name"]


def test_denying_terminal_takes_the_authoring_parameters_out_of_the_skill_schema() -> None:
    properties = _schema("skill", _policy.effective_denies(["terminal"]))["function"]["parameters"]["properties"]

    assert sorted(properties) == ["action", "args", "file", "name"]


def test_every_skill_action_and_parameter_is_accounted_for() -> None:
    from alpi.tools.skill import Skill

    properties = set(Skill.parameters["properties"]) - {"action"}
    declared = set().union(*Skill.action_parameters.values())

    assert set(Skill.action_parameters) == set(Skill.parameters["properties"]["action"]["enum"])
    assert declared == properties
    for action in ("run", "test", "invoke"):
        assert Skill.action_parameters[action] == {"name", "args"}
    assert Skill.action_parameters["view"] == {"name", "file"} and Skill.action_parameters["list"] == frozenset()


def test_a_peer_whose_tool_list_names_skill_actions_gets_the_same_trimmed_schema() -> None:
    with _policy.use(["skill:run", "skill:view", "skill:list"], "peer 'carol'"):
        properties = _schema("skill", [])["function"]["parameters"]["properties"]
        runs = _schema("skill_run", []) is not None

    assert properties["action"]["enum"] == ["list", "view"] and runs
    assert sorted(properties) == ["action", "file", "name"]


def test_a_member_device_does_not_see_the_authoring_parameters_either(tmp_home_no_env) -> None:
    from alpi.host.connection_context import ConnectionContext, use as use_connection

    member = ConnectionContext(connection_id="c2", device_id="d2", source="remote", role="member")
    with use_connection(member):
        properties = _schema("skill", [])["function"]["parameters"]["properties"]

    assert not {"body", "subdir", "tools", "requires_env", "platforms", "fields"} & set(properties)
    assert {"action", "name", "args"} <= set(properties)
