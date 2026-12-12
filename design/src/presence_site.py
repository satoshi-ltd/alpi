import marks
import presence_color as pc
from accent_lift import light_dark
from brand_boards import CREAM, INK_MARK, lockup, solid
from desktop_boards import INK, INK3, MONO
from presence_kit import column, labelled, line, note, stage, tag

CAST = (("round", "working"), ("squircle", "needs"), ("drop", "done"), ("dome", "idle"), ("pill", "working"), ("clover", "busy"),
        ("TWIN", "idle"),
        ("cloud", "paused"), ("bean", "working"), ("pebble", "done"), ("arch", "failed"), ("heart", "needs"), ("bell", "idle"))
CELL = 38
TWIN_CELL = 56
GAP = 2
NIGHT = "#0c0b09"
WORKING = ("round", "pill", "bean")


def accent_name(shape):
    return pc.accent_of(marks.accent_of(shape))


def cell_mark(shape, state, size):
    if shape == "TWIN":
        return marks.twin(size, state, seed="site-twin", still=True)
    return marks.shape_mark(shape, marks.accent_of(shape), size, state, seed="site-" + shape, still=True)


def positions():
    x, out = 0, {}
    for shape, _ in CAST:
        width = TWIN_CELL if shape == "TWIN" else CELL
        out[shape] = x + width / 2
        x += width + GAP
    return out, x - GAP


def glow_of(shape):
    n = accent_name(shape)
    return light_dark(pc.tone(pc.accent(n), "light"), pc.lift(n))


def halo(shape, size):
    c = glow_of(shape)
    d = size * 2.2
    return (f'<span aria-hidden="true" style="position: absolute; left: 50%; top: 50%; width: {d}px; height: {d}px; margin: -{d / 2}px 0 0 -{d / 2}px; border-radius: 999px; '
            f'background: radial-gradient(closest-side, color-mix(in srgb, {c} 34%, transparent), transparent)"></span>')


def thread_svg(width, height, rise=26, y=0):
    xs, _ = positions()
    out = []
    for a, b in zip(WORKING, WORKING[1:]):
        xa, xb = xs[a], xs[b]
        na, nb = accent_name(a), accent_name(b)
        stops = [(i / 5, light_dark(pc.thread(pc.tone(pc.accent(na), "light"), pc.tone(pc.accent(nb), "light"), i / 5), pc.thread(pc.lift(na), pc.lift(nb), i / 5))) for i in range(6)]
        gid = f"th-{a}-{b}"
        grad = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
        mid = (xa + xb) / 2
        path = f"M {xa:.1f} {y + rise} Q {mid:.1f} {y - rise * 0.2:.1f} {xb:.1f} {y + rise}"
        out.append(f'<defs><linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{xa:.1f}" y1="0" x2="{xb:.1f}" y2="0">{grad}</linearGradient></defs>'
                   f'<path d="{path}" fill="none" stroke="url(#{gid})" stroke-width="5" stroke-linecap="round" opacity="0.18"/>'
                   f'<path d="{path}" fill="none" stroke="url(#{gid})" stroke-width="1.75" stroke-linecap="round"/>')
    return f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" aria-hidden="true" style="position: absolute; left: 0; top: 0; overflow: visible">{"".join(out)}</svg>'


def cast(proposed):
    xs, total = positions()
    cells = []
    for shape, state in CAST:
        size = 44 if shape == "TWIN" else 30
        width = TWIN_CELL if shape == "TWIN" else CELL
        lit = proposed and shape in WORKING
        cells.append(f'<span style="position: relative; width: {width}px; height: 56px; display: inline-flex; align-items: center; justify-content: center">'
                     f'{halo(shape, size) if lit else ""}<span style="position: relative; display: inline-flex">{cell_mark(shape, state, size)}</span></span>')
    row = f'<div style="position: relative; display: flex; gap: {GAP}px; align-items: center; width: {total}px; height: 56px">{"".join(cells)}</div>'
    if not proposed:
        return row
    return f'<div style="position: relative; padding-top: 30px; width: {total}px">{thread_svg(round(total), 80, 26, 8)}{row}</div>'


