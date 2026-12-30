import re
import json
import os
import subprocess
from datetime import datetime, timezone

from accent_lift import light_dark, lift_of, tint_amount

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "project")
os.makedirs(ROOT, exist_ok=True)

FONT_LINK = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&amp;family=Geist+Mono:wght@400;500;600&amp;display=swap">'

DOC_ACCENT = "#3899e2"
UPDATE_STEP = "Set the image tag to 0.16.19 in docker-compose.yml, then docker compose up -d."
ALPI_ACCENT = "#14110c"
DANGER = "#b73737"
MONO = "'Geist Mono', monospace"
SANS = "Geist, ui-sans-serif, system-ui, sans-serif"


PATHS = {
    "terminal": '<path d="M4 17l6-5-6-5"/><path d="M12 19h8"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "file": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    "link": '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "pin": '<path d="M12 17v5"/><path d="M8 3h8l-1 7 3 3v2H6v-2l3-3z"/>',
    "activity": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "alert": '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.5"/>',
    "back": '<path d="M15 18l-6-6 6-6"/>',
    "chev-r": '<path d="M9 18l6-6-6-6"/>',
    "chev-d": '<path d="M6 9l6 6 6-6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "more": '<circle cx="5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="19" cy="12" r="1.4" fill="currentColor"/>',
    "panel": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "bell": '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>',
    "clip": '<path d="M21.4 11.05l-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/>',
    "up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "arrow-left": '<path d="M12 19l-7-7 7-7M19 12H5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "x": '<path d="M18 6L6 18M6 6l12 12"/>',
    "chip": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    "copy": '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "refresh": '<path d="M21 12a9 9 0 1 1-2.6-6.4"/><path d="M21 3v6h-6"/>',
    "pencil": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "volume": '<path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M19 5a10 10 0 0 1 0 14"/>',
    "qr": '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><path d="M14 14h3v3h-3zM20 14v3M17 20h3"/>',
    "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "sparkle": '<path d="M9.94 15.5a2 2 0 0 0-1.44-1.44l-6.13-1.58a.5.5 0 0 1 0-.96L8.5 9.94A2 2 0 0 0 9.94 8.5l1.58-6.14a.5.5 0 0 1 .96 0L14.06 8.5a2 2 0 0 0 1.44 1.44l6.13 1.58a.5.5 0 0 1 0 .96L15.5 14.06a2 2 0 0 0-1.44 1.44l-1.58 6.14a.5.5 0 0 1-.96 0z"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "pin-off": '<path d="M12 17v5"/><path d="M15 9.34V6h1a2 2 0 0 0 0-4H7.89"/><path d="M2 2l20 20"/><path d="M9 9v1.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h11"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    "pause": '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
}


COMMON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "common")
DESIGN_TO_SHARED = {
    "back": "chevron-left", "chev-d": "chevron-down", "chev-r": "chevron-right", "chip": "cpu", "clip": "paperclip",
    "gear": "settings", "more": "ellipsis", "panel": "panel-left", "refresh": "refresh-cw", "trash": "trash-2",
    "up": "arrow-up", "volume": "volume-2", "alert": "triangle-alert",
}


def _load_shared():
    script = (
        "const [{ICONS}, {ICON_ROLES}, {countBadgeSpec}, T] = await Promise.all(["
        f"import({json.dumps(os.path.join(COMMON, 'iconPaths.mjs'))}), import({json.dumps(os.path.join(COMMON, 'iconRoles.mjs'))}), import({json.dumps(os.path.join(COMMON, 'countBadge.mjs'))}), import({json.dumps(os.path.join(COMMON, 'tokens.mjs'))})]);"
        "process.stdout.write(JSON.stringify({icons: ICONS, roles: ICON_ROLES, badge: countBadgeSpec, radii: T.radii, palettes: T.palettes, bannerTint: T.bannerTint, stateFill: T.stateFill, focusRing: T.focusRing}));"
    )
    try:
        out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    except FileNotFoundError:
        raise SystemExit("design/build.py needs node on PATH to read the shared icons in common/")
    return json.loads(out.stdout)


_SHARED = _load_shared()
BADGE = _SHARED["badge"]
BADGE_FONT = SANS if BADGE["family"] == "sans" else MONO
SHARED_ICONS, ICON_ROLES = _SHARED["icons"], _SHARED["roles"]
RADII, PALETTES, BANNER_TINT, STATE_FILL, FOCUS_RING = _SHARED["radii"], _SHARED["palettes"], _SHARED["bannerTint"], _SHARED["stateFill"], _SHARED["focusRing"]
R_XS, R_CONTROL, R_SURFACE, R_SHEET, R_PILL = (RADII[k] for k in ("xs", "control", "surface", "sheet", "pill"))
R_CHIP = R_PILL
NEST = R_SURFACE - R_CONTROL
def ladder_px(v1):
    if v1 >= 24:
        return v1
    return next(v2 for top, v2 in ((12, 12), (13, 14), (15, 15), (17, 16), (24, 20)) if v1 < top)


def section_label(text, color="#6b6b6b", extra=""):
    return f'<span style="font-family: Geist, ui-sans-serif, system-ui, sans-serif; font-size: 14px; font-weight: 500; line-height: 20px; color: {color}; {extra}">{text}</span>'


def mono_px(v1):
    return max(12, round(ladder_px(v1) * 0.92))


HOVER_FILL = f"rgba(20,20,20,{STATE_FILL['hover']:g})"
SELECTED_FILL = f"rgba(20,20,20,{STATE_FILL['selected']:g})"
RING_COLOUR = f"color-mix(in srgb, var(--ink, #141414) {round(FOCUS_RING['alpha'] * 100)}%, transparent)"
FOCUS_OUT = f"outline: {FOCUS_RING['width']}px solid {RING_COLOUR}; outline-offset: {FOCUS_RING['offset']}px"
FOCUS_IN = f"outline: {FOCUS_RING['width']}px solid {RING_COLOUR}; outline-offset: -{FOCUS_RING['width']}px"


def _svg_children(elements):
    kebab = lambda k: re.sub(r"[A-Z]", lambda m: "-" + m.group(0).lower(), k)
    return "".join("<" + tag + "".join(f' {kebab(k)}="{v}"' for k, v in attrs.items()) + "/>" for tag, attrs in elements)


def ic(name, size=16, color="currentColor", stroke=2):
    if name.startswith("role:"):
        return role_ic(name[5:], size, color, stroke)
    shared = SHARED_ICONS.get(DESIGN_TO_SHARED.get(name, name))
    inner = _svg_children(shared) if shared else PATHS[name]
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
        f'data-icon="{DESIGN_TO_SHARED.get(name, name)}" style="flex-shrink: 0; display: block">{inner}</svg>'
    )


def role_ic(role, size=16, color="currentColor", stroke=2):
    return ic(ICON_ROLES[role], size, color, stroke).replace("<svg ", f'<svg data-icon-role="{role}" ', 1)


def icon_px(size):
    return 16 if size <= 16 else 20 if size <= 20 else 24


def mi(name, size=16, color="currentColor", stroke=None):
    px = icon_px(size)
    return ic(name, px, color, round(1.5 * 24 / px, 2))


def di(name, size=16, color="currentColor", stroke=None):
    px = icon_px(size)
    return ic(name, px, color, round(1.5 * 24 / px, 2))


def identity_glyph(name, color, px=16, state="idle"):
    import marks
    return marks.profile(name, color, px, state)


def profile_mark(color, px=16):
    import marks
    return marks.profile("alpi" if color in marks.BRAND_LITERALS else "", color, px)


