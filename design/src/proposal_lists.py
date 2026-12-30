import notif_studies as ns
from desktop_boards import AMBER, BLEED, FILL, INK, INK2, INK3, INK4, LINE, PANE, WG_GRID, button, chip, h1, iconbtn, seg_counts, wg_mark
from gen import R_CONTROL, R_PILL, R_SURFACE, WARNING_TEXT, WG_LIST, di, identity_glyph, m_screen_header, m_wg_list_row
from mobile_attention_studies import SCOUT, fold_detail, fold_list, fold_pane, obj_scout
from notif_studies import dot, flex, spacer, stack
from panel_kit import ELLIPSIS, span as text


def ell(label, size, color, weight=400, extra=""):
    return text(label, size, color, weight, extra=f"min-width: 0; {ELLIPSIS}; {extra}")


def grid(columns, *items, gap=12, height=0):
    return (f'<div style="display: grid; grid-template-columns: {columns}; gap: {gap}px; align-items: center; '
            f'min-height: {height}px">{"".join(items)}</div>')


def search(label, height=32, size=15):
    return flex(di("search", 20 if height == 48 else 16, INK3), ell(label, size, INK3),
                extra=f"height: {height}px; padding: 0 12px; background: {FILL}; border-radius: {R_CONTROL}px")


def audit_headers(proposed):
    mark = identity_glyph("alpi", AMBER, 28)
    label = text("Connections", 20, INK3, extra="white-space: nowrap")
    title = flex(h1("alpi", mark), label, extra="position: relative")
    log = flex(h1("Audit log" if proposed else "Audit<br>log", mark), "" if proposed else label,
               di("chev-d", 16, INK3), extra="position: relative")
    back = iconbtn("arrow-left", "Back to settings")
    refresh = iconbtn("refresh", "Refresh connections")
    enter = button("Audit log", icon="history")
    create = button("New connection", icon="plus")
    leave = button("Connections", "ghost", "sm" if proposed else "md", "arrow-left")
    if proposed:
        start = stack(flex(title, spacer(), refresh, back, gap=4), flex(enter, create, gap=4))
    else:
        start = grid("minmax(0, 1fr) max-content", title, flex(refresh, enter, create, back, gap=4), gap=0)
    end = grid("minmax(0, 1fr) max-content", log, flex(leave, back, gap=4), gap=0, height=44)
    start = f'<div style="padding-bottom: 16px; border-bottom: 1px solid {LINE}">{start}</div>'
    return stack(start, end, gap=16, extra="padding: 0 24px 8px 32px")


def audit(width, proposed):
    narrow = width < 600
    fields = [flex(ell(label, 15, INK, 500), spacer(), di("chev-d", 16, INK3), gap=4,
                   extra=f"height: 40px; padding: 0 12px 0 16px; background: {FILL}; border-radius: {R_PILL}px")
              for label in ("All connections", "All devices", "Every result")]
    query = search("Search activity…")
    refresh = iconbtn("refresh", "Refresh activity")
    if proposed:
        filters = stack(fields[0], grid("1fr 1fr", *fields[1:], gap=8), gap=8) if narrow else grid("repeat(3, 1fr)", *fields, gap=8)
        controls = stack(grid("1fr 32px", query, refresh, gap=8), filters, gap=8)
    elif narrow:
        controls = stack(query, grid("1fr 1fr", *fields, refresh, gap=8), gap=8)
    else:
        controls = grid("180px 170px 170px 130px 32px", query, *fields, refresh, gap=8)

    cols = "138px 140px 190px 80px" if narrow else "158px 150px 210px 150px 90px"
    headings = ["When", "Actor", "Action"] + ([] if narrow else ["Target"]) + ["Result"]
    if proposed:
        cols = "142px minmax(0, 1fr) minmax(0, 1.4fr) 90px"
        headings = [] if narrow else ["When", "Actor", "Action and target", "Result"]
    head = grid(cols, *(text(t, 14, INK3) for t in headings), height=32) if headings else ""

    def event(time, actor, origin, action, method, target, result):
        state = chip(result, "on" if result == "success" else "warn", "sm")
        when = text("Dec 29, 2026, 09:" + time + " AM", 12, INK3)
        name = text(actor, 12, INK, 500)
        what = text(action, 12, INK, 500)
        if proposed and narrow:
            return stack(flex(what, spacer(), state), flex(name, when), text(target, 12, INK2) if target != "—" else "",
                         text(origin, 12, INK3), text(method, 12, INK3), extra="padding: 12px 0")
        who = stack(name, ell(origin, 12, INK3), gap=2)
        action_lines = [what, ell(method, 12, INK3)]
        if proposed and target != "—":
            action_lines.append(text(target, 12, INK2))
        target_col = [] if proposed or narrow else [text(target, 12, INK2)]
        return grid(cols, when, who, stack(*action_lines, gap=2), *target_col, state, height=68)

    rows = (event("13", "Local host", "local · admin · host", "Changed profile setting", "host.config.set_field", "@doc · model", "success"),
            event("11", "Studio", "ws · member · desk", "Restarted daemon", "host.daemon.restart", "—", "denied"))
    body = stack(controls, stack(head, *rows, gap=0), gap=12, extra="padding: 4px 32px")
    if narrow:
        return audit_headers(proposed) + body, ("The actions wrap. Both ways back stay visible. Each event leads with its result." if proposed else
                                                "The title covers Audit log on entry and overlaps the way back inside the log.")
    return body, ("Refresh stays beside search. Each action keeps its target and result." if proposed else
                  "Refresh is off the right edge. Neither event shows how it ended.")


