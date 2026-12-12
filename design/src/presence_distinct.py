import itertools

import marks
import presence_color as pc
import agent_marks as am
from accent_lift import light_dark
from desktop_boards import INK, INK2, INK3, LINE, MONO, PANE
from presence_kit import column, labelled, line, note, phone, tag

CANDIDATE = ("round", "amber")
EXISTING = (("etxea", "arch", "vermilion"), ("abby", "drop", "magenta"), ("doc", "bell", "blue"))
GRID_SHAPES = am.SHAPE_ORDER


def flat(shape, fill, size):
    d = am.outline(shape)["d"]
    eyes = "".join(f'<path d="{am._d(p)}" fill="{am.EYE_INK}"/>' for p in am.eye_pair(shape, size, am.STILL["idle"]))
    return (f'<svg viewBox="0 0 100 100" width="{size}" height="{size}" role="img" aria-label="{shape}" style="flex-shrink: 0; display: block; overflow: visible">'
            f'<path d="{d}" fill="{fill}"/>{eyes}</svg>')


def seen(accent, kind):
    light = pc.simulate(pc.tone(pc.accent(accent), "light"), kind)
    dark = pc.simulate(pc.accent(accent), kind)
    return light_dark(light, dark)


def ink_fill():
    return light_dark("#444444", "#b5b5b5")


def pair_mark(shape, accent, kind, size):
    fill = ink_fill() if kind == "ink" else seen(accent, kind)
    return flat(shape, fill, size)


def shape_grid():
    cells = []
    for shape in GRID_SHAPES:
        sel = shape == CANDIDATE[0]
        ring = f"box-shadow: 0 0 0 1.5px {INK}; " if sel else ""
        cells.append(f'<span style="width: 42px; height: 42px; border-radius: 12px; {ring}display: inline-flex; align-items: center; justify-content: center">'
                     f'{marks.shape_mark(shape, pc.accent(CANDIDATE[1]), 28, "idle", seed="pick-" + shape, still=True)}</span>')
    return f'<div style="display: grid; grid-template-columns: repeat(6, 42px); gap: 8px; justify-content: space-between">{"".join(cells)}</div>'


def colour_grid():
    cells = []
    for name, hex_ in pc.accents():
        sel = name == CANDIDATE[1]
        ring = f"box-shadow: 0 0 0 1.5px {INK}; " if sel else ""
        cells.append(f'<span style="width: 42px; height: 42px; border-radius: 12px; {ring}display: inline-flex; align-items: center; justify-content: center">'
                     f'<span style="width: 32px; height: 32px; border-radius: 12px; background: {hex_}; box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.18)"></span></span>')
    return f'<div style="display: grid; grid-template-columns: repeat(6, 42px); gap: 8px; justify-content: space-between">{"".join(cells)}</div>'


def preview():
    return (f'<div style="display: flex; align-items: center; gap: 12px">{marks.shape_mark(CANDIDATE[0], pc.accent(CANDIDATE[1]), 40, "idle", seed="pick-preview", still=True)}'
            f'<div style="display: flex; flex-direction: column; gap: 2px"><span style="font-size: 15px; font-weight: 600; color: {INK}">Amber round</span>'
            f'<span style="font-family: {MONO}; font-size: 12px; color: {INK3}">shape: round · accent: "{pc.accent(CANDIDATE[1])}"</span></div></div>')


