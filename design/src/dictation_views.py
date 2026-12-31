from composer_light import lit
from conversation_boards import d_send
from desktop_boards import FILL, INK, INK3, SELECTED
from gen import R_SHEET, di, mi

SWEEP = range(30, 42)

LEVELS = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.05, 0.1, 0.05, 0, 0.08, 0.04, 0, 0.12,
          0.85, 0.9, 0.8, 0.95, 0.75, 0.9, 0.6, 0.4, 0.7, 0.3, 0.1, 0.05, 0.08, 0.1, 0.55, 0.6, 0.35, 0.7,
          0.8, 0.25, 0.65, 0.2, 0.15, 0.3, 0.2, 0.5, 0.4, 0.3, 0.2, 0.35, 0.15, 0.1, 0.25, 0.05, 0.04, 0, 0)


def wave(h=24):
    bars = "".join(f'<span style="width: 2px; height: {max(2, round(h * v))}px; border-radius: 999px; background: {INK3}; flex-shrink: 0"></span>' for v in LEVELS)
    return f'<span aria-hidden="true" style="flex: 1; min-width: 0; display: inline-flex; align-items: center; justify-content: flex-end; gap: 3px; height: {h}px; overflow: hidden; padding: 0 12px">{bars}</span>'


def ring(icon, label, phone=False, colour=INK):
    size = 44 if phone else 40
    return (f'<span role="button" aria-label="{label}" style="width: {size}px; height: {size}px; border-radius: 999px; background: {SELECTED}; '
            f'display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{(mi if phone else di)(icon, 20, colour)}</span>')


def pill(middle, right, phone=False, left=None):
    left = left or ring("x", "Discard recording", phone)
    return (f'<div style="display: flex; align-items: center; gap: 6px; min-height: 56px; padding: 8px; box-sizing: border-box; border-radius: {R_SHEET}px; background: {FILL}">'
            f'{left}<span style="flex: 1; min-width: 0; display: flex; align-items: center">{middle}</span>{right}</div>')


def meter(h=24, bars=8):
    peaks = LEVELS[24:24 + bars]
    drawn = "".join(f'<span style="width: 2px; height: {max(2, round(h * v))}px; border-radius: 999px; background: {INK3}; flex-shrink: 0"></span>' for v in peaks)
    return f'<span aria-hidden="true" style="display: inline-flex; align-items: center; justify-content: flex-end; gap: 3px; height: {h}px; flex-shrink: 0">{drawn}</span>'


def live(phone=False):
    words = f'<span style="font-size: 16px; line-height: 1.5; color: {INK}">Check the weekly report and summarise the three <span style="color: {INK3}">biggest iss</span></span>'
    if phone:
        return f'<span style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px">{words}{meter(14, 24)}</span>'
    return f'<span style="flex: 1; min-width: 0; padding: 0 4px">{words}</span><span style="padding: 0 8px; display: inline-flex">{meter()}</span>'


def downloading(phone=False):
    note = f'<span style="flex: 1; min-width: 0; text-align: {"left" if phone else "right"}; font-size: 12px; color: {INK3}; padding: 0 12px; white-space: nowrap">Downloading speech model · 42%</span>'
    return pill(note, ring("spinner", "Downloading…", phone, colour=INK3) + d_send("idle"), phone, left=ring("x", "Cancel download", phone))


def desktop_live(accent=None):
    return lit(pill(live(), ring("square", "Finish dictation") + d_send("idle")), accent, "listening")


def phone_live(accent=None):
    return lit(pill(live(True), ring("square", "Finish dictation", True) + d_send("idle"), True), accent, "listening")


def desktop_downloading():
    return downloading()


def phone_downloading():
    return downloading(True)


def desktop_listening(accent=None):
    return lit(pill(wave(), ring("square", "Finish dictation") + d_send("idle")), accent, "listening")


def frozen_wave(h=24):
    bars = "".join(
        f'<span style="width: 2px; height: {max(2, round(h * v))}px; border-radius: 999px; background: {INK if i in SWEEP else INK3}; '
        f'opacity: {0.9 if i in SWEEP else 0.45}; flex-shrink: 0"></span>'
        for i, v in enumerate(LEVELS))
    return f'<span aria-hidden="true" style="flex: 1; min-width: 0; display: inline-flex; align-items: center; justify-content: flex-end; gap: 3px; height: {h}px; overflow: hidden; padding: 0 12px">{bars}</span>'


def transcribing(phone=False, slow=False):
    note = f'<span style="font-size: 12px; color: {INK3}; padding: 0 12px; white-space: nowrap">Still transcribing · 0:42 of audio</span>' if slow else ""
    middle = f'<span style="flex: 1; min-width: 0; display: flex; align-items: center">{frozen_wave()}{note}</span>'
    return pill(middle, ring("spinner", "Transcribing…", phone, colour=INK3), phone, left=ring("x", "Cancel transcription", phone))


def landed(phone=False):
    plus = f'<span style="width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{(mi if phone else di)("plus", 20, INK3)}</span>'
    mark = f'<span style="background: {SELECTED}; border-radius: 6px">summarise the three biggest issues</span>' if not phone else "summarise the three biggest issues"
    words = (f'<span style="font-size: 16px; line-height: 1.5; color: {INK}">Check the weekly report and {mark}'
             f'<span style="display: inline-block; width: 1.5px; height: 18px; margin-left: 1px; vertical-align: -3px; background: {INK}"></span></span>')
    mic_ = f'<span style="width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{(mi if phone else di)("mic", 20, INK3)}</span>'
    return (f'<div style="display: flex; align-items: center; gap: 6px; min-height: 56px; padding: 8px; box-sizing: border-box; border-radius: {R_SHEET}px; background: {FILL}">'
            f'{plus}<span style="flex: 1; min-width: 0; padding: 0 4px">{words}</span>{mic_}{d_send("ready")}</div>')


def desktop_transcribing():
    return transcribing() + '<div style="height: 10px"></div>' + transcribing(slow=True)


def desktop_landed():
    return landed()


def phone_transcribing():
    return transcribing(True, slow=True)


def phone_listening(accent=None):
    return lit(pill(wave(), ring("square", "Finish dictation", True) + d_send("idle"), True), accent, "listening")
