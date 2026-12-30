import re

from conversation_boards import spec
from desktop_boards import INK3, MONO
from proposal_chat import stream, work
from proposal_mobile import fold_details
from proposal_lists import audit, compact_groups, filters, reader, workgroups


def as_rgb(html):
    return re.sub(r"#([0-9a-fA-F]{6})\b", lambda m: "rgb({}, {}, {})".format(*(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))), html)


def stack(*items, gap=10):
    return f'<div style="display: flex; flex-direction: column; gap: {gap}px">{"".join(items)}</div>'


def hrow(*items, gap=8):
    return f'<div style="display: flex; flex-wrap: wrap; gap: {gap}px; align-items: flex-start">{"".join(items)}</div>'


def caption(text):
    return f'<span style="font-size: 12px; line-height: 1.45; color: {INK3}">{text}</span>'


def labelled(text, inner):
    return stack(f'<span style="font-family: {MONO}; font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: {INK3}">{text}</span>', inner, gap=6)


def sample(width, draw, *args):
    body, note = draw(width, *args)
    scale = min(1, 532 / width)
    view = (f'<div style="width: {width}px; zoom: {scale:.5f}; margin: auto; overflow: hidden; '
            f'background: #ffffff; font-variant-numeric: tabular-nums">{body}</div>')
    return stack(view, caption(note), gap=16)


def compare(width, draw, *args):
    return lambda: sample(width, draw, False, *args), lambda: sample(width, draw, True, *args)


def after_collapse():
    return hrow(spec("After closing · 852 pt Fold", sample(852, reader, True, "jobs", True), 580),
                spec("After closing · 800 pt tablet", sample(800, reader, True, "notifications", True), 580), gap=24)


def narrow_groups():
    return hrow(spec("Proposed · Fold · 296 pt pane · largest text", sample(296, compact_groups, True), 580),
                spec("Proposed · 368 px desktop pane at 150% zoom", sample(368, compact_groups, False), 580), gap=24)


PROPOSALS = [
    dict(
        id="FOLD.CHAT-LIMITS", client="mobile", area="Profile chat · Two panes",
        title="Show the limit that needs attention first",
        why="A long model name pushes spending and context off the right edge. On a constrained pane keep the fuller meter "
            "in sight and let the profile name open the same details as on the phone.",
        rows=("800 pt tablet · 520 pt pane · context nearly full", "852 pt Fold · 572 pt pane · checking spend"),
        mobile=compare(520, fold_details, False), desktop=compare(572, fold_details, True),
        accept="Use the full strip when it fits. Compare only known limits, prefer context on ties and keep urgent flags visible. "
               "If neither meter fits, keep the flag and details trigger. Check large text, sidebar transitions and rotation. "
               "Dismiss to the same reading position. Preserve workgroup controls.",
        h=1250,
    ),
    dict(
        id="DESK.STREAM-POSITION", client="desktop", area="Chat · Streaming Markdown",
        title="Keep the same columns in view as the answer grows",
        why="Scroll right in a table or code block while the agent writes. The next update jumps back to the left edge "
            "in both Chromium and WebKit. Keep the reader’s place through the last update, including when a block finishes.",
        rows=("Desktop · reading Artifacts when a row arrives", "Desktop · reading the owner when a line arrives"),
        mobile=compare(624, stream, "table"), desktop=compare(624, stream, "code"),
        accept="In a 960 px window, scroll a table to the right and code halfway across. Append, finish the block and end the reply. "
               "Keep each horizontal position within its limits, including with reduced motion. Leave vertical scrolling and Copy intact. "
               "A new answer starts at the left. Compare update times on a 300-row table and ordinary paragraphs.",
        h=1020,
    ),
    dict(
        id="DESK.AUDIT-FIT", client="desktop", area="Connections · Audit log",
        title="Keep Audit log within reach and show how each action ended",
        why="At 960 px the log cuts off Refresh and the Result column. A denied restart can look successful. At 150% zoom "
            "the Connections title covers the button that opens the log. Wrap the actions and keep the result beside each event.",
        rows=("Desktop · 960 px window · 688 px pane", "Desktop · 150% zoom · from Connections to Audit log · 368 px pane"),
        mobile=compare(688, audit), desktop=compare(368, audit),
        accept="At 960, 1024 and 1280 px through 150% zoom, open the log and return by mouse and keyboard. Keep both headers, "
               "search, all three filters and Refresh usable. Stack events below 600 px of pane width. Keep time, actor, action, target "
               "and result visible. Return to five columns when they fit. Preserve filters and loaded rows on resize.",
        h=1375,
    ),
    dict(
        id="FOLD.READER-WIDTH", client="mobile", area="Schedules and Notifications · Sidebar",
        title="Wait for room before splitting the view",
        why="The sidebar still occupies 280 pt as it slides away. On an 852 pt Fold the reader opens at 272 pt, then grows to 552 pt. "
            "Keep the list in place through the slide and lay out the reader once at its final width.",
        rows=("Fold · Schedules · 852 pt window", "Tablet · Notifications · 800 pt window"),
        mobile=compare(572, reader, "jobs"), desktop=compare(520, reader, "notifications"),
        extra=after_collapse,
        accept="Pause the closing animation at 759, 760, 800, 852, 1039 and 1040 pt. Split only with at least 760 pt available "
               "for the 300 pt list and its reader. Keep the chosen item through a quick reversal or rotation. "
               "With reduced motion, show the final layout immediately. Do not measure on every frame.",
        h=1920,
    ),
    dict(
        id="WG.LIST-FIT", client="mobile · desktop", area="Workgroups · Filters and results",
        title="Keep every filter count and the last update in view",
        why="At 320 pt each filter has about 43 pt for its label and count. On desktop the Updated column disappears at 960 px. "
            "Put counts below the filter labels on phones and status below each group name on narrow desktop windows.",
        rows=("Phone · 320 pt wide", "Desktop · 960 px window · 688 px pane"),
        mobile=compare(320, filters), desktop=compare(688, workgroups),
        extra=narrow_groups,
        accept="Check 296, 320 and 390 pt plus a wide tablet with two-digit counts and the largest text setting. "
               "Keep one selection, disabled zeros, spoken counts and 44 pt targets. Drag on a single row. Tap in the two-row layout. "
               "At 960 and 1024 px through 150% zoom show all five facts per group. Wrap the toolbar before search is cut off. "
               "Keep the wide table when it fits.",
        h=1455,
    ),
    dict(
        id="CHAT.WORK-FIT", client="mobile · desktop", area="Chat · Work summary",
        title="Keep failures and the step count together",
        why="A long duration leaves almost no room for the step count. With larger text even the disclosure can fall outside the row. "
            "Keep live updates on one line. When the turn ends, let the timing move below the result if space is tight.",
        rows=("Phone or narrow Fold · 320 pt · largest text", "Desktop · 304 px of chat text at 150% zoom"),
        mobile=compare(320, work, True), desktop=compare(304, work, False),
        accept="Stream a long tool name across the minute boundary. The clock and chevron stay put while the phrase shortens. "
               "Finish with 12 steps and two failures. Duration, count and failures remain visible in one disclosure "
               "with a single spoken label and a 44 pt mobile target. Keep the wide layout and the open state.",
        h=905,
    ),
]
