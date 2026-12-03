import marks
from brand_boards import app_name
from desktop_boards import AMBER, FILL, FLOAT, INK, INK2, INK3, LINE2, PANE, SELECTED, SIDE
from gen import DOC_ACCENT, mi
from organic_motion_proposals import cell, column, frame, spring_ms, strip, text

ABBY, LINGO, YURI = "#df4b9d", "#9b5ad9", "#f36a8a"
CAST = (("abby", ABBY), ("doc", DOC_ACCENT), ("lingo", LINGO), ("yuri", YURI))
NEEDS_SPRING = ""


def bar(w, tone=LINE2, h=8, mt=6):
    return f'<span style="display: block; width: {w}px; height: {h}px; margin-top: {mt}px; border-radius: 999px; background: {tone}"></span>'


def mini_row(name, colour, y, size=24, selected=False, faded=False, mark=True):
    m = marks.profile(name, colour, size, "idle") if mark else f'<span style="display: inline-block; width: {size}px; height: {size}px"></span>'
    fill = f"background: {SELECTED};" if selected else ""
    return (f'<div style="position: absolute; left: 6px; right: 6px; top: {y}px; height: 40px; display: flex; align-items: center; gap: 8px; padding: 0 8px; border-radius: 12px; {fill} opacity: {0.35 if faded else 1}">'
            f'{m}<span style="display: flex; flex-direction: column"><span style="font-size: 12px; font-weight: 600; color: {INK}">{name}</span>{bar(56, mt=4, h=5)}</span></div>')


def mini_roster(selected=None, faded=False, hide_mark=None):
    rows = "".join(mini_row(n, c, 40 + i * 44, selected=n == selected, faded=faded and n != selected, mark=n != hide_mark) for i, (n, c) in enumerate(CAST))
    head = f'<div style="position: absolute; left: 14px; top: 12px; font-size: 14px; font-weight: 600; color: {INK}">casa</div>'
    return head + rows


def mini_chat(name="doc", colour=DOC_ACCENT, mark=True, opacity=1.0, dx=0):
    m = marks.profile(name, colour, 20, "idle") if mark else '<span style="display: inline-block; width: 20px; height: 20px"></span>'
    head = (f'<div style="position: absolute; left: 0; right: 0; top: 8px; display: flex; justify-content: center; align-items: center; gap: 6px">{m}'
            f'{app_name(name, 14, colour, "#ffffff")}</div>')
    bubbles = (f'<div style="position: absolute; left: 12px; right: 12px; top: 56px">{bar(110)}{bar(90)}{bar(120)}'
               f'<span style="display: block; margin: 16px 0 0 auto; width: 80px; height: 26px; border-radius: 14px; background: {FILL}"></span>{bar(100, mt=16)}{bar(70)}</div>')
    return f'<div style="position: absolute; inset: 0; background: {PANE}; opacity: {opacity:.2f}; transform: translateX({dx}px)">{head}{bubbles}</div>'


def phone_mini(inner, w=160, h=250):
    return frame(inner, w, h, PANE, radius=18)


def flying(name, colour, x, y, size):
    return f'<span style="position: absolute; left: {x}px; top: {y}px; z-index: 3; display: inline-flex">{marks.profile(name, colour, size, "idle")}</span>'


def arc(points):
    d = "M " + " L ".join(f"{x},{y}" for x, y in points)
    return f'<svg width="160" height="250" style="position: absolute; inset: 0; z-index: 2" aria-hidden="true"><path d="{d}" fill="none" stroke="{INK3}" stroke-width="1.2" stroke-dasharray="3 4"/></svg>'


def handoff_phone_now():
    frames = (cell(phone_mini(mini_roster(selected="doc")), "tap"),
              cell(phone_mini(mini_roster() + mini_chat(dx=72)), "120 ms"),
              cell(phone_mini(mini_chat()), "end"))
    return column(strip(*frames, gap=10), text("The chat slides in from the right and covers the roster: the mark you tapped leaves with the list, and a second copy of it is already waiting in the new header."), gap=14)