def page(title, w, h, body, bg="#ffffff", lang="en"):
    import marks
    if marks.animated(body):
        body = marks.styles() + body
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<title>{title}</title>
<link rel="icon" href="../../favicon.svg" type="image/svg+xml">
<script src="./support.js"></script>
{FONT_LINK}
<link rel="stylesheet" href="parity.css">
</head>
<body>
<x-dc>
<helmet>
{FONT_LINK}
<style>
body{{margin:0;background:{bg};font-family:"Geist",ui-sans-serif,system-ui,sans-serif;color:#141414}}
a{{color:#14110c}}a:hover{{color:#3b362d}}
</style>
</helmet>
<div style="position: relative; width: {w}px; height: {h}px; box-sizing: border-box; overflow: hidden; background: {bg}; font-family: Geist, ui-sans-serif, system-ui, sans-serif; color: #141414">
{body}
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":{w},"height":{h}}}}}'>
class Component extends DCLogic {{
renderVals() {{ return {{}}; }}
}}
</script>
</body>
</html>
"""



def m_eyebrow(text, color="#6b6b6b", weight=500, track=0, size=14, extra=""):
    return f'<span style="font-weight: {weight}; font-size: {max(size, 12)}px; line-height: {round(max(size, 12) * 1.45)}px; color: {color}; {extra}">{text}</span>'


def m_meta_strip(items, gap=8):
    return f'<div style="display: flex; align-items: center; gap: {gap}px; white-space: nowrap; overflow: hidden; font-size: 14px; color: #6b6b6b">{" · ".join(items)}</div>'


def _wg_mark(color, size):
    from desktop_boards import wg_mark
    return wg_mark(color, size)


def m_back_margins(leading):
    ink = 5.25 if leading else 0
    return f"margin-left: -{12 + ink:g}px; margin-right: {ink:g}px"


def m_screen_header(title, subtitle, accent=DOC_ACCENT, glyph=None, back=True, wide=False, right="", sidebar_toggle=False, meta=None, named=False):
    from brand_boards import app_name
    title_html = app_name(title, 28, None if named == "ink" else accent, "#ffffff") if named else f'<span style="font-weight: 600; font-size: 20px; line-height: 1.25; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{title}</span>'
    padx = 16
    padt = 12 if wide else 8
    parts = []
    if sidebar_toggle:
        parts.append(f'<button aria-label="Show sidebar" class="m-chrome" style="margin-left: -12px">{mi("panel", 20, "#454545")}</button>')
    if back:
        parts.append(f'<button aria-label="Back" class="m-chrome" style="{m_back_margins(not sidebar_toggle)}">{mi("back", 20, "#454545")}</button>')
    g = glyph if glyph is not None else profile_mark(accent, 20)
    if wide:
        sub = f'<span style="font-size: 14px; line-height: 20px; color: #6b6b6b; margin-top: 4px">{subtitle}</span>'
        title_row = f'<div style="display: flex; align-items: center; gap: 12px">{g}{title_html}{sub}</div>'
        meta_row = f'<div style="margin-top: 8px">{m_meta_strip(meta)}</div>' if meta else ""
        return f"""<div style="position: relative; display: flex; align-items: flex-start; gap: 12px; padding: {padt}px {padx}px 12px; background: #ffffff">
{''.join(parts)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column">{title_row}{meta_row}</div>
{right}
</div>"""
    return f"""<div style="position: relative; display: flex; align-items: center; gap: 12px; padding: {padt}px {padx}px 12px; background: #ffffff">
{''.join(parts)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column">
<div style="display: flex; align-items: center; gap: 8px">{g}{title_html}</div>
<span style="font-size: 14px; line-height: 20px; color: #6b6b6b">{subtitle}</span>
</div>
{right}
</div>"""


def m_section(title, kicker="", first=False, main=False):
    k = f' · {kicker}' if kicker else ""
    label = m_eyebrow(title + k)
    if main:
        label = f'<div style="font-size: 14px; font-weight: 500; line-height: 20px; color: #141414">{title}</div>'
    return f'<div style="padding: {8 if first else 24}px 32px 8px">{label}</div>'


def m_row(label, helper="", value="", chevron=True, control="", danger=False, sep=True, helper_lines=2, helper_danger=False):
    color = DANGER if danger else "#141414"
    val = f'<span style="font-size: 15px; color: #6b6b6b; text-align: right; max-width: 55%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{value}</span>' if value else ""
    chev = f'<span style="display: inline-flex; flex-shrink: 0">{mi("chev-r", 20, "#b4b4b4")}</span>' if chevron and not danger else '<span style="width: 20px; flex-shrink: 0"></span>'
    help_ = f'<span style="font-size: 12px; line-height: 16px; color: {DANGER if helper_danger else "#6b6b6b"}; {"white-space: nowrap; overflow: hidden; text-overflow: ellipsis" if helper_lines == 1 else ""}">{helper}</span>' if helper else ""
    return f"""<div data-tile="" style="display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 12px 16px; box-sizing: border-box">
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 15px; font-weight: 500; line-height: 21px; color: {color}">{label}</span>{help_}</div>
{val}{control}{chev}
</div>"""


def m_segmented(options, value):
    cells = "".join(
        f'<span role="radio" aria-checked="{"true" if o == value else "false"}" style="flex: 1; height: 44px; padding: 0 12px; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; border-radius: 999px; '
        f'{"background: #ffffff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12);" if o == value else ""} font-size: 15px; font-weight: {600 if o == value else 400}; color: {"#141414" if o == value else "#454545"}">{o}</span>' for o in options)
    return f'<div role="radiogroup" style="display: flex; gap: 2px; padding: 4px; border-radius: 999px; background: #f2f2f2">{cells}</div>'


def m_row_below(label, helper, below, sep=True):
    help_ = f'<span style="font-size: 12px; line-height: 16px; color: #6b6b6b">{helper}</span>' if helper else ""
    return (f'<div data-tile="" style="display: flex; flex-direction: column; gap: 12px; padding: 16px"><div style="display: flex; flex-direction: column; gap: 4px">'
            f'<span style="font-size: 15px; font-weight: 500; line-height: 21px; color: #141414">{label}</span>{help_}</div>{below}</div>')


GROUP_TONE = "#f2f2f2"
FIELD = "var(--field)"
WELL = "background: var(--well, #f2f2f2)"
WELL_FOCUS = f"{WELL}; box-shadow: inset 0 0 0 1.5px #6b6b6b"
M_WELL = "background: var(--field, #f2f2f2)"
M_RECESS = "background: var(--m-recess, #f2f2f2)"
TILE_GAP = 0
PILL_TONE = "#f2f2f2"
M_FILL = "#f2f2f2"


def m_group(*rows):
    inner = "".join(r for r in rows if r.strip())
    return f'<div style="margin: 0 16px; border-radius: {R_SURFACE}px; background: {GROUP_TONE}; display: flex; flex-direction: column; gap: {TILE_GAP}px">{inner}</div>'


def m_band(inner):
    return f'<div style="padding: 16px">{inner}</div>'


def pill(text, on=False, tone="off"):
    tone = "success" if on and tone == "off" else tone
    fg, dot, bg = {
        "success": ("#217a45", "#3fb37a", "color-mix(in srgb, #3fb37a 16%, #ffffff)"),
        "danger": ("#b73737", "#c14545", "color-mix(in srgb, #c14545 16%, #ffffff)"),
        "warning": ("#141414", "#e08a3c", PILL_TONE),
        "neutral": ("#454545", "", PILL_TONE),
        "off": ("#454545", "#6b6b6b", PILL_TONE),
    }[tone]
    lead = f'<span style="width: 8px; height: 8px; border-radius: 999px; background: {dot}"></span>' if dot else ""
    return (f'<span style="display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 12px; box-sizing: border-box; border-radius: 999px; background: {bg}; '
            f'font-weight: 500; font-size: 14px; line-height: 1; white-space: nowrap; color: {fg}{"; opacity: 0.55" if tone == "off" else ""}">{lead}{text}</span>')


def m_wide_section(title, kicker="", first=False):
    return m_section(title, kicker, first=first)


def m_wide_row(label, helper="", value="", chevron=True, control="", danger=False, value_html="", item=False):
    return "<!--r-->" + m_row(label, helper, value, chevron, value_html or control, danger) + "<!--/r-->"


def carded(html):
    def wrap_run(match):
        return m_group(*re.findall(r"<!--r-->(.*?)<!--/r-->", match.group(0), flags=re.S))

    return re.sub(r"(?:<!--r-->.*?<!--/r-->\s*)+", wrap_run, html, flags=re.S)


def fold_column(inner, top=20, centred=False):
    return f'<div style="max-width: 560px; {"width: 100%; align-self: center; " if centred else ""}padding: {top}px 0 40px; box-sizing: border-box; display: flex; flex-direction: column">{carded(inner)}</div>'


def switch(on=False, accent=DOC_ACCENT, label="", disabled=False):
    bg = "#14110c" if on else "#8c8c8c"
    return (f'<button role="switch" aria-checked="{"true" if on else "false"}" aria-label="{label}" style="position: relative; width: 51px; height: 31px; border: 0; border-radius: 999px; '
            f'background: {bg}; opacity: {0.45 if disabled else 1}; padding: 0; cursor: pointer; flex-shrink: 0">'
            f'<span style="position: absolute; top: 3px; left: {23 if on else 3}px; width: 25px; height: 25px; border-radius: 999px; background: #ffffff"></span></button>')


def textbox(text, rows=3, placeholder=False):
    color = "#6b6b6b" if placeholder else "#141414"
    return (f'<div style="min-height: {rows * 22 + 24}px; padding: 12px 12px; border-radius: {R_CONTROL}px; {M_WELL}; '
            f'font-size: 15px; line-height: 22px; color: {color}">{text}</div>')


def app_version(client):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", client, "package.json")
    with open(path) as f:
        return json.load(f)["version"]

def button_heights(client):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "common", "button.mjs")
    with open(path) as f:
        src = f.read()
    return {size: int(value) for size, value in re.findall(r"(\w+): \{[^}]*" + client + r": (\d+)", src)}

def m_button(title, variant="secondary", size="sm", accent=None, disabled=False):
    h = button_heights("mobile")[size]
    padx = {"sm": 16, "md": 24, "lg": 24, "hero": 24}[size]
    fs = {"sm": 14, "md": 15, "lg": 15, "hero": 16}[size]
    if variant == "primary":
        bg, fg = ALPI_ACCENT, "#ffffff"
    elif variant == "danger":
        bg, fg = "#c14545", "#fffffe"
    elif variant == "ghost":
        bg, fg = "transparent", "#454545"
    elif variant == "danger-ghost":
        bg, fg = "transparent", DANGER
    else:
        bg, fg = M_FILL, "#141414"
    fade = "opacity: 0.45; " if disabled else ""
    return (
        f'<button style="{fade}min-height: {h}px; padding: 0 {padx}px; border: 0; border-radius: 999px; background: {bg}; '
        f'color: {fg}; font-family: Geist, sans-serif; font-weight: 500; font-size: {fs}px; cursor: pointer; white-space: nowrap">{title}</button>'
    )


EDGE = "#8c8c8c"
SHEET_EDGE = "box-shadow: var(--m-sheet-shadow, 0 -4px 16px rgba(0, 0, 0, 0.10))"
FLOAT_EDGE = "box-shadow: var(--shadow-float, 0 12px 32px rgba(0, 0, 0, 0.10), 0 1px 3px rgba(0, 0, 0, 0.06))"
BANNER_KEYS = {"danger": ("danger", "dangerText"), "warning": ("warning", "warningText"), "success": ("success", "successText"), "info": ("ink", "ink2")}
BANNER_VARS = {"danger": "--c-danger", "warning": "--c-warning", "success": "--c-success", "info": "--ink"}
BANNER_HUE = {kind: PALETTES["light"][hue] for kind, (hue, _) in BANNER_KEYS.items()}
BANNER_TEXT = {kind: PALETTES["light"][text] for kind, (_, text) in BANNER_KEYS.items()}
BANNER_DOT = {"info": PALETTES["light"]["ink3"], "success": PALETTES["light"]["successText"]}


def banner_surface(kind, mode="light"):
    amounts = BANNER_TINT[mode]
    hue = PALETTES[mode][BANNER_KEYS[kind][0]]
    if kind == "info":
        tint = f"var(--banner-tint-quiet, {round(amounts['quiet'] * 100)}%)"
    else:
        tint = f"var(--banner-tint, {round(amounts['tint'] * 100)}%)"
    return f"color-mix(in srgb, var({BANNER_VARS[kind]}, {hue}) {tint}, var(--bg-pane, {PALETTES[mode]['bgPane']}))"


def m_banner(message, action="", kind="danger", secondary=""):
    text_tint = BANNER_TEXT[kind]
    lead = f'<span style="width: 6px; height: 6px; border-radius: 999px; background: {BANNER_DOT[kind]}"></span>' if kind in BANNER_DOT else mi("alert", 16, text_tint)
    act = lambda label, color: f'<span role="button" style="min-height: 44px; min-width: 44px; padding: 0 10px; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; font-weight: 600; font-size: 14px; color: {color}">{label}</span>'
    return (f'<div role="{"alert" if kind == "danger" else "status"}" style="display: flex; align-items: center; gap: 10px; padding: 4px 10px 4px 16px; background: {banner_surface(kind)}">{lead}'
            f'<span style="flex: 1; font-weight: 500; font-size: 14px; line-height: 1.45; color: {text_tint if kind != "info" else "#454545"}">{message}</span>'
            f'{act(secondary, "#454545") if secondary else ""}{act(action, text_tint) if action else ""}</div>')


def m_empty_state(title, detail="", action="", mark="", mono_detail=False, hero=False):
    detail_html = (f'<span style="font-size: {12 if mono_detail else 15}px; line-height: 1.3; color: #6b6b6b; max-width: 320px">{detail}</span>' if detail else "")
    button = f'<div style="margin-top: 8px">{m_button(action, "secondary", "md")}</div>' if action else ""
    return (f'<div style="flex: 1; min-height: 240px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 24px; text-align: center">'
            f'<div style="width: 100%; display: flex; flex-direction: column; align-items: center; gap: 8px">{mark}'
            f'<span style="font-weight: 600; font-size: 20px; line-height: 1.3; letter-spacing: -0.018em; color: #141414; margin-top: {12 if mark else 0}px">{title}</span>{detail_html}{button}</div></div>')


TOAST_DOT = {"danger": "#c14545", "success": "#3fb37a", "warning": "#e08a3c", "info": "#6b6b6b"}
TOAST_STATE = {"success": "done", "danger": "failed", "warning": "needs", "info": "idle"}


def toast_lead(kind="info", subject=None, colour=None):
    if subject:
        return f'<span style="width: 24px; height: 24px; display: inline-flex; flex-shrink: 0">{identity_glyph(subject, colour, 24, TOAST_STATE[kind])}</span>'
    return f'<span style="width: 24px; height: 24px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0"><span style="width: 8px; height: 8px; border-radius: 999px; background: {TOAST_DOT[kind]}"></span></span>'


def toast_card(title, hint="", kind="info", subject=None, colour=None, action="", dismiss=False, count=0, phone=False, clip=None):
    tap = 44 if phone else 32
    one = lambda text, size, colour_, weight=400: f'<span style="display: block; min-width: 0; font-size: {size}px; font-weight: {weight}; line-height: 20px; color: {colour_}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{text}</span>'
    extra = f'<span style="font-weight: 400; color: #6b6b6b"> ×{count}</span>' if count > 1 else ""
    body = one(title + extra, 15, "#141414", 600 if hint else 400) + (one(hint, 14, "#6b6b6b") if hint else "")
    act = f'<span role="button" style="flex-shrink: 0; height: {tap}px; padding: 0 12px; border-radius: 999px; display: inline-flex; align-items: center; font-size: 14px; font-weight: 500; color: #141414">{action}</span>' if action else ""
    close = f'<span role="button" aria-label="Dismiss" style="width: {tap}px; height: {tap}px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{mi("x", 16, "#454545")}</span>' if dismiss else ""
    size = f"height: {clip}px; overflow: hidden;" if clip else f"min-height: {64 if hint else 48}px;"
    return (f'<div role="{"alert" if kind == "danger" else "status"}" style="width: 100%; {size} box-sizing: border-box; display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 12px; '
            f'border-radius: {R_SURFACE}px; background: var(--bg-elev, #ffffff); {FLOAT_EDGE}">{toast_lead(kind, subject, colour)}'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px">{body}</div>{act}{close}</div>')


def toast_pile(cards, fanned=False, width=380):
    heights = [64 if c.get("hint") else 48 for c in cards]
    out, above = [], 0
    for depth, (card, h) in enumerate(zip(cards, heights)):
        if fanned:
            y, scale, clip = -above, 1, None
            above += h + 8
        else:
            y, scale, clip = -10 * depth, 1 - 0.05 * depth, heights[0] if depth else None
        out.append(f'<div style="position: absolute; left: 0; right: 0; bottom: 0; transform: translateY({y}px) scale({scale:.2f}); transform-origin: top center; z-index: {len(cards) - depth}">{toast_card(**card, clip=clip)}</div>')
    tall = sum(heights) + 8 * (len(heights) - 1) if fanned else heights[0] + 10 * (len(heights) - 1)
    return f'<div style="position: relative; width: {width}px; max-width: 100%; height: {tall}px">{"".join(out)}</div>'


def m_toast(title, hint="", kind="info", subject=None, colour=None, action="", dismiss=False, bottom=72):
    return (f'<div style="position: absolute; left: 16px; right: 16px; bottom: {bottom}px">'
            f'{toast_card(title, hint, kind, subject, colour, action, dismiss, phone=True)}</div>')


def m_confirm_dialog(title, body, confirm, typed="", tone="danger", ready=False, value="", alternate="", cancel="Cancel"):
    danger = tone == "danger"
    field = ""
    if typed:
        shown = value or typed
        field = (f'<div style="display: flex; flex-direction: column; gap: 8px"><span style="font-family: {MONO}; font-size: 12px; letter-spacing: 0.06em; color: #6b6b6b">TYPE <span style="font-weight: 500; font-size: 14px; color: #141414; background: var(--m-recess, #ececec); border-radius: {R_XS}px; padding: 0 8px; letter-spacing: 0">{typed}</span> TO CONFIRM</span>'
                 f'<div style="min-height: 44px; box-sizing: border-box; border-radius: {R_CONTROL}px; {M_RECESS}; display: flex; align-items: center; padding: 0 12px; font-family: {MONO}; font-size: 15px; color: {"#141414" if value else "#6b6b6b"}">{shown}</div></div>')
    ok = ready or not typed
    return (f'<div style="width: 100%; max-width: 420px; box-sizing: border-box; border-radius: {R_SHEET}px; background: var(--bg-elev, #ffffff); {FLOAT_EDGE}; padding: 24px; display: flex; flex-direction: column; gap: 16px">'
            f'<span style="font-weight: 600; font-size: 20px; letter-spacing: -0.005em; color: {DANGER if danger else "#141414"}">{title}</span>'
            f'<span style="font-size: 15px; line-height: 21px; color: #454545">{body}</span>{field}'
            f'<div style="display: flex; flex-direction: column; gap: 8px; margin-top: 4px">{m_button(confirm, "danger" if danger else "primary", "lg", disabled=not ok).replace("border-radius: 999px", "border-radius: 999px; width: 100%")}{m_button(alternate, "secondary", "lg").replace("border-radius: 999px", "border-radius: 999px; width: 100%") if alternate else ""}{m_button(cancel, "ghost", "lg").replace("border-radius: 999px", "border-radius: 999px; width: 100%")}</div></div>')


def meter(value, tail, pct, color=DOC_ACCENT, percent=True, label="", detail_size=None):
    size = detail_size or 12
    p = f'<span style="font-family: {MONO}; font-size: {size}px; color: #6b6b6b">{round(pct * 100)}%</span>' if percent else ""
    track = "flex: 1; min-width: 24px" if detail_size else "width: 56px"
    value_attr = f' aria-valuenow="{round(pct * 100)}"' if label else ""
    return f"""<span style="display: inline-flex; align-items: center; gap: 8px"><span style="font-family: {MONO}; font-size: {size}px; color: #454545">{value}<span style="color: #6b6b6b">{tail}</span></span><span role="progressbar" aria-label="{label or value + tail}"{value_attr} style="{track}; height: 5px; border-radius: 999px; background: rgba(20,20,20,0.14); overflow: hidden; display: inline-block"><span style="display: block; width: {pct * 100}%; height: 100%; background: {color}"></span></span>{p}</span>"""


DAYS = [("W", 0.22, 0.02), ("T", 0.30, 0.02), ("F", 0.10, 0.01), ("S", 0.24, 0.02), ("S", 0.78, 0.05), ("M", 0.14, 0.01),
        ("T", 0.20, 0.02), ("W", 0.20, 0.02), ("T", 0.08, 0.01), ("F", 0.18, 0.02), ("S", 0.12, 0.01), ("S", 1.0, 0.06),
        ("M", 0.34, 0.03), ("T", 0.16, 0.02)]


def usage_chart(accent=DOC_ACCENT, today="$0.00", tin="102K", tout="831", cap="$1.00", left="100% left",
                footer="30-day total $1.61 · 17.2M in / 277K out", days=DAYS, mobile=True, empty=False, ground=None, narrow=False):
    in_col = tint(accent, 0.24) if ground is None else tint(accent, 0.24, ground)
    bars = []
    labels = []
    n = len(days)
    for i, (d, t, o) in enumerate(days):
        last = i == n - 1
        total = 0 if empty else max(3, round(t * 104))
        out = 0 if empty else max(0, round(o * 104))
        bar = (f'<div style="width: 100%; max-width: 20px; height: {total}px; border-radius: 3px; overflow: hidden; display: flex; flex-direction: column">'
               f'<div style="height: {out}px; background: {accent}"></div><div style="flex: 1; background: {in_col}"></div></div>')
        if last and total > 0:
            bar = (f'<div style="width: 100%; max-width: 26px; padding: 1.5px; border-radius: 4px; border: 1.5px solid {accent}; '
                   f'background: {ground or "#ffffff"}; display: flex; justify-content: center; box-sizing: border-box">{bar}</div>')
        bars.append(f'<div style="flex: 1; height: 100%; display: flex; justify-content: flex-end; align-items: center; flex-direction: column">{bar}</div>')
        labels.append(f'<span style="flex: 1; text-align: center; font-family: {MONO}; font-weight: {600 if last else 400}; font-size: 12px; line-height: 1; color: {accent if last else "#6b6b6b"}">{d}</span>')
    track = (f'<div style="margin-top: 20px; display: flex; flex-direction: column">'
             f'<div style="height: 104px; display: flex; align-items: flex-end; gap: 4px">{"".join(bars)}</div>'
             f'<div style="display: flex; gap: 4px; margin-top: 8px">{"".join(labels)}</div></div>'
             f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 14px">'
             f'<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #6b6b6b"><span style="width: 9px; height: 9px; border-radius: 2px; background: {in_col}"></span>input <span style="color: #6b6b6b">·</span> <span style="width: 9px; height: 9px; border-radius: 2px; background: {accent}"></span>output</span>'
             f'<span style="font-family: {MONO}; font-size: 12px; color: #6b6b6b">{footer}</span></div>')
    empty_line = f'<span style="font-family: {MONO}; font-size: 12px; color: #6b6b6b; margin-top: 14px">No usage in the last {n} days</span>'
    tile = lambda label, body: f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column">{m_eyebrow(label, "#6b6b6b", 400, 0.1, 11, "margin-bottom: 6px")}{body}</div>'
    def mono(v, u):
        unit = f'<span style="font-weight: 400; font-size: 12px; color: #6b6b6b"> {u}</span>' if u else ""
        return f'<span style="font-family: {MONO}; font-weight: 500; font-size: 20px; line-height: 1; color: #141414">{v}{unit}</span>'
    today_tile = tile("Today", f'<span style="font-weight: 600; font-size: 28px; line-height: 1; letter-spacing: -0.018em; color: {accent}">{today}</span>')
    cap_label = ("Cap left" if cap else "Avg / day") if narrow else ("Cap / day" if cap else "Avg / day")
    cap_unit = (left.split(" ")[0] if left else None) if narrow else left
    cap_tile = tile(cap_label, mono(cap or "$0.00", cap_unit))
    if narrow:
        cap_tile = cap_tile.replace("display: flex; flex-direction: column\"", "display: flex; flex-direction: column; align-items: flex-end\"", 1)
        stats = (f'<div style="display: flex; align-items: flex-end">{today_tile}{cap_tile}</div>'
                 f'<div style="display: flex; align-items: flex-start; margin-top: 14px">{tile("Input", mono(tin, "tok"))}{tile("Output", mono(tout, "tok"))}</div>')
    else:
        stats = f'<div style="display: flex; align-items: flex-start">{today_tile}{tile("Input", mono(tin, "tok"))}{tile("Output", mono(tout, "tok"))}{cap_tile}</div>'
    return f"""<div style="display: flex; flex-direction: column">
<div style="padding-bottom: 14px">{stats}</div>
{empty_line if empty else track}
</div>"""


def mix(color, amount, over="var(--bg-pane, #ffffff)"):
    return f"color-mix(in srgb, {color} {round(amount * 100)}%, {over})"


def tint(color, amount, over="var(--bg-pane, #ffffff)"):
    old = mix(color, amount, over)
    lift = None if color.lower() == ALPI_ACCENT else lift_of(color)
    return old if lift is None else light_dark(f"color-mix(in oklab, {lift} {round(tint_amount(amount) * 100)}%, {over})", old)



PROFILES = [("doc", DOC_ACCENT, "6w", True), ("alpi", "#f0b447", "", False), ("abby", "#df4b9d", "", False),
            ("clonara", "#f05940", "", False), ("galt", "#3ac9f3", "", False), ("lingo", "#9b5ad9", "", False),
            ("yuri", "#f36a8a", "6w", False), ("etxea", "#3ec173", "", False)]

WARNING_TEXT = "#b3470e"
M_STATES = {"alpi": ("working", None), "abby": ("needs-you", None), "clonara": ("failed", None)}
M_STATE_TEXT = {"needs-you": "needs you", "failed": "failed", "working": "working"}
M_PINNED = ("doc",)
FRONT = "alpi"
PREVIEWS = {"doc": "Triglycerides moved most: 142 → 88 mg/dL", "alpi": "Summarizing yesterday’s deploys…", "abby": "Wants to send the invoice reminder",
            "clonara": "weekly labs failed · timeout", "galt": "Filed the Q3 receipts", "lingo": "Ready for today’s Basque drill?", "yuri": "Translation of the letter is in",
            "etxea": "needs provider — tap to set up", "alpha": "Working · media · @lingo", "launch-crew": "last run done"}


def m_row_state(state, phases=None, profile=None):
    color = {"needs-you": WARNING_TEXT, "failed": DANGER, "working": mix(profile, 0.5, "#141414") if profile else "#6b6b6b"}[state]
    return (f'<span data-state="{state}" style="display: inline-flex; align-items: center; gap: 8px; white-space: nowrap">'
            f'<span style="font-weight: 500; font-size: 12px; line-height: 1.3; color: {color}">{phases or M_STATE_TEXT[state]}</span></span>')


def m_count_badge(n, tone="danger", ring=None):
    bg = "#e08a3c" if tone == "warning" else "#c14545"
    fg = "#141414" if tone == "warning" else "#ffffff"
    size = BADGE["size"]["mobile"]
    return (f'<span style="position: absolute; left: 100%; bottom: 100%; margin: 0 0 -8px -8px; min-width: {size}px; height: {size}px; padding: 0 4px; border-radius: {R_PILL}px; background: {bg}; '
            f'color: {fg}; font-family: {BADGE_FONT}; font-weight: {BADGE["weight"]}; font-size: 12px; line-height: {size}px; text-align: center; box-sizing: border-box; white-space: nowrap">{n}</span>')


def m_bell_dot(color="#c14545"):
    return f'<span style="position: absolute; top: -2px; right: -2px; width: 8px; height: 8px; border-radius: 999px; background: {color}"></span>'


def m_glyph(kind, color, name="", unfolded=False, outlined=False, working=False, phases=None, px=24):
    import marks
    state = "paused" if unfolded else "needs" if outlined else "working" if working else "idle"
    if kind == "workgroup":
        phase = tuple(int(n) for n in phases.split("/")) if working and phases else None
        return marks.workgroup(color, px, "running" if working else "paused" if unfolded else "idle", phase=phase)
    return marks.profile(name, color, px, state)


def m_roster_row(name, color, kind="profile", ts="", state=None, phases=None, selected=False, unread=False, compact=True, dim=False, href="Fold-Chat.dc.html", paused=False, offline=False):
    needs = state == "needs-you"
    muted = dim or paused
    unfolded = paused or offline
    meta = []
    if ts:
        meta.append(f'<span style="font-weight: 500; font-size: 12px; line-height: 1; color: {"#454545" if selected else "#6b6b6b"}">{ts}</span>')
    if paused:
        meta.append('<span style="font-weight: 500; font-size: 12px; line-height: 1; color: #6b6b6b">paused</span>')
    if state:
        meta.append(m_row_state(state, phases, color))
    meta_html = f'<span style="display: flex; flex-direction: column; align-items: flex-end; justify-content: center; gap: 4px; flex-shrink: 0">{"".join(meta)}</span>' if meta else ""
    glyph_args = (kind, color, name, unfolded, dim and kind == "profile", state == "working", phases)
    if compact:
        weight = 600 if (unread or needs) else 500 if selected else 400
        ink = "#6b6b6b" if muted else "#141414" if (unread or selected or needs) else "#454545"
        return (f'<a href="{href}" aria-current="{"true" if selected else "false"}" style="position: relative; display: flex; align-items: center; gap: 12px; min-height: 44px; margin: 0 12px; padding: 8px 12px; border-radius: {R_CONTROL}px; box-sizing: border-box; '
                f'background: {SELECTED_FILL if selected else "transparent"}; text-decoration: none; color: inherit">'
                f'<span style="width: 24px; display: inline-flex; justify-content: center">{m_glyph(*glyph_args)}</span>'
                f'<span style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 15px; font-weight: {weight}; line-height: 21px; color: {ink}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{name}</span></span>{meta_html}</a>')
    weight = 700 if (unread or needs) else 600
    preview = PREVIEWS.get(name, "3 members · hub @doc")
    title = f'<span style="font-size: 15px; font-weight: {weight}; line-height: 21px; color: {"#6b6b6b" if muted else "#141414"}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{name}</span>'
    return (f'<a href="Phone-Chat.dc.html" style="display: flex; align-items: center; gap: 12px; min-height: 64px; margin: 0 8px; padding: 8px 8px; border-radius: {R_CONTROL}px; box-sizing: border-box; background: {SELECTED_FILL if selected else "transparent"}; text-decoration: none; color: inherit">'
            f'<span style="width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{m_glyph(*glyph_args, px=40)}</span>'
            f'<span style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px">{title}'
            f'<span style="font-size: 14px; line-height: 20px; color: #454545; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{preview}</span></span>{meta_html}</a>')


def m_roster_label(label, add=True, gutter=12):
    plus = f'<button aria-label="New {label.lower()[:-1]}" class="m-chrome" style="width: 44px; height: 44px; margin: -6px -10px -6px 0">{mi("plus", 20, "#454545")}</button>' if add else ""
    return f'<div style="display: flex; align-items: center; gap: 8px; min-height: 32px; margin-top: 16px; padding: 0 {gutter + 12}px">{m_eyebrow(label, "#6b6b6b", 500, 0, 14, "flex: 1")}{plus}</div>'


def m_tile(name, color, state="idle", ring="#ffffff"):
    from brand_boards import app_name
    import marks
    pip = ""
    if state in ("needs", "failed"):
        pip = (f'<span style="position: absolute; top: -2px; right: -2px; width: 10px; height: 10px; border-radius: 999px; '
               f'background: {"#e08a3c" if state == "needs" else "#c14545"}; box-shadow: 0 0 0 2px {ring}"></span>')
    return (f'<a href="Phone-Chat.dc.html" data-tile="{name}" style="display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; padding: 8px 0; text-decoration: none">'
            f'<span style="position: relative; display: inline-flex; width: 48px; height: 48px">{marks.profile(name, color, 48, state)}{pip}</span>'
            f'{app_name(name, 14, None if name == FRONT else color, "#ffffff")}</a>')


def m_tiles(compact=False):
    tiles = "".join(m_tile(n, c, {"needs-you": "needs", "failed": "failed", "working": "working"}.get(M_STATES.get(n, (None,))[0], "idle"), "#f6f6f6" if compact else "#ffffff")
                    for n, c, _, _ in sorted(PROFILES, key=lambda p: p[0] != FRONT) if n == FRONT or n in M_PINNED)
    return f'<div aria-label="Pinned" style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); padding: 4px 4px 8px">{tiles}</div>'


def m_roster(selected="doc", compact=True, wg_selected=False, offline=False, tiles=True):
    gutter = 12 if compact else 4

    def prow(name, col, ts):
        state, phases = M_STATES.get(name, (None, None))
        if offline and state == "working":
            state, phases = None, None
        return m_roster_row(name, col, ts=ts, state=state, phases=phases, selected=compact and name == selected, unread=name == "yuri", compact=compact, dim=name == "etxea", paused=name == "galt", offline=offline)

    rows = "".join(prow(n, c, t) for n, c, t, _ in PROFILES if n not in M_PINNED and n != FRONT)
    wgs = "".join((m_roster_row("alpha", "#9b5ad9", "workgroup", state=None if offline else "working", phases=None if offline else "2/4", selected=wg_selected, compact=compact, offline=offline),
                   m_roster_row("launch-crew", "#f0b447", "workgroup", ts="2h", compact=compact, offline=offline)))
    return f'{m_tiles(compact) if tiles else ""}{m_roster_label("Profiles", True, gutter)}{rows}{m_roster_label("Workgroups", True, gutter)}{wgs}'


CONN_STATUS = {"online": ("online", "#3fb37a", "#217a45"), "offline": ("offline · retrying…", "#c14545", "#b73737"), "connecting": ("connecting…", "#6b6b6b", "#6b6b6b"),
               "auth-failed": ("sign-in failed", "#c14545", "#b73737"), "disabled": ("disabled", "#6b6b6b", "#6b6b6b"), "ended": ("ended", "#6b6b6b", "#6b6b6b")}


def m_conn_header(ring="#f6f6f6", collapse=True, bg="#f6f6f6", selected=False, status="online"):
    word, dot_color, word_color = CONN_STATUS[status]
    phone = not collapse
    tail = (f'<button aria-label="Hide sidebar" class="m-chrome">{mi("panel", 20, "#454545")}</button>' if collapse
            else f'<button aria-label="Filter profiles and workgroups" class="m-chrome">{mi("search", 20, "#454545")}</button>')
    state = "" if status == "online" else f'<span style="min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; font-size: 14px; color: {word_color}">{word}</span>'
    name_px = 20 if phone else 16
    return (f'<div style="display: flex; align-items: center; height: 52px; box-sizing: border-box; padding: 8px 12.5px 0 4px; background: {bg}; flex-shrink: 0">'
            f'<span role="button" aria-label="Connection casa, 100.99.29.84:49200, {word}" style="display: inline-flex; align-items: center; gap: 8px; min-width: 0; height: 44px; padding: 0 12px; border-radius: 999px; {"background: " + SELECTED_FILL + ";" if selected else ""}">'
            f'<span style="font-weight: 600; font-size: {name_px}px; line-height: 1.3; color: #141414; white-space: nowrap">casa</span>'
            f'<span style="width: 8px; height: 8px; border-radius: 999px; background: {dot_color}; flex-shrink: 0"></span>{state}{mi("chev-d", 16, "#6b6b6b")}</span>'
            f'<span style="flex: 1"></span>{tail}</div>')


def m_shell_footer(ring="#f6f6f6", border=False, icons_only=False):
    wrap = '<span style="position: relative; display: inline-flex">'
    caption = lambda label: "" if icons_only else f'<span style="font-weight: 500; font-size: 12px; line-height: 1.35; color: #454545; white-space: nowrap">{label}</span>'
    entry = lambda icon, label, aria: (f'<span role="button" aria-label="{aria}" style="{"width: 40px" if icons_only else "flex: 1"}; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; min-height: 44px; padding: 0; border-radius: 999px">'
                                       f'{icon}{caption(label)}</span>')
    bell = wrap + mi("role:notifications", 24 if not icons_only else 20, "#454545") + m_bell_dot() + "</span>"
    activity = wrap + mi("role:activity", 24 if not icons_only else 20, "#454545") + m_bell_dot("#e08a3c") + "</span>"
    pane_extra = (entry(mi("search", 20, "#454545"), "", "Filter profiles and workgroups") + entry(mi("sun-moon", 20, "#454545"), "", "Theme: System")) if icons_only else ""
    version = f'<span style="flex: 1; min-width: 0; display: flex; justify-content: flex-end; padding-right: 10px; font-size: 12px; font-weight: 500; color: #6b6b6b; white-space: nowrap">{app_version("mobile")}</span>' if icons_only else ""
    return (f'<div style="min-height: {44 if icons_only else 64}px; padding: {"0 8px" if icons_only else "8px 8px 12px"}; display: flex; align-items: center">'
            f'{entry(mi("role:settings", 24 if not icons_only else 20, "#454545"), "Settings", "Settings")}{entry(bell, "Notifications", "Notifications · 1 unread")}{entry(activity, "Activity", "Activity · 2 need you")}{pane_extra}{version}'
            f'</div>')


def m_sidebar(h, selected="doc", badge="1", conn_selected=False, wg_selected=False):
    return f"""<div style="width: 280px; height: {h}px; flex-shrink: 0; box-sizing: border-box; background: #f6f6f6; display: flex; flex-direction: column">
{m_conn_header(selected=conn_selected)}
<div style="flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column">{m_roster(selected, True, wg_selected)}</div>
{m_shell_footer(icons_only=True)}
</div>"""


def m_chat_details(long=False, large=False):
    size, mono = (20, 15) if large else (15, 12)
    if long:
        model, provider = "studio-archive-instruct-32b-q4_k_m-2026-09-10", "Ollama"
        context, cost = ("123K", "/128K", 0.96), ("$82.15", "/$100.00", 0.8215)
    else:
        model, provider = "deepseek-v4.1-flash", "OpenRouter"
        context, cost = ("36K", "/1.0M", 0.04), ("$0.07", "/$1.00", 0.07)

    def row(label, body, inline=False):
        layout = ("flex-wrap: wrap; align-content: center; align-items: center; justify-content: space-between; gap: 4px 12px; min-height: 44px" if inline else
                  "flex-direction: column; gap: 8px; padding: 8px 0")
        return (f'<div style="display: flex; {layout}"><span style="flex-shrink: 0; font-size: {size}px; font-weight: 500; '
                f'color: #454545">{label}</span>{body}</div>')

    value = lambda text: f'<span style="font-family: {MONO}; font-size: {mono}px; color: #454545">{text}</span>'
    return (f'<div role="dialog" aria-label="doc details" style="max-width: 360px; box-sizing: border-box; padding: 12px 16px 16px; '
            f'border-radius: {R_SURFACE}px; background: var(--bg-elev, #ffffff); {FLOAT_EDGE}; overflow-wrap: anywhere; overflow-y: auto">'
            f'{row("Model", value(model))}{row("Provider", value(provider), inline=True)}'
            f'{row("Context", meter(*context, label="Context window", detail_size=mono))}'
            f'{row("Cost today", meter(*cost, label="Daily budget", detail_size=mono))}</div>')


def m_chat_header(title, accent, meta_items=(), two_pane=False, back=True, details_open=False):
    from brand_boards import app_name
    more = f'<button aria-label="More" class="m-chrome">{mi("more", 20, "#141414")}</button>'
    sessions = f'<button aria-label="Sessions" class="m-chrome">{mi("history", 20, "#454545")}</button>'
    if two_pane:
        sep = '<span style="flex: none; width: 1px; height: 10px; background: rgba(20,20,20,0.14)"></span>'
        return (f'<div style="flex: none; padding: 8px 16px; background: #ffffff">'
                f'<div style="display: flex; align-items: center; gap: 12px">{identity_glyph(title, accent, 28)}'
                f'<span style="flex: 1">{app_name(title, 20, accent, "#ffffff")}</span><div style="display: flex">{sessions}{more}</div></div>'
                f'<div style="display: flex; align-items: center; gap: 16px; white-space: nowrap; overflow-x: auto; scrollbar-width: none">{sep.join(meta_items)}</div></div>')
    popover = f'<div style="position: absolute; z-index: 3; top: 86px; width: 360px; max-width: calc(100% - 16px)">{m_chat_details()}</div>' if details_open else ""
    return m_phone_header(identity_glyph(title, accent, 40), app_name(title, 16, accent, "#f2f2f2"), sessions + more, f"{title}, profile details", back, popover, details_open)


def m_phone_header(mark_html, name_html, actions_html, label, back=True, popover="", open_=False, pill_extra="", compact=False, side=88):
    fade = '<div style="position: absolute; left: 0; right: 0; top: 100%; height: 16px; background: linear-gradient(#ffffff, transparent); pointer-events: none"></div>'
    disc = lambda inner, side: f'<span style="position: absolute; {side}: 16px; top: {4 if compact else 2}px; {"max-width: 36%; " if side == "right" else ""}display: inline-flex; align-items: center; border-radius: 999px; background: #f2f2f2">{inner}</span>'
    back_html = disc(f'<button aria-label="Back" class="m-chrome">{mi("back", 20, "#141414")}</button>', "left") if back else ""
    pill_fill = "rgba(20,20,20,0.12)" if open_ else "#f2f2f2"
    button = f'<span role="button" aria-expanded="{"true" if open_ else "false"}" aria-label="{label}" style="min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{name_html}</span>'
    if compact:
        pill = (f'<span style="display: inline-flex; align-items: center; gap: 8px; min-height: 44px; max-width: 100%; box-sizing: border-box; padding: 0 12px 0 8px; border-radius: 999px; background: {pill_fill}">'
                f'{mark_html}{button}{pill_extra}</span>')
        hero = f'<span style="align-self: stretch; display: flex; justify-content: center; min-width: 0; margin: 0 {side + 8}px 0 {52 if back else 8}px">{pill}</span>'
    else:
        pill = (f'<span style="display: inline-flex; align-items: center; gap: 8px; min-height: 32px; max-width: 100%; box-sizing: border-box; padding: 0 12px; border-radius: 999px; background: {pill_fill}">'
                f'{button}{pill_extra}</span>')
        hero = f'<span style="display: flex; flex-direction: column; align-items: center; gap: 2px; max-width: 100%">{mark_html}{pill}</span>'
    return (f'<div style="position: relative; z-index: 2; flex-shrink: 0; display: flex; flex-direction: column; align-items: center; padding: 4px 16px 4px; background: #ffffff">'
            f'{hero}{back_html}{disc(actions_html, "right")}{fade}{popover}</div>')


def m_thread(accent, pane=False, warning=False):
    from conversation_boards import answer_with_warning, m_agent_text, m_user, work_line
    if warning:
        thread = m_user("Pause the weekly digest.", accent, pane) + answer_with_warning(mobile=True)
    else:
        thread = "\n".join((
            m_user("Pull my last three lipid panels and tell me what moved.", accent, pane),
            work_line("done", secs="5s", steps=3, phone=True),
            m_agent_text("Triglycerides moved most: <strong>142 → 88 mg/dL</strong> since March. LDL-P eased to 1,180 nmol/L; HDL held at 68.", more=True),
        ))
    return f"""<div style="flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; justify-content: flex-end; gap: 10px; padding-bottom: 12px">
{thread}
</div>"""


def m_composer(name="doc"):
    from conversation_boards import m_composer as composer
    return composer(name=name, chip="", accent=DOC_ACCENT)


def phone_chat(warning=False):
    body = f"""<div style="display: flex; flex-direction: column; height: 100%">
{m_chat_header("doc", DOC_ACCENT)}
{m_thread(DOC_ACCENT, warning=warning)}
{m_composer()}
</div>
"""
    return page("Phone · chat, unsaved answer" if warning else "Phone · chat", 390, 844, body)


def phone_reading():
    from conversation_boards import m_agent_text, m_jump, m_reading_header, m_user, m_wide_draft
    thread = (m_agent_text("The preview keeps all existing conversations and their attachments. "
                           "You can open an older chat and pick up where you left off.<br><br>"
                           "<strong>Before rollout</strong><br>Save a draft, switch profiles and come back. Check that the cursor stays in place.")
              + m_user("How do I keep my notes?", ALPI_ACCENT, False)
              + m_agent_text("Open the conversation on your phone. The notes stay with the original thread.<br><br>"
                             "You can also select a passage and copy it to a new message.", more=True)
              + m_user("Check the tablet too.", ALPI_ACCENT, False))
    body = (f'<div style="display: flex; flex-direction: column; height: 100%">'
            f'<div style="position: relative; flex: 1; min-height: 0; overflow: hidden">'
            f'<div style="display: flex; flex-direction: column; gap: 16px; padding-top: 12px; '
            f'mask-image: linear-gradient(transparent, rgba(0,0,0,0.12) 38px, black 60px)">{thread}</div>'
            f'<div style="position: absolute; inset: 0 0 auto">{m_reading_header()}</div>'
            f'<div style="position: absolute; bottom: 16px; left: calc(50% - 22px)">{m_jump()}</div></div>{m_wide_draft()}</div>')
    return page("Phone · reading history", 390, 844, body)


def phone_chat_details():
    body = f"""<div style="display: flex; flex-direction: column; height: 100%">
{m_chat_header("doc", DOC_ACCENT, details_open=True)}
{m_thread(DOC_ACCENT)}
{m_composer()}
</div>
"""
    return page("Phone · chat, profile details", 390, 844, body)


def fold_chat(warning=False):
    items = [f'<span style="font-family: {MONO}; font-size: 13px; color: #454545">deepseek-v4.1-flash</span>',
             meter("24K", "/1.0M", 0.024, label="Context window"), meter("$0.00", "/$1.00", 0, label="Daily budget")]
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(884)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_chat_header("doc", DOC_ACCENT, items, two_pane=True, back=False)}
<div style="flex: 1; min-height: 0; display: flex; flex-direction: column; max-width: 720px; width: 100%; align-self: center; box-sizing: border-box">{m_thread(DOC_ACCENT, pane=True, warning=warning)}</div>
<div style="max-width: 720px; width: 100%; align-self: center; box-sizing: border-box">{m_composer()}</div>
</div>
</div>
"""
    return page("Fold · chat, unsaved answer" if warning else "Fold · chat, two panes", 852, 884, body)


def m_activity_row(icon, title, sub, tone="quiet", action="", when="", separate=False):
    tint = {"warning": WARNING_TEXT, "accent": ALPI_ACCENT, "danger": DANGER, "quiet": "#6b6b6b"}[tone]
    lead = icon if icon.startswith("<") else mi(icon, 20, tint)
    chip = f'<span style="display: inline-flex; align-items: center; padding: 8px 12px; border-radius: 999px; background: #141414; color: #ffffff; font-weight: 600; font-size: 14px; line-height: 20px; white-space: nowrap">{action}</span>' if action else ""
    at = f'<span style="font-weight: 500; font-size: 15px; color: #454545">{when}</span>' if when else ""
    right = 8 if separate else 16
    main = (f'<div role="button" style="flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 8px {right}px 8px 16px; box-sizing: border-box">{lead}'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-weight: 500; font-size: 16px; line-height: 20.8px; color: #141414">{title}</span>'
            f'<span style="font-size: 14px; line-height: 18.2px; color: {tint if tone in ("danger", "warning") else "#6b6b6b"}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{sub}</span></div>{at}{"" if separate else chip}</div>')
    if not separate:
        return main
    return f'<div style="display: flex; align-items: center">{main}<span role="button" style="display: inline-flex; align-items: center; justify-content: center; min-width: 44px; min-height: 44px; padding: 0 16px 0 8px; box-sizing: border-box">{chip}</span></div>'


def m_activity_list():
    import mobile_attention_studies as ms
    return ms.activity_list()


def phone_activity():
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("Activity", "Across profiles", glyph="")}
{m_activity_list()}
</div>
"""
    return page("Phone · activity", 390, PHONE_ACTIVITY_H, body)


def fold_activity():
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(FOLD_ACTIVITY_H, selected="")}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_screen_header("Activity", "Across profiles", glyph="", wide=True, back=False)}
<div style="max-width: 720px; width: 100%; align-self: center">{m_activity_list()}</div>
</div>
</div>
"""
    return page("Fold · activity", 852, FOLD_ACTIVITY_H, body)


def fold_home():
    import marks
    mark = f'<span style="display: inline-flex">{marks.twin(72, "idle", seed="home-alive")}</span>'
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(884, selected="")}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_empty_state("Pick a profile or a workgroup", "Their chats open here.", "New profile", mark=mark)}
</div>
</div>
"""
    return page("Fold · nothing selected", 852, 884, body)


def phone_roster():
    body = f"""<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">
{m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff")}
<div style="flex: 1; min-height: 0; overflow: hidden">{m_tiles()}{_ms().needs_band()}{m_roster(compact=False, tiles=False)}</div>
{m_shell_footer(ring="#ffffff", border=True)}
</div>
"""
    return page("Phone · roster", 390, 844, body)


WG_LIST = (("release-train", "#df4b9d", "Needs you · approval · @yuri", "now", "needs", "needs", None),
           ("upgrade-build", "#3899e2", "Working · build · @pixel", "2m", "active", "running", (2, 4)),
           ("alpha", "#9b5ad9", "Working · media · @lingo", "4m", "active", "running", (3, 4)),
           ("launch-crew", "#f0b447", "Queued · #2", "9m", "queued", "queued", None),
           ("digest", "#9b5ad9", "last run done", "2h", "idle", "idle", None),
           ("weekly-report", "#3899e2", "Report for the week is in", "1d", "idle", "idle", None),
           ("triage", "#f36a8a", "last run done", "3d", "idle", "idle", None))


def m_wg_list_row(name, color, line, ts, tone, state, phase):
    import marks
    ink = WARNING_TEXT if tone == "needs" else "#454545"
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 64px; margin: 0 8px; padding: 8px; border-radius: {R_CONTROL}px; box-sizing: border-box">'
            f'<span style="width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{marks.workgroup(color, 40, state, phase=phase)}</span>'
            f'<span style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 15px; font-weight: 600; line-height: 21px; color: #141414; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{name}</span>'
            f'<span style="font-size: 14px; line-height: 20px; color: {ink}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{line}</span></span>'
            f'<span style="flex-shrink: 0; font-weight: 500; font-size: 12px; color: #6b6b6b">{ts}</span></div>')


def m_all_workgroups(count):
    return (f'<div role="button" aria-label="All workgroups, {count}" style="display: flex; align-items: center; gap: 8px; min-height: 44px; margin: 4px 16px 0; padding: 0 16px; border-radius: {R_SURFACE}px; background: {M_FILL}">'
            f'<span style="flex: 1; font-weight: 500; font-size: 15px; color: #141414">All workgroups</span><span style="font-size: 15px; color: #6b6b6b">{count}</span>{mi("chev-r", 20, "#b4b4b4")}</div>')


def m_count_segmented(options, value):
    cells = "".join(
        f'<span role="radio" aria-checked="{"true" if o == value else "false"}" style="flex: 1; height: 44px; padding: 0 8px; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; border-radius: 999px; white-space: nowrap; '
        f'{"background: #ffffff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12);" if o == value else ""}{"opacity: 0.45;" if n == 0 and o != value else ""} font-size: 15px; font-weight: {600 if o == value else 400}; color: {"#141414" if o == value else "#454545"}">{o} {n}</span>' for o, n in options)
    return f'<div role="radiogroup" style="display: flex; gap: 2px; padding: 4px; border-radius: 999px; background: #f2f2f2">{cells}</div>'


def phone_roster_workgroups():
    rows = "".join(m_wg_list_row(*w) for w in WG_LIST[:5])
    body = f"""<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">
{m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff")}
<div style="flex: 1; min-height: 0; overflow: hidden">{m_roster_label("Workgroups", True, 4)}{rows}{m_all_workgroups(59)}</div>
{m_shell_footer(ring="#ffffff", border=True)}
</div>
"""
    return page("Phone · roster, workgroups", 390, 844, body)


def phone_workgroups():
    groups = (("Needs you · 1", WG_LIST[:1], WARNING_TEXT), ("Working · 2", WG_LIST[1:3], "#6b6b6b"), ("Queued · 1", WG_LIST[3:4], "#6b6b6b"), ("Idle · 55", WG_LIST[4:], "#6b6b6b"))
    listed = "".join(f'<div style="padding: 16px 16px 4px">{m_eyebrow(label, tone)}</div>' + "".join(m_wg_list_row(*w) for w in rows) for label, rows, tone in groups)
    search = (f'<div style="margin: 0 16px 8px; display: flex; align-items: center; gap: 8px; height: 48px; padding: 0 16px; border-radius: {R_CONTROL}px; {M_WELL}; box-sizing: border-box">'
              f'{mi("search", 20, "#6b6b6b")}<span style="font-size: 15px; color: #6b6b6b">Search workgroups</span></div>')
    body = f"""<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">
{m_screen_header("Workgroups", "59 · 2 working · 1 needs you", glyph="")}
{search}
<div style="padding: 0 16px 4px">{m_count_segmented((("All", 59), ("Active", 3), ("Queued", 1), ("Paused", 0)), "All")}</div>
<div style="flex: 1; min-height: 0; overflow: hidden">{listed}</div>
</div>
"""
    return page("Phone · workgroups", 390, 844, body)


def phone_notifications():
    from notif_studies import VIEW, phone_triage
    body = f"""<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">
{m_screen_header("Notifications", "2 unread", glyph="", right=m_button("Mark all read", "ghost", "md"))}
{phone_triage(VIEW)}
</div>
"""
    return page("Phone · notifications", 390, 844, body)


def phone_notification_page():
    from notif_studies import VIEW, phone_page_nav, phone_reader
    body = f"""<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">
{m_screen_header("", "", glyph="", right=phone_page_nav(VIEW))}
{phone_reader(VIEW)}
</div>
"""
    return page("Phone · notification", 390, 844, body)


PHONE_ACTIVITY_H = 1024
FOLD_ACTIVITY_H = 984


PHONE_SETTINGS_H = 3960
FOLD_SETTINGS_H = 3780


def _ms():
    import mobile_attention_studies as ms
    return ms


def phone_profile_settings():
    from approval_parts import phone_saved
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("doc", "Profile · settings", named=True)}
{_ms().settings_head_chips("Overview")}
{_ms().settings_summary()}
{m_section("Overview", main=True)}
{m_group(
    m_row("Paused", "paused profiles can't be chatted and sort last in new-chat", control=switch(False, DOC_ACCENT, "Paused"), chevron=False),
    m_row("Providers", "openrouter", "1"),
    m_row("Model", "", "deepseek-v4.1-flash"),
    m_row("Reasoning", "how hard the model thinks before answering", "default"),
    m_row("Fast model", "side-tasks and delegation", "Profile model"),
    m_row("Deep model", "escalation and deep research", "Profile model"),
    m_row("Vision model", "images and screenshots", "Profile model"),
    m_row("Budget", "daily spend cap", control=meter("$0.00", "/$1.00", 0)),
    m_row("Workspace", "", "/data/workspace/doc"),
    m_row("Appearance", "", control='<span style="display: inline-flex; align-items: center; gap: 8px">' + identity_glyph("doc", DOC_ACCENT, 28) + '<span style="font-size: 14px; font-weight: 500; color: #454545">blue bell</span><span style="font-family: ' + MONO + '; font-size: 13px; font-weight: 500; color: #6b6b6b">#3899e2</span></span>', sep=False),
)}
{m_section("Usage", "last 14 days")}
{m_group(
    m_band(usage_chart(ground="transparent", narrow=True)),
)}
{m_section("Identity", "how peers see this agent")}
{m_group(
    m_row("Ancestral, lab-savvy personal doctor; food-first, skeptical of mainstream dogma", sep=False),
)}
{m_section("Abilities", main=True)}
{m_group(
    m_row("Skills", "instructions loaded on demand", "5"),
    m_row("Memories", "User · memory · agent", "3 files"),
    m_row("Tools", "native callable functions", "view"),
    m_row("Schedule", "disable · fire · delete · add new", "4 jobs"),
    m_row("MCP servers", "add, remove, inspect tools", "0"),
    m_row("Email", "IMAP / Gmail accounts", control=pill("No accounts yet")),
    m_row("Voice", "", "Alvaro · Spanish (ES) · male"),
    m_row("Auto-read replies", "reads each agent reply aloud as it arrives — never your messages", control=switch(False, DOC_ACCENT, "Auto-read replies"), chevron=False, sep=False),
)}
{m_section("Safety", main=True)}
{m_group(
    m_row("Terminal sandbox", "shell commands run isolated", control=switch(False, DOC_ACCENT, "Terminal sandbox"), chevron=False),
    m_row("Sandbox network", "enable terminal sandbox first", control=switch(False, DOC_ACCENT, "Sandbox network", disabled=True), chevron=False, sep=False),
)}
{phone_saved()}
{m_section("Peers", main=True)}
{m_group(
    m_row("Public key", "tap to copy", "X+iAJ/6f…lNs=", chevron=False),
    m_row("Port", "ALP listener · set from alpi setup on the daemon's machine", "7423", chevron=False),
    m_row("Concurrency", "active workgroup pipelines at once", "unlimited"),
    m_row("Peers", "", "0"),
    m_row("Workgroups", "", "0", chevron=False, sep=False),
)}
{m_section("Machine", main=True)}
{m_group(
    m_row("Update alpi", "installs the newest alpi and restarts", control=m_button("Update"), chevron=False),
    m_row("Restart daemon", "exits the daemon · supervisor relaunches · reconnects automatically", control=m_button("Restart"), chevron=False),
    m_row("Home", "", "~/.alpi/profiles/doc", chevron=False, sep=False),
)}
{m_section("Storage", "disk footprint")}
{m_group(
    m_row("sessions", "42 files", "3.1 MB", chevron=False),
    m_row("skills", "18 files", "212 kb", chevron=False),
    m_row("memories", "3 files", "14 kb", chevron=False),
    m_row("knowledge", "1 file", "6.4 MB", chevron=False),
    m_row("Reclaim space", "caches, logs, old transcripts, index bloat", sep=False),
)}
{m_section("Danger zone")}
{m_group(
    m_row("Delete profile", "removes identity, memory, skills, schedule from disk. Cannot be undone.", danger=True, sep=False),
)}
{m_section("Machine", "a daemon that cannot update itself")}
{m_group(
    m_row("Update alpi", UPDATE_STEP, chevron=False, helper_lines=2),
    m_row("Restart daemon", "exits the daemon · supervisor relaunches · reconnects automatically", control=m_button("Restart"), chevron=False, sep=False),
)}
</div>
"""
    return page("Phone · profile settings", 390, PHONE_SETTINGS_H, body)


def fold_profile_settings():
    from approval_parts import fold_saved
    inner = fold_column(f"""{_ms().settings_summary()}
{m_section("Overview", main=True)}
{m_wide_row("Paused", "paused profiles can't be chatted and sort last in new-chat", control=switch(False, DOC_ACCENT, "Paused"), chevron=False)}
{m_wide_row("Providers", "API keys + local Ollama", control='<span style="display: inline-flex; align-items: center; padding: 4px 10px; border-radius: ' + str(R_CHIP) + 'px; background: ' + FIELD + '; font-family: ' + MONO + '; font-size: 14px; color: #454545">openrouter</span>')}
{m_wide_row("Model", "", "deepseek-v4.1-flash")}
{m_wide_row("Reasoning", "how hard the model thinks before answering", "default")}
{m_wide_row("Fast model", "side-tasks and delegation", "Profile model")}
{m_wide_row("Deep model", "escalation and deep research", "Profile model")}
{m_wide_row("Vision model", "images and screenshots", "Profile model")}
{m_wide_row("Budget", "daily spend cap", control=meter("$0.00", "/$1.00", 0))}
{m_wide_row("Workspace", "", "/data/workspace/doc")}
{m_wide_row("Appearance", "", control='<span style="display: inline-flex; align-items: center; gap: 8px">' + identity_glyph("doc", DOC_ACCENT, 28) + '<span style="font-size: 14px; font-weight: 500; color: #454545">blue bell</span><span style="font-family: ' + MONO + '; font-size: 13px; font-weight: 500; color: #6b6b6b">#3899e2</span></span>')}
{m_wide_section("Usage", "last 14 days")}
{m_group(m_band(usage_chart(ground="transparent", narrow=True)))}
{m_wide_section("Identity", "how peers see this agent")}
{m_group(m_row("Ancestral, lab-savvy personal doctor; food-first, skeptical of mainstream dogma", sep=False))}
{m_section("Abilities", main=True)}
{m_wide_row("Skills", "instructions loaded on demand", "5")}
{m_wide_row("Memories", "User · memory · agent", "3 files")}
{m_wide_row("Tools", "native callable functions", "view")}
{m_wide_row("Schedule", "disable · fire · delete · add new", "4 jobs")}
{m_wide_row("MCP servers", "add, remove, inspect tools", "0")}
{m_wide_row("Email", "IMAP / Gmail accounts", control=pill("No accounts yet"))}
{m_wide_row("Voice", "", "Alvaro · Spanish (ES) · male")}
{m_wide_row("Auto-read replies", "reads each agent reply aloud as it arrives — never your messages", control=switch(False, DOC_ACCENT, "Auto-read replies"), chevron=False)}
{m_section("Safety", main=True)}
{m_wide_row("Terminal sandbox", "shell commands run isolated", control=switch(False, DOC_ACCENT, "Terminal sandbox"), chevron=False)}
{m_wide_row("Sandbox network", "enable terminal sandbox first", control=switch(False, DOC_ACCENT, "Sandbox network", disabled=True), chevron=False)}
{fold_saved()}
{m_section("Peers", main=True)}
{m_wide_row("Public key", "tap to copy", "X+iAJ/6f…lNs=", chevron=False)}
{m_wide_row("Port", "ALP listener · set from alpi setup on the daemon's machine", "7423", chevron=False)}
{m_wide_row("Concurrency", "active workgroup pipelines at once", "unlimited")}
{m_wide_row("Peers", "", "0")}
{m_wide_row("Workgroups", "", "0", chevron=False)}
{m_section("Machine", main=True)}
{m_wide_row("Update alpi", "installs the newest alpi and restarts", control=m_button("Update"), chevron=False)}
{m_wide_row("Restart daemon", "exits the daemon · supervisor relaunches · reconnects automatically", control=m_button("Restart"), chevron=False)}
{m_wide_row("Home", "", "~/.alpi/profiles/doc", chevron=False)}
{m_wide_section("Storage", "disk footprint")}
{m_wide_row("sessions", "42 files", "3.1 MB", chevron=False)}
{m_wide_row("skills", "18 files", "212 kb", chevron=False)}
{m_wide_row("memories", "3 files", "14 kb", chevron=False)}
{m_wide_row("knowledge", "1 file", "6.4 MB", chevron=False)}
{m_wide_row("Reclaim space", "caches, logs, old transcripts, index bloat")}
{m_wide_section("Danger zone")}
{m_wide_row("Delete profile", "removes identity, memory, skills, schedule from disk. Cannot be undone.", danger=True)}
{m_wide_section("Machine", "a daemon that cannot update itself")}
{m_wide_row("Update alpi", UPDATE_STEP, chevron=False)}
{m_wide_row("Restart daemon", "exits the daemon · supervisor relaunches · reconnects automatically", control=m_button("Restart"), chevron=False)}
""", top=0)
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(FOLD_SETTINGS_H)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_screen_header("doc", "Settings", wide=True, named=True, meta=[f'<span style="font-family: {MONO}; font-size: 14px; color: #454545">deepseek-v4.1-flash</span>', meter("$0.00", "/$1.00", 0)])}
{_ms().settings_head_chips("Overview")}
{inner}
</div>
</div>
"""
    return page("Fold · profile settings", 852, FOLD_SETTINGS_H, body)



def wg_budget_band():
    return m_band(f'''<div style="display: flex; flex-direction: column; gap: 10px"><div style="display: flex; align-items: baseline; gap: 10px"><span style="font-weight: 600; font-size: 28px; line-height: 1; letter-spacing: -0.018em; color: #141414">$0.40</span><span style="font-family: {MONO}; font-size: 15px; color: #6b6b6b">of <span style="color: #454545">$5.00</span> · 8%</span><span style="flex: 1"></span>{m_button("Edit", "ghost")}</div><span style="display: block; height: 6px; border-radius: 999px; background: rgba(20,20,20,0.07); overflow: hidden"><span style="display: block; width: 8%; height: 100%; background: {ALPI_ACCENT}"></span></span></div>''')


def phone_wg_settings():
    from wg_settings_studies import LAUNCH, PIPELINES, RUN, m_invites_group, m_members_group, m_pipelines_group
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("alpha", "Workgroup · hub", accent=ALPI_ACCENT, named="ink", glyph=_wg_mark(ALPI_ACCENT, 20))}
{m_section("Overview")}
{m_group(
    m_row("Hub", "", "@mira", chevron=False),
    m_row("Status", "pause stops dispatch · leave drops membership", control=pill("active", tone="success"), chevron=False),
    m_row("Auto-read messages", "reads agents' automatic messages aloud — never your directives", control=switch(False, ALPI_ACCENT, "Auto-read messages"), chevron=False),
    m_row("Waits for members", "then the round goes on", "10 min", chevron=False),
    m_row("Accent", "", control='<span style="display: inline-flex; align-items: center; gap: 8px"><span style="width: 16px; height: 16px; border-radius: 4px; background: ' + ALPI_ACCENT + '"></span><span style="font-family: ' + MONO + '; font-size: 14px; color: #454545">&#35;14110c</span></span>'),
    m_row("Id", "", "wg_4f2a…9c1e", chevron=False, sep=False),
)}
{m_section("Budget", "workgroup spend cap")}
{m_group(
    wg_budget_band(),
)}
{m_section("Usage", "last 14 days")}
{m_group(
    m_band(usage_chart(ALPI_ACCENT, "$0.00", "12K", "310", None, None, "14-day total $0.40 · 0.9M in / 22K out", ground="transparent", narrow=True)),
)}
{m_section("Briefing")}
{m_group(
    m_row("Edit briefing", "shared context every member reads first", sep=False),
)}
{m_section("Pipelines", "declared by the recipe")}
{m_pipelines_group(PIPELINES, LAUNCH, RUN)}
{m_section("Members", "7")}
{m_members_group(("mira", "scout", "muse", "quill", "lingua", "pixel", "lens"))}
{m_section("Invitations", "1 pending")}
{m_invites_group()}
{m_section("Danger zone")}
{m_group(
    m_row("Leave workgroup", "drops this profile's membership", danger=True),
    m_row("Delete workgroup", "removes it for every member. Cannot be undone.", danger=True, sep=False),
)}
</div>
"""
    return page("Phone · workgroup settings", 390, 3788, body)


def fold_wg_settings():
    from wg_settings_studies import LAUNCH, PIPELINES, RUN, m_invites_group, m_members_group, m_pipelines_group
    inner = fold_column(f"""{m_wide_section("Overview", first=True)}
{m_wide_row("Hub", "", "@mira", chevron=False)}
{m_wide_row("Status", "pause stops dispatch · leave drops membership", control=pill("active", tone="success"), chevron=False)}
{m_wide_row("Auto-read messages", "reads agents' automatic messages aloud — never your directives", control=switch(False, ALPI_ACCENT, "Auto-read messages"), chevron=False)}
{m_wide_row("Waits for members", "then the round goes on", "10 min", chevron=False)}
{m_wide_row("Id", "", "wg_4f2a…9c1e", chevron=False)}
{m_wide_section("Budget", "workgroup spend cap")}
{m_group(wg_budget_band())}
{m_wide_section("Usage", "last 14 days")}
{m_group(m_band(usage_chart(ALPI_ACCENT, "$0.00", "12K", "310", None, None, "14-day total $0.40 · 0.9M in / 22K out", ground="transparent", narrow=True)))}
{m_wide_section("Briefing")}
{m_wide_row("Edit briefing", "shared context every member reads first")}
{m_wide_section("Pipelines", "declared by the recipe")}
{m_pipelines_group(PIPELINES, LAUNCH, RUN)}
{m_wide_section("Members", "7")}
{m_members_group(("mira", "scout", "muse", "quill", "lingua", "pixel", "lens"))}
{m_wide_section("Invitations", "1 pending")}
{m_invites_group()}
{m_wide_section("Danger zone")}
{m_wide_row("Leave workgroup", "drops this profile's membership", danger=True)}
{m_wide_row("Delete workgroup", "removes it for every member. Cannot be undone.", danger=True)}
""")
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(3310, selected="", wg_selected=True)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_screen_header("alpha", "Settings", accent=ALPI_ACCENT, named="ink", glyph=_wg_mark(ALPI_ACCENT, 20), wide=True, meta=['<span style="font-family: ' + MONO + '; font-size: 14px; color: #454545">hub @mira</span>', '<span style="font-family: ' + MONO + '; font-size: 14px; color: #454545">7 members</span>', '<span style="font-family: ' + MONO + '; font-size: 14px; color: #217a45">active</span>', '<span style="font-family: ' + MONO + '; font-size: 14px; color: #6b6b6b">wg_4f2a…9c1e</span>'])}
{inner}
</div>
</div>
"""
    return page("Fold · workgroup settings", 852, 3310, body)



ACCESS_CAST = {"doc": ("squircle", "#3899e2"), "lingo": ("clover", "#9b5ad9"), "abby": ("drop", "#df4b9d"), "yuri": ("heart", "#f36a8a"), "galt": ("arch", "#6572e4")}


def access_line(scope, ground="bgPane", size=14, align="flex-start", limit=3):
    import marks
    import volume_marks as vm
    if not scope:
        return f'<span style="font-size: {size}px; color: #454545">All profiles</span>'

    def one(name):
        if name not in ACCESS_CAST:
            return f'<span title="No longer on this daemon" style="font-size: {size}px; color: #6b6b6b; text-decoration: line-through">{name}</span>'
        shape, accent = ACCESS_CAST[name]
        tone = f"light-dark({marks.name_tone(accent, PALETTES['light'][ground])}, {marks.name_tone(accent, PALETTES['dark'][ground])})"
        return (f'<span style="display: inline-flex; align-items: center; gap: 4px; white-space: nowrap">{vm.mark(shape, accent, 16, "idle", seed="access" + name, still=True)}'
                f'<span style="font-size: {size}px; font-weight: 500; color: {tone}">{name}</span></span>')

    more = f'<span title="{", ".join(scope[limit:])}" style="font-size: {size}px; color: #6b6b6b">+{len(scope) - limit}</span>' if len(scope) > limit else ""
    return f'<span aria-label="{", ".join(scope)}" style="display: inline-flex; flex-wrap: wrap; align-items: center; justify-content: {align}; gap: 4px 12px; min-width: 0">{"".join(one(n) for n in scope[:limit])}{more}</span>'


def conn_row(label, scope, meta, cost):
    return f"""<div data-tile="" style="display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 12px 16px; box-sizing: border-box">
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 15px; font-weight: 500; line-height: 21px; color: #141414">{label}</span>{access_line(scope, "card")}<span style="font-size: 12px; line-height: 16px; color: #6b6b6b">{meta}</span></div>
<span style="font-size: 15px; color: #6b6b6b">{cost}</span><span style="display: inline-flex; flex-shrink: 0">{mi("chev-r", 20, "#b4b4b4")}</span>
</div>"""


def phone_connections():
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("Connections", "Daemon · paired apps", glyph="", right=m_button("New", "primary", "md"))}
{m_section("Host", "local socket · setup, TUI, CLI", first=True)}
{m_group(
    m_row("Local host", "14 sessions · seen now", "$6.28", sep=False),
)}
{m_section("Connections", "3 paired")}
{m_group(
    conn_row("emulator-android", [], "admin · 2 devices · seen now", "$0.00"),
    conn_row("front-desk", ["lingo"], "member · 1 device · seen now · ends in 7 days", "$0.12"),
    conn_row("ops-team", ["doc", "abby", "yuri", "galt"], "member · 3 devices · seen 9m ago · ends tomorrow", "$0.44"),
)}
</div>
"""
    return page("Phone · connections", 390, 844, body)


def device_row(name, meta, wide=False):
    ctl = f'<button aria-label="Revoke {name}" class="m-chrome">{mi("x", 20, "#454545")}</button>'
    return m_wide_row(name, meta, control=ctl, chevron=False) if wide else m_row(name, meta, control=ctl, chevron=False)


def phone_connection_detail():
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("emulator-android", "Connection · admin", glyph="")}
{m_section("Overview", first=True)}
{m_group(
    m_row("Label", "", "emulator-android"),
    m_row("Role", "full control: can run commands where alpi runs", control=pill("admin", tone="warning"), chevron=False),
    m_row("Profiles", "blank = all", access_line([], "card", 15, "flex-end")),
    m_row("Session scope", "one thread per connection, or one per device", "connection"),
    m_row("Access ends", "choose a day when every device stops", "never"),
    m_row("Enabled", "this phone goes offline with it · an admin elsewhere must re-enable it", control=switch(True, ALPI_ACCENT, "Enabled"), chevron=False),
    m_row("Sessions", "", "4", chevron=False),
    m_row("Last seen", "", "now", chevron=False, sep=False),
)}
{m_section("Usage", "last 14 days")}
{m_group(
    m_band(usage_chart(ALPI_ACCENT, "$0.00", "0", "0", None, None, "14-day total $0.00 · 0 in / 0 out", empty=True, ground="transparent", narrow=True)),
)}
{m_section("Devices", "2 paired")}
{m_group(
    device_row("sdk_gphone64_arm64", "mobile · 0.4.11 · 7d ago"),
    device_row("sdk_gphone64_arm64", "mobile · 0.5.0 · now"),
    m_row("+ Add device", "one-time pairing link", chevron=False, sep=False),
)}
{m_section("Danger zone")}
{m_group(
    m_row("Delete connection", "revokes every device and its sessions. Cannot be undone.", danger=True, sep=False),
)}
</div>
"""
    return page("Phone · connection detail", 390, 1300, body)


def fold_connection_detail():
    inner = fold_column(f"""{m_wide_section("Overview", first=True)}
{m_wide_row("Label", "", "emulator-android")}
{m_wide_row("Role", "full control: can run commands where alpi runs", control=pill("admin", tone="warning"), chevron=False)}
{m_wide_row("Profiles", "blank = all", access_line([], "card", 15, "flex-end"))}
{m_wide_row("Session scope", "one thread per connection, or one per device", "connection")}
{m_wide_row("Access ends", "choose a day when every device stops", "never")}
{m_wide_row("Enabled", "this phone goes offline with it · an admin elsewhere must re-enable it", control=switch(True, ALPI_ACCENT, "Enabled"), chevron=False)}
{m_wide_row("Sessions", "", "4", chevron=False)}
{m_wide_row("Last seen", "", "now", chevron=False)}
{m_wide_section("Usage", "last 14 days")}
{m_group(m_band(usage_chart(ALPI_ACCENT, "$0.00", "0", "0", None, None, "14-day total $0.00 · 0 in / 0 out", empty=True, ground="transparent", narrow=True)))}
{m_wide_section("Devices", "2 paired")}
{device_row("sdk_gphone64_arm64", "mobile · 0.4.11 · 7d ago", wide=True)}
{device_row("sdk_gphone64_arm64", "mobile · 0.5.0 · now", wide=True)}
{m_wide_row("+ Add device", "one-time pairing link", chevron=False)}
{m_wide_section("Danger zone")}
{m_wide_row("Delete connection", "revokes every device and its sessions. Cannot be undone.", danger=True)}
""", centred=True)
    body = f"""<div style="display: flex; height: 100%">
{m_sidebar(1300, selected="", conn_selected=True)}
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_screen_header("emulator-android", "Connection · admin", glyph="", wide=True, accent=ALPI_ACCENT, meta=None)}
{inner}
</div>
</div>
"""
    return page("Fold · connection detail", 852, 1300, body)



def phone_settings():
    import marks
    from brand_boards import app_name
    body = f"""<div style="display: flex; flex-direction: column">
{m_screen_header("Settings", "This phone", glyph="")}
{m_section("This phone")}
{m_group(
    m_row("Re-pair this phone", "opens QR scanner"),
    m_row("Fingerprint unlock", "not enrolled in OS settings", control=switch(False, DOC_ACCENT, "Fingerprint unlock"), chevron=False, sep=False),
)}
{m_section("Daemon")}
{m_group(
    m_row("Connections", "paired apps, devices, pairing links, usage", sep=False),
)}
{m_section("Notifications")}
{m_group(
    m_row("System permission", "instant while alpi is open · in the background via push", control=pill("off")),
    m_row("Delivery status", "Permission denied — enable alpi in system notifications", control=pill("blocked", tone="danger"), chevron=False),
    m_row("Test notifications", "dev-only · sample notifications + routing check", sep=False),
)}
{m_section("Appearance")}
{m_group(
    m_row_below("Theme", "", m_segmented(("System", "Light", "Dark"), "Light")),
    m_row_below("Text size", "multiplies your OS text size", m_segmented(("Small", "Default", "Large", "Largest"), "Default"), sep=False),
)}
{m_section("Danger zone")}
{m_group(
    m_row("Sign out", "forgets the pairing on this phone", danger=True, sep=False),
)}
<div style="padding: 24px 20px; display: flex; justify-content: space-between; align-items: center">{m_eyebrow("About")}<span style="font-family: 'Geist Mono', monospace; font-size: 12px; color: #6b6b6b">Alpi mobile · v{app_version('mobile')}</span></div>
<div style="padding: 0 20px 28px; display: flex; align-items: center; gap: 12px">{marks.twin(36)}{app_name("alpi", 32, None, "#ffffff")}</div>
</div>
"""
    return page("Phone · app settings", 390, 1268, body)



def write(name, html):
    with open(os.path.join(ROOT, name), "w") as f:
        f.write(html)


CSS = """
.m-chrome{width:44px;height:44px;flex-shrink:0;border:0;border-radius:999px;background:transparent;display:inline-flex;align-items:center;justify-content:center;padding:0;cursor:pointer;color:#454545}
.m-chrome:hover{background:rgba(20,20,20,0.04)}
button,input{font-family:inherit}
"""


def build(desktop_boards):
    from profile_panel_studies import PANELS_DESKTOP_H, PANELS_MOBILE_H, desktop_panels_board, mobile_panels_board
    with open(os.path.join(ROOT, "parity.css"), "w") as f:
        f.write(CSS)

    boards = {}
    order = []
    notes = {}

    def place(name, html, x, y, w, h, title, page):
        write(name, html)
        drawn = re.search(r"position: relative; width: (\d+)px; height: (\d+)px", html)
        if drawn:
            w, h = int(drawn.group(1)), int(drawn.group(2))
        boards[name] = {"x": x, "y": y, "w": w, "h": h, "title": title, "page": page}
        order.append(name)

    def title(id_, text, y, page, x=0, max_w=2600):
        notes[id_] = {"x": x, "y": y, "text": text, "kind": "title1", "maxW": max_w, "page": page}

    from desktop_overlays import OVERLAYS_H, desktop_overlays
    from desktop_tray import TRAY_H, TRAY_ICON_H, tray_board, tray_icon_board
    from appearance_parts import phone_appearance
    from mobile_overlays import MOBILE_OVERLAYS
    from system_boards import DESKTOP_COMPONENTS_H, MOBILE_COMPONENTS_H, SYSTEM, TOKENS_H

    from conversation_boards import CONVERSATION
    from onboarding_studies import DESKTOP_ONBOARDING_H, desktop_onboarding, phone_onboarding
    from mobile_attention_studies import FOLD_NOTIFICATIONS_H, FOLD_SCHEDULE_H, fold_notifications, fold_schedule
    from mobile_state_studies import STATES_H, phone_states

    y = 0
    for label, items in (
        ("Foundations", [("System-Tokens.dc.html", SYSTEM["tokens"](), TOKENS_H, "System · tokens"), ("System-Motion.dc.html", SYSTEM["motion"](), 900, "System · motion and feel")]),
        ("Controls and feedback", [("System-DesktopComponents.dc.html", SYSTEM["desktop"](), DESKTOP_COMPONENTS_H, "Desktop · controls and feedback"), ("System-MobileComponents.dc.html", SYSTEM["mobile"](), MOBILE_COMPONENTS_H, "Mobile · controls and feedback")]),
        ("Conversation", [("System-DesktopConversation.dc.html", CONVERSATION["desktop"](), 2520, "Desktop · conversation"), ("System-MobileConversation.dc.html", CONVERSATION["mobile"](), 1400, "Mobile · conversation")]),
        ("Workgroups", [("System-DesktopWorkgroup.dc.html", CONVERSATION["desktop_wg"](), 2240, "Desktop · workgroups"), ("System-MobileWorkgroup.dc.html", CONVERSATION["mobile_wg"](), 1560, "Mobile · workgroups")]),
    ):
        y += 240
        title(f"s-{label}", label, y - 223, "system")
        for i, (name, html, h, t) in enumerate(items):
            place(name, html, i * 1360, y, 1280, h, t, "system")
        y += max(boards[name]["h"] for name, _, _, _ in items)

    y = 0
    for name, html, h, label in (
        ("Desktop-Chat.dc.html", desktop_boards["chat"], 800, "Chat"),
        ("Desktop-ChatWarning.dc.html", desktop_boards["chat-warning"], 800, "Chat, unsaved answer"),
        ("Desktop-ProfileSettings.dc.html", desktop_boards["profile"], 2520, "Profile settings"),
        ("Desktop-WorkgroupSettings.dc.html", desktop_boards["wg"], 2510, "Workgroup settings"),
        ("Desktop-ProfilePanels.dc.html", desktop_panels_board(), PANELS_DESKTOP_H, "Profile panels"),
        ("Desktop-Workgroups.dc.html", desktop_boards["workgroups"], 630, "Workgroups"),
        ("Desktop-WorkgroupsStale.dc.html", desktop_boards["workgroups-stale"], 630, "Workgroups · stale"),
        ("Desktop-Connections.dc.html", desktop_boards["connections"], 900, "Connections"),
        ("Desktop-AppSettings.dc.html", desktop_boards["app"], 740, "App settings"),
        ("Desktop-FirstRun.dc.html", desktop_onboarding(), DESKTOP_ONBOARDING_H, "First run"),
        ("Desktop-Overlays.dc.html", desktop_overlays(), OVERLAYS_H, "Overlays"),
        ("Desktop-Tray.dc.html", tray_board(), TRAY_H, "Tray"),
        ("Desktop-TrayIcon.dc.html", tray_icon_board(), TRAY_ICON_H, "Tray icon"),
    ):
        y += 240
        title(f"d-{label}", label, y - 223, "desktop")
        place(name, html, 0, y, 1280, h, f"Desktop · {label.lower()}", "desktop")
        y += boards[name]["h"]

    X_FOLD, X_PHONE = 0, 932
    y = 0
    first_run = phone_onboarding()
    rows = (
        ("First run", [("Fold-FirstRun.dc.html", first_run["fold_welcome"], X_FOLD, 852, 884, "Fold · pair with your alpi"), ("Phone-PairWelcome.dc.html", first_run["welcome"], X_PHONE, 390, 844, "Phone · pair with your alpi"), ("Phone-PairPaste.dc.html", first_run["paste"], X_PHONE + 470, 390, 844, "Phone · paste link"), ("Phone-Pairing.dc.html", first_run["connecting"], X_PHONE + 940, 390, 844, "Phone · pairing, each step named")]),
        ("Scan and keyboard", [("Phone-PairScan.dc.html", first_run["scan"], X_PHONE, 390, 844, "Phone · scan"), ("Phone-PairCamera.dc.html", first_run["camera"], X_PHONE + 470, 390, 844, "Phone · camera not allowed"), ("Phone-PairCameraBlocked.dc.html", first_run["blocked"], X_PHONE + 940, 390, 844, "Phone · camera blocked, Open settings"), ("Phone-PairKeyboard.dc.html", first_run["keyboard"], X_PHONE + 1410, 390, 844, "Phone · typing, keyboard open")]),
        ("Pairing safeguards", [
            ("Phone-PairScanConfirm.dc.html", first_run["scan_confirm"], X_PHONE, 390, 844, "Phone · confirm scanned daemon"),
            ("Phone-PairMoveConfirm.dc.html", first_run["move_confirm"], X_PHONE + 470, 390, 844, "Phone · confirm address change"),
            ("Phone-PairTokenRefused.dc.html", first_run["refused"], X_PHONE + 940, 390, 844, "Phone · device token refused"),
        ]),
        ("Pairing failures", [("Phone-PairUnreachable.dc.html", first_run["unreachable"], X_PHONE, 390, 844, "Phone · host unreachable, link kept"), ("Phone-PairLinkUsed.dc.html", first_run["used"], X_PHONE + 470, 390, 844, "Phone · link used, cleared"), ("Phone-PairKept.dc.html", first_run["kept"], X_PHONE + 940, 390, 844, "Phone · failed, connection kept"), ("Phone-PairSaved.dc.html", first_run["saved"], X_PHONE + 1410, 390, 844, "Phone · pair again, connection saved")]),
        ("Paired", [("Fold-Paired.dc.html", first_run["fold_paired"], X_FOLD, 852, 884, "Fold · paired"), ("Phone-Paired.dc.html", first_run["paired"], X_PHONE, 390, 844, "Phone · paired, two optional rows"), ("Phone-PairedDone.dc.html", first_run["paired_done"], X_PHONE + 470, 390, 844, "Phone · paired, both on"), ("Phone-PairedDenied.dc.html", first_run["paired_denied"], X_PHONE + 940, 390, 844, "Phone · paired, alerts denied")]),
        ("First profile", [("Fold-FirstProfile.dc.html", first_run["fold_profile"], X_FOLD, 852, 884, "Fold · first profile, list and pane"), ("Phone-FirstProfile.dc.html", first_run["first_profile"], X_PHONE, 390, 844, "Phone · first profile"), ("Phone-NothingShared.dc.html", first_run["member"], X_PHONE + 470, 390, 844, "Phone · member with nothing shared")]),
        ("First profile, list folded", [("Fold-FirstProfileFolded.dc.html", first_run["fold_profile_folded"], X_FOLD, 852, 884, "Fold · first profile, list folded")]),
        ("Chat", [("Fold-Chat.dc.html", fold_chat(), X_FOLD, 852, 884, "Fold · chat"), ("Phone-Chat.dc.html", phone_chat(), X_PHONE, 390, 844, "Phone · chat"), ("Phone-ChatDetails.dc.html", phone_chat_details(), X_PHONE + 470, 390, 844, "Phone · chat, profile details"), ("Phone-ChatReading.dc.html", phone_reading(), X_PHONE + 940, 390, 844, "Phone · reading history and drafting")]),
        ("Chat, unsaved answer", [("Fold-ChatWarning.dc.html", fold_chat(warning=True), X_FOLD, 852, 884, "Fold · chat, unsaved answer"), ("Phone-ChatWarning.dc.html", phone_chat(warning=True), X_PHONE, 390, 844, "Phone · chat, unsaved answer")]),
        ("Home", [("Fold-Home.dc.html", fold_home(), X_FOLD, 852, 884, "Fold · nothing selected")]),
        ("Profile settings", [("Fold-ProfileSettings.dc.html", fold_profile_settings(), X_FOLD, 852, 2000, "Fold · profile settings"), ("Phone-ProfileSettings.dc.html", phone_profile_settings(), X_PHONE, 390, 2360, "Phone · profile settings")]),
        ("Workgroup settings", [("Fold-WorkgroupSettings.dc.html", fold_wg_settings(), X_FOLD, 852, 2400, "Fold · workgroup settings"), ("Phone-WorkgroupSettings.dc.html", phone_wg_settings(), X_PHONE, 390, 2960, "Phone · workgroup settings")]),
        ("Profile panels", [("Phone-ProfilePanels.dc.html", mobile_panels_board(), X_FOLD, 1280, PANELS_MOBILE_H, "Phone · profile panels")]),
        ("Connections", [("Fold-ConnectionDetail.dc.html", fold_connection_detail(), X_FOLD, 852, 1300, "Fold · connection detail"), ("Phone-Connections.dc.html", phone_connections(), X_PHONE, 390, 844, "Phone · connections"), ("Phone-ConnectionDetail.dc.html", phone_connection_detail(), X_PHONE + 470, 390, 1224, "Phone · connection detail")]),
        ("App settings", [("Phone-Settings.dc.html", phone_settings(), X_PHONE, 390, 1100, "Phone · app settings")]),
        ("Notifications", [("Phone-Notifications.dc.html", phone_notifications(), X_PHONE, 390, 844, "Phone · notifications, filters and swipe"), ("Phone-NotificationPage.dc.html", phone_notification_page(), X_PHONE + 470, 390, 844, "Phone · notification page, actions at the thumb")]),
        ("Activity", [("Fold-Activity.dc.html", fold_activity(), X_FOLD, 852, FOLD_ACTIVITY_H, "Fold · activity"), ("Phone-Roster.dc.html", phone_roster(), X_PHONE, 390, 844, "Phone · roster"), ("Phone-Activity.dc.html", phone_activity(), X_PHONE + 470, 390, PHONE_ACTIVITY_H, "Phone · activity")]),
        ("Workgroups", [("Phone-RosterWorkgroups.dc.html", phone_roster_workgroups(), X_PHONE, 390, 844, "Phone · roster, workgroups that move, then recent ones up to five, then All workgroups"), ("Phone-Workgroups.dc.html", phone_workgroups(), X_PHONE + 470, 390, 844, "Phone · all workgroups, the four filters with counts and the rows by state")]),
        ("Overlays", [("Fold-Sheet.dc.html", MOBILE_OVERLAYS["fold_sheet"](), X_FOLD, 852, 884, "Fold · sheet as a centred dialog"), ("Phone-Sheet.dc.html", MOBILE_OVERLAYS["phone_sheet"](), X_PHONE, 390, 844, "Phone · sheet"), ("Phone-ActionSheet.dc.html", MOBILE_OVERLAYS["phone_action"](), X_PHONE + 470, 390, 844, "Phone · action sheet"), ("Phone-TypedConfirm.dc.html", MOBILE_OVERLAYS["phone_confirm"](), X_PHONE + 940, 390, 844, "Phone · typed confirm"), ("Phone-ConnectionSheet.dc.html", MOBILE_OVERLAYS["phone_connection"](), X_PHONE + 1410, 390, 844, "Phone · connection sheet")]),
        ("Fold overlays and the row menu", [("Fold-ActionPopover.dc.html", MOBILE_OVERLAYS["fold_popover"](), X_FOLD, 852, 884, "Fold · action sheet as a popover under its trigger"), ("Phone-RowMenu.dc.html", MOBILE_OVERLAYS["phone_row_menu"](), X_PHONE, 390, 844, "Phone · a long-pressed row lifts with its menu")]),
        ("Sheets", [("Phone-ToolSheet.dc.html", MOBILE_OVERLAYS["phone_tool"](), X_PHONE, 390, 844, "Phone · tool step sheet"), ("Phone-SelectText.dc.html", MOBILE_OVERLAYS["phone_select"](), X_PHONE + 470, 390, 844, "Phone · select text"), ("Phone-MessageActions.dc.html", MOBILE_OVERLAYS["phone_message"](), X_PHONE + 940, 390, 844, "Phone · message actions"), ("Phone-Appearance.dc.html", phone_appearance(), X_PHONE + 1410, 390, 884, "Phone · appearance sheet, the pick among the other profiles")]),
        ("Approvals", [("Phone-Approval.dc.html", MOBILE_OVERLAYS["phone_approval"](), X_PHONE, 390, 844, "Phone · approval sheet; closing it denies"), ("Phone-ApprovalPaused.dc.html", MOBILE_OVERLAYS["phone_approval_paused"](), X_PHONE + 470, 390, 844, "Phone · a scheduled job’s request, opened from Review; closing it leaves it waiting")]),
        ("Schedule", [("Fold-Schedule.dc.html", fold_schedule(), X_FOLD, 1104, FOLD_SCHEDULE_H, "Fold · schedule, list and job side by side"), ("Fold-Notifications.dc.html", fold_notifications(), X_FOLD + 1180, 1104, FOLD_NOTIFICATIONS_H, "Fold · notifications, list and reader side by side")]),
        ("States", [("Phone-States.dc.html", phone_states(), X_FOLD, 1280, STATES_H, "Phone · empty, error and offline states")]),
    )
    for label, items in rows:
        y += 240
        title(f"m-{label}", label, y - 223, "mobile")
        for name, html, x, w, h, t in items:
            place(name, html, x, y, w, h, t, "mobile")
        y += max(boards[name]["h"] for name, *_ in items)

    from brand_boards import BRAND_BOARDS
    y = 0
    for name, fn, h, t in BRAND_BOARDS:
        y += 240
        title(f"b-{t}", t, y - 223, "brand")
        place(name, fn(), 0, y, 1280, h, f"Brand · {t.lower()}", "brand")
        y += boards[name]["h"]

    from proposals import PROPOSAL_BOARDS
    y = 0
    for name, fn, h, t in PROPOSAL_BOARDS:
        y += 240
        title(f"p-{t}", t, y - 223, "proposals")
        place(name, fn(), 0, y, 1280, h, f"Proposals · {t.lower()}", "proposals")
        y += boards[name]["h"]

    live_path = os.path.join(os.path.dirname(ROOT), "live", "project", "canvas.json")
    created = {"v": 1, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    previous_path = os.path.join(ROOT, "canvas.json")
    try:
        with open(previous_path) as f:
            previous = json.load(f)
        if isinstance(previous, dict) and isinstance(previous.get("createdOnFiles"), dict):
            created = previous["createdOnFiles"]
    except (OSError, ValueError):
        pass
    index = {
        "v": 3,
        "createdOnFiles": created,
        "title": "Alpi desktop and mobile parity",
        "launch": {"view": "canvas", "page": "brand"},
        "pages": [{"id": "brand", "name": "Brand"}, {"id": "system", "name": "System"}, {"id": "desktop", "name": "Desktop"}, {"id": "mobile", "name": "Mobile"}, {"id": "proposals", "name": "Proposals"}],
        "boards": boards,
        "order": order,
        "notes": notes,
        "designSystems": [],
    }
    if os.path.exists(live_path):
        # Keys the page added (attachments, …) survive; frames are the generator's, the layout moved to pages on purpose.
        with open(live_path) as f:
            live = json.load(f)
        for k, v in live.items():
            if k not in index:
                index[k] = v
    with open(os.path.join(ROOT, "canvas.json"), "w") as f:
        json.dump(index, f, indent=1)
    return order


if __name__ == "__main__":
    from desktop_boards import DESKTOP
    names = build(DESKTOP)
    print("\n".join(names))
