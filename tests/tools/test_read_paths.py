from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from alpi import config
from alpi import tools as tools_mod
from alpi.tools import _paths, _policy, _state

PAGE = "---\ntype: concept\ntitle: A\ntags: []\nupdated_at: 2026-01-01T00:00:00Z\nsources: []\n---\n# A\n\n{}\n"


def _configure(home: Path, read_paths, **tools) -> tuple[Path, Path]:
    shared, private = home / "shared", home / "private"
    for folder, text in ((shared, "open needle"), (private, "hidden needle")):
        (folder / "knowledge" / "concepts").mkdir(parents=True)
        (folder / "knowledge" / "concepts" / "a.md").write_text(PAGE.format(text))
    (home / "out").mkdir()
    (home / "config.yaml").write_text(yaml.safe_dump({
        "workspace": str(shared), "tools": {"read_paths": read_paths, **tools},
    }))
    return shared, private


def _run(tool, /, **args):
    return tools_mod._execute_registered(tool, args)


def test_reads_stay_inside_the_listed_folders(tmp_home_no_env: Path) -> None:
    shared, private = _configure(tmp_home_no_env, ["shared"])
    inside = _run("read_file", path="knowledge/concepts/a.md")
    assert inside.ok and "open needle" in inside.output, inside.error
    page = private / "knowledge" / "concepts" / "a.md"
    for name, args in (
        ("read_file", {"path": str(page)}),
        ("read_file", {"path": "../private/knowledge/concepts/a.md"}),
        ("read_file", {"path": str(private)}),
        ("search", {"pattern": "needle", "path": str(tmp_home_no_env)}),
        ("search", {"pattern": "*.md", "target": "files", "path": str(private)}),
        ("attach_file", {"path": str(page)}),
        ("pdf", {"path": str(page), "name": "copy"}),
        ("edit_file", {"path": str(page), "old_string": "hidden needl", "new_string": "x"}),
        ("knowledge", {"action": "search", "path": str(page)}),
        ("knowledge", {"action": "lint", "path": str(private / "knowledge")}),
        ("knowledge", {"action": "ingest", "source_path": str(page), "apply": False}),
    ):
        result = _run(name, **args)
        assert result.ok is False, (name, args)
        assert "tools.read_paths" in result.error, (name, result.error)
        assert "hidden" not in result.output + result.error, name
    assert str(shared.resolve()) in _run("read_file", path=str(page)).error


def test_a_symlink_out_of_a_listed_folder_does_not_escape(tmp_home_no_env: Path) -> None:
    shared, private = _configure(tmp_home_no_env, ["shared"])
    (shared / "link").symlink_to(private)
    (shared / "a-link.md").symlink_to(private / "knowledge" / "concepts" / "a.md")
    assert _run("read_file", path="link/knowledge/concepts/a.md").ok is False
    listing = _run("read_file", path=str(shared))
    assert listing.ok and listing.output.splitlines()[1:] == ["knowledge/"]
    for args in ({"pattern": "needle"}, {"pattern": "*.md", "target": "files"}):
        found = _run("search", path=str(shared), **args)
        assert found.ok and "a-link.md" not in found.output and "hidden" not in found.output
    assert "open needle" in _run("search", pattern="needle", path=str(shared)).output


def test_a_missing_file_does_not_name_what_is_outside(tmp_home_no_env: Path) -> None:
    _configure(tmp_home_no_env, ["shared/priv"])
    (tmp_home_no_env / "shared" / "private-notes").mkdir()
    result = _run("read_file", path="priv")
    assert result.ok is False and "private-notes" not in result.error


def test_the_default_base_is_checked_too(tmp_home_no_env: Path) -> None:
    _configure(tmp_home_no_env, ["out"])
    for args in ({"action": "search", "query": "needle"}, {"action": "index"}, {"action": "lint"}):
        result = _run("knowledge", **args)
        assert result.ok is False and "tools.read_paths" in result.error, args


def test_a_file_attached_to_the_turn_is_readable(tmp_home_no_env: Path) -> None:
    _, private = _configure(tmp_home_no_env, ["shared"])
    page = private / "knowledge" / "concepts" / "a.md"
    token = _state._turn_attachments.set([{"path": str(page), "name": "a.md"}])
    try:
        assert "hidden needle" in _run("read_file", path=str(page)).output
    finally:
        _state._turn_attachments.reset(token)
    assert _run("read_file", path=str(page)).ok is False


def test_an_edit_of_the_config_applies_to_the_next_read(tmp_home_no_env: Path) -> None:
    _, private = _configure(tmp_home_no_env, [])
    page = str(private / "knowledge" / "concepts" / "a.md")
    assert _run("read_file", path=page).ok
    cfg = config.load(tmp_home_no_env)
    cfg.tools.read_paths = ["shared"]
    config.save(cfg)
    assert _run("read_file", path=page).ok is False
    assert _paths.is_read_denied(page)
    cfg.tools.read_paths = []
    config.save(cfg)
    assert _run("read_file", path=page).ok
    assert "read_paths" not in (yaml.safe_load((tmp_home_no_env / "config.yaml").read_text()).get("tools") or {})


