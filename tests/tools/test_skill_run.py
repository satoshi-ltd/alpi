"""Tests for ``skill(action="run", name=...)``.

Why this exists: before this action, the only way for the agent to
"execute" a skill was to view SKILL.md and improvise terminal calls.
That broke reproducibility — chat output drifted from scheduled
output. ``run`` collapses both paths into one well-defined call.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from alpi.tools.skill import Skill


@pytest.fixture
def isolated_home(tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ALPI_HOME", str(tmp_home_no_env))
    return tmp_home_no_env


def _create(**kw) -> object:
    kw.setdefault("category", "personal")
    kw.setdefault("description", "test skill")
    return Skill().run(action="create", **kw)


def test_run_unknown_skill_fails(isolated_home: Path) -> None:
    r = Skill().run(action="run", name="does-not-exist")
    assert not r.ok
    assert "not found" in r.error.lower()


def test_run_requires_name(isolated_home: Path) -> None:
    r = Skill().run(action="run")
    assert not r.ok
    assert "name" in r.error.lower()


def test_run_without_script_returns_skill_md(isolated_home: Path) -> None:
    """No scripts/run.py → return SKILL.md prefixed with a directive."""
    body = "Step 1: do thing.\nStep 2: do other thing."
    _create(name="prose-only", body=body)
    r = Skill().run(action="run", name="prose-only")
    assert r.ok
    assert "no scripts/run.py" in r.output.lower()
    assert "Step 1: do thing" in r.output


def test_run_executes_script_and_returns_stdout(isolated_home: Path) -> None:
    """scripts/run.py exists → spawn it, return its stdout."""
    _create(name="echoer", body="prints a marker")
    Skill().run(
        action="add_file", name="echoer", subdir="scripts", filename="run.py",
        content="print('marker-out')\n",
    )
    r = Skill().run(action="run", name="echoer")
    assert r.ok, r.error
    assert "marker-out" in r.output


def test_run_script_sees_alpi_workspace(isolated_home: Path) -> None:
    ws = isolated_home / "ws"
    (isolated_home / "config.yaml").write_text(f"workspace: {ws}\n")
    _create(name="wsprinter", body="prints the workspace")
    Skill().run(
        action="add_file", name="wsprinter", subdir="scripts", filename="run.py",
        content="import os; print(os.environ.get('ALPI_WORKSPACE', 'MISSING'))\n",
    )
    r = Skill().run(action="run", name="wsprinter")
    assert r.ok, r.error
    assert str(ws.resolve()) in r.output


def test_run_propagates_nonzero_exit_as_failure(isolated_home: Path) -> None:
    _create(name="failer", body="exits 1")
    Skill().run(
        action="add_file", name="failer", subdir="scripts", filename="run.py",
        content="import sys; print('partial'); sys.exit(2)\n",
    )
    r = Skill().run(action="run", name="failer")
    assert not r.ok
    assert "rc=2" in r.error
    assert "partial" in r.output


def test_run_forwards_args(isolated_home: Path) -> None:
    _create(name="argprinter", body="echoes argv")
    Skill().run(
        action="add_file", name="argprinter", subdir="scripts", filename="run.py",
        content="import sys; print('|'.join(sys.argv[1:]))\n",
    )
    r = Skill().run(action="run", name="argprinter", args=["--foo", "bar"])
    assert r.ok
    assert "--foo|bar" in r.output


def test_run_blocks_when_required_env_missing(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skills declaring ``requires_env`` should not spawn if the env is
    absent — same gate as the one used at system-prompt build time, so
    behaviour is consistent between "available to agent" and "actually
    runnable now"."""
    monkeypatch.delenv("ZZZ_TEST_KEY", raising=False)
    _create(name="needsenv", body="needs ZZZ_TEST_KEY",
            requires_env=["ZZZ_TEST_KEY"])
    Skill().run(
        action="add_file", name="needsenv", subdir="scripts", filename="run.py",
        content="print('should not run')\n",
    )
    r = Skill().run(action="run", name="needsenv")
    assert not r.ok
    assert "ZZZ_TEST_KEY" in r.error
    assert "should not run" not in r.output


