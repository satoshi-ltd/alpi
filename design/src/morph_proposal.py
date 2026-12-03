from desktop_boards import INK, INK2, INK3, SIDE
from organic_motion_proposals import cell, column, frame, strip, text

SIZE = 40
STROKE = round(1.5 * 24 / SIZE * 1.6, 2)
STEPS = (0, 0.5, 1)


def svg(inner, size=SIZE, colour=INK):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{colour}" stroke-width="{STROKE}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{inner}</svg>')


def g(inner, opacity=1.0, scale=1.0, origin=(12, 12)):
    ox, oy = origin
    return f'<g transform="translate({ox} {oy}) scale({scale:.3f}) translate({-ox} {-oy})" opacity="{opacity:.2f}">{inner}</g>'


def drawn(tag_attrs, length, t):
    return f'<{tag_attrs} stroke-dasharray="{length:.2f}" stroke-dashoffset="{length * (1 - t):.2f}"/>'


def lerp(a, b, t):
    return a + (b - a) * t


COPY = '<rect x="8" y="8" width="14" height="14" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>'
CHECK = 'path d="M20 6 9 17l-5-5"'
CHECK_LEN = 22.63
RAYS = ('<path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/>'
        '<path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>')
SUN = '<circle cx="12" cy="12" r="4"/>' + RAYS
MOON = '<path d="M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401"/>'
SUN_MOON = ('<path d="M12 2v2"/><path d="M14.837 16.385a6 6 0 1 1-7.223-7.222c.624-.147.97.66.715 1.248a4 4 0 0 0 5.26 5.259c.589-.255 1.396.09 1.248.715"/>'
            '<path d="M16 12a4 4 0 0 0-4-4"/><path d="m19 5-1.256 1.256"/><path d="M20 12h2"/>')
PIN = '<path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>'
PIN_OFF_BODY = ('<path d="M12 17v5"/><path d="M15 9.34V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H7.89"/>'
                '<path d="M9 9v1.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h11"/>')
PIN_OFF = PIN_OFF_BODY + '<path d="m2 2 20 20"/>'
SLASH_LEN = 28.28
SPEAKER = '<path d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z"/>'
WAVES = '<path d="M16 9a5 5 0 0 1 0 6"/><path d="M19.364 18.364a9 9 0 0 0 0-12.728"/>'
SQUARE = '<rect x="3" y="3" width="18" height="18" rx="2"/>'
SPIN = '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>'
MIC = '<path d="M12 19v3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><rect x="9" y="2" width="6" height="13" rx="3"/>'


def copy_check(t):
    if t >= 1:
        return svg(f"<{CHECK}/>")
    return svg(g(COPY, opacity=1 - t, scale=1 - 0.4 * t) + drawn(CHECK, CHECK_LEN, t))


def light_dark(t):
    if t <= 0:
        return svg(SUN)
    if t >= 1:
        return svg(MOON)
    return svg(g(RAYS, opacity=1 - t, scale=1 - 0.5 * t) + f'<circle cx="12" cy="12" r="{lerp(4, 6, t):.2f}" opacity="{1 - t:.2f}"/>' + g(MOON, opacity=t, scale=lerp(0.6, 1, t)))


def cross(a, b, t, s0=0.8):
    if t <= 0:
        return svg(a)
    if t >= 1:
        return svg(b)
    return svg(g(a, opacity=1 - t, scale=lerp(1, s0, t)) + g(b, opacity=t, scale=lerp(s0, 1, t)))


def pin_unpin(t):
    if t <= 0:
        return svg(PIN)
    if t >= 1:
        return svg(PIN_OFF)
    return svg(g(PIN, opacity=1 - t) + g(PIN_OFF_BODY, opacity=t) + drawn('path d="m2 2 20 20"', SLASH_LEN, t))


def read_aloud(step):
    if step == 0:
        return svg(SPEAKER + WAVES)
    if step == 1:
        return svg(g(SPEAKER + WAVES, opacity=0.35, scale=0.7) + g(SPIN, opacity=0.65, scale=0.8))
    if step == 2:
        return svg(SPIN)
    if step == 3:
        return svg(g(SPIN, opacity=0.4, scale=0.8) + g(SQUARE, opacity=0.7, scale=0.6))
    return svg(SQUARE)


def mic_wave(t):
    if t <= 0:
        return svg(MIC)
    heights = (6, 12, 16, 12, 6)
    bars = "".join(f'<path d="M{4 + i * 4} {12 - h * t / 2:.2f}v{max(0.01, h * t):.2f}"/>' for i, h in enumerate(heights))
    return svg(g(MIC, opacity=1 - t, scale=1 - 0.3 * t) + f'<g opacity="{t:.2f}">{bars}</g>')


def tile(icon):
    return frame(f'<div style="display: flex; align-items: center; justify-content: center; height: 100%">{icon}</div>', 56, 56, SIDE, radius=14)


