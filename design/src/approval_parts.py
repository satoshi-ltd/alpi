from desktop_boards import CARD, ELEV, FILL, FLOAT, INK, INK2, INK3, MONO, SELECTED, button, group, row, section
from gen import DOC_ACCENT, R_SHEET, R_SURFACE, identity_glyph, m_button, m_group, m_row, m_section, m_wide_row, m_wide_section

ABBY = "#df4b9d"
KIND = "recursive rm"
COMMAND = "rm -rf dist &amp;&amp; npm run build"
CWD = "~/git/site"
JOB = "Weekly invoices"
UNTIL = "tomorrow 09:40"
WELL = "background: var(--well, #f2f2f2)"
SAVED = ((KIND, ""), ("sudo", "until alpi restarts"), ("git reset --hard origin/*", "commands that match"))


def text(value, size=15, color=INK, weight=400):
    return f'<span style="font-size: {size}px; line-height: 1.45; font-weight: {weight}; color: {color}">{value}</span>'


def asker(tail, right="", who="abby", colour=ABBY):
    return (f'<div style="display: flex; align-items: center; gap: 8px">{identity_glyph(who, colour, 28, "needs")}{text(who, 15, INK, 600)}'
            f'<span style="flex: 1; min-width: 0">{text(tail, 14, INK3)}</span>{text(right, 12, INK3) if right else ""}</div>')


def folder(cwd=CWD, mono=True):
    face = f"font-family: {MONO}; " if mono else ""
    return f'<span style="{face}font-size: 12px; color: {INK3}">cwd <span style="color: {INK2}">{cwd}</span></span>'


def well(mobile=False):
    return (f'<div style="display: flex; flex-direction: column; gap: 4px"><div style="padding: 12px 16px; border-radius: {R_SURFACE}px; {WELL}; font-family: {MONO}; '
            f'font-size: {16 if mobile else 14}px; line-height: 1.6; color: {INK}">{COMMAND}</div>{folder(mono=not mobile)}</div>')


def reason(kind=KIND):
    return text(f"alpi asks before any {kind}.", 14, INK2)


def grant(label, hint):
    return (f'<div role="button" style="display: flex; flex-direction: column; justify-content: center; gap: 4px; min-height: 44px; padding: 12px 16px; box-sizing: border-box">'
            f'{text(label, 15, INK, 500)}{text(hint, 14, INK3)}</div>')


def grants(*rows):
    return (f'<div style="display: flex; flex-direction: column; gap: 8px"><span style="font-size: 14px; font-weight: 500; color: {INK2}">Stop asking for any {KIND} in abby</span>'
            f'<div style="border-radius: {R_SURFACE}px; {WELL}; overflow: hidden">{"".join(rows)}</div></div>')


FOR_NOW = grant("Until alpi restarts", "then it asks again")
FOR_GOOD = grant("From now on", "you can take it back in abby’s settings")


def pair(mobile, first, second, lead=""):
    if mobile:
        half = lambda label, kind: m_button(label, kind, "lg").replace("border-radius: 999px", "border-radius: 999px; flex: 1", 1)
        return f'<div style="display: flex; gap: 12px">{half(first, "secondary")}{half(second, "primary")}</div>'
    start = f'<span style="margin-right: auto; margin-left: -16px">{lead}</span>' if lead else ""
    return f'<div style="display: flex; align-items: center; justify-content: flex-end; gap: 8px">{start}{button(first, "secondary")}{button(second, "primary")}</div>'


def live_form(mobile=False):
    return asker("wants to run a command", "denied in 42 s") + well(mobile) + reason() + pair(mobile, "Deny", "Allow once") + grants(FOR_NOW, FOR_GOOD)


def paused_form(mobile=False):
    head = asker(f"paused in {JOB}", "since 09:40") + well(mobile) + reason() + text(f"It waits until {UNTIL}. Your answer starts one more run of {JOB}.", 14, INK2)
    if mobile:
        later = f'<div style="display: flex; flex-direction: column">{m_button("Decide later", "ghost", "lg")}</div>'
        return head + pair(True, "Deny", "Allow and run") + later + grants(FOR_GOOD)
    return head + pair(False, "Deny", "Allow and run", button("Decide later", "ghost")) + grants(FOR_GOOD)


def dialog(inner):
    return (f'<div role="dialog" style="width: 520px; box-sizing: border-box; padding: 24px; border-radius: {R_SHEET}px; background: {ELEV}; --well: var(--well-float); {FLOAT}; '
            f'display: flex; flex-direction: column; gap: 16px">{inner}</div>')


def inline_approval(who="abby", colour=ABBY, command=COMMAND, cwd=CWD, kind=KIND):
    from desktop_overlays import dropdown_trigger
    return (f'<div style="display: flex; flex-direction: column; gap: 8px; padding: 12px 16px; border-radius: {R_SURFACE}px; background: {CARD}">'
            f'{asker("wants to run a command", "denied in 42 s", who, colour)}<span style="font-family: {MONO}; font-size: 12px; line-height: 1.65; color: {INK}">{command}</span>'
            f'<span style="font-family: {MONO}; font-size: 12px; color: {INK3}">cwd {cwd}</span>{reason(kind)}'
            f'<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 8px">{button("Deny", "secondary", "sm").replace(FILL, SELECTED)}{button("Allow once", "primary", "sm")}'
            f'{dropdown_trigger(f"Stop asking for any {kind}")}</div></div>')


def desktop_saved():
    return group("Runs without asking", "commands you stopped approving", "".join(row(f"<span>{entry}</span>", button("Ask again", "ghost", "sm"), desc=note) for entry, note in SAVED))


def phone_saved():
    return m_section("Runs without asking") + m_group(*(m_row(entry, note, control=m_button("Ask again"), chevron=False) for entry, note in SAVED))


def fold_saved():
    return m_wide_section("Runs without asking") + "".join(m_wide_row(entry, note, control=m_button("Ask again"), chevron=False) for entry, note in SAVED)


LABS = dict(who="doc", colour=DOC_ACCENT, command="rm -rf exports-2025", cwd="/data/workspace/doc/labs")
JOB_WAITS = f"{JOB} wants to run a command"
