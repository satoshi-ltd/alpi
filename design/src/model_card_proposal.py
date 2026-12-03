from conversation_boards import d_composer
from desktop_boards import ELEV, FLOAT, INK, INK3, INK4, MONO, PANE, SELECTED
from desktop_overlays import effort_block
from gen import DOC_ACCENT, R_SURFACE, SHEET_EDGE, di, pill
from organic_motion_proposals import column, frame, text

GROUPS = (
    ("OpenRouter", (("deepseek-v4.1-flash", True, "fast tier"), ("deepseek-v4.1-pro", False, "deep tier"), ("sonnet-4", False, "fallback 1"))),
    ("Ollama", (("llama3.3:70b", False, ""),)),
)


def eyebrow(label):
    return f'<div style="padding: 10px 12px 4px; font-size: 14px; font-weight: 500; color: {INK3}">{label}</div>'


def option(model, on, role="", hover=False):
    check = f'<span style="width: 20px; display: inline-flex; justify-content: center">{di("check", 16, INK) if on else ""}</span>'
    tag = pill(role, tone="neutral") if role else ""
    bg = f"background: {SELECTED};" if (on or hover) else ""
    return (f'<div role="option" aria-selected="{"true" if on else "false"}" style="display: flex; align-items: center; gap: 10px; height: 40px; padding: 0 10px; border-radius: 12px; {bg}">'
            f'{check}<span style="flex: 1; font-family: {MONO}; font-size: 14px; color: {INK}">{model}</span>{tag}</div>')


def menu(roles, hover=None, w=330):
    body = "".join(eyebrow(g) + "".join(option(m, on, role if roles else "", hover == m) for m, on, role in rows) for g, rows in GROUPS)
    return (f'<div style="width: {w}px; padding: 6px 6px 0; box-sizing: border-box; border-radius: {R_SURFACE}px; background: {ELEV}; {FLOAT}">'
            f'<div role="listbox">{body}</div>{effort_block("Medium", w=w - 40, pad="10px 14px 8px")}'
            f'<div style="padding: 4px 14px 12px; font-size: 14px; color: {INK3}">Override for this message only · <span style="color: {INK}">Set default…</span></div></div>')


def fact(label, value):
    return (f'<div style="display: flex; align-items: baseline; gap: 10px; min-height: 24px"><span style="width: 72px; flex-shrink: 0; font-size: 14px; color: {INK3}">{label}</span>'
            f'<span style="font-size: 14px; color: {INK}">{value}</span></div>')


def card():
    return (f'<div style="width: 200px; box-sizing: border-box; padding: 12px 14px; border-radius: {R_SURFACE}px; background: {ELEV}; {FLOAT}; display: flex; flex-direction: column; gap: 4px">'
            f'<span style="font-family: {MONO}; font-size: 14px; color: {INK}">deepseek-v4.1-pro</span>'
            f'<span style="font-family: {MONO}; font-size: 12px; color: {INK3}; overflow-wrap: anywhere">openrouter/deepseek/deepseek-v4.1-pro</span>'
            f'<div style="margin-top: 6px">{fact("Here", "deep tier")}{fact("Context", "1.0M tokens")}{fact("Reasoning", "yes")}</div></div>')


def composer():
    return d_composer(name="doc", hint=False, model_name="deepseek-v4.1-flash", effort="medium")


def desktop_now():
    inner = (f'<div style="position: absolute; left: 12px; right: 12px; bottom: 12px">{composer()}</div>'
             f'<div style="position: absolute; right: 12px; bottom: 80px">{menu(False)}</div>')
    return column(frame(inner, 530, 470, PANE),
                  text("Today the composer’s picker lists the ids in mono under provider eyebrows with the current one checked, then the effort slider and the override line. Nothing in a row says that one id is the fast tier, another the deep tier, another the first fallback."), gap=14)


def desktop_proposed():
    inner = (f'<div style="position: absolute; left: 12px; right: 12px; bottom: 12px">{composer()}</div>'
             f'<div style="position: absolute; right: 12px; bottom: 80px">{menu(True, hover="deepseek-v4.1-pro", w=320)}</div>'
             f'<div style="position: absolute; left: 4px; bottom: 230px">{card()}</div>')
    return column(frame(inner, 530, 470, PANE),
                  text("Rows keep their mono ids and groups, and gain a quiet tag for the role the model already has on this profile: fast tier, deep tier, fallback 1. Hovering or arrowing onto a row opens a card beside the menu with the full id, the role, and, once the daemon can answer per model, its context window and whether it reasons. "
                       "A fact the daemon only guesses is left out, never shown as known."), gap=14)


