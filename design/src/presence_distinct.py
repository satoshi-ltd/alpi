import agent_marks as am
import marks
from desktop_boards import INK, INK2, INK3, LINE, MONO, SELECTED
from mobile_overlays import ELEV, primary_bar, sheet_header
from presence_color import gap
from presence_kit import column, note, phone, tag

CLOSE = 8.0
PICK = ("squircle", "sky")
ME = "otto"
TEAM = [(name, shape, colour) for name, _, colour, shape, _, _ in marks.CAST if name != ME]


def twin_of(pick, team=TEAM):
    same = [(gap(pick[1], colour), name, colour) for name, shape, colour in team if shape == pick[0]]
    close = min(same, default=None)
    return close if close and close[0] < CLOSE else None


def warned(team):
    return sum(1 for shape in am.SHAPE_ORDER for colour in am.COLOUR if twin_of((shape, colour), team))


def default_team(count):
    order = ("amber", "blue", "vermilion", "green", "violet", "orange", "teal", "magenta", "lime", "indigo", "rose", "sky")
    shape = {colour: name for name, colour in marks.SHAPE_ACCENT.items()}
    return [(colour, shape[colour], colour) for colour in order[:count]]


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


def lineup(size, pick=PICK):
    looks = [(name, mark(shape, colour, size, "team-" + name), False) for name, shape, colour in TEAM]
    looks.insert(4, (ME, mark(*pick, size, "team-" + ME), True))
    twin = [("alpi", marks.twin(size, "idle", seed="team-alpi", still=True), False)]
    row = "".join(f'<span title="{name}" style="width: {size + 8}px; height: {size + 8}px; border-radius: 12px; {f"background: {SELECTED}; " if me else ""}display: inline-flex; align-items: center; justify-content: center">{inner}</span>'
                  for name, inner, me in twin + looks)
    return f'<div data-lineup style="display: flex; flex-wrap: wrap; gap: 2px">{row}</div>'


def close_line(size):
    name = twin_of(PICK)[1]
    return (f'<span data-close style="font-size: {size}px; line-height: 1.4; color: {INK2}">Easy to mix up with '
            f'<b style="font-weight: 600; color: {INK}">{name}</b>: same shape, close colour.</span>')


def head(proposed, reset):
    hex_ = am.COLOUR[PICK[1]]
    face, value = ("inherit", hex_) if reset else (MONO, f'"{hex_}"')
    meta = "" if proposed else f'<span style="font-family: {face}; font-size: 12px; color: {INK3}">shape: {PICK[0]} · accent: {value}</span>'
    return (f'<div style="display: flex; align-items: center; gap: 12px">{mark(*PICK, 40, "preview")}'
            f'<div style="flex: 1; display: flex; flex-direction: column; gap: 2px"><span style="font-size: 15px; font-weight: 600; color: {INK}">Sky squircle</span>{meta}</div>{reset}</div>')


def team(proposed, text):
    return column(eyebrow("With your other profiles"), lineup(24), close_line(text), gap=8) if proposed else ""


def link(text):
    return f'<span style="font-size: 12px; color: {INK2}">{text}</span>'


def popover(proposed):
    parts = [eyebrow("Shape"), shapes(42, 8, True), eyebrow("Colour"), colours(42, 8, True), field(am.COLOUR[PICK[1]]), head(proposed, ""), team(proposed, 12), link("Reset to round")]
    return (f'<div style="width: 340px; padding: 16px; box-sizing: border-box; border-radius: 20px; background: {ELEV}; box-shadow: 0 0 0 0.5px {LINE}, 0 8px 24px rgba(0, 0, 0, 0.08)">'
            f'{column(*(p for p in parts if p), gap=8)}</div>')


def sheet(proposed):
    hex_field = field(am.COLOUR[PICK[1]]).replace("height: 32px", "height: 48px").replace("font-size: 12px", "font-size: 15px")
    parts = [column(eyebrow("Shape"), shapes(48, 4, False), gap=8), column(eyebrow("Colour"), colours(48, 4, False), gap=8), head(proposed, link("Reset to round")), team(proposed, 14),
             column(eyebrow("Custom hex"), hex_field, note("6-digit #hex — overrides the curated set", 14, INK3), gap=8)]
    return phone(f'{sheet_header("Appearance", "@" + ME + " · shape and colour")}<div style="padding: 0 16px 16px">{column(*(p for p in parts if p), gap=16)}</div>{primary_bar("Save appearance")}', bg=ELEV)


def quiet():
    pick = ("cloud", "sky")
    assert twin_of(pick) is None
    row = f'<div style="display: flex; align-items: center; gap: 12px">{mark(*pick, 40, "quiet")}<span style="font-size: 15px; font-weight: 600; color: {INK}">Sky cloud</span></div>'
    return column(row, lineup(24, pick), note("Nothing alike: the line-up stays and the sentence is absent.", 13, INK3), gap=10)


def extra():
    counts = " · ".join(f"{n} profiles: {warned(default_team(n))} of 144" for n in (3, 5, 8, 12))
    return column(
        tag("When nothing is close"),
        quiet(),
        note(f"How often the sentence shows, by the number of profiles wearing the default looks: {counts}. "
             f"Counting different shapes and simulated colour blindness too, as an earlier version did, warns on 68 of 144 looks with 8 profiles and on 103 with 12: too often to mean anything. "
             "Different shapes are left to the eye, which has them side by side in the line-up, in the owner's own vision.", 13, INK3, 1000),
        gap=12)


BOARD = dict(
    id="PRESENCE.DISTINCT",
    client="mobile · desktop",
    area="Appearance picker",
    title="Pick a look beside the profiles it will live with",
    why=("A profile is recognised by its mark, and the mark is chosen alone: the picker shows one shape in one colour and, under it, the config values. "
         "The place where looks get confused is the list, and the picker never shows it. "
         "Proposal: the config line gives way to the line-up, every profile of the connection at the small row size with the one you are editing in its place. "
         "You see the clash, or that there is none, before you pick. One sentence names the profile only when the shape is the same and the colour is close."),
    mobile=(lambda: sheet(False), lambda: sheet(True)),
    desktop=(lambda: popover(False), lambda: popover(True)),
    extra=extra,
    accept=("AppearancePicker and AppearanceSheet draw the connection's profiles in roster order, Twin first for the default one, still, at the row size of 24, with the edited profile in its place wearing the current pick on the selected fill; the row wraps and is one image to a screen reader, named by its profiles. "
            f"The sentence shows only when another profile has the same shape and an OKLab gap under {CLOSE:g} on the mark tones of either theme, names the closest one, says “Same look as doc.” when shape and colour are equal, never uses a warning colour and never blocks. "
            "With no other profile besides the default there is no line-up. The rule lives in common/ with one test for both clients; the shape and accent line goes, the hex field stays; the views gain the picker and this board is deleted."),
    h=2104,
)
