from conversation_boards import m_composer
from desktop_boards import INK3, LINE2, MONO
from gen import m_banner, m_conn_header, m_empty_state, m_roster, m_screen_header, m_toast, page
from quiet_views import SCOUT, quiet_mark

TITLES = {
    "activity": "Activity · nothing running",
    "notifications": "Notifications · none yet",
    "schedule_empty": "Schedule · no jobs, New schedule",
    "schedule_error": "Schedule · could not load, Retry",
    "roster": "Roster · daemon unreachable",
    "roster_rows": "Roster · rows kept, glyphs unfolded",
    "composer": "Composer · offline and paused",
    "undo": "Notifications · deleted, Undo",
    "error": "Toast · error, Retry and Dismiss",
    "pull": "Pull to refresh · Twin, iOS",
}


def frame(inner, h=300):
    return f'<div style="width: 390px; height: {h}px; box-sizing: border-box; border-radius: 12px; border: 0.5px solid {LINE2}; overflow: hidden; background: #ffffff; display: flex; flex-direction: column">{inner}</div>'


def caption(key):
    return f'<span style="font-size: 14px; color: {INK3}">{TITLES[key]}</span>'


def activity_empty():
    return frame(m_screen_header("Activity", "Across profiles", glyph="") + m_empty_state("Nothing running", "Running turns, workgroup phases, schedules and anything waiting on you show up here.", mark=quiet_mark("activity")))


def notifications_empty():
    return frame(m_screen_header("Notifications", "Inbox zero", glyph="") + m_empty_state("No notifications yet", "Notifications land here when an agent notifies you or a scheduled job fails.", mark=quiet_mark("notifications")))


def schedule_empty():
    return frame(m_screen_header("scout", "Schedules · 0", glyph="") + m_empty_state("No scheduled jobs", "Ask the agent to set one up.", "New schedule", mark=quiet_mark("schedule", SCOUT)))


def schedule_error():
    return frame(m_screen_header("scout", "Schedules", glyph="") + m_empty_state("Couldn’t load schedule", "Cannot reach the daemon.", "Retry", mark=quiet_mark("loadFailed")))


def roster_down():
    banner = m_banner("Daemon unreachable. Reconnecting…", "Retry", "danger", secondary="Manage")
    return frame(m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff", status="offline") + banner + m_empty_state("Daemon unreachable", "Profiles and workgroups show up again once the connection is back.", "Retry", mark=quiet_mark("unreachable")), 360)


def roster_rows_down():
    banner = m_banner("Daemon unreachable. Reconnecting…", "Retry", "danger", secondary="Manage")
    return frame(m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff", status="offline") + banner + f'<div style="flex: 1; min-height: 0; overflow: hidden">{m_roster(compact=False, offline=True)}</div>', 560)


def composer_states():
    body = (f'<div style="flex: 1; display: flex; flex-direction: column; justify-content: center">'
            f'{m_composer(state="offline")}{m_composer(state="paused")}'
            f'<span style="padding: 12px 20px 0; font-family: {MONO}; font-size: 12px; color: {INK3}">Offline above, a paused profile below; only the controls dim and the send button stays off in both.</span></div>')
    return frame(body, 360)


def undo_toast():
    return frame(f'<div style="position: relative; flex: 1"><span style="position: absolute; left: 20px; right: 20px; top: 16px; font-family: {MONO}; font-size: 12px; color: {INK3}">One toast for the batch, above the bottom edge; Undo restores every pending row for 6 s, and a tap that fans the pile holds the window.</span>'
                 f'{m_toast("Deleted 3 notifications", action="Undo", bottom=40)}</div>')


def error_toast():
    return frame(f'<div style="position: relative; flex: 1"><span style="position: absolute; left: 20px; right: 20px; top: 16px; font-family: {MONO}; font-size: 12px; color: {INK3}">An error says what failed and why in two lines; with Retry it stays until dismissed or swiped away.</span>'
                 f'{m_toast("Couldn’t save settings", "The daemon refused the request for this device.", kind="danger", action="Retry", dismiss=True, bottom=40)}</div>', 300)


def pull_step(state, sy, gap, label):
    import marks
    from gen import DOC_ACCENT
    cast = (("abby", "#df4b9d"), ("doc", DOC_ACCENT), ("lingo", "#9b5ad9"))
    rows = "".join(f'<div style="display: flex; align-items: center; gap: 6px; height: 36px; padding: 0 8px">{marks.profile(n, c, 20, "idle")}<span style="font-size: 12px; color: #141414">{n}</span></div>' for n, c in cast)
    mark = f'<span style="display: inline-flex; transform: scaleY({sy}); transform-origin: 50% 100%">{marks.twin(28, state, seed=f"pull{state}{sy}")}</span>'
    return (f'<div style="display: flex; flex-direction: column; gap: 6px; align-items: center"><div style="position: relative; width: 84px; height: 170px; border-radius: 12px; border: 0.5px solid {LINE2}; overflow: hidden; background: #ffffff">'
            f'<div style="position: absolute; left: 0; right: 0; top: 0; height: {gap}px; display: flex; align-items: center; justify-content: center">{mark}</div>'
            f'<div style="position: absolute; left: 0; right: 0; top: {gap}px">{rows}</div></div><span style="font-family: {MONO}; font-size: 12px; color: {INK3}">{label}</span></div>')


def pull_refresh():
    steps = "".join(pull_step(*a) for a in (("idle", 1.0, 30, "pull"), ("working", 1.12, 60, "threshold"), ("working", 1.0, 60, "refreshing"), ("done", 1.0, 60, "fresh")))
    return frame(f'<div style="display: flex; gap: 8px; justify-content: center; padding: 16px 12px 8px">{steps}</div>'
                 f'<span style="padding: 4px 20px 0; font-family: {MONO}; font-size: 12px; color: {INK3}">Twin in the gap, in ink: it stretches with a haptic as the pull triggers, works while the list refreshes and smiles 600 ms when rows land. Android keeps its spinner, in ink.</span>', 300)


STATES = (("activity", activity_empty), ("notifications", notifications_empty), ("schedule_empty", schedule_empty), ("schedule_error", schedule_error),
          ("roster", roster_down), ("roster_rows", roster_rows_down), ("composer", composer_states), ("undo", undo_toast), ("error", error_toast), ("pull", pull_refresh))
STATES_H = 1800


def phone_states():
    cells = "".join(f'<div style="display: flex; flex-direction: column; gap: 8px">{caption(key)}{draw()}</div>' for key, draw in STATES)
    body = f'<div style="padding: 40px 30px; display: flex; flex-wrap: wrap; gap: 40px 24px; align-items: flex-start">{cells}</div>'
    return page("Phone · empty, error and offline states", 1280, STATES_H, body)