def row(label, frames, where, how):
    strip_html = strip(*(cell(tile(icon), cap) for icon, cap in frames), gap=6)
    words = column(f'<span style="font-size: 15px; font-weight: 600; color: {INK}">{label}</span>', text(where, 14, INK2), text(how, 12, INK3), gap=2)
    return column(words, strip_html, gap=8)


def thirds(fn):
    return [(fn(t), f"{int(t * 100)} %") for t in STEPS]


def theme_row():
    frames = [(light_dark(0), "light"), (light_dark(0.5), "→"), (light_dark(1), "dark"), (cross(MOON, SUN_MOON, 0.5), "→"), (cross(MOON, SUN_MOON, 1), "system"),
              (cross(SUN_MOON, SUN, 0.5, 0.7), "→"), (cross(SUN_MOON, SUN, 1), "light")]
    return row("theme", frames, "the footer’s theme button, three states", "light → dark: the rays draw in and the disc becomes the moon; dark → system and system → light cross-scale between the two glyphs")


def swap(icons, cap):
    return cell(strip(*(tile(i) for i in icons), gap=6), cap)


def desktop_now():
    return column(strip(swap((copy_check(0), copy_check(1)), "copy"), swap((svg(PIN), svg(PIN_OFF)), "sidebar pin"), gap=16, align="flex-start"),
                  strip(swap((read_aloud(0), read_aloud(2), read_aloud(4)), "read aloud · loading · playing"), swap((light_dark(0), light_dark(1), cross(MOON, SUN_MOON, 1)), "theme"), gap=16, align="flex-start"),
                  text("Desktop swaps glyphs between frames: Copy for a check on message, tool and id copy buttons, the sidebar row’s pin for pin-off, read aloud for a spinner and then a stop square, and the theme button’s sun, moon and sun-moon."), gap=14)


def desktop_proposed():
    reads = [(read_aloud(i), cap) for i, cap in enumerate(("idle", "→", "loading", "→", "playing"))]
    return column(row("copy → copied", thirds(copy_check), "message, tool and id copy buttons", "the two sheets shrink away as the check draws itself"),
                  row("pin ↔ unpin", thirds(pin_unpin), "the sidebar row’s pin button", "the slash draws across as the body opens into pin-off"),
                  row("read aloud", reads, "a reply or notification read aloud", "the waves fold into the spinner while audio loads, which closes into the stop square"),
                  theme_row(),
                  text("Each morph starts and ends on the shipped glyph; only the frames between are new. Strokes draw in by dash offset, leaving parts shrink and fade, entering parts grow. 240 ms on the surface spring."), gap=16)


def phone_now():
    return column(strip(swap((light_dark(0), light_dark(1), cross(MOON, SUN_MOON, 1)), "theme"), swap((copy_check(0), copy_check(1)), "id copy"), gap=16, align="flex-start"),
                  text("The phone swaps the theme button’s glyphs the same way. Copying an id in a detail header swaps to a check; other copies on the phone (a message, a tool result) close their sheet and confirm with a toast."), gap=14)


def phone_proposed():
    return column(theme_row(),
                  row("copy → copied", thirds(copy_check), "the id copy button in detail headers", "the same draw-in; copies made from a sheet keep their toast"),
                  row("dictation", thirds(mic_wave), "the composer’s mic, once UI-HOST.TRANSCRIBE ships", "the mic gives way to the level bars it listens with"),
                  text("The same morphs on the phone with react-native-svg and Reanimated, already in the app."), gap=16)


PROPOSAL = {
    "id": "UX.MORPH",
    "client": "mobile · desktop",
    "area": "icons that change state in place",
    "title": "Icons morph into their next state",
    "why": ("Where an icon changes state in place (copy, the sidebar pin, read aloud, the theme button), both clients swap one glyph for another between two frames, so the change reads as a flicker. "
            "Recommended: a small set of morphs that start and end on the shipped glyphs, where strokes draw in, leaving parts shrink and fade and entering parts grow, so the control you pressed visibly becomes its next state. "
            "Send and stop stay with UX.SEND-STOP; controls inside menus that close on pick are left alone."),
    "rows": ("Desktop", "Phone"),
    "mobile": (desktop_now, desktop_proposed),
    "desktop": (phone_now, phone_proposed),
    "accept": ("<code>common/iconMorphs.mjs</code> defines each morph by the parts of <code>common/iconPaths.mjs</code> that leave, enter and draw in, with the precomputed length of every drawn stroke, and its 0 % and 100 % render exactly the shipped glyphs; "
               "desktop <code>Icon</code> animates opacity, transform and <code>stroke-dashoffset</code> with CSS and interpolates any shape change in JavaScript, never a CSS transition on <code>d</code>; the phone’s <code>Icon</code> animates the same props with Reanimated on react-native-svg, dash offsets in user units; "
               "copy (desktop message, tool and id buttons, the phone’s id copy), the desktop sidebar pin, desktop read aloud (idle → loading → playing) and the theme button’s three transitions use them, and the mic once UI-HOST.TRANSCRIBE ships; 240 ms on the surface spring; sizes and stroke unchanged; reduce motion keeps the swap; no new dependency; "
               "the System icon board shows the pairs."),
    "h": 1960,
}
