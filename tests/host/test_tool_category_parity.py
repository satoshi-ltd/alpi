import re
from pathlib import Path

from alpi.host import tools as host_tools


def test_the_apps_order_every_category_the_daemon_sends() -> None:
    text = (Path(__file__).resolve().parents[2] / "common" / "toolCategories.mjs").read_text()
    listing = re.search(r"TOOL_CATEGORY_ORDER = \[(.*?)\]", text, re.S).group(1)
    shared = re.findall(r'"([^"]+)"', listing)

    assert shared == [label for label, _members in host_tools._CATEGORIES]
