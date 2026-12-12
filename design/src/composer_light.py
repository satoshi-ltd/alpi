from functools import lru_cache

from accent_lift import light_dark, light_spec, light_tones
from gen import R_SHEET


@lru_cache(maxsize=None)
def motion_css():
    spec = light_spec()
    arc = spec["arc"] * 100
    return ("<style>"
            "@keyframes pr-lap { to { stroke-dashoffset: -100; } }"
            f"@keyframes pr-breathe {{ 0%, 100% {{ opacity: {spec['low']:g}; }} 50% {{ opacity: 1; }} }}"
            f".pr-arc {{ stroke-dasharray: {arc:g} {100 - arc:g}; animation: pr-lap {spec['lapMs'] / 1000:g}s linear infinite; }}"
            f".pr-breathe {{ animation: pr-breathe {spec['breatheMs'] / 1000:g}s ease-in-out infinite; }}"
            "@media (prefers-reduced-motion: reduce) { .pr-breathe { animation: none; } .pr-track, .pr-glow { display: none; } .pr-arc { animation: none; stroke-dasharray: none; } }"
            "</style>")


def rect(radius, width, colour, cls="", opacity=1.0, stroke_width=None):
    w = stroke_width or width
    r = max(radius - width / 2, 0)
    return (f'<rect class="{cls}" x="{width / 2}" y="{width / 2}" rx="{r}" ry="{r}" pathLength="100" fill="none" style="width: calc(100% - {width}px); height: calc(100% - {width}px); '
            f'stroke: {colour}; stroke-width: {w}px; stroke-opacity: {opacity}"/>')


def light(accent, radius=R_SHEET, mode="steady", warm=False):
    spec = light_spec()
    width = spec["width"]
    lit_tones, dark_tones = light_tones(accent, "light", warm), light_tones(accent, "dark", warm)
    core = light_dark(lit_tones["core"], dark_tones["core"])
    wash = light_dark(f"color-mix(in srgb, {lit_tones['wash']} {spec['wash'] * 100:g}%, transparent)", f"color-mix(in srgb, {dark_tones['wash']} {spec['wash'] * 100:g}%, transparent)")
    cls = "pr-breathe" if mode == "breathe" else ""
    glow = f"box-shadow: 0 0 0 {width + 1.5:g}px {wash}"
    if mode == "travel":
        ring = rect(radius, width, core, "pr-track", spec["track"]) + rect(radius, width, core, "pr-arc pr-glow", 0.28, width * 3) + rect(radius, width, core, "pr-arc")
    else:
        ring = rect(radius, width, core)
    return (f'<span aria-hidden="true" class="{cls}" style="position: absolute; inset: 0; border-radius: {radius}px; pointer-events: none; {glow}"></span>'
            f'<svg aria-hidden="true" class="{cls}" style="position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; overflow: visible">{ring}</svg>')


def mode_of(state, needs=False):
    if needs:
        return "steady", True
    return {"busy": ("travel", False), "listening": ("breathe", False)}.get(state)


def lit(inner, accent, state, needs=False, radius=R_SHEET):
    chosen = mode_of(state, needs)
    if chosen is None:
        return inner
    mode, warm = chosen
    return f'<div style="position: relative">{motion_css()}{inner}{light(accent, radius, mode, warm)}</div>'