def notifications(width, split, height):
    v = ns.VIEW
    action = text("Mark all read", 15, INK2, 500, extra="padding: 0 12px")
    head = m_screen_header("Notifications", "1 unread", glyph="", wide=True, back=False, sidebar_toggle=True, right=action)
    filters = ns.phone_segmented(v, [("All", ""), ("To fix", "1"), ("Unread", "1")])
    picked = ns.phone_row(dict(v, pane=v["selected"]) if split else v, dict(ns.ROWS[0], unread=False))
    listing = stack(filters, ns.eyebrow("To fix · 1", v, "14px 16px 6px"), ns.phone_row(v, ns.ROWS[1]),
                    ns.eyebrow("Today", v, "14px 16px 6px"), picked, ns.phone_row(v, ns.ROWS[2]), gap=0,
                    extra=f"width: {300 if split else width}px; flex: none; padding-top: 8px; overflow: hidden")
    nav = flex(text("2 of 5", 12, INK3), ns.phone_icon_button("chevron-up", v, "Previous notification"),
               ns.phone_icon_button("chevron-down", v, "Next notification"), ns.phone_icon_button("ellipsis", v, "More"),
               gap=0, extra="padding: 8px 12px 0; justify-content: flex-end")
    detail = stack(nav, ns.phone_reader(v), gap=0, extra="flex: 1") if split else ""
    return head + flex(listing, detail, gap=0, align="stretch", extra=f"height: {height - 64}px; overflow: hidden")


def reader(width, proposed, area, settled=False):
    split = settled or not proposed
    height = 500 if settled else 388
    if area == "jobs":
        groups, chosen = fold_pane(1)
        listing = fold_list(300 if split else width, groups, chosen if split else None, height - 64)
        detail = fold_detail(chosen, height - 64) if split else ""
        head = m_screen_header("scout", "Schedules · 4", accent=SCOUT, glyph=obj_scout(), wide=True, sidebar_toggle=True, named=True)
        body = head + flex(listing, detail, gap=0, align="stretch")
    else:
        body = notifications(width, split, height)
    sizes = [("List", 300), ("Reader", width - 300)] if split else [("List", width)]
    ruler = "".join(f'<span style="width: {w}px; background: {FILL if i == 0 else LINE}; text-align: center; '
                    f'font-size: 12px; line-height: 28px; color: {INK2}">{label} · {w} pt</span>'
                    for i, (label, w) in enumerate(sizes))
    if settled:
        note = f"The selected {'job' if area == 'jobs' else 'notification'} opens once, with {width - 300} pt for its content."
    elif proposed:
        note = "The list stays in place until the sidebar clears."
    else:
        note = f"The sidebar is still sliding away. Only {width} pt are free for both columns."
    return flex(ruler, gap=0) + body, note


OPTIONS = (("All", 59), ("Active", 3), ("Queued", 12), ("Paused", 0))