def hero(proposed):
    flow = f"linear-gradient(90deg, {', '.join(light_dark(pc.tone(hex_, 'light'), hex_) for _, hex_ in pc.accents())})"
    word = f'<span style="background: {flow}; -webkit-background-clip: text; background-clip: text; color: transparent">agents</span>'
    head = f'<span style="font-size: 30px; font-weight: 700; letter-spacing: -0.03em; color: {INK}; line-height: 1.05">Your {word}.<br>Your machines.</span>'
    sub = note("Review pull requests. Keep a knowledge base. Run the nightly job.", 13, INK3)
    return stage(f'<div style="display: flex; flex-direction: column; align-items: center; gap: 16px; text-align: center">{head}{sub}{cast(proposed)}</div>', pad=24)


def alp_card(label, title, body_html):
    return (f'<div style="flex: 1; min-width: 0; border-radius: 16px; background: var(--bg-side, #f6f6f6); padding: 14px; display: flex; flex-direction: column; gap: 10px">{body_html}'
            f'<span style="font-family: {MONO}; font-size: 11px; color: {INK3}">{label}</span><span style="font-size: 14px; font-weight: 600; color: {INK}">{title}</span></div>')


def link(a, b, kind, proposed):
    na, nb = a, b
    if not proposed:
        return f'<span style="color: {INK3}; font-size: 14px; flex-shrink: 0">{kind}</span>'
    ta, tb = pc.tone(pc.accent(na), "light"), pc.tone(pc.accent(nb), "light")
    la, lb = pc.lift(na), pc.lift(nb)
    stops = [light_dark(pc.thread(ta, tb, i / 5), pc.thread(la, lb, i / 5)) for i in range(6)]
    head = light_dark(tb, lb)
    return (f'<span aria-hidden="true" style="position: relative; flex: 1; min-width: 14px; height: 2px; border-radius: 1px; background: linear-gradient(90deg, {", ".join(stops)}); '
            f'box-shadow: 0 0 8px color-mix(in srgb, {head} 45%, transparent)"></span>')


def alp(proposed):
    def pair(a_shape, a_acc, b_shape, b_acc, kind):
        a = marks.shape_mark(a_shape, pc.accent(a_acc), 28, "idle", seed="alp-" + a_shape, still=True)
        b = marks.shape_mark(b_shape, pc.accent(b_acc), 28, "idle", seed="alp-" + b_shape, still=True)
        return f'<div style="display: flex; align-items: center; gap: 8px; height: 40px">{a}{link(a_acc, b_acc, kind, proposed)}{b}</div>'

    machine = pair("bell", "blue", "clover", "violet", "⇄")
    if proposed:
        boundary = f'<span aria-hidden="true" style="position: absolute; left: 50%; top: 0; bottom: 0; border-left: 1.5px dashed {INK3}; opacity: 0.55"></span>'
        machine = f'<div style="position: relative">{machine}{boundary}</div>'
    honey = marks.workgroup(pc.accent("blue"), 28, "running", phase=(1, 3))
    cards = (
        alp_card("ALP.1", "Profile to profile", pair("bell", "blue", "pebble", "green", "")),
        alp_card("ALP.2", "Machine to machine", machine),
        alp_card("ALP.3", "Workgroups", f'<div style="height: 40px; display: flex; align-items: center">{honey}</div>'),
    )
    return stage(f'<div style="display: flex; gap: 10px">{"".join(cards)}</div>', pad=14)


def social_now():
    inner = f'<div style="height: 294px; display: flex; align-items: center; justify-content: center; background: #ffffff">{lockup(54, INK_MARK)}</div>'
    return stage(inner, w=560, pad=0, radius=10, bg="#ffffff")


