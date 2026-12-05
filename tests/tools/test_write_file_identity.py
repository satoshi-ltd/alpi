from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from alpi.tools.write_file import WriteFile

posix = pytest.mark.skipif(os.name != "posix", reason="POSIX modes")


@posix
@pytest.mark.parametrize("mode", [0o755, 0o600, 0o640])
def test_overwriting_keeps_the_mode_of_the_file(tmp_home_no_env: Path, mode: int) -> None:
    target = tmp_home_no_env / "run.sh"
    target.write_text("#!/bin/sh\necho one\n")
    target.chmod(mode)

    result = WriteFile().run(path=str(target), content="#!/bin/sh\necho two\n")

    assert result.ok, result.error
    assert target.read_text() == "#!/bin/sh\necho two\n" and stat.S_IMODE(target.stat().st_mode) == mode
    assert [p.name for p in tmp_home_no_env.iterdir() if p.name.endswith(".tmp")] == []


@posix
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes anywhere")
def test_a_read_only_file_is_refused_and_left_as_it_was(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "locked.txt"
    target.write_text("keep")
    target.chmod(0o444)

    result = WriteFile().run(path=str(target), content="replaced")

    assert not result.ok and "read-only" in result.error
    assert target.read_text() == "keep" and stat.S_IMODE(target.stat().st_mode) == 0o444


def test_a_file_that_is_not_text_can_be_overwritten(tmp_home_no_env: Path) -> None:
    target = tmp_home_no_env / "data.bin"
    target.write_bytes(b"\xff\xfe\x00binary")

    result = WriteFile().run(path=str(target), content="now text\n")

    assert result.ok, result.error
    assert target.read_bytes() == b"now text\n"


def test_failures_come_back_as_results_not_exceptions(tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_home_no_env / "a-folder"
    folder.mkdir()
    assert "Not a regular file" in WriteFile().run(path=str(folder), content="x").error

    lone = WriteFile().run(path=str(tmp_home_no_env / "odd.txt"), content="bad \ud800 text")
    assert not lone.ok and "not valid text" in lone.error and not (tmp_home_no_env / "odd.txt").exists()

    def refuse(*_args, **_kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    fresh = WriteFile().run(path=str(tmp_home_no_env / "new.txt"), content="x")
    assert not fresh.ok and "No space left" in fresh.error
    assert [p.name for p in tmp_home_no_env.iterdir() if p.name.endswith(".tmp")] == []
    existing = tmp_home_no_env / "old.txt"
    existing.write_text("old")
    again = WriteFile().run(path=str(existing), content="new")
    assert not again.ok and "No space left" in again.error and existing.read_text() == "old"


@posix
def test_a_file_with_another_hard_link_is_written_in_place(tmp_home_no_env: Path) -> None:
    target, other = tmp_home_no_env / "a.txt", tmp_home_no_env / "b.txt"
    target.write_text("one")
    os.link(target, other)

    assert WriteFile().run(path=str(target), content="two").ok

    assert other.read_text() == "two" and target.stat().st_ino == other.stat().st_ino


@posix
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes anywhere")
def test_a_file_in_a_folder_that_takes_no_new_entry_is_written_in_place_with_its_mode(tmp_home_no_env: Path) -> None:
    folder = tmp_home_no_env / "sealed"
    folder.mkdir()
    target = folder / "conf.ini"
    target.write_text("a=1\n")
    target.chmod(0o640)
    inode = target.stat().st_ino
    folder.chmod(0o555)
    try:
        result = WriteFile().run(path=str(target), content="a=2\n")
    finally:
        folder.chmod(0o755)

    assert result.ok, result.error
    assert target.read_text() == "a=2\n" and target.stat().st_ino == inode and stat.S_IMODE(target.stat().st_mode) == 0o640


def test_a_failed_in_place_write_says_the_file_may_be_cut(tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.tools import edit_file

    target = tmp_home_no_env / "big.txt"
    target.write_text("whole")
    monkeypatch.setattr(edit_file, "_replaced", lambda *_a: False)
    monkeypatch.setattr(Path, "write_bytes", lambda self, data: (_ for _ in ()).throw(OSError(28, "No space left on device")))

    result = WriteFile().run(path=str(target), content="new")

    assert not result.ok and "No space left" in result.error and "may now be empty or incomplete" in result.error


def test_overwriting_a_file_that_is_not_text_is_recorded_as_a_write(tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.tools import _mutations

    seen: list = []
    monkeypatch.setattr(_mutations, "record_mutation", seen.append)
    target = tmp_home_no_env / "data.bin"
    target.write_bytes(b"\xff\xfe")

    assert WriteFile().run(path=str(target), content="text").ok
    assert WriteFile().run(path=str(tmp_home_no_env / "fresh.txt"), content="text").ok

    assert [record.op for record in seen] == ["write", "create"]


@posix
def test_a_fenced_profile_cannot_write_through_a_hard_link(tmp_home_no_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alpi.tools import _paths

    target, outside = tmp_home_no_env / "in.txt", tmp_home_no_env / "outside.txt"
    outside.write_text("theirs")
    os.link(outside, target)
    monkeypatch.setattr(_paths, "private_areas_fenced", lambda: True)

    result = WriteFile().run(path=str(target), content="mine")

    assert not result.ok and "another hard link" in result.error and outside.read_text() == "theirs"