def segments(proposed, compact=False, size=15):
    def cell(label, count):
        on = label == "All"
        tone = INK if on else INK2
        fill = PANE if on else "transparent"
        opacity = 1 if count else 0.45
        if compact:
            inner = flex(text(label, size, tone, 600 if on else 400), text(count, size, tone), gap=6)
        elif proposed:
            inner = stack(text(label, 14, tone, 600 if on else 400), text(count, 14, tone), gap=0, extra="align-items: center")
        else:
            inner = ell(f"{label} {count}", 15, tone, 600 if on else 400, "font-size: 0.9em" if on else "font-size: 0.75em")
        lift = "box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12)" if on else ""
        return flex(inner, extra=f"justify-content: center; font-size: 15px; min-height: 44px; padding: 0 {4 if proposed else 12}px; "
                    f"border: 1px solid transparent; border-radius: {R_PILL}px; background: {fill}; opacity: {opacity}; {lift}")

    track = grid(f"repeat({2 if compact else 4}, minmax(0, 1fr))", *(cell(*o) for o in OPTIONS), gap=2)
    return f'<div style="padding: 4px; background: {FILL}; border-radius: {R_SURFACE if compact else R_PILL}px">{track}</div>'


def filters(width, proposed):
    head = m_screen_header("Workgroups", "59 · 2 working · 1 needs you", glyph="")
    body = head + stack(search("Search workgroups", 48), segments(proposed), text("Needs you · 1", 14, WARNING_TEXT, 500),
                        gap=10, extra="padding: 0 16px") + m_wg_list_row(*WG_LIST[0])
    return body, ("The count sits below its label. Both share the same tap target." if proposed else
                  "Even at 75% type, Queued 12 needs 54 pt. Its cell leaves 42.5 pt.")


def compact_groups(width, mobile):
    if mobile:
        return (stack(search("Search workgroups", 48, 20), segments(True, compact=True, size=20),
                      text("Needs you · 1", 18, WARNING_TEXT, 500), gap=10, extra="padding: 0 16px"),
                "When labels alone grow too wide, use two rows with one selection.")
    identity = flex(wg_mark("#df4b9d", state="needs"), text("release-train", 15, INK, 500), spacer(), text("now", 12, INK3))
    facts = stack(text("Needs you · approval · @yuri", 12, WARNING_TEXT), text("3 members · $4.80 spent", 12, INK3),
                  extra="padding-left: 32px")
    return (stack(search("Search workgroups…"), segments(True, compact=True), identity, facts, gap=8, extra="padding: 0 32px"),
            "At maximum zoom, the timestamp stays beside the name. The figures follow.")


def workgroups(width, proposed):
    def line(*cells, height):
        if proposed:
            return grid("minmax(0, 1fr) 76px 96px 80px", *cells, height=height)
        return f'<div style="display: grid; {WG_GRID}; {BLEED}; align-items: center; min-height: {height}px">{"".join(cells)}</div>'

    headings = ["Workgroup"] + ([] if proposed else ["Status"]) + ["Members", "Spend", "Updated"]
    head = line(*(text(t, 14, INK3, extra="text-align: right" if t in headings[-3:] else "") for t in headings), height=32)

    def row(group, name, state, status, count, spend, time):
        tone = WARNING_TEXT if state == "needs" else INK2
        detail = flex(dot("#e08a3c" if state == "needs" else INK4, 8), ell(status, 12, tone))
        identity = text(name, 15, INK2)
        lead = flex(wg_mark("#df4b9d" if state == "needs" else "#14110c", state=state),
                    stack(identity, detail) if proposed else identity, gap=12)
        values = [text(v, 12, INK3 if v == time else INK2, extra="text-align: right") for v in (count, spend, time)]
        title = flex(text(group, 14, tone if state == "needs" else INK3, 500), text(1 if state == "needs" else 12, 14, INK3))
        return title + line(lead, *([] if proposed else [detail]), *values, height=56 if proposed else 40)

    query = search("Search workgroups…")
    choices = seg_counts(OPTIONS, "All")
    if proposed:
        tools = flex(stack(query, extra="flex: 1 1 200px"), choices, gap=16, extra="flex-wrap: wrap")
    else:
        tools = grid("1fr auto", query, choices, gap=16)
    body = stack(tools, head, row("Needs you", "release-train", "needs", "Needs you · approval · @yuri", 3, "$4.80", "now"),
                 row("Queued", "launch-crew", "queued", "Queued · #2", 4, "$1.12", "9m"), gap=10, extra="padding: 4px 32px")
    return body, ("Status moves under the name. The three numeric columns stay aligned." if proposed else
                  "The five columns need 740 px. Only 624 px fit between the gutters.")