@pytest.mark.parametrize("bad", [None, "", {"out": True}, [None], ["shared", ""], 5])
def test_an_invalid_setting_refuses_every_read_and_survives_a_save(tmp_home_no_env: Path, bad) -> None:
    shared, _ = _configure(tmp_home_no_env, bad)
    result = _run("read_file", path=str(shared / "knowledge" / "concepts" / "a.md"))
    assert result.ok is False and "tools.read_paths in config.yaml is invalid" in result.error
    cfg = config.load(tmp_home_no_env)
    assert "skill:create" in _policy.profile_denies(cfg)
    cfg.model = "openai/gpt-4o"
    config.save(cfg)
    assert config.load(tmp_home_no_env).tools.read_paths is None


def test_an_entry_that_cannot_be_resolved_or_a_broken_config_refuses_reads(tmp_home_no_env: Path) -> None:
    shared, _ = _configure(tmp_home_no_env, ["~nosuchuser-alpi/x"])
    page = str(shared / "knowledge" / "concepts" / "a.md")
    assert "cannot be resolved" in _run("read_file", path=page).error
    (tmp_home_no_env / "config.yaml").write_text("tools: [unclosed\n")
    assert _run("read_file", path=page).ok is False
    assert _paths.is_read_denied(page)


def test_read_and_write_limits_are_independent(tmp_home_no_env: Path) -> None:
    shared, private = _configure(tmp_home_no_env, ["shared", "out"], write_paths=["out"])
    assert _run("write_file", path=str(tmp_home_no_env / "out" / "a.md"), content="x").ok
    assert _run("read_file", path=str(tmp_home_no_env / "out" / "a.md")).ok
    assert "tools.write_paths" in _run("write_file", path=str(shared / "a.md"), content="x").error
    assert "tools.read_paths" in _run("read_file", path=str(private / "knowledge")).error


def test_read_paths_denies_skill_authoring_but_not_running(tmp_home_no_env: Path) -> None:
    _configure(tmp_home_no_env, ["shared"])
    denies = _policy.profile_denies(config.load(tmp_home_no_env))
    assert "skill:create" in denies and "skill:run" not in denies
    refused = tools_mod._execute_registered(
        "skill", {"action": "create", "name": "peek", "category": "miscellaneous", "description": "d", "body": "b"}, deny=denies,
    )
    assert refused.ok is False and "tools.read_paths" in refused.error


class _Stub:
    name, dim = "stub", 4

    def embed(self, texts):
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


def test_a_looped_link_beside_a_missing_file_does_not_break_the_tool(tmp_home_no_env: Path) -> None:
    shared, _ = _configure(tmp_home_no_env, [])
    (shared / "notes-loop.md").symlink_to(shared / "notes-loop.md")
    (shared / "notes-real.md").write_text("x")
    for tool, args in (
        ("read_file", {"path": "notes"}),
        ("search", {"pattern": "x", "path": "notes"}),
        ("edit_file", {"path": "notes", "old_string": "a", "new_string": "b"}),
        ("delete_file", {"path": "notes"}),
    ):
        result = _run(tool, **args)
        assert result.ok is False and "notes-real.md" in result.error, (tool, result.error)


def test_names_outside_do_not_use_up_the_hints(tmp_home_no_env: Path) -> None:
    shared, private = _configure(tmp_home_no_env, ["shared"])
    for i in range(6):
        (shared / f"plan-{i}.md").symlink_to(private)
    (shared / "plan-ours.md").write_text("x")
    error = _run("read_file", path="plan").error
    assert "plan-ours.md" in error and "plan-0.md" not in error


def test_an_index_built_elsewhere_does_not_name_the_folder(tmp_home_no_env: Path, monkeypatch) -> None:
    from alpi.core import embed as embed_mod

    monkeypatch.setattr(embed_mod, "_DEFAULT", _Stub())
    _, private = _configure(tmp_home_no_env, [])
    base = private / "knowledge"
    assert _run("knowledge", action="index", path=str(base), force=True).ok
    unlimited = _run("knowledge", action="search", query="needle")
    assert str(base.resolve()) in unlimited.output
    cfg = config.load(tmp_home_no_env)
    cfg.tools.read_paths = ["shared"]
    config.save(cfg)
    for args in ({"action": "search", "query": "needle"}, {"action": "index"}):
        result = _run("knowledge", **args)
        said = result.output + (result.error or "")
        assert "another folder" in said and str(base.resolve()) not in said, said


def test_knowledge_search_works_inside_the_folders(tmp_home_no_env: Path, monkeypatch) -> None:
    from alpi.core import embed as embed_mod

    monkeypatch.setattr(embed_mod, "_DEFAULT", _Stub())
    _configure(tmp_home_no_env, ["shared"])
    assert _run("knowledge", action="index").ok
    found = _run("knowledge", action="search", query="needle")
    assert found.ok and json.loads(found.output)["results"], found.error
