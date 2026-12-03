import math

from desktop_boards import INK, INK2, INK3, LINE2, MONO, PANE
from gen import di
from system_boards import T

ACCENT = "#8a5a0a"
SPRINGS = {name: (s["dampingRatio"], s["response"]) for name, s in T["motion"]["springs"].items()}


def spring_at(t, zeta, response):
    w = 2 * math.pi / response
    if zeta >= 1:
        return 1 - math.exp(-w * t) * (1 + w * t)
    wd = w * math.sqrt(1 - zeta * zeta)
    return 1 - math.exp(-zeta * w * t) * (math.cos(wd * t) + zeta * w / wd * math.sin(wd * t))


def settle(zeta, response, eps=0.004):
    t, last = 0.0, 0.0
    while t < 3:
        if abs(1 - spring_at(t, zeta, response)) > eps:
            last = t
        t += 0.001
    return round(last + 0.001, 3)


def spring_ms(name):
    return round(settle(*SPRINGS[name]) * 1000)


def text(t, size=12, colour=INK3, mono=False):
    family = f"font-family: {MONO}; " if mono else ""
    return f'<span style="{family}font-size: {size}px; line-height: 1.5; color: {colour}">{t}</span>'


def column(*items, gap=10, align="stretch"):
    return f'<div style="display: flex; flex-direction: column; align-items: {align}; gap: {gap}px">{"".join(items)}</div>'


def strip(*items, gap=16, align="flex-end"):
    return f'<div style="display: flex; flex-wrap: wrap; gap: {gap}px; align-items: {align}">{"".join(items)}</div>'


def frame(inner, w, h, bg=PANE, radius=12, extra=""):
    return (f'<div style="position: relative; width: {w}px; height: {h}px; flex-shrink: 0; border-radius: {radius}px; background: {bg}; overflow: hidden; '
            f'box-shadow: 0 0 0 0.5px {LINE2}; {extra}">{inner}</div>')


def cell(inner, caption):
    return (f'<span style="display: inline-flex; flex-direction: column; align-items: center; gap: 8px">{inner}'
            f'<span style="font-family: {MONO}; font-size: 11px; color: {INK3}; white-space: nowrap">{caption}</span></span>')


def section(title, *items):
    return column(f'<span style="font-size: 17px; font-weight: 600; color: {INK}">{title}</span>', *items, gap=12)


def spring_curve(name):
    zeta, response = SPRINGS[name]
    d = settle(zeta, response)
    return lambda f: spring_at(f * d, zeta, response)


TIMES = (0, 60, 120, 200, 300)


def _fx(scale, op):
    return f"transform: scale({scale:.2f}); opacity: {op:.2f}"


def _swap_parts(value, fx, phone):
    label, colour, count, icon = value
    badge = (f'<span style="display: inline-flex; align-items: center; justify-content: center; min-width: 20px; height: 20px; padding: 0 6px; box-sizing: border-box; border-radius: 999px; background: #c14545; '
             f'color: #fffffe; font-size: 12px; font-weight: 600; {fx}">{count}</span>')
    name = ""
    word = f'<span style="font-size: 14px; color: {INK2}; white-space: nowrap; {fx}">{label}</span>'
    status = f'<span style="display: inline-flex; align-items: center; gap: 6px">{name}<span style="width: 8px; height: 8px; border-radius: 999px; background: {colour}"></span>{word}</span>'
    glyph = di(icon, 18, INK2).replace("<svg", f'<svg style="{fx}"', 1)
    return (status, badge) if phone else (status, badge, glyph)


def swap_row(now, phone=False):
    old = ("connecting…", "#e08a3c", 2, "refresh")
    new = ("online", "#3fb37a", 3, "check")
    cells = []
    for t in (0, 100, 200):
        if t == 100 and not now:
            a = _swap_parts(old, _fx(0.8, 0.3), phone)
            b = _swap_parts(new, _fx(0.8, 0.6), phone)
            layer = '<span style="grid-area: 1 / 1; display: inline-flex; align-items: center">{}</span>'
            parts = ['<span style="display: inline-grid">' + "".join(layer.format(x) for x in pair) + "</span>" for pair in zip(a, b)]
        else:
            parts = _swap_parts(new if t >= 100 else old, _fx(1, 1), phone)
        cells.append(cell(frame(f'<div style="display: flex; align-items: center; gap: 10px; height: 100%; padding: 0 10px">{"".join(parts)}</div>', 166, 56, PANE), f"{t} ms"))
    return strip(*cells, gap=8)


def swap_desktop_now():
    return column(swap_row(True), text("Status words, counts and icons cut from one value to the next between two frames: when several change at once the header flickers."), gap=14)


def swap_desktop_proposed():
    return column(swap_row(False), text("A changed value crossfades in place: the old one shrinks and fades while the new one grows in from 60 %, 200 ms on the pop spring, both in place so nothing shifts. Counts roll a digit up or down. The status dot crossfades its colour."), gap=14)


def swap_phone_now():
    return column(swap_row(True, True), text("The phone cuts the same way in the connection status, the footer badges and the chat header."), gap=14)


def swap_phone_proposed():
    return column(swap_row(False, True), text("The same swap in the same places, with Reanimated layout transitions; under reduce motion it stays a cut."), gap=14)


def _p(id_, area, title, why, mobile, desktop, accept, h, extra=None):
    out = {"id": id_, "client": "mobile · desktop", "area": area, "title": title, "why": why, "rows": ("Desktop", "Phone"), "mobile": desktop, "desktop": mobile, "accept": accept, "h": h}
    if extra:
        out["extra"] = extra
    return out


PROPOSALS = [
    _p("UX.SWAP", "status words, counts and icons", "A changed value morphs instead of cutting",
       "Status words, unread counts and state icons cut between frames, so a header where several values change at once flickers. Recommended: a short in-place crossfade, the new value growing from 60 % on the pop spring, counts rolling a digit, the status dot crossfading its colour.",
       (swap_phone_now, swap_phone_proposed), (swap_desktop_now, swap_desktop_proposed),
       "One swap helper per client wraps the connection status, the footer and sidebar badges, the chat header’s status and the run-state icons: old value out (scale 0.6, fade), no blur, as the paper direction asks, new value in on <code>--spring-pop</code>, "
       "laid out in place so neighbours never move; counts roll by digit; reduce motion keeps the cut; the System motion board is regenerated.",
       900),
]