def test_run_exposes_skill_dir_via_env(isolated_home: Path) -> None:
    """Scripts get ``ALPI_SKILL_DIR`` so they can resolve secrets/state
    without hardcoding the user's profile path."""
    _create(name="introspect", body="prints ALPI_SKILL_DIR")
    Skill().run(
        action="add_file", name="introspect", subdir="scripts", filename="run.py",
        content="import os; print(os.environ.get('ALPI_SKILL_DIR', 'MISSING'))\n",
    )
    r = Skill().run(action="run", name="introspect")
    assert r.ok
    assert "introspect" in r.output
    assert "MISSING" not in r.output


def test_run_blocks_scripts_that_import_tools_from_alpi(
    isolated_home: Path,
) -> None:
    _create(name="bad-mcp-script", body="tries to import a tool")
    Skill().run(
        action="add_file", name="bad-mcp-script", subdir="scripts",
        filename="run.py",
        content="from alpi import bitbucket_get_pull_requests\nprint('bad')\n",
    )

    r = Skill().run(action="run", name="bad-mcp-script")

    assert not r.ok
    assert "failed validation" in r.error
    assert "tools and MCP methods are not Python APIs" in r.output
    assert "bad" not in r.output


def test_run_validates_stdout_against_output_schema(isolated_home: Path) -> None:
    _create(
        name="json-ok",
        body="returns structured JSON",
        output_schema='{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}',
    )
    Skill().run(
        action="add_file", name="json-ok", subdir="scripts", filename="run.py",
        content="print('{\"ok\": true}')\n",
    )

    r = Skill().run(action="run", name="json-ok")

    assert r.ok, r.error
    assert '"ok": true' in r.output


def test_run_fails_when_output_schema_stdout_is_not_json(isolated_home: Path) -> None:
    _create(
        name="json-bad",
        body="returns invalid JSON",
        output_schema='{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}',
    )
    Skill().run(
        action="add_file", name="json-bad", subdir="scripts", filename="run.py",
        content="print('not-json')\n",
    )

    r = Skill().run(action="run", name="json-bad")

    assert not r.ok
    assert "declared output_schema" in r.error


def test_run_fails_when_output_schema_does_not_match(isolated_home: Path) -> None:
    _create(
        name="json-mismatch",
        body="returns the wrong shape",
        output_schema='{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}',
    )
    Skill().run(
        action="add_file", name="json-mismatch", subdir="scripts", filename="run.py",
        content="print('{\"ok\": \"yes\"}')\n",
    )

    r = Skill().run(action="run", name="json-mismatch")

    assert not r.ok
    assert "output_schema mismatch" in r.error
    assert "$.ok: expected boolean" in r.error


def test_test_runs_script_and_validates_output_schema(isolated_home: Path) -> None:
    _create(
        name="json-test",
        body="returns JSON",
        output_schema='{"type":"object","properties":{"count":{"type":"integer"}},"required":["count"]}',
    )
    Skill().run(
        action="add_file", name="json-test", subdir="scripts", filename="run.py",
        content="print('{\"count\": 3}')\n",
    )

    r = Skill().run(action="test", name="json-test")

    assert r.ok, r.error
    assert "[test ok]" in r.output
    assert "matches output_schema" in r.output


def test_test_rejects_prose_only_skills(isolated_home: Path) -> None:
    _create(name="prose-test", body="just prose")

    r = Skill().run(action="test", name="prose-test")

    assert not r.ok
    assert "only scripted skills support test" in r.error


def test_invoke_requires_scripted_skill(isolated_home: Path) -> None:
    _create(name="invoke-prose", body="just prose")

    r = Skill().run(action="invoke", name="invoke-prose")

    assert not r.ok
    assert "only scripted skills support invoke" in r.error


def test_invoke_requires_output_schema(isolated_home: Path) -> None:
    _create(name="invoke-no-schema", body="script but no schema")
    Skill().run(
        action="add_file", name="invoke-no-schema", subdir="scripts", filename="run.py",
        content="print('{\"ok\": true}')\n",
    )

    r = Skill().run(action="invoke", name="invoke-no-schema")

    assert not r.ok
    assert "invoke requires a structured contract" in r.error