def handoff_phone_proposed():
    mid = mini_roster(selected="doc", faded=True, hide_mark="doc") + mini_chat(mark=False, opacity=0.55) + arc([(26, 96), (40, 60), (58, 22)]) + flying("doc", DOC_ACCENT, 40, 48, 22)
    frames = (cell(phone_mini(mini_roster(selected="doc")), "tap"),
              cell(phone_mini(mid), "120 ms"),
              cell(phone_mini(mini_chat()), f"{spring_ms('surface')} ms"))
    return column(strip(*frames, gap=10),
                  text("The mark you tapped is the one that arrives: it lifts off the row and travels into the chat header, shrinking from 40 to 28 pt, while the chat fades up in place of today’s slide. A swipe back carries it home with the finger, and a cancelled swipe puts it back. The fold, which opens chats in the other pane without a transition, is unchanged."), gap=14)


def desk_header(name, colour, fx="opacity: 1"):
    return (f'<span style="display: inline-flex; align-items: center; gap: 10px; {fx}">{marks.profile(name, colour, 28, "idle")}'
            f'{app_name(name, 20, colour, "#ffffff")}{mi("chev-d", 16, INK3)}</span>')


def header_frame(inner):
    return frame(f'<div style="display: flex; align-items: center; height: 100%; padding: 0 16px">{inner}</div>', 170, 64, PANE)


def overlay(*layers):
    return '<span style="display: inline-grid">' + "".join(f'<span style="grid-area: 1 / 1; display: inline-flex; align-items: center">{x}</span>' for x in layers) + "</span>"


def handoff_desktop_now():
    return column(strip(cell(header_frame(desk_header("doc", DOC_ACCENT)), "doc"), cell(header_frame(desk_header("lingo", LINGO)), "next frame"), gap=10),
                  text("Picking another profile in the sidebar swaps the chat header and the conversation in one frame."), gap=14)


def handoff_desktop_proposed():
    mid = overlay(desk_header("doc", DOC_ACCENT, "opacity: 0.25; transform: translateY(-6px)"), desk_header("lingo", LINGO, "opacity: 0.6; transform: translateY(6px)"))
    return column(strip(cell(header_frame(desk_header("doc", DOC_ACCENT)), "0 ms"), cell(header_frame(mid), "80 ms"), cell(header_frame(desk_header("lingo", LINGO)), f"{spring_ms('surface')} ms"), gap=10),
                  text("The header rolls: the old name lifts away as the new one rises into place on the surface spring, and the conversation below crossfades. The selected row glides to the new profile at the same time (UX.GLIDE), so the eye follows one move from the list to the header."), gap=14)


def side_slice(fill_top, fill_h, stretch=False, second=None):
    rows = "".join(f'<div style="position: absolute; left: 8px; right: 8px; top: {8 + i * 40}px; height: 36px; display: flex; align-items: center; gap: 10px; padding: 0 10px; z-index: 1">'
                   f'{marks.profile(n, c, 20, "idle")}<span style="font-size: 14px; color: {INK}">{n}</span></div>' for i, (n, c) in enumerate(CAST))
    radius = "14px" if stretch else "12px"
    sel = f'<div style="position: absolute; left: 8px; right: 8px; top: {fill_top}px; height: {fill_h}px; border-radius: {radius}; background: {SELECTED}"></div>'
    if second is not None:
        top, alpha = second
        sel = (f'<div style="position: absolute; left: 8px; right: 8px; top: {fill_top}px; height: {fill_h}px; border-radius: 12px; background: {SELECTED}; opacity: {1 - alpha:.2f}"></div>'
               f'<div style="position: absolute; left: 8px; right: 8px; top: {top}px; height: 36px; border-radius: 12px; background: {SELECTED}; opacity: {alpha:.2f}"></div>')
    return frame(sel + rows, 170, 176, SIDE)


def glide_desktop_now():
    return column(strip(cell(side_slice(8, 36), "abby"), cell(side_slice(8, 36, second=(88, 0.5)), "60 ms"), cell(side_slice(88, 36), "end"), gap=10),
                  text("Each sidebar row paints its own selected fill: picking another profile fades one row’s fill out and the other’s in at the same time, in place, so nothing travels between them."), gap=14)


