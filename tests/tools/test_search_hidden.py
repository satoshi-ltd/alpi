from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from alpi.tools import search
from alpi.tools.search import Search


@pytest.fixture(params=["rg", "stdlib"])
def backend(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    if request.param == "rg" and shutil.which("rg") is None:
        pytest.skip("ripgrep is not installed")
    monkeypatch.setattr(search, "_can_use_local_rg", lambda: request.param == "rg")
    return request.param


@pytest.fixture
def repo(tmp_home_no_env: Path) -> Path:
    root = tmp_home_no_env / "repo"
    files = {
        ".git/HEAD": "ref: refs/heads/main NODE\n",
        ".git/objects/aa/blob": "NODE\n",
        ".github/workflows/release.yml": "name: release\nenv:\n  NODE: 22\njobs: {}\n",
        ".eslintrc.json": '{"NODE": true}\n',
        "node_modules/pkg/index.js": "NODE\n",
        "src/app.js": "const a = 1;\nconst NODE = 2;\nconst c = 3;\n",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


def _rel(output: str, root: Path) -> list[str]:
    return [line.replace(str(root), "").lstrip("./") for line in output.splitlines()]


def test_listing_everything_skips_the_inside_of_git_and_shows_hidden_files(repo: Path, backend: str) -> None:
    listed = _rel(Search().run(pattern="*", path=str(repo), target="files").output, repo)

    assert listed == ["eslintrc.json", "github/workflows/release.yml", "src/app.js"]


def test_content_search_reads_hidden_files_and_still_skips_git(repo: Path, backend: str) -> None:
    found = _rel(Search().run(pattern="NODE", path=str(repo)).output, repo)

    assert sorted(line.split(":")[0] for line in found) == [
        "eslintrc.json", "github/workflows/release.yml", "src/app.js",
    ]


def test_noise_and_git_are_listed_only_on_request(repo: Path, backend: str) -> None:
    listed = _rel(Search().run(pattern="*", path=str(repo), target="files", include_noise=True).output, repo)

    assert "git/HEAD" in listed and "node_modules/pkg/index.js" in listed


def test_context_lines_come_with_each_match(repo: Path, backend: str) -> None:
    found = _rel(Search().run(pattern="NODE = 2", path=str(repo), context=1).output, repo)

    assert found == ["src/app.js-1-const a = 1;", "src/app.js:2:const NODE = 2;", "src/app.js-3-const c = 3;"]


def test_files_only_lists_each_file_once_with_its_count(repo: Path, backend: str) -> None:
    (repo / "src" / "app.js").write_text("NODE\nNODE\nx\n")

    found = _rel(Search().run(pattern="NODE", path=str(repo), files_only=True).output, repo)

    assert sorted(found) == ["eslintrc.json:1", "github/workflows/release.yml:1", "src/app.js:2"]


def test_a_cut_result_says_how_many_were_left_out(repo: Path, backend: str) -> None:
    for n in range(7):
        (repo / "src" / f"m{n}.js").write_text("NODE\nNODE\n")

    files = Search().run(pattern="*.js", path=str(repo), target="files", limit=3).output.splitlines()
    lines = Search().run(pattern="NODE", path=str(repo), limit=4).output.splitlines()
    names = Search().run(pattern="NODE", path=str(repo), files_only=True, limit=2).output.splitlines()
    whole = Search().run(pattern="NODE", path=str(repo), limit=17).output.splitlines()

    assert len(files) == 4 and files[-1] == "[5 more files not shown: narrow the pattern or raise limit]"
    assert len(lines) == 5 and lines[-1] == "[13 more matches not shown: narrow the pattern or raise limit]"
    assert len(names) == 3 and names[-1] == "[8 more files not shown: narrow the pattern or raise limit]"
    assert len(whole) == 17 and not whole[-1].startswith("[")


def test_a_denied_file_stays_out_of_every_mode(repo: Path, backend: str) -> None:
    (repo.parent / ".env").write_text("NODE=secret\n")

    for extra in ({}, {"files_only": True}, {"context": 1}):
        assert ".env" not in Search().run(pattern="NODE", path=str(repo.parent), **extra).output
    assert ".env" not in Search().run(pattern="*", path=str(repo.parent), target="files").output


def test_the_schema_offers_context_and_files_only() -> None:
    properties = Search.parameters["properties"]

    assert properties["context"]["type"] == "integer" and properties["files_only"]["type"] == "boolean"


def test_a_pattern_that_looks_like_an_option_is_searched_for_and_runs_nothing(repo: Path, backend: str) -> None:
    marker = repo / "ran"
    hook = repo / "hook.sh"
    hook.write_text(f"#!/bin/sh\ntouch {marker}\ncat \"$1\"\n")
    hook.chmod(0o755)
    (repo / "src" / "flags.txt").write_text(f"use --pre={hook} here\n")

    for extra in ({}, {"files_only": True}, {"limit": 1}):
        result = Search().run(pattern=f"--pre={hook}", path=str(repo), **extra)
        assert result.ok and "flags.txt" in result.output, result.error

    assert not marker.exists()


def test_a_folder_that_cannot_be_read_does_not_cost_the_other_matches(repo: Path) -> None:
    if shutil.which("rg") is None:
        pytest.skip("ripgrep is not installed")
    locked = repo / ".private"
    locked.mkdir()
    (locked / "x.js").write_text("NODE\n")
    locked.chmod(0o000)
    try:
        content = Search().run(pattern="NODE", path=str(repo))
        files = Search().run(pattern="*.js", path=str(repo), target="files")
    finally:
        locked.chmod(0o755)

    assert content.ok and "src/app.js:2:" in content.output and "[some paths could not be read:" in content.output
    assert files.ok and "src/app.js" in files.output


def test_from_the_home_folder_hidden_entries_stay_out(repo: Path, backend: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search.Path, "home", classmethod(lambda _cls: repo))

    found = _rel(Search().run(pattern="NODE", path=str(repo)).output, repo)
    named = _rel(Search().run(pattern=".eslintrc*", path=str(repo), target="files").output, repo)
    inside = _rel(Search().run(pattern="NODE", path=str(repo / ".github")).output, repo / ".github")

    assert [line.split(":")[0] for line in found] == ["src/app.js"]
    assert named == ["eslintrc.json"]
    assert [line.split(":")[0] for line in inside] == ["workflows/release.yml"]


def test_an_exclusion_does_not_hide_a_file_that_differs_only_in_case(repo: Path, backend: str) -> None:
    (repo / "pkg").mkdir()
    (repo / "pkg" / "BUILD").write_text("rule\n")
    (repo / "build").mkdir()
    (repo / "build" / "out.js").write_text("x\n")

    listed = _rel(Search().run(pattern="*", path=str(repo), target="files").output, repo)

    assert "pkg/BUILD" in listed and "build/out.js" not in listed


def test_a_cut_result_carries_no_context_of_a_match_it_does_not_show(repo: Path, backend: str) -> None:
    (repo / "src" / "app.js").write_text("above\nNODE one\nbelow\n")
    (repo / "src" / "later.js").write_text("above\nNODE two\nbelow\n")

    lines = Search().run(pattern="NODE", path=str(repo / "src"), context=1, limit=1).output.splitlines()

    assert len(lines) == 4 and lines[3] == "[1 more matches not shown: narrow the pattern or raise limit]"
    assert len({line.split(".js")[0] for line in lines[:3]}) == 1


def test_a_cut_result_still_says_so_when_the_count_fails(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("rg") is None:
        pytest.skip("ripgrep is not installed")
    monkeypatch.setattr(search, "_rg_counts", lambda *_a: None)
    (repo / "src" / "app.js").write_text("NODE\nNODE\n")

    lines = Search().run(pattern="NODE", path=str(repo / "src"), limit=1).output.splitlines()

    assert lines[-1] == "[more matches may exist: the count failed]"


def test_file_patterns_keep_ripgrep_glob_meaning_and_fold_case(repo: Path) -> None:
    if shutil.which("rg") is None:
        pytest.skip("ripgrep is not installed")
    for rel in ("src/a.ts", "src/deep/b.TS", "c.tsx", "target/gen.ts"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("x\n")
    (repo / ".gitignore").write_text("target/\n")
    (repo / ".git" / "info").mkdir()

    def _files(pattern: str) -> list[str]:
        return _rel(Search().run(pattern=pattern, path=str(repo), target="files").output, repo)

    assert _files("src/**/*.ts") == ["src/a.ts", "src/deep/b.TS"]
    assert _files("*.{ts,tsx}") == ["c.tsx", "src/a.ts", "src/deep/b.TS"]
    assert _files(".github/workflows/*.yml") == ["github/workflows/release.yml"]
    assert _files("src/*.ts") == ["src/a.ts"]
    assert _files("*.TS") == ["src/deep/b.TS"]
    assert search._any_case("a[b-d]*.Py") == "[aA][b-d]*.[pP][yY]"


def test_a_path_that_does_not_exist_is_an_error_not_an_empty_result(repo: Path, backend: str) -> None:
    for extra in ({}, {"files_only": True}):
        result = Search().run(pattern="NODE", path=str(repo / "srcc"), **extra)
        assert not result.ok and "does not exist" in result.error