def beside():
    hit = None
    for name, shape, accent in EXISTING:
        found = pc.look_alike(CANDIDATE, (shape, accent))
        if found:
            hit = (name, shape, accent, found)
            break
    name, shape, accent, (overlap, kind, gap) = hit
    cols = []
    for label, view in (("normal", "normal"), (pc.CVD_LABEL[kind], kind), ("one ink", "ink")):
        size = 16 if view == "ink" else 28
        pair = (f'<div style="display: flex; align-items: center; gap: 10px; height: 36px">{pair_mark(CANDIDATE[0], CANDIDATE[1], view, size)}{pair_mark(shape, accent, view, size)}</div>')
        cols.append(column(pair, f'<span style="white-space: nowrap">{tag(label)}</span>', gap=6))
    head = f'<span style="font-size: 14px; font-weight: 600; color: {INK}">Close to {name}</span>'
    why = (f'<span style="font-size: 13px; line-height: 1.45; color: {INK2}">{CANDIDATE[1]} {CANDIDATE[0]} and {accent} {shape} overlap by {round(overlap * 100)} % in area, '
           f'and with {pc.CVD_LABEL[kind]} their colours differ by {gap:.1f}. You can still pick it.</span>')
    return (f'<div style="display: flex; flex-direction: column; gap: 10px; padding: 12px; border-radius: 12px; border: 0.5px solid {LINE}">'
            f'{head}<div style="display: flex; gap: 24px">{"".join(cols)}</div>{why}</div>')


def picker(proposed, width):
    parts = [tag("Shape"), shape_grid(), tag("Colour"), colour_grid(), preview()]
    if proposed:
        parts.append(beside())
    return column(*parts, gap=12, width=width)


def desktop_now():
    return column(labelled("Appearance popover", f'<div style="padding: 16px; border-radius: 20px; background: {PANE}; box-shadow: 0 0 0 0.5px {LINE}, 0 8px 24px rgba(0, 0, 0, 0.08); width: 360px; box-sizing: border-box">{picker(False, 328)}</div>'), gap=12)


def desktop_proposed():
    return column(labelled("Appearance popover", f'<div style="padding: 16px; border-radius: 20px; background: {PANE}; box-shadow: 0 0 0 0.5px {LINE}, 0 8px 24px rgba(0, 0, 0, 0.08); width: 360px; box-sizing: border-box">{picker(True, 328)}</div>'), gap=12)


def mobile_now():
    return column(labelled("Appearance sheet", phone(f'<div style="padding: 16px 20px">{picker(False, 350)}</div>')), gap=12)


def mobile_proposed():
    return column(labelled("Appearance sheet", phone(f'<div style="padding: 16px 20px">{picker(True, 350)}</div>')), gap=12)


def shape_row():
    out = []
    for shape in GRID_SHAPES:
        out.append(f'<span style="display: inline-flex; flex-direction: column; align-items: center; gap: 4px">{flat(shape, ink_fill(), 24)}<span style="font-family: {MONO}; font-size: 10px; color: {INK3}">{shape}</span></span>')
    pairs = [p for p in pc.silhouette_table() if p[2] >= pc.SHAPE_OVERLAP]
    cap = ", ".join(f"{a}–{b} {v:.2f}" for a, b, v in pairs)
    return column(line(*out, gap=14, wrap=True), note(f"Twelve shapes in one ink at 24 px. Pairs whose outlines overlap by {round(pc.SHAPE_OVERLAP * 100)} % or more: {cap}.", 12, INK3, 900), gap=8)


def accent_rows():
    out = []
    for kind in pc.VISIONS:
        sw = "".join(f'<span title="{name}" style="width: 36px; height: 22px; border-radius: 6px; background: {seen(name, kind)}; display: inline-block"></span>' for name, _ in pc.accents())
        light_n, dark_n = len(pc.confusable("light", kind)), len(pc.confusable("dark", kind))
        out.append(f'<div style="display: grid; grid-template-columns: 120px auto 1fr; gap: 12px; align-items: center"><span style="font-size: 13px; color: {INK}">{pc.CVD_LABEL[kind]}</span>'
                   f'<span style="display: inline-flex; gap: 4px">{sw}</span><span style="font-family: {MONO}; font-size: 11px; color: {INK3}">of 66 pairs under ΔE {pc.SEEN_APART:g}: light {light_n} · dark {dark_n}</span></div>')
    return column(*out, gap=8)


