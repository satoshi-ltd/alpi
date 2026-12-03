from conversation_boards import d_send
from desktop_boards import FILL, INK, INK3, SELECTED
from gen import R_SHEET, di, mi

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


def desktop_listening():
    return pill(wave(), ring("square", "Stop and transcribe") + d_send("idle"))


def desktop_transcribing():
    busy = f'<span style="font-size: 14px; color: {INK3}; padding: 0 12px">Transcribing…</span>'
    return pill(busy, ring("spinner", "Transcribing…", colour=INK3) + d_send("idle"), left=ring("x", "Cancel transcription"))


def phone_listening():
    return pill(wave(), ring("square", "Stop and transcribe", True) + d_send("idle"), True)
