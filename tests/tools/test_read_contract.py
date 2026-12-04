from __future__ import annotations

from pathlib import Path

from alpi.tools.read_file import ReadFile


def _file(home: Path, lines: int) -> Path:
    path = home / "notes.txt"
    path.write_text("".join(f"line {n}\n" for n in range(1, lines + 1)))
    return path


def test_offset_is_the_number_printed_beside_the_line(tmp_home_no_env: Path) -> None:
    path = _file(tmp_home_no_env, 10)

    out = ReadFile().run(path=str(path), offset=4, limit=2).output.splitlines()

    assert out == ["     4\tline 4", "     5\tline 5", "[lines 4–5 of 10; continue with offset=6]"]
    assert ReadFile().run(path=str(path), offset=6, limit=1).output.splitlines()[0] == "     6\tline 6"


def test_zero_and_one_both_start_at_the_top(tmp_home_no_env: Path) -> None:
    path = _file(tmp_home_no_env, 3)

    assert ReadFile().run(path=str(path), offset=0).output == ReadFile().run(path=str(path), offset=1).output
    assert ReadFile().run(path=str(path)).output.splitlines() == ["     1\tline 1", "     2\tline 2", "     3\tline 3"]


def test_a_partial_read_says_where_it_stands_and_a_whole_one_does_not(tmp_home_no_env: Path) -> None:
    path = _file(tmp_home_no_env, 10)

    head = ReadFile().run(path=str(path), limit=3).output.splitlines()
    tail = ReadFile().run(path=str(path), offset=9).output.splitlines()
    past = ReadFile().run(path=str(path), offset=40)

    assert head[-1] == "[lines 1–3 of 10; continue with offset=4]"
    assert tail == ["     9\tline 9", "    10\tline 10", "[lines 9–10 of 10]"]
    assert past.ok and past.output == "[no lines from 40: the file has 10]"


def test_a_folder_returns_its_listing(tmp_home_no_env: Path) -> None:
    folder = tmp_home_no_env / "project"
    (folder / "src").mkdir(parents=True)
    (folder / "README.md").write_text("x")
    (folder / "app.py").write_text("x")
    (folder / ".env").write_text("TOKEN=1")

    result = ReadFile().run(path=str(folder))

    assert result.ok
    assert result.output.splitlines() == [f"{folder} is a folder:", "src/", "app.py", "README.md"]


def test_a_long_listing_is_cut_and_says_so(tmp_home_no_env: Path) -> None:
    folder = tmp_home_no_env / "many"
    folder.mkdir()
    for n in range(205):
        (folder / f"f{n:03}.txt").write_text("x")

    lines = ReadFile().run(path=str(folder)).output.splitlines()

    assert len(lines) == 202
    assert lines[-1] == "[about 5 more not shown: search(target='files', pattern='*', path=...) lists them, subfolders included]"


def test_a_read_too_long_for_one_result_stops_at_a_whole_line_and_still_says_where(tmp_home_no_env: Path) -> None:
    from alpi.tools import _budget

    path = tmp_home_no_env / "big.txt"
    path.write_text("".join("x" * 80 + "\n" for _ in range(3000)))

    output = ReadFile().run(path=str(path)).output
    lines = output.splitlines()
    shown = len(lines) - 1

    assert len(output) <= 100_000 and _budget.apply("read_file", output) == output
    assert 1000 < shown < 2000 and lines[-2].endswith("x" * 80)
    assert lines[-1] == f"[lines 1–{shown} of 3000; continue with offset={shown + 1}]"


def test_line_numbers_count_newlines_only(tmp_home_no_env: Path) -> None:
    path = tmp_home_no_env / "page.txt"
    path.write_text("one\x0ctwo\r\nthree\u2028four\nlast")

    assert ReadFile().run(path=str(path)).output.split("\n")[:2] == ["     1\tone\x0ctwo", "     2\tthree\u2028four"]
    assert ReadFile().run(path=str(path), offset=3).output == "     3\tlast\n[lines 3–3 of 3]"


def test_a_limit_of_zero_is_one_line_not_the_default(tmp_home_no_env: Path) -> None:
    path = _file(tmp_home_no_env, 5)

    assert ReadFile().run(path=str(path), limit=0).output.splitlines() == [
        "     1\tline 1", "[lines 1–1 of 5; continue with offset=2]",
    ]


def test_a_broken_entry_does_not_cost_the_listing(tmp_home_no_env: Path) -> None:
    folder = tmp_home_no_env / "odd"
    folder.mkdir()
    (folder / "ok.txt").write_text("x")
    (folder / "loop").symlink_to(folder / "loop")

    result = ReadFile().run(path=str(folder))

    assert result.ok and result.output.splitlines() == [f"{folder} is a folder:", "loop", "ok.txt"]


def test_a_listing_of_the_profile_home_hides_its_private_areas(tmp_home_no_env: Path) -> None:
    for name in ("secrets", "memories", "skills"):
        (tmp_home_no_env / name).mkdir(exist_ok=True)
    (tmp_home_no_env / ".env").write_text("TOKEN=1")

    listed = ReadFile().run(path=str(tmp_home_no_env)).output.splitlines()

    assert "skills/" in listed and "secrets/" not in listed and ".env" not in listed