def social_proposed():
    xs, total = positions()
    scale = 0.9
    cells = []
    for shape, state in CAST:
        size = 36 if shape == "TWIN" else 26
        width = (TWIN_CELL if shape == "TWIN" else CELL) * scale
        lit = shape in WORKING
        cells.append(f'<span style="position: relative; width: {width:.0f}px; height: 48px; display: inline-flex; align-items: center; justify-content: center">'
                     f'{halo(shape, size) if lit else ""}<span style="position: relative; display: inline-flex">{cell_mark(shape, state, size)}</span></span>')
    row_w = round(total * scale)
    row = f'<div style="position: relative; display: flex; gap: 2px; align-items: center; width: {row_w}px; height: 48px">{"".join(cells)}</div>'
    threads = f'<div style="transform: scale({scale}); transform-origin: 0 0; position: absolute; left: 0; top: 0">{thread_svg(round(total), 70, 24, 6)}</div>'
    cast_block = f'<div style="position: relative; width: {row_w}px; height: 48px; margin-top: 30px">{threads}{row}</div>'
    tagline = solid("Your agents. Your machines.", 25, CREAM)
    inner = (f'<div data-mode="dark" style="height: 294px; box-sizing: border-box; padding: 26px 30px; background: {NIGHT}; display: flex; flex-direction: column; justify-content: space-between">'
             f'{lockup(30, CREAM)}<div style="display: flex; flex-direction: column; gap: 6px">{tagline}{cast_block}</div></div>')
    return stage(inner, w=560, pad=0, radius=10, bg=NIGHT)


def hero_now():
    return labelled("Hero · the cast, each mark on its own", hero(False))


def hero_proposed():
    return labelled("Hero · the light passes between the agents that work together", hero(True))


def alp_now():
    return labelled("ALP cards", alp(False))


def alp_proposed():
    return labelled("ALP cards · the thread, and the machine boundary it crosses", alp(True))


def extra():
    return column(
        tag("Social card · 1200 × 630, shown at 560"),
        line(labelled("Now · the lockup, nothing else", social_now()), labelled("Proposed · the lockup and the team it stands for", social_proposed()), gap=20, align="flex-start"),
        note("The night card carries the one line the landing page already ships and the cast the hero already draws, with the light on the agents that are working. It stays a single flat image: no gradient on any mark, the halos and thread sit behind and above the marks, and the lockup is the unchanged ink-on-night one.", 12, INK3, 1000),
        gap=12)


BOARD = dict(
    id="PRESENCE.SITE",
    client="site",
    area="Landing hero, ALP section and social card",
    title="The site shows the light that passes between agents, in the hero, in ALP and in the card people share",
    why=("The Google essay is, before anything, a brand piece: one idea (energy) carried from the interface into the icons into the wordmark so every surface reads as the same company, with the wordmark itself kept constant while everything around it moves. "
         "alpi's site already carries the most important half: Twin and the twelve marks with their states, names in their accents, and a headline word that flows through the twelve accents. What it does not show is the relation between agents, which is the product: "
         "profiles that hand work to each other, machines that talk over ALP, a workgroup that lights where something happens. Today the hero cast is thirteen marks, each in its own state and none connected to another, the three ALP cards draw two marks side by side or a honeycomb, and the card people share when they paste the link is a logo on white. "
         "Proposal: a thread between the agents that work together and the lift of each accent as a halo, used as the site's one device. The agents that are working in the hero (the cast already says which) are joined by a thread; the ALP cards draw the passing (profile to profile, and across a machine boundary); "
         "and the social card becomes the cast on night under the one-line promise. The wordmark, the lockup and every mark stay exactly as they are."),
    rows=("Hero", "ALP section"),
    mobile=(hero_now, hero_proposed),
    desktop=(alp_now, alp_proposed),
    extra=extra,
    accept=("site/scripts/brand.mjs draws the hero cast's thread and halos from the same lift and thread values as the clients (stops computed at build time, not in the browser), only for the agents whose cast state is working, with no animation under reduced motion and never a gradient or filter on a mark; "
            "the first two ALP cards draw their thread and the machine boundary from the same helpers and the honeycomb of the third stays as it is; alpi-social.svg and alpi-social.png are regenerated as the night card on the board, 1200 by 630, from the shared mark modules, with the lockup unchanged. "
            "Contrast of the thread and of the card's tagline holds 3:1 on night in both site themes; the site build tests and test_design_kit pass, and this board is deleted."),
    h=1715,
)