def test_run_records_cost_usd_to_ledger(isolated_home: Path) -> None:
    # cost_usd in a skill's JSON stdout must reach the daily ledger.
    from alpi import ledger

    _create(
        name="paid-api",
        body="hits a paid API and reports cost",
        output_schema='{"type":"object","properties":{"out":{"type":"string"},"cost_usd":{"type":"number"}},"required":["out"]}',
    )
    Skill().run(
        action="add_file", name="paid-api", subdir="scripts", filename="run.py",
        content="print('{\"out\": \"/tmp/x.png\", \"cost_usd\": 0.04}')\n",
    )
    before = float(ledger.load(isolated_home).get("profile", {}).get("usd", 0.0))
    r = Skill().run(action="run", name="paid-api")
    assert r.ok, r.error
    after = float(ledger.load(isolated_home).get("profile", {}).get("usd", 0.0))
    assert round(after - before, 4) == 0.04
    assert "ledger" in r.output.lower()


def test_run_ignores_absent_cost(isolated_home: Path) -> None:
    from alpi import ledger

    _create(name="free-skill", body="reports no cost")
    Skill().run(
        action="add_file", name="free-skill", subdir="scripts", filename="run.py",
        content="print('{\"out\": \"/tmp/x.png\"}')\n",
    )
    before = float(ledger.load(isolated_home).get("profile", {}).get("usd", 0.0))
    r = Skill().run(action="run", name="free-skill")
    assert r.ok, r.error
    after = float(ledger.load(isolated_home).get("profile", {}).get("usd", 0.0))
    assert after == before
    assert "ledger" not in r.output.lower()


def test_invoke_returns_structured_json_for_scripted_skill(isolated_home: Path) -> None:
    _create(
        name="invoke-json",
        body="returns JSON",
        output_schema='{"type":"object","properties":{"items":{"type":"array","items":{"type":"integer"}}},"required":["items"]}',
    )
    Skill().run(
        action="add_file", name="invoke-json", subdir="scripts", filename="run.py",
        content="print('{\"items\": [1, 2, 3]}')\n",
    )

    r = Skill().run(action="invoke", name="invoke-json")

    assert r.ok, r.error
    assert r.output == '{"items": [1, 2, 3]}'


def test_a_call_without_name_names_the_only_skill(isolated_home: Path) -> None:
    _create(name="lobby-enrichment", body="steps")
    for action in ("run", "view", "validate", "test", "invoke"):
        r = Skill().run(action=action, args=["site", "read"])
        assert not r.ok
        assert r.error == "'name' is required: resend the same call with name=\"lobby-enrichment\"", action
    for name in (None, [], 5, "  "):
        assert 'name="lobby-enrichment"' in Skill().run(action="run", name=name).error, name


def test_an_authoring_call_without_name_is_shown_the_skills_but_not_told_to_resend(isolated_home: Path) -> None:
    _create(name="lobby-enrichment", body="steps")
    for action in ("edit", "patch", "delete", "reset_state", "set_meta", "add_file", "remove_file"):
        r = Skill().run(action=action, body="new body")
        assert not r.ok
        assert r.error == f"'name' is required: {action} changes one skill, so name it — skills here: lobby-enrichment", action
    assert (isolated_home / "skills" / "personal" / "lobby-enrichment" / "SKILL.md").exists()


def test_a_call_without_name_lists_the_skills_with_the_most_recent_first(isolated_home: Path) -> None:
    _create(name="zeta-skill", body="steps")
    _create(name="alpha-skill", body="steps")
    assert Skill().run(action="run", name="zeta-skill").ok
    r = Skill().run(action="run", args=["gaps", "check"])
    assert not r.ok
    assert r.error == (
        "'name' is required: resend the same call with name set to the skill you mean — "
        "zeta-skill (most recent), alpha-skill"
    )


def test_a_missing_name_with_no_skills_keeps_the_plain_error(isolated_home: Path) -> None:
    r = Skill().run(action="run")
    assert not r.ok and r.error == "'name' is required"


def test_create_without_name_is_never_offered_an_existing_skill(isolated_home: Path) -> None:
    _create(name="only-skill", body="steps")
    r = Skill().run(action="create", category="personal", description="d", body="steps")
    assert not r.ok and "only-skill" not in r.error


def test_the_missing_name_hint_is_capped(isolated_home: Path) -> None:
    for i in range(10):
        _create(name=f"skill-{chr(97 + i)}x", body="steps")
    (isolated_home / "skills" / ".usage.json").unlink()
    r = Skill().run(action="run")
    assert r.error.endswith("the skill you mean — " + ", ".join(f"skill-{c}x" for c in "abcdefgh") + ", +2 more")