def glide_desktop_proposed():
    return column(strip(cell(side_slice(8, 36), "0 ms"), cell(side_slice(30, 72, True), "90 ms"), cell(side_slice(88, 36), f"{spring_ms('surface')} ms"), gap=10),
                  text("One fill for the whole list travels to the picked row on the surface spring, stretching a little along the way and settling to the row’s height. Hover keeps its own quiet fill on each row. The profile window’s tabs and the settings sections use the same moving fill."), gap=14)


SEG = ("System", "Light", "Dark")


def seg(thumb_x, thumb_w, on=0):
    cells = "".join(f'<span style="position: relative; z-index: 1; flex: 1; height: 44px; display: inline-flex; align-items: center; justify-content: center; font-size: 15px; '
                    f'font-weight: {600 if i == on else 400}; color: {INK if i == on else INK2}">{t}</span>' for i, t in enumerate(SEG))
    thumb = f'<span style="position: absolute; top: 4px; left: {thumb_x}px; width: {thumb_w}px; height: 44px; border-radius: 999px; background: #ffffff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12)"></span>'
    return f'<div style="position: relative; width: 300px; display: flex; padding: 4px; box-sizing: border-box; border-radius: 999px; background: {FILL}">{thumb}{cells}</div>'


def glide_phone_now():
    return column(cell(seg(4, 97), "System"), cell(seg(199, 97, on=2), "next frame"),
                  text("The Theme control in Settings, like every segmented control on the phone, redraws its white thumb under the new choice in one frame."), gap=14)


def glide_phone_proposed():
    return column(cell(seg(4, 97), "0 ms"), cell(seg(70, 160, on=1), "90 ms"), cell(seg(199, 97, on=2), "end"),
                  text("The thumb slides under the new choice on the surface spring and stretches while it travels; the label weight changes when the thumb arrives. A drag across the control moves the thumb with the finger."), gap=14)


WG = {"release": ("#df4b9d", "needs you"), "upgrade": ("#3899e2", "working"), "alpha": ("#9b5ad9", "working"), "launch": ("#f0b447", "queued"), "digest": ("#9b5ad9", "2h")}


def reflow_list(order, offsets=None, band=0):
    offsets = offsets or {}
    rows = []
    top = 10 + band
    for i, n in enumerate(order):
        c, meta = WG[n]
        dy = offsets.get(n, 0)
        rows.append(f'<div style="position: absolute; left: 6px; right: 6px; top: {top + i * 44 + dy}px; height: 40px; display: flex; align-items: center; gap: 6px; padding: 0 6px; border-radius: 12px; background: {PANE if dy else "transparent"}; {FLOAT if dy else ""}">'
                    f'{marks.workgroup(c, 20, "idle")}<span style="flex: 1; min-width: 0; font-size: 14px; font-weight: 600; color: {INK}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{n}</span><span style="font-size: 12px; color: {INK3}; white-space: nowrap">{meta}</span></div>')
    band_html = f'<div style="position: absolute; left: 0; right: 0; top: 0; height: {band}px; background: rgba(20,20,20,0.04); overflow: hidden"><span style="display: block; padding: 10px 14px; font-size: 14px; font-weight: 500; color: #b3470e">Needs you · 1</span></div>' if band else ""
    return frame(band_html + "".join(rows), 164, 270, PANE)


BEFORE = ("upgrade", "alpha", "launch", "release", "digest")
AFTER = ("release", "upgrade", "alpha", "launch", "digest")


def reflow_phone_now():
    return column(strip(cell(reflow_list(BEFORE), "release asks"), cell(reflow_list(AFTER, band=40), "next frame"), gap=12),
                  text("When a workgroup starts waiting for you it jumps to the top of its list and the Needs you band (drawn here by its header; it carries up to three rows) appears above, all in one frame: every row below moves at once and whatever you were about to tap is somewhere else."), gap=14)


