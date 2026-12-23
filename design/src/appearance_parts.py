import agent_marks as am
import marks
from desktop_boards import INK, INK2, INK3, LINE, MONO, SELECTED
from mobile_overlays import ELEV, sheet

PICK = ("squircle", "sky")
ME = "otto"
TEAM = [(name, shape, colour) for name, _, colour, shape, _, _ in marks.CAST if name != ME]


def mark(shape, colour, size, seed=""):
    return marks.shape_mark(shape, am.COLOUR[colour], size, "idle", seed=seed or shape + colour, still=True)


def cells(items, column_gap):
    return f'<div style="display: grid; grid-template-columns: repeat(6, 1fr); gap: {column_gap}px; justify-items: center">{"".join(items)}</div>'


def slot(inner, box, chosen, ring):
    look = "" if not chosen else f"box-shadow: 0 0 0 1.5px {INK}; " if ring else f"background: {SELECTED}; "
    return f'<span style="width: {box}px; height: {box}px; border-radius: 12px; {look}display: inline-flex; align-items: center; justify-content: center">{inner}</span>'


def shapes(box, column_gap, ring):
    return cells([slot(mark(shape, PICK[1], 28), box, shape == PICK[0], ring) for shape in am.SHAPE_ORDER], column_gap)


def colours(box, column_gap, ring):
    size, radius = (32, 12) if ring else (28, 999)
    chip = lambda hex_: f'<span style="width: {size}px; height: {size}px; border-radius: {radius}px; background: {hex_}"></span>'
    return cells([slot(chip(hex_), box, name == PICK[1], ring) for name, hex_ in am.PALETTE], column_gap)


def eyebrow(text):
    return f'<span style="font-size: 14px; font-weight: 500; color: {INK3}">{text}</span>'


def field(text):
    return f'<span style="height: 32px; padding: 0 12px; border-radius: 12px; background: #f2f2f2; display: flex; align-items: center; font-family: {MONO}; font-size: 12px; color: {INK}">{text}</span>'


def column(*items, gap):
    return f'<div style="display: flex; flex-direction: column; gap: {gap}px; min-width: 0">{"".join(items)}</div>'


def lineup(size):
    looks = [(name, mark(shape, colour, size, "team-" + name), False) for name, shape, colour in TEAM]
    looks.insert(4, (ME, mark(*PICK, size, "team-" + ME), True))
    twin = [("alpi", marks.twin(size, "idle", seed="team-alpi", still=True), False)]
    row = "".join(f'<span title="{name}" style="width: {size + 8}px; height: {size + 8}px; border-radius: 12px; {f"background: {SELECTED}; " if me else ""}display: inline-flex; align-items: center; justify-content: center">{inner}</span>'
                  for name, inner, me in twin + looks)
    return f'<div data-lineup style="display: flex; flex-wrap: wrap; gap: 2px">{row}</div>'


def team(text):
    alike = f'<span style="font-size: {text}px; line-height: 1.4; color: {INK2}">Easy to mix up with <b style="font-weight: 600; color: {INK}">doc</b>: same shape, close colour.</span>'
    return column(eyebrow("With your other profiles"), lineup(24), alike, gap=8)


def head(reset=""):
    return (f'<div style="display: flex; align-items: center; gap: 12px">{mark(*PICK, 40, "preview")}'
            f'<span style="flex: 1; font-size: 15px; font-weight: 600; color: {INK}">Sky squircle</span>{reset}</div>')


def link(text):
    return f'<span style="font-size: 12px; color: {INK2}">{text}</span>'


def appearance_popover():
    parts = [eyebrow("Shape"), shapes(42, 8, True), eyebrow("Colour"), colours(42, 8, True), field(am.COLOUR[PICK[1]]), head(), team(12), link("Reset to round")]
    return (f'<div data-appearance style="width: 340px; padding: 16px; box-sizing: border-box; border-radius: 20px; background: {ELEV}; box-shadow: 0 0 0 0.5px {LINE}, 0 8px 24px rgba(0, 0, 0, 0.08)">'
            f'{column(*parts, gap=8)}</div>')


def phone_appearance():
    from gen import page
    from mobile_overlays import settings_backdrop_rows, stepped_back
    hex_field = field(am.COLOUR[PICK[1]]).replace("height: 32px", "height: 48px").replace("font-size: 12px", "font-size: 15px")
    helper = f'<span style="font-size: 14px; color: {INK3}">6-digit #hex — overrides the curated set</span>'
    parts = [column(eyebrow("Shape"), shapes(48, 4, False), gap=8), column(eyebrow("Colour"), colours(48, 4, False), gap=8), head(link("Reset to round")), team(14),
             column(eyebrow("Custom hex"), hex_field, helper, gap=8)]
    body = f'<div data-appearance style="padding: 0 16px">{column(*parts, gap=16)}</div>'
    backdrop = stepped_back(f'<div style="display: flex; flex-direction: column">{settings_backdrop_rows()}</div>')
    return page("Phone · appearance sheet", 390, 884, f'{backdrop}\n{sheet(390, 884, "Appearance", "@" + ME + " · shape and colour", body, "Save appearance")}\n')