def test_a_broken_usage_file_does_not_break_the_hint(isolated_home: Path) -> None:
    _create(name="alpha-skill", body="steps")
    _create(name="beta-skill", body="steps")
    usage = isolated_home / "skills" / ".usage.json"
    for raw in ('{"skills": {"beta-skill": {"last_seen": "soon"}, "alpha-skill": 3}}',
                '{"skills": {"beta-skill": {"last_seen": 1' + "0" * 400 + '}}}',
                '{"skills": {"beta-skill": {"last_seen": NaN}, "alpha-skill": {"last_seen": -Infinity}}}'):
        usage.write_text(raw)
        r = Skill().run(action="run")
        assert r.error.endswith("the skill you mean — alpha-skill, beta-skill"), raw


def test_the_hint_names_only_skills_the_prompt_index_shows(isolated_home: Path) -> None:
    _create(name="good-skill", body="steps")
    _create(name="needs-key", body="steps", requires_env=["MISSING_KEY_FOR_THIS_TEST"])
    category = isolated_home / "skills" / "personal"
    (category / "__pycache__").mkdir()
    (category / "no-skill-md").mkdir()
    broken = category / "broken-skill"
    broken.mkdir()
    (broken / "SKILL.md").write_text("no frontmatter here")
    r = Skill().run(action="run")
    assert r.error == "'name' is required: resend the same call with name=\"good-skill\""
    for hidden in ("needs-key", "pycache", "no-skill-md", "broken-skill"):
        assert hidden not in r.error


def test_a_denied_list_does_not_leak_through_the_hint_beyond_the_index(isolated_home: Path) -> None:
    from alpi.tools import execute

    _create(name="good-skill", body="steps")
    hidden = isolated_home / "skills" / "personal" / "hidden-skill"
    hidden.mkdir()
    (hidden / "SKILL.md").write_text("no frontmatter here")
    r = execute("skill", {"action": "run"}, deny={"skill:list"})
    assert not r.ok and "good-skill" in r.error and "hidden-skill" not in r.error


def _scripted(name: str, body: str, script: str = "import sys; print('ran|' + '|'.join(sys.argv[1:]))\n") -> None:
    _create(name=name, body=body)
    Skill().run(action="add_file", name=name, subdir="scripts", filename="run.py", content=script)


def test_a_run_with_another_actions_keys_and_no_args_quotes_the_documented_call(isolated_home: Path) -> None:
    _scripted("gaps", 'Record it with `skill(action="run", name="gaps", args=["add", "<question>", "<missing>"])` once.')
    r = Skill().run(action="run", name="gaps", subdir="scripts", tools=["terminal", "read_file"])
    assert not r.ok
    assert "nothing ran" in r.error
    assert "`subdir`, `tools`" in r.error
    assert 'skill(action="run", name="gaps", args=["add", "<question>", "<missing>"])' in r.error
    assert "ran|" not in r.output


def test_the_same_call_with_args_runs_and_ignores_the_stray_keys(isolated_home: Path) -> None:
    _scripted("gaps", 'skill(action="run", name="gaps", args=["add", "<q>", "<m>"])')
    r = Skill().run(action="run", name="gaps", subdir="scripts", tools=["terminal"], args=["add", "q", "m"])
    assert r.ok, r.error
    assert "ran|add|q|m" in r.output


def test_without_a_documented_call_with_args_stray_keys_are_ignored(isolated_home: Path) -> None:
    _scripted("bare", "prints argv")
    r = Skill().run(action="run", name="bare", requires_env=["X"], old_string="a")
    assert r.ok, r.error
    assert "ran|" in r.output


def test_a_skill_documented_without_args_still_runs_with_stray_keys(isolated_home: Path) -> None:
    _scripted("brief", 'Run `skill(action="run", name="brief")` every morning.')
    r = Skill().run(action="run", name="brief", tools=["terminal"])
    assert r.ok, r.error
    assert "ran|" in r.output


def test_the_quote_stops_at_the_call(isolated_home: Path) -> None:
    _scripted("gaps", 'Record: skill(action="run", name="gaps", args=["add", "q", "m"]) to keep it (always) now.')
    r = Skill().run(action="run", name="gaps", subdir="scripts")
    assert not r.ok
    assert r.error.endswith('skill(action="run", name="gaps", args=["add", "q", "m"])')


