from __future__ import annotations

from pathlib import Path

import pytest

from alpi.tools.edit_file import EditFile


def _edit(path: Path, old: str, new: str):
    return EditFile().run(path=str(path), old_string=old, new_string=new)


@pytest.mark.parametrize("name, text, old, new", [
    ("tsconfig.json", '{\n  // strict on\n  "strict": false\n}\n', '"strict": false', '"strict": true'),
    ("values.yaml", "replicas: {{ .Values.replicas }}\nimage: a\n  tag: b\n", "image: a", "image: c"),
    ("merge.py", "<<<<<<< HEAD\nx = 1\n=======\nx = 2\n>>>>>>> other\ny = 3\n", "y = 3", "y = 4"),
])
def test_a_file_that_did_not_parse_before_can_still_be_edited(tmp_home_no_env: Path, name, text, old, new) -> None:
    path = tmp_home_no_env / name
    path.write_text(text)

    result = _edit(path, old, new)

    assert result.ok, result.error
    assert path.read_text() == text.replace(old, new)


def test_an_edit_that_breaks_a_parsing_file_is_still_refused(tmp_home_no_env: Path) -> None:
    path = tmp_home_no_env / "ok.json"
    path.write_text('{"a": 1}\n')

    result = _edit(path, '"a": 1', '"a": 1,')

    assert not result.ok and "would make ok.json unparseable" in result.error
    assert path.read_text() == '{"a": 1}\n'


def test_a_broken_file_can_be_repaired_and_one_left_broken_says_so(tmp_home_no_env: Path) -> None:
    path = tmp_home_no_env / "bad.json"
    path.write_text('{"a": 1,, "b": 2,}\n')

    half = _edit(path, '"a": 1,,', '"a": 1,')
    whole = _edit(path, '"b": 2,}', '"b": 2}')

    assert half.ok and "(it still does not parse: JSON parse error" in half.output
    assert whole.ok and whole.output == f"Edited {path}"
    assert path.read_text() == '{"a": 1, "b": 2}\n'


def test_a_missed_old_string_names_the_closest_line_and_keeps_its_error(tmp_home_no_env: Path) -> None:
    path = tmp_home_no_env / "app.py"
    original = "def run():\n\tretries = 3\n    timeout_seconds = 30\n"
    path.write_text(original)

    spaced = _edit(path, "    retries = 3", "    retries = 5")
    near = _edit(path, "    timeout_second = 30", "    timeout_seconds = 45")
    later = _edit(path, "def run():\n\tretries = 4", "x")
    nothing = _edit(path, "completely unrelated text here", "x")

    assert {r.error for r in (spaced, near, later, nothing)} == {"old_string not found"}
    assert spaced.output == "Line 2 differs from '    retries = 3' only in whitespace: '\\tretries = 3'"
    assert near.output == "No line is '    timeout_second = 30'; the closest is line 3: '    timeout_seconds = 30'"
    assert later.output == "No line is '\\tretries = 4'; the closest is line 2: '\\tretries = 3'"
    assert nothing.output == ""
    assert path.read_text() == original