def phone_sheet(rows_html, h=520):
    sheet = (f'<div style="position: absolute; left: 0; right: 0; bottom: 0; border-radius: 22px 22px 0 0; background: {ELEV}; {SHEET_EDGE}; padding: 8px 0 12px">'
             f'<span style="display: block; width: 36px; height: 4px; margin: 0 auto 12px; border-radius: 999px; background: {INK4}"></span>'
             f'<div style="display: flex; flex-direction: column; padding: 0 16px 8px"><span style="font-weight: 600; font-size: 20px; color: {INK}">Model</span><span style="font-size: 14px; color: {INK3}">@doc · default model</span></div>{rows_html}</div>')
    return frame(f'<div style="position: absolute; inset: 0; background: var(--veil, rgba(255, 255, 255, 0.72))"></div>{sheet}', 362, h, PANE, radius=16)


def phone_row(model, on, note="", second=""):
    dot = f'<span style="width: 8px; height: 8px; border-radius: 999px; background: {DOC_ACCENT}"></span>' if on else ""
    sub = f'<span style="font-size: 14px; color: {INK3}">{second}</span>' if second else ""
    tag = pill(note, tone="neutral") if note else ""
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 52px; padding: 6px 16px; box-sizing: border-box; background: {SELECTED if on else "transparent"}">'
            f'<span style="width: 14px; display: inline-flex; justify-content: center">{dot}</span>'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px"><span style="font-size: 15px; font-weight: 500; color: {INK}">{model}</span>{sub}</div>{tag}</div>')


def section(label):
    return f'<div style="padding: 10px 16px 4px; font-size: 14px; font-weight: 500; color: {INK3}">{label}</div>'


def phone_now():
    rows = (section("ollama/casa") + phone_row("llama3.3:70b", False)
            + section("OpenRouter") + phone_row("deepseek-v4.1-flash", True, "balanced · 1M") + phone_row("deepseek-v4.1-pro", False) + phone_row("sonnet-4", False))
    return column(phone_sheet(rows),
                  text("The phone’s sheet lists local groups first, then each provider; a row is the id with the pick’s dot and, for curated models, a note pill such as balanced · 1M. Roles on the profile are not shown."), gap=14)


def phone_proposed():
    rows = (section("ollama/casa") + phone_row("llama3.3:70b", False, second="local")
            + section("OpenRouter") + phone_row("deepseek-v4.1-flash", True, "balanced · 1M", "fast tier")
            + phone_row("deepseek-v4.1-pro", False, second="deep tier · 1.0M context · reasons") + phone_row("sonnet-4", False, second="fallback 1"))
    return column(phone_sheet(rows),
                  text("A second line names the model’s role here, available today from the profile’s tiers and fallbacks, and appends context and reasoning only where the daemon answers for that model. The curated pill stays."), gap=14)


PROPOSAL = {
    "id": "UI-HOST.MODEL-INFO",
    "client": "mobile · desktop",
    "area": "model picker",
    "title": "The model picker says what each model is to this profile",
    "why": ("Both pickers list ids by provider and check the current one, but none says which id is this profile’s fast tier, deep tier or fallback, though both clients already hold that, and neither can say per model how much context it takes or whether it reasons. "
            "Recommended: a role tag on each row now, and a detail card on desktop (a second line on the phone) whose context and reasoning come from a per-model info verb, task HOST.MODEL-INFO, that marks each answer known or guessed. Model ids stay in mono."),
    "rows": ("Desktop", "Phone"),
    "mobile": (desktop_now, desktop_proposed),
    "desktop": (phone_now, phone_proposed),
    "accept": ("Desktop <code>ModelPicker</code> rows and the phone’s <code>ModelSheet</code> rows show the model’s role on the profile (fast tier, deep tier, fallback n, local) from the profile detail; desktop opens a detail card on hover or arrow focus and the phone shows a second line, "
               "with context and reasoning only where HOST.MODEL-INFO answers known for that model; ids stay in Geist Mono; groups, order, the curated pills and the effort slider unchanged; the interface for HOST.MODEL-INFO follows this board; views regenerated."),
    "h": 1800,
}