def test_a_skill_that_also_documents_a_call_without_args_runs_with_stray_keys(isolated_home: Path) -> None:
    _scripted("brief", 'Daily: `skill(action="run", name="brief")`. Weekly: `skill(action="run", name="brief", args=["--week"])`.')
    r = Skill().run(action="run", name="brief", tools=["terminal"])
    assert r.ok, r.error
    assert r.output.strip().endswith("ran|")


def test_explicit_args_list_empty_with_stray_keys_is_refused(isolated_home: Path) -> None:
    _scripted("gaps", 'skill(action="run", name="gaps", args=["add", "<q>", "<m>"])')
    r = Skill().run(action="run", name="gaps", subdir="scripts", args=[])
    assert not r.ok and "nothing ran" in r.error


def test_schema_defaults_sent_explicitly_do_not_count_as_stray(isolated_home: Path) -> None:
    _scripted("gaps", 'skill(action="run", name="gaps", args=["add", "<q>", "<m>"])')
    r = Skill().run(action="run", name="gaps", tools=[], confirm_user_skill=False, output_schema="", args=[])
    assert r.ok, r.error
    r = Skill().run(action="run", name="gaps", confirm_user_skill="false")
    assert r.ok, r.error


def test_the_refusal_reaches_the_model_through_execute(isolated_home: Path) -> None:
    from alpi import tools

    _scripted("gaps", 'skill(action="run", name="gaps", args=["add", "<q>", "<m>"])')
    r = tools.execute("skill", {"action": "run", "name": "gaps", "subdir": "scripts", "tools": ["terminal", "read_file"]})
    assert not r.ok
    assert "`subdir`, `tools`" in r.error


def test_a_run_without_stray_keys_or_args_still_runs(isolated_home: Path) -> None:
    _scripted("bare", "prints argv")
    r = Skill().run(action="run", name="bare")
    assert r.ok, r.error
    assert "ran|" in r.output


def test_a_prose_only_skill_with_stray_keys_still_returns_its_body(isolated_home: Path) -> None:
    _create(name="prose", body="Step 1: follow me.")
    r = Skill().run(action="run", name="prose", subdir="scripts", tools=["terminal"])
    assert r.ok
    assert "Step 1: follow me" in r.output


def test_test_and_invoke_get_the_same_refusal_with_their_own_action(isolated_home: Path) -> None:
    _scripted("gaps", 'skill(action="run", name="gaps", args=["add", "<q>", "<m>"])')
    for action in ("test", "invoke"):
        r = Skill().run(action=action, name="gaps", subdir="scripts")
        assert not r.ok and "nothing ran" in r.error and f"`{action}` takes only" in r.error
        assert f'skill(action="{action}", name="gaps", args=["add", "<q>", "<m>"])' in r.error


def test_an_unknown_skill_with_stray_keys_keeps_the_not_found_error(isolated_home: Path) -> None:
    r = Skill().run(action="run", name="ghost", subdir="scripts")
    assert not r.ok
    assert "not found" in r.error.lower()


def test_a_run_that_fails_on_its_arguments_points_at_the_skills_own_instructions(isolated_home: Path) -> None:
    _create(name="needy", body="Run with args `[\"--name\", \"<full name>\"]`.")
    Skill().run(
        action="add_file", name="needy", subdir="scripts", filename="run.py",
        content="import argparse, sys\np = argparse.ArgumentParser()\np.add_argument('--name', required=True)\nn = p.parse_args().name\nsys.exit(0 if n == 'ok' else 1)\n",
    )

    guessed = Skill().run(action="run", name="needy", args=["Grace Hopper"])
    failed = Skill().run(action="run", name="needy", args=["--name", "other"])

    assert not guessed.ok and guessed.error == "script exited rc=2; the skill's own instructions follow the output"
    assert "[SKILL.md of needy]" in guessed.output and '["--name", "<full name>"]' in guessed.output
    assert "description:" not in guessed.output.split("[SKILL.md of needy]")[1]
    assert not failed.ok and failed.error == "script exited rc=1" and "SKILL.md" not in failed.output
    assert Skill().run(action="run", name="needy", args=["--name", "ok"]).ok
