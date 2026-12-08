import sys
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from alpi import tool_switches
from alpi.tools import skill as skill_mod


def _skill(home: Path, name: str = "greet") -> Path:
    folder = home / "skills" / "personal" / name
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Greets the owner.\ncategory: personal\n---\n\n## When to use\nAlways.\n")
    (folder / "scripts" / "run.py").write_text("print('hello')\n")
    return folder


def test_a_disabled_skill_leaves_the_index_and_reports_why(tmp_home: Path) -> None:
    _skill(tmp_home)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\nskills:\n  disabled: [greet]\n")
    cfg_raw = skill_mod._load_cfg_raw(tmp_home)
    meta = skill_mod._frontmatter(tmp_home / "skills" / "personal" / "greet" / "SKILL.md")

    assert skill_mod.skill_eligibility(meta, cfg_raw=cfg_raw, folder="greet") == (False, [skill_mod.SKILL_OFF])
    assert skill_mod.skill_status(meta, cfg_raw=cfg_raw, folder="greet") == ("inactive", skill_mod.SKILL_OFF)
    assert "greet" not in (skill_mod.skills_index_block(tmp_home, cfg_raw=cfg_raw) or "")
    assert skill_mod.skill_eligibility(meta, cfg_raw={}, folder="greet")[0] is True


def test_the_switch_edits_only_skills_disabled_and_survives_a_config_save(tmp_home: Path) -> None:
    from alpi import config as cfg_mod

    _skill(tmp_home)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\ntools:\n  deny: [browser]\n")

    assert tool_switches.set_skill_disabled(tmp_home, "greet", True) == ["greet"]
    cfg_mod.save(cfg_mod.load(tmp_home))
    saved = yaml.safe_load((tmp_home / "config.yaml").read_text())
    assert saved["skills"] == {"disabled": ["greet"]} and saved["tools"]["deny"] == ["browser"]

    assert tool_switches.set_skill_disabled(tmp_home, "greet", False) == []
    assert "skills" not in yaml.safe_load((tmp_home / "config.yaml").read_text())
    with pytest.raises(tool_switches.SwitchRefused, match="not a skill"):
        tool_switches.set_skill_disabled(tmp_home, "nosuch", True)
    assert tool_switches.set_skill_disabled(tmp_home, "nosuch", False) == []
    with pytest.raises(tool_switches.SwitchRefused):
        tool_switches.set_skill_disabled(tmp_home, "../x", True)


def test_a_script_job_of_a_disabled_skill_is_refused(tmp_home: Path) -> None:
    from alpi.scheduler import run as run_mod

    folder = _skill(tmp_home)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\nskills:\n  disabled: [greet]\n")
    job = {"id": "j", "no_agent": True, "prompt": f"{sys.executable} {folder / 'scripts' / 'run.py'}"}

    outcome = run_mod._run_script_only(job, tmp_home, 30)

    assert outcome.ok is False and "skill greet is turned off" in outcome.message


def test_jobs_that_name_the_skill_are_counted(tmp_home: Path) -> None:
    from alpi.scheduler import jobs_store

    _skill(tmp_home)
    jobs_store.update(tmp_home, lambda jobs: [{"id": "a", "prompt": "Run the greet skill"}, {"id": "b", "prompt": "greeting card"}])
    assert tool_switches.jobs_using_skill(tmp_home, "greet") == 1


def test_the_cli_lists_switches_and_asks_when_jobs_use_the_skill(tmp_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.cli import main
    from alpi.scheduler import jobs_store

    _skill(tmp_home)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\n")
    jobs_store.update(tmp_home, lambda jobs: [{"id": "a", "prompt": "Run the greet skill"}])
    runner = CliRunner()

    assert runner.invoke(main, ["skills", "set", "greet", "off"], input="n\n").exit_code != 0
    assert runner.invoke(main, ["skills", "set", "greet", "off", "--yes"]).exit_code == 0
    assert "greet" in runner.invoke(main, ["skills", "list"]).output.split("off")[0]
    monkeypatch.setenv("ALPI_AGENT_SHELL", "1")
    assert runner.invoke(main, ["skills", "set", "greet", "on"]).exit_code == 1
    assert yaml.safe_load((tmp_home / "config.yaml").read_text())["skills"]["disabled"] == ["greet"]


def test_renaming_an_off_skill_does_not_turn_it_back_on(tmp_home: Path) -> None:
    from alpi import tools

    _skill(tmp_home)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\nskills:\n  disabled: [greet]\n")
    renamed = tools.execute("skill", {"action": "set_meta", "name": "greet", "fields": {"name": "greet-x"}, "confirm_user_skill": True})
    folder_md = (tmp_home / "skills" / "personal" / "greet" / "SKILL.md").read_text()

    result = tools.execute("skill", {"action": "run", "name": "greet"})
    listing = tools.execute("skill", {"action": "list"}).output

    assert renamed.ok and "greet-x" in folder_md
    assert not result.ok and "turned off by the owner" in (result.error or "")
    assert "greet-x" not in (skill_mod.skills_index_block(tmp_home) or "")
    assert "[off:" in listing


def test_the_curator_never_archives_an_off_skill(tmp_home: Path) -> None:
    import os
    import time

    from alpi import curator

    folder = _skill(tmp_home)
    old = time.time() - 400 * 86400
    os.utime(folder / "SKILL.md", (old, old))
    (tmp_home / "config.yaml").write_text("model: openrouter/x\nskills:\n  disabled: [greet]\n")

    report = curator.review(tmp_home)

    assert all(entry["name"] != "greet" for entry in report.get("stale", []) + report.get("cold", []))



def test_the_keyword_hint_never_suggests_an_off_skill(tmp_home: Path) -> None:
    folder = _skill(tmp_home)
    text = (folder / "SKILL.md").read_text().replace("category: personal\n", "category: personal\nkeywords: [hello]\n")
    (folder / "SKILL.md").write_text(text)
    (tmp_home / "config.yaml").write_text("model: openrouter/x\n")
    assert "greet" in skill_mod.keyword_match_hint(tmp_home, "say hello")

    (tmp_home / "config.yaml").write_text("model: openrouter/x\nskills:\n  disabled: [greet]\n")
    assert skill_mod.keyword_match_hint(tmp_home, "say hello") == ""


def test_a_saved_curator_report_does_not_archive_a_skill_turned_off_since(tmp_home: Path) -> None:
    import os
    import time

    from alpi import curator, curator_apply

    folder = _skill(tmp_home)
    old = time.time() - 400 * 86400
    os.utime(folder / "SKILL.md", (old, old))
    (tmp_home / "config.yaml").write_text("model: openrouter/x\n")
    report = curator.review(tmp_home)
    assert any(entry["name"] == "greet" for entry in report.get("cold", []) + report.get("stale", []))

    tool_switches.set_skill_disabled(tmp_home, "greet", True)
    results = curator_apply.apply_report(tmp_home, report)

    assert folder.is_dir()
    assert any(r.get("reason") == "off" for r in (results if isinstance(results, list) else results.get("results", [])))
