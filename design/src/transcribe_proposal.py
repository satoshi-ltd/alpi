from conversation_boards import d_composer, d_send
from desktop_boards import FILL, INK, INK2, INK3, MONO, PANE
from gen import DOC_ACCENT, R_SHEET, di, mi
from organic_motion_proposals import cell, column, frame, text

LEVELS = (0.3, 0.55, 0.8, 0.45, 0.95, 0.6, 0.35, 0.7, 0.9, 0.5, 0.3, 0.65, 0.85, 0.4, 0.25, 0.55, 0.75, 0.45, 0.3, 0.2)


def wave(colour=DOC_ACCENT, h=28):
    bars = "".join(f'<span style="width: 3px; height: {max(3, round(h * v))}px; border-radius: 999px; background: {colour}"></span>' for v in LEVELS)
    return f'<span aria-hidden="true" style="display: inline-flex; align-items: center; gap: 3px; height: {h}px">{bars}</span>'


def mic(on=False, phone=False):
    icon = (mi if phone else di)("mic", 20, PANE if on else INK2)
    bg = DOC_ACCENT if on else "transparent"
    return (f'<span role="button" aria-label="{"Stop dictation" if on else "Dictate"}" aria-pressed="{"true" if on else "false"}" style="width: {44 if phone else 40}px; height: {44 if phone else 40}px; border-radius: 999px; background: {bg}; '
            f'display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{icon}</span>')


def model_chip():
    return (f'<span style="display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px 0 12px; border-radius: 999px; flex-shrink: 0">'
            f'<span style="font-family: {MONO}; font-size: 13px; color: {INK2}">deepseek-v…</span>{di("chev-d", 16, INK3)}</span>')


def pill(middle, right, phone=False):
    plus = f'<span style="width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center">{(mi if phone else di)("plus", 20, INK2)}</span>'
    return (f'<div style="display: flex; align-items: center; gap: 6px; min-height: 56px; padding: 8px; box-sizing: border-box; border-radius: {R_SHEET}px; background: {FILL}">'
            f'{plus}<span style="flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px">{middle}</span>{right}</div>')


def placeholder():
    return f'<span style="font-size: 16px; color: {INK3}">Message doc</span>'


def listening():
    return f'{wave()}<span style="font-family: {MONO}; font-size: 12px; color: {INK3}">0:04</span>'


def transcript():
    return (f'<span style="font-size: 16px; color: {INK}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">Book the lab for Thursday '
            f'<span style="color: color-mix(in srgb, {INK} 45%, transparent)">morning</span></span>')


def states(phone):
    chip = "" if phone else model_chip()
    rows = (("idle", pill(placeholder(), chip + mic(phone=phone) + d_send("idle"), phone)),
            ("listening", pill(listening(), chip + mic(True, phone) + d_send("idle"), phone)),
            ("transcribed", pill(transcript(), chip + mic(phone=phone) + d_send("ready"), phone)))
    w = 380 if phone else 520
    return column(*(cell(frame(f'<div style="padding: 10px">{inner}</div>', w, 76, PANE), label) for label, inner in rows), gap=12)


def keyboard_strip():
    keys = "".join(f'<span style="flex: 1; height: 34px; border-radius: 6px; background: {PANE}; box-shadow: 0 1px 0 rgba(20,20,20,0.14); display: inline-flex; align-items: center; justify-content: center; font-size: 14px; color: {INK}">{k}</span>'
                   for k in ("q", "w", "e", "r", "t", "y"))
    micro = f'<span style="width: 44px; height: 34px; border-radius: 6px; background: {PANE}; box-shadow: 0 1px 0 rgba(20,20,20,0.14); display: inline-flex; align-items: center; justify-content: center">{mi("mic", 20, INK)}</span>'
    return f'<div style="display: flex; gap: 6px; padding: 10px; background: {FILL}">{micro}{keys}</div>'


def desktop_now():
    return column(frame(f'<div style="padding: 10px">{d_composer(name="doc", hint=False, model_name="deepseek-v4.1-flash", effort="medium")}</div>', 520, 76, PANE),
                  text("The composer has no voice control. macOS Dictation works in it (double-tap Fn, or Edit → Start Dictation), but nothing on screen says so, and it depends on the Mac’s own dictation being on and holding focus."), gap=14)


def desktop_proposed():
    return column(states(False),
                  text("A mic button beside Send, shown when the connected daemon can transcribe. While you speak, the field becomes a live level wave in the profile’s accent with a clock and the mic fills with the accent; tap it again and the transcript lands in the field, settling in like streamed text, ready to edit. Nothing is ever sent on its own. macOS Dictation keeps working as today."), gap=14)


def phone_now():
    return column(frame(f'<div style="padding: 10px">{pill(placeholder(), d_send("idle"), True)}</div>{keyboard_strip()}', 380, 130, PANE),
                  text("On the phone the only voice path is the keyboard’s own mic (Samsung Keyboard, Gboard, the iOS keyboard): it works, but it transcribes on the device or the keyboard vendor’s service, not with the profile’s own speech model, and the app itself never asks for the microphone."), gap=14)


def phone_proposed():
    return column(states(True),
                  text("The same mic in the composer, with a light haptic as listening starts and stops; audio goes to the daemon and comes back as text in the field. The keyboard’s mic stays available. The app asks for the microphone the first time the button is used, with a plain reason."), gap=14)


PROPOSAL = {
    "id": "UI-HOST.TRANSCRIBE",
    "client": "mobile · desktop",
    "area": "composer · dictation",
    "title": "A mic in the composer that transcribes with the daemon",
    "why": ("Today voice input is borrowed from the platform: macOS Dictation on desktop, invisible and dependent on the system, and the keyboard’s mic on the phone. The daemon already has a speech-to-text tool. "
            "Recommended: a mic button in both composers that records, sends the audio to the daemon and drops the transcript into the field for review, never sending it. The recording and transcription path is the logic task HOST.TRANSCRIBE "
            "(a host verb that takes audio and answers text with the profile’s speech model, and says whether the daemon can transcribe); this board is the interface it follows."),
    "rows": ("Desktop", "Phone"),
    "mobile": (desktop_now, desktop_proposed),
    "desktop": (phone_now, phone_proposed),
    "accept": ("Desktop <code>Composer</code> and the phone composer show a mic button beside Send only when HOST.TRANSCRIBE reports the daemon can transcribe; listening replaces the field with a level wave in the profile accent and a clock, the mic fills with the accent with its glyph in the send button’s on-accent foreground, "
               "and a second tap ends it and fills the field with the transcript, editable, never sent automatically; the phone re-enables the microphone in four places (the expo-audio <code>microphonePermission</code> string and <code>recordAudioAndroid: true</code>, expo-camera’s <code>microphonePermission: false</code> removed or given the same string so it cannot strip the iOS usage text, <code>RECORD_AUDIO</code> out of <code>android.blockedPermissions</code>), "
               "answers the store privacy questions and asks on first use; desktop’s <code>NSMicrophoneUsageDescription</code> in <code>Info.plist</code> names the in-app recording too; "
               "macOS Dictation and the keyboard’s mic keep working; reduce motion freezes the wave to a static level; the interface for HOST.TRANSCRIBE follows this board; views regenerated."),
    "h": 1540,
}