def default_flags():
    return [(a, b) for a, b in itertools.combinations(sorted(marks.SHAPE_ACCENT.items()), 2) if pc.look_alike(a, b)]


def default_text():
    return "; ".join(f"{a[1]} {a[0]} and {b[1]} {b[0]} ({pc.CVD_LABEL[pc.look_alike(a, b)[1]]}, gap {pc.look_alike(a, b)[2]:.1f})" for a, b in default_flags()) or "none"


def figures():
    total, hits, normal = pc.look_alike_counts("light")
    d_total, d_hits, d_normal = pc.look_alike_counts("dark")
    default = default_text()
    return (f"Of the {total:,} pairs of the 144 looks, {hits} in light ({d_hits} in dark) have outlines that overlap by {round(pc.SHAPE_OVERLAP * 100)} % or more and colours under ΔE {pc.SEEN_APART:g} for some vision; "
            f"{normal} ({d_normal} in dark) for normal vision alone. Among the twelve default pairs, in light: {default}.")


def extra():
    return column(
        tag("The twelve shapes, without colour"),
        shape_row(),
        tag("The twelve accents as the light-theme marks draw them, for four kinds of vision"),
        accent_rows(),
        note(figures(), 12, INK3, 1000),
        note("Light is the tighter theme because the mark body is deepened until its white eyes reach 3:1: sky and teal land at ΔE 5.5 and blue and sky at 5.4 even for normal vision, where dark has no pair under 8. "
             "Shape, the other half of every profile's identity, carries the difference; this board is about the pairs where it cannot.", 12, INK3, 1000),
        gap=12)


SHAPE_PAIRS = [p for p in pc.silhouette_table() if p[2] >= pc.SHAPE_OVERLAP]


BOARD = dict(
    id="PRESENCE.DISTINCT",
    client="mobile · desktop",
    area="Appearance picker",
    title="The picker says what a profile's look will be mistaken for",
    why=("The Google essay designs its icons to survive without colour: Android dynamic theming and iOS monochrome can strip a palette, so each silhouette had to be strong and distinct enough to stand alone, and a dominant single hue helped people find Workspace apps 20 % faster. "
         "alpi's identity is exactly that pair, a shape and an accent, 144 looks, yet nothing tells a user when the pair they pick will be mistaken for another of their profiles. "
         f"Measured on the shipped shapes and accents: the outlines of {len(SHAPE_PAIRS)} pairs of shapes overlap in area by 85 % or more in one ink, "
         f"and with the colours that mark bodies wear in light, {pc.look_alike_counts('light')[1]} of the {pc.look_alike_counts('light')[0]:,} pairs of looks are hard to tell apart for someone ({pc.look_alike_counts('light')[2]} even for normal vision), including, among the twelve defaults, {default_text()}. "
         "Proposal: no new shapes, no new palette. The picker shows, under the preview, the profile on this device the pick is closest to by the rule on the board, with both marks as you see them, with the worst-case colour vision and in one ink at 16 px. It informs and never blocks."),
    mobile=(mobile_now, mobile_proposed),
    desktop=(desktop_now, desktop_proposed),
    extra=extra,
    accept=("The desktop AppearancePicker and the phone AppearanceSheet show a Close to line, with the three renderings, only when the preview pair look-alikes another profile on the device under the rule (outline overlap of 0.85 or more and a colour gap under ΔE 8 for normal vision, protanopia, deuteranopia or tritanopia, measured on the tone the mark body wears in the current theme); "
            "the line is absent otherwise, never disables a choice and never appears for the default profile. The rule and its thresholds live in common/ and one parity test pins the six overlapping shape pairs and the flagged default pair; the shape overlap is computed from the exported outlines, the colour gap from the accents and markTone. "
            "Choosing a default pair that avoids look-alikes is logic and follows this board in its own task; this board is deleted and the views regenerate."),
    h=2241,
)
