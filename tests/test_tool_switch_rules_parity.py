import re
from pathlib import Path

from alpi import tool_switches


def _list(text: str, name: str) -> set[str]:
    return set(re.findall(r'"([^"]+)"', re.search(rf"{name} = \[(.*?)\]", text, re.S).group(1)))


def test_the_apps_ask_before_the_same_risky_switches_as_the_console() -> None:
    text = (Path(__file__).resolve().parents[1] / "common" / "toolSwitchRules.mjs").read_text()

    assert _list(text, "RISKY_TOOL_OFF") == set(tool_switches.RISKY_OFF)
    assert _list(text, "RISKY_TOOL_ON") == set(tool_switches.RISKY_ON)


def test_the_apps_recognise_the_daemon_off_reason() -> None:
    from alpi.tools.skill import SKILL_OFF

    text = (Path(__file__).resolve().parents[1] / "common" / "toolSwitchRules.mjs").read_text()
    assert f'SKILL_OFF_REASON = "{SKILL_OFF}"' in text