def reflow_phone_proposed():
    mid = reflow_list(BEFORE, offsets={"release": -56, "upgrade": 22, "alpha": 22, "launch": 22}, band=20)
    return column(strip(cell(reflow_list(BEFORE), "0 ms"), cell(mid, "120 ms"), cell(reflow_list(AFTER, band=40), f"{spring_ms('surface')} ms"), gap=8),
                  text("The rising row lifts and slides up past the others while they step down to make room, and the band grows open from nothing, all on the surface spring, so the eye can follow where each row went. A new row fades and grows in; a removed one collapses."), gap=14)


def reflow_desktop_now():
    return column(strip(cell(reflow_list(BEFORE), "before"), cell(reflow_list(AFTER), "next frame"), gap=12),
                  text("The workgroups page re-sorts by state and the sidebar re-sorts profiles by their latest activity: either way rows trade places between two frames."), gap=14)


def reflow_desktop_proposed():
    mid = reflow_list(BEFORE, offsets={"release": -66, "upgrade": 22, "alpha": 22, "launch": 22})
    return column(strip(cell(reflow_list(BEFORE), "0 ms"), cell(mid, "120 ms"), cell(reflow_list(AFTER), "end"), gap=8),
                  text("Each row animates from where it was to where it lands (measure first and last positions, play the difference on the surface spring), so a re-sort reads as rows moving, not a list being replaced."), gap=14)


def stop_glyph(size=20, opacity=1.0):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{PANE}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="opacity: {opacity:.2f}">'
            f'<rect x="3" y="3" width="18" height="18" rx="2"/></svg>')


def disc(state, stop_fill=INK):
    if state == "send":
        inner, bg = mi("arrow-up", 24, PANE), AMBER
    elif state == "stop":
        inner, bg = stop_glyph(24), stop_fill
    else:
        inner = (f'<span style="position: relative; width: 24px; height: 24px; display: inline-flex; align-items: center; justify-content: center">'
                 f'<span style="position: absolute; display: inline-flex; transform: rotate(60deg) scale(0.55); opacity: 0.45">{mi("arrow-up", 24, PANE)}</span>'
                 f'<span style="position: absolute; display: inline-flex; transform: scale(0.7)">{stop_glyph(24, 0.75)}</span></span>')
        bg = f"color-mix(in srgb, {AMBER} 50%, {stop_fill})"
    return f'<span style="width: 56px; height: 56px; border-radius: 999px; background: {bg}; display: inline-flex; align-items: center; justify-content: center">{inner}</span>'


def disc_frame(state, stop_fill=INK):
    return frame(f'<div style="display: flex; align-items: center; justify-content: center; height: 100%">{disc(state, stop_fill)}</div>', 104, 88, FILL, radius=20)


def send_states(states, labels, stop_fill=INK):
    return strip(*(cell(disc_frame(st, stop_fill), lb) for st, lb in zip(states, labels)), gap=10)


def send_desktop_now():
    return column(send_states(("send", "stop"), ("ready", "next frame")),
                  text("Desktop swaps the arrow for the stroked stop square between two frames; only the fill eases, from the accent to ink."), gap=14)


def send_desktop_proposed():
    return column(send_states(("send", "mid", "stop"), ("0 ms", "80 ms", "end")),
                  text("The arrow turns and folds into the stop square on the pop spring while the fill eases from the accent to ink, inside the same 40 px disc (drawn larger here), so the control you just pressed visibly becomes the one that stops it. Stop back to Send unfolds the same way when the turn ends."), gap=14)


def send_phone_now():
    return column(send_states(("send", "stop"), ("ready", "next frame"), stop_fill=AMBER),
                  text("The phone keeps the accent fill for both and swaps only the glyph, arrow to square, with no easing."), gap=14)


def send_phone_proposed():
    return column(send_states(("send", "mid", "stop"), ("0 ms", "80 ms", "end"), stop_fill=AMBER),
                  text("The same fold on the phone, on its accent fill, with the send haptic landing as it starts."), gap=14)


def _p(id_, area, title, why, first, second, accept, h, rows=("Desktop", "Phone"), client="mobile · desktop"):
    return {"id": id_, "client": client, "area": area, "title": title, "why": why, "rows": rows, "mobile": first, "desktop": second, "accept": accept, "h": h}


PROPOSALS = [
    _p("UX.HANDOFF", "opening a profile or a workgroup", "Opening a profile carries its mark into the chat",
       "On the phone the chat slides over the roster and the tapped mark disappears with the list while a copy waits in the header; on desktop the header swaps in one frame. Recommended: the tapped mark is the one that arrives, flying into the header on the phone and rolling in on desktop, so opening a profile reads as one continuous move.",
       (handoff_desktop_now, handoff_desktop_proposed), (handoff_phone_now, handoff_phone_proposed),
       "On the phone, opening a roster row replaces the stack’s <code>slide_from_right</code> with a fade-up, measures the row’s mark and the chat header’s slot and flies one mark between them in an overlay above the native stack on the surface spring (40 → 28 pt), hiding both copies during the flight; "
       "the interactive swipe back drives the flight in reverse and a cancelled swipe returns it; Reanimated’s experimental shared transitions are not used; the fold’s two-pane layout is unchanged; desktop’s <code>ChatHeader</code> rolls the outgoing name and mark up and the incoming down and the conversation crossfades; "
       "reduce motion keeps today’s cut and slide; views regenerated." + NEEDS_SPRING,
       1160),
    _p("UX.GLIDE", "selection in lists, tabs and segmented controls", "The selection glides to what you picked",
       "The sidebar crossfades its selection in place between two rows, and the profile window’s tabs and the phone’s segmented controls repaint theirs in one frame, so nothing shows where the selection went. Recommended: one selection fill per group that travels to the new choice on the surface spring, stretching slightly on the way.",
       (glide_desktop_now, glide_desktop_proposed), (glide_phone_now, glide_phone_proposed),
       "Desktop <code>Sidebar</code>, the panel tabs and the settings sections draw one absolutely positioned selected fill that animates top and height to the selected row, with hover staying per row; mobile <code>Segmented</code> (Theme, Text size, the workgroups filter) draws one thumb that slides on <code>withSpring</code>, stretches in flight and follows a drag, with 44 pt targets; "
       "keyboard and screen-reader selection are unchanged; reduce motion jumps the fill; views regenerated." + NEEDS_SPRING,
       1230),
    _p("UX.REFLOW", "lists that re-sort and bands that appear", "Lists move instead of jumping",
       "Workgroups re-sort by state, sidebar profiles by recency, and the phone’s Needs you band mounts and unmounts, so rows trade places and the whole roster shifts in one frame. Recommended: rows animate from their old place to their new one and bands grow open, on the surface spring, so a re-sort reads as rows moving.",
       (reflow_desktop_now, reflow_desktop_proposed), (reflow_phone_now, reflow_phone_proposed),
       "The phone’s roster moves from <code>SectionList</code> to an <code>Animated.FlatList</code> with section headers as items, so Reanimated’s item layout transitions apply (rows move on the surface spring, new rows fade in, removed rows collapse), and <code>NeedsYouBand</code> grows from zero height; "
       "desktop sidebar and workgroup rows play first-to-last position changes; no movement while the user is dragging or scrolling the list; reduce motion keeps the jump; views regenerated." + NEEDS_SPRING,
       1360),
    _p("UX.SEND-STOP", "the composer’s send button", "Send folds into Stop",
       "Send becomes Stop by swapping its glyph between frames: desktop eases only the fill, from the accent to ink, and the phone swaps the glyph on its accent fill with no easing. Recommended: the arrow turns and folds into the stop square on the pop spring while the fill eases, so the control you pressed visibly becomes the one that stops the turn.",
       (send_desktop_now, send_desktop_proposed), (send_phone_now, send_phone_proposed),
       "Desktop <code>SendButton</code> and the phone composer’s <code>RoundButton</code> morph send ↔ stop (the arrow rotates and scales down while the stroked square grows in) on the pop spring, desktop easing its fill accent ↔ ink and the phone keeping its accent fill; glyphs, size, hit area and labels unchanged; reduce motion keeps the swap; views regenerated." + NEEDS_SPRING,
       990),
]
