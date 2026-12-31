from gen import ic as _ic, R_SHEET, DANGER, DOC_ACCENT, WELL, FLOAT_EDGE, R_XS, R_CHIP, R_CONTROL, R_SURFACE, NEST, di as ic, identity_glyph, m_button, mi, mix, tint, page, profile_mark, ladder_px, mono_px
from composer_light import lit
from desktop_boards import ELEV, FILL, HOVER, INK, INK2, INK3, INK4, LINE, LINE2, MONO, PANE, SELECTED, SM_FLOAT, CARD

AMBER = "#14110c"
BRAND = "#14110c"
BUILDER = "#c14545"
SUCCESS, WARNING, DANGER_FILL = "#3fb37a", "#e08a3c", "#c14545"
SUCCESS_TEXT, WARNING_TEXT = "#217a45", "#b3470e"
SANS = "Geist, ui-sans-serif, system-ui, sans-serif"


def h1(text, sub):
    return (f'<div style="display: flex; flex-direction: column; gap: 6px"><span style="font-size: 28px; font-weight: 600; letter-spacing: -0.02em; line-height: 1.15">{text}</span>'
            f'<span style="font-size: 15px; line-height: 1.5; color: {INK3}; max-width: 900px">{sub}</span></div>')


def label(text):
    return f'<span style="font-size: 14px; color: {INK3}">{text}</span>'


def _dictation(name):
    import dictation_views
    return getattr(dictation_views, name)()


def spec(title, inner, w=None, pad=20, bg=PANE):
    width = f"width: {w}px;" if w else ""
    return (f'<div style="display: flex; flex-direction: column; gap: 8px; {width} flex-shrink: 0">{label(title)}'
            f'<div style="display: flex; flex-direction: column; gap: 14px; padding: {pad}px; border-radius: 12px; background: {bg}; border: 0.5px solid {LINE}">{inner}</div></div>')


def stack_(*items, gap=14):
    return f'<div style="display: flex; flex-direction: column; gap: {gap}px">{"".join(items)}</div>'


def row(*items, gap=22):
    return f'<div style="display: flex; gap: {gap}px; align-items: flex-start; flex-wrap: wrap">{"".join(items)}</div>'


def mono(text, size=12, color=INK3, weight=400):
    return f'<span style="font-family: {MONO}; font-size: {mono_px(size)}px; color: {color}; font-weight: {weight}">{text}</span>'


def iconbtn(name, size=32, glyph=16, color=INK2):
    return (f'<span role="button" aria-label="{name}" style="width: {size}px; height: {size}px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">'
            f'{ic(name, glyph, color)}</span>')


def sep():
    return f'<span style="color: {INK4}; margin: 0 6px">·</span>'


def dot(color, size=8, ring=False):
    shadow = f"box-shadow: 0 0 0 4px {mix(color, 0.4)};" if ring else ""
    return f'<span style="width: {size}px; height: {size}px; border-radius: 999px; background: {color}; display: inline-block; flex-shrink: 0; {shadow}"></span>'


def meter(value, tail, pct, color=BRAND, percent=True):
    drawn = pct >= 0.01
    p = mono(f"{round(pct * 100)}%" if drawn else "—", 11) if percent else ""
    bar = (f'<span style="width: 56px; height: 5px; border-radius: 999px; background: {LINE2}; overflow: hidden; display: inline-block"><span style="display: block; width: {pct * 100}%; height: 100%; background: {color}"></span></span>') if drawn else ""
    return f'<span style="display: inline-flex; align-items: center; gap: 8px">{mono(value, 11, INK2)}{mono(tail, 11)}{bar}{p}</span>'


def vsep():
    return f'<span style="width: 1px; height: 10px; background: {LINE2}; display: inline-block"></span>'



def d_user(text, accent=AMBER, pending=False):
    footer = "" if pending else (
        f'<div data-foot="right" style="display: flex; align-items: center; justify-content: flex-end; gap: 4px; color: {INK3}">'
        f'<span style="opacity: 0.4; display: inline-flex">{iconbtn("pencil", 32, 16)}{iconbtn("copy", 32, 16)}</span>'
        f'<span style="font-size: 12px; padding-left: 4px">2m</span></div>')
    return (f'<div style="display: flex; flex-direction: column; align-items: flex-end; gap: 4px">'
            f'<div style="max-width: 76%; padding: 8px 16px; box-sizing: border-box; border-radius: {R_SURFACE}px; background: #f2f2f2; font-size: 16px; line-height: 1.6; color: {INK}">{text}</div>'
            f'{footer}</div>')


def d_assistant(body, meta=True, hover=True):
    footer = ""
    if meta:
        tip = (f'<span style="display: inline-flex; flex-direction: column; gap: 4px; margin-left: 8px; padding: 6px 10px; border-radius: 8px; background: {INK}">'
               f'<span style="font-size: 12px; font-weight: 500; color: {PANE}">3.4K tokens · $0.0123</span>{mono("sonnet-4 · 12.4s", 11, INK4)}</span>')
        footer = (f'<div data-foot="left" style="display: flex; align-items: center; gap: 4px"><span style="font-size: 12px; color: {INK3}; padding-right: 4px">2m</span>'
                  f'<span style="display: inline-flex; opacity: {1 if hover else 0.4}">{iconbtn("copy", 32, 16, INK3)}{iconbtn("refresh", 32, 16, INK3)}{iconbtn("volume", 32, 16, INK3)}{iconbtn("download", 32, 16, INK3)}</span>{tip if hover else ""}</div>')
    return f'<div style="display: flex; flex-direction: column; gap: 10px"><div style="font-size: 16px; line-height: 1.6; color: {INK}">{body}</div>{footer}</div>'


def code_inline(text):
    return f'<code style="font-family: {MONO}; font-size: 0.92em; background: {HOVER}; padding: 1px 5px; border-radius: {R_XS}px">{text}</code>'


def d_code_block(lang, code):
    return (f'<div style="margin: 12px 0; border-radius: {R_SURFACE}px; overflow: hidden">'
            f'<div style="display: flex; justify-content: space-between; padding: 8px 12px; background: {HOVER}">{mono(lang, 11)}{mono("copy", 11)}</div>'
            f'<pre style="margin: 0; padding: 12px; font-family: {MONO}; font-size: 12px; line-height: 1.5; color: {INK}; background: {HOVER}">{code}</pre></div>')


def d_table():
    cells = [("job", "status", "time"), ("api-migrate", "timed out", "300s"), ("web-build", "lint error", "42s")]
    head = "".join(f'<th style="text-align: left; padding: 12px 14px; font-weight: 600; color: {INK2}; background: {HOVER}">{c}</th>' for c in cells[0])
    body = "".join("<tr>" + "".join(f'<td style="padding: 12px 14px; border-top: 2px solid {PANE}">{c}</td>' for c in r) + "</tr>" for r in cells[1:])
    return f'<div style="margin: 12px 0; border-radius: {R_SURFACE}px; overflow: hidden; background: {CARD}"><table style="width: 100%; border-collapse: collapse; font-size: 15px"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def d_reasoning(open_=False, streaming=False):
    caret = ic("chev-r", 14, INK3).replace('style="', 'style="transform: rotate(90deg); ' if open_ else 'style="', 1)
    peek = "" if open_ else f'<span style="flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{mono("Checking which jobs exited non-zero…", 11)}</span>'
    lines = ""
    if open_:
        body = "".join(f'<div style="font-family: {MONO}; font-size: 12px; line-height: 1.65; color: {INK3}">{t}</div>' for t in ("The user wants a summary of yesterday's deploys.", "Read the log, group by job, count exits.", "Two jobs failed; call them out first."))
        mask = "mask-image: linear-gradient(to bottom, transparent, black 28px); max-height: 116px; overflow: hidden;" if streaming else ""
        lines = f'<div style="margin-top: 8px; display: flex; flex-direction: column; gap: 8px; {mask}">{body}</div>'
    label_text = "thinking · 4s" if streaming else "thinking · 7s"
    return f'<div><div style="display: flex; align-items: center; gap: 8px">{mono(label_text, 11)}<span style="margin-left: -4px; display: inline-flex">{caret}</span>{peek}</div>{lines}</div>'


def d_tool(name, args, state="done"):
    color = {"running": BRAND, "done": INK3, "failed": DANGER_FILL}[state]
    name_color = DANGER if state == "failed" else INK
    arg_html = "".join(f'<span style="color: {INK4}">{k}=</span><span style="color: {INK2}; margin-right: 8px">{v}</span>' for k, v in args)
    trailer = ""
    if state == "running":
        trailer = f'<span style="display: inline-flex; gap: 2px; margin-left: 4px">{"".join(dot(BRAND, 3) for _ in range(3))}</span>'
    return (f'<div style="display: inline-flex; align-items: center; gap: 8px; padding: 2px 0; font-family: {MONO}; font-size: 12px; color: {INK2}">'
            f'{ic("chip", 14, color)}<span style="font-weight: 500; color: {name_color}">{name}</span><span style="white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{arg_html}</span>{trailer}</div>')


def d_bucket(text, failed=0, size=11, h=24, open_=False):
    fail = f'<span style="display: inline-flex; align-items: center; gap: 4px; margin-left: 4px">{ic("alert", 14, DANGER_FILL)}{mono(f"{failed} failed", size, DANGER)}</span>' if failed else ""
    chev = ic("chev-r", 14, INK3).replace("style=" + chr(34), "style=" + chr(34) + ("transform: rotate(90deg); " if open_ else ""), 1)
    return f'<div style="display: flex; align-items: center; gap: 8px; height: {h}px; padding: 0 12px">{mono(text, size)}<span style="margin-left: -4px; display: inline-flex">{chev}</span>{fail}</div>'


def d_attachment(name, sub, variant="composer"):
    bg = SELECTED if variant == "composer" else HOVER
    box_bg = HOVER if variant == "composer" else PANE
    remove = iconbtn("x", 24, 14, INK3) if variant == "composer" else ""
    return (f'<div style="display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: {R_CONTROL}px; background: {bg}; max-width: 280px">'
            f'<span style="width: 32px; height: 32px; border-radius: {R_CHIP}px; background: {box_bg}; display: inline-flex; align-items: center; justify-content: center">{ic("copy", 16, INK3)}</span>'
            f'<span style="display: flex; flex-direction: column; min-width: 0"><span style="font-size: 12px; color: {INK}">{name}</span>{mono(sub, 11)}</span>{remove}</div>')


def d_images():
    tile = lambda c: f'<div style="aspect-ratio: 4 / 3; border-radius: {R_SURFACE}px; background: linear-gradient(135deg, {mix(c, 0.35)}, {mix(c, 0.12)})"></div>'
    return f'<div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; max-width: 420px">{tile(DOC_ACCENT)}{tile(AMBER)}</div>'


def d_peer():
    return (f'<div style="display: flex; flex-direction: column; align-items: flex-start; gap: 8px">'
            f'<div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: {INK3}">{profile_mark(DOC_ACCENT)}<span style="font-weight: 600; color: {INK}">@doc</span></div>'
            f'<div style="max-width: 76%; padding: 12px 16px; border-radius: {R_SURFACE}px; background: {tint(DOC_ACCENT, 0.11)}; font-size: 16px; line-height: 1.65">The staging migration is safe to rerun; I added the missing index.</div></div>')


def d_ask_answered():
    return f'<div style="display: flex; align-items: center; gap: 8px; font-size: 15px; color: {INK}">{profile_mark(AMBER)}Use the staging database</div>'


def d_ask_missing():
    return (f'<div style="display: flex; flex-direction: column; gap: 4px; padding: 8px 12px; border-radius: {R_SURFACE}px; background: {CARD}">'
            f'<span style="font-size: 15px; color: {INK3}">Which environment should I target?</span>'
            f'<span style="font-size: 14px; color: {INK3}">∅ expired</span></div>')


def kbd(t):
    return f'<span style="min-width: 20px; height: 20px; padding: 0 5px; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; border-radius: {R_XS}px; background: #f2f2f2; font-size: 12px; font-weight: 500; color: {INK3}">{t}</span>'


def d_send(state="idle", accent=AMBER):
    if state == "busy":
        return f'<button aria-label="Stop" style="width: 40px; height: 40px; border: 0; border-radius: 999px; background: {AMBER}; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0"><span style="width: 12px; height: 12px; background: {PANE}; border-radius: 3px"></span></button>'
    bg, fg = (AMBER, PANE) if state == "ready" else ("#ffffff", INK3)
    return f'<button aria-label="Send · ⌘↵" title="Send · ⌘↵" style="width: 40px; height: 40px; border: 0; border-radius: 999px; background: {bg}; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{ic("up", 20, fg)}</button>'


def d_composer(text="", state="idle", hint=True, model=True, name="alpi", model_name="sonnet-4", reason=None, reason_action=None, dim=False, placeholder=None, accent=None, needs=False):
    shown = placeholder or f"Message {name}"
    value = f'<span style="font-size: 16px; line-height: 1.5; color: {INK}">{text}</span>' if text else f'<span style="font-size: 16px; line-height: 1.5; color: {INK3}">{shown}</span>'
    label = (f'<span style="display: inline-flex; min-width: 0; max-width: 160px; font-family: {MONO}; font-size: 13px; color: {INK2}">'
             f'<span style="min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{model_name}</span></span>')
    picker = f'<span style="display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px 0 12px; border-radius: 999px; flex-shrink: 0">{label}{ic("chev-d", 16, INK3)}</span>' if model else ""
    fade = "opacity: 0.6;" if dim else ""
    why = ""
    if reason:
        from desktop_boards import button
        act = button(reason_action, "secondary", "sm") if reason_action else ""
        why = f'<div style="display: flex; align-items: center; gap: 12px; min-height: 32px; padding: 0 12px 8px"><span style="flex: 1; min-width: 0; font-size: 14px; font-weight: 500; color: {INK2}">{reason}</span>{act}</div>'
    pill = (f'<div style="display: flex; align-items: center; gap: 8px; min-height: 56px; padding: 8px; box-sizing: border-box; border-radius: {R_SHEET}px; background: #f2f2f2">'
            f'<span style="{fade} display: inline-flex">{iconbtn("plus", 40, 20, INK2)}</span><span style="flex: 1; min-width: 0; padding-left: 2px; {fade}">{value}</span><span style="display: inline-flex; align-items: center; gap: 8px; {fade}">{picker}{d_send(state)}</span></div>')
    pill = lit(pill, accent, state, needs)
    return f'<div style="display: flex; flex-direction: column">{why}{pill}</div>' if why else pill


def d_mention(rows=None, empty=None):
    people = (("doc", DOC_ACCENT, ""), ("abby", "#c14580", "Abby · labs"), ("builder", BUILDER, "")) if rows is None else rows
    items = "".join(f'<div role="option" style="display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: {R_CONTROL}px; {"background: " + SELECTED + ";" if i == 0 else ""} font-size: 15px; font-weight: 500">{profile_mark(c)}{n}'
                    + (f'<span style="font-size: 12px; font-weight: 400; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{h}</span>' if h else "") + '</div>'
                    for i, (n, c, h) in enumerate(people))
    if empty:
        items = f'<div style="padding: 8px 12px; font-size: 15px; color: {INK2}">{empty}</div>'
    w = 260 if empty else 200
    return f'<div style="width: {w}px; padding: {NEST}px; border-radius: {R_SURFACE}px; background: {ELEV}; {SM_FLOAT}">{items}</div>'


def d_jump():
    return f'<span style="width: 32px; height: 32px; border-radius: {R_CONTROL}px; background: {ELEV}; {SM_FLOAT}; display: inline-flex; align-items: center; justify-content: center">{ic("chev-d", 14, INK2)}</span>'


def d_header(kind="profile", w=1032):
    from brand_boards import app_name
    from desktop_boards import wg_mark
    if kind == "profile":
        glyph = identity_glyph("alpi", AMBER, 28)
        title = "alpi"
        right = f'<span style="display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 14px; font-size: 14px; font-weight: 500; color: {INK}">{ic("history", 16, INK)}Sessions</span>{iconbtn("more", 32, 16)}'
    else:
        glyph = wg_mark(AMBER, 28)
        title = "launch-crew"
        right = f'<span style="display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 14px; font-size: 14px; font-weight: 500; color: {INK}"><span style="width: 9px; height: 9px; box-sizing: border-box; border-radius: 50%; border: 1.5px solid #8c8c8c; display: inline-block"></span>Tasks</span>{iconbtn("more", 32, 16)}'
    return (f'<div style="position: relative; height: 56px; display: flex; align-items: center; justify-content: space-between; padding: 0 20px 0 18px; background: {PANE}">'
            f'<span style="display: inline-flex; align-items: center; gap: 10px; height: 40px; padding: 0 10px 0 6px; border-radius: 999px">{glyph}{app_name(title, 20, None, PANE)}{ic("chev-d", 16, INK3)}</span>'
            f'<div style="display: flex; align-items: center; gap: 4px">{right}</div>'
            f'<div style="position: absolute; left: 0; right: 0; top: 56px; height: 20px; background: linear-gradient({PANE}, transparent)"></div></div>')


def d_skeleton():
    from loading_studies import BREATH, bone
    return (f'{BREATH}<div style="display: flex; flex-direction: column; gap: 9px">{bone("88%", 13, 4, 0)}{bone("100%", 13, 4, 1)}{bone("62%", 13, 4, 2)}</div>'
            f'<div style="align-self: flex-end; min-width: 220px; max-width: 70%; padding: 12px 16px; border-radius: {R_SURFACE}px; background: {HOVER}">{bone("160px", 13, 4, 3)}</div>')


TOOL_ICONS = {"read_file": "file", "grep": "search", "shell": "terminal", "web_fetch": "globe", "memory": "chip", "send_message": "link"}


def d_step(name, summary, dur, state="done", body="", size=11, h=24, open_=None):
    icon = TOOL_ICONS.get(name, "chip")
    color = {"done": INK3, "failed": DANGER_FILL, "running": BRAND}[state]
    status = {"done": mono(dur, size), "failed": mono(f"failed · {dur}", size, DANGER), "running": mono(f"{dur} …", size, BRAND)}[state]
    expanded = bool(body) if open_ is None else open_
    chev = ic("chev-r", 14, INK3).replace("style=" + chr(34), "style=" + chr(34) + ("transform: rotate(90deg); " if expanded else ""), 1)
    head = (f'<div style="display: flex; align-items: center; gap: 8px; height: {h}px; padding: 0 12px">'
            f'{ic(icon, 14, color)}{mono(name, size, DANGER if state == "failed" else INK2)}<span style="margin-left: -4px; display: inline-flex">{chev}</span>'
            f'<span style="flex: 1; min-width: 0; font-family: {MONO}; font-size: {mono_px(size)}px; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{summary}</span>{status}</div>')
    return f'<div style="display: flex; flex-direction: column; gap: 4px">{head}{body}</div>'


def step_body(lines, size=11):
    return f'<div style="margin: 4px 12px 4px 34px; padding: 12px; border-radius: {R_SURFACE}px; background: {CARD}; font-family: {MONO}; font-size: {mono_px(size)}px; line-height: 1.65; color: {INK2}">{"<br>".join(lines)}</div>'


def req_btn(text, variant="ghost"):
    bg, fg = {"primary": (AMBER, PANE), "secondary": (SELECTED, INK), "ghost": ("transparent", INK2)}[variant]
    return f'<span style="display: inline-flex; align-items: center; height: 28px; padding: 0 12px; border-radius: {R_CONTROL}px; font-size: 12px; font-weight: 500; white-space: nowrap; background: {bg}; color: {fg}">{text}</span>'


def inline_ask(question="Which lab should I book with?", choices=("Quest · Main St", "Labcorp · 5th Ave"), seconds=88):
    return (f'<div style="display: flex; flex-direction: column; gap: 8px; padding: 12px 16px; border-radius: {R_SURFACE}px; background: var(--card, #f4f4f4)">'
            f'<span style="display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600">{ic("sparkle", 14, BRAND)}<span style="flex: 1">{question}</span>{mono(f"auto-cancel in {seconds}s", 11)}</span>'
            f'<span style="display: flex; flex-wrap: wrap; gap: 8px">{"".join(req_btn(c, "secondary") for c in choices)}{req_btn("Type your own…", "ghost")}</span></div>')


def reasoning_mark(glyph=14):
    import marks
    return marks.shape_mark("bell", DOC_ACCENT, glyph, seed="reasoning")


def reasoning_label(text, size):
    return f'<span style="font-size: {ladder_px(size)}px; font-weight: 500; color: color-mix(in srgb, {DOC_ACCENT} 50%, {INK})">{text}</span>'


def d_reasoning_label(text, size):
    return f'<span style="font-size: {ladder_px(size)}px; font-weight: 500; color: {INK3}">{text}</span>'


def thinking(peek="reading the deploy log", size=12, h=22, pad=10, glyph=14, label=None):
    label = label or size + 1
    return (f'<div style="display: flex; align-items: center; gap: 10px; height: {h}px; padding: 0 {pad}px">{reasoning_mark(glyph)}{reasoning_label("Thinking…", label)}'
            f'<span style="font-size: {ladder_px(label)}px; font-style: italic; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{peek}</span></div>')


def d_thinking(peek="reading the deploy log", size=11, h=24, pad=12, glyph=14, label=None):
    label = label or 13
    return (f'<div style="display: flex; align-items: center; gap: 8px; height: {h}px; padding: 0 {pad}px">{reasoning_mark(glyph)}{d_reasoning_label("Thinking…", label)}'
            f'<span style="font-size: {ladder_px(label)}px; font-style: italic; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{peek}</span></div>')


def thought(open_=False, size=12, h=22, secs="7s", chev=INK3, pad=10, glyph=14, rule=(2, 14, 12), label=None, lines=("The user wants a summary of yesterday’s deploys.", "Read the log, group by job, count exits.", "Two jobs failed; call them out first.")):
    head = (f'<div style="display: flex; align-items: center; gap: 10px; height: {h}px; padding: 0 {pad}px">{reasoning_mark(glyph)}{reasoning_label(f"Thought for {secs}", label or size + 1)}'
            f'<span style="margin-left: auto">{_ic("chev-d" if open_ else "chev-r", 12, chev)}</span></div>')
    if not open_:
        return head
    body = "".join(f'<div style="font-family: {MONO}; font-size: {mono_px(size)}px; line-height: 1.65; color: {INK2}">{t}</div>' for t in lines)
    return head + f'<div style="display: flex; flex-direction: column; gap: 4px; margin: 4px 0 4px {rule[1]}px; padding-left: {rule[2]}px; border-left: {rule[0]}px solid {LINE}">{body}</div>'


def d_thought(open_=False, size=11, h=24, secs="7s", chev=INK3, pad=12, glyph=14, rule=(2, 4, 12), label=None, lines=("The user wants a summary of yesterday’s deploys.", "Read the log, group by job, count exits.", "Two jobs failed; call them out first.")):
    chev_html = ic("chev-r", 14, chev).replace("style=" + chr(34), "style=" + chr(34) + ("transform: rotate(90deg); " if open_ else ""), 1)
    head = (f'<div style="display: flex; align-items: center; gap: 8px; height: {h}px; padding: 0 {pad}px">{reasoning_mark(glyph)}{d_reasoning_label(f"Thought for {secs}", label or 13)}'
            f'<span style="margin-left: -4px; display: inline-flex">{chev_html}</span></div>')
    if not open_:
        return head
    body = "".join(f'<div style="font-family: {MONO}; font-size: {mono_px(size)}px; line-height: 1.65; color: {INK2}">{t}</div>' for t in lines)
    return head + f'<div style="display: flex; flex-direction: column; gap: 8px; margin: 4px 0 4px {rule[1]}px; padding: 4px 12px 4px {rule[2]}px; border-left: {rule[0]}px solid {LINE}">{body}</div>'


def process(*rows, gap=2):
    return f'<div style="display: flex; flex-direction: column; gap: {gap}px; margin-left: -12px">{"".join(rows)}</div>'


def answer_with_warning(mobile=False):
    from desktop_boards import button
    from gen import banner_surface
    answer = "I paused the weekly digest. The other three schedules are still active."
    warning = "The final turn was not saved. Check completed actions before retrying."
    if mobile:
        message = m_agent_text(answer, more=True)
        layout = "flex-direction: column; padding: 12px 16px 4px"
        lead = "line-height: 20px"
        copy = (f'<button style="display: flex; align-items: center; gap: 8px; margin-left: 24px; min-height: 44px; '
                f'padding: 0; border: 0; background: transparent; color: {INK}; font: inherit; font-size: 14px; font-weight: 600">'
                f'{mi("copy", 16, INK)}Copy answer</button>')
    else:
        message = d_assistant(answer, meta=False)
        layout = "flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 16px"
        lead = "flex: 1 1 16rem; align-items: baseline; line-height: 1.5"
        copy = button("Copy answer", "ghost", "sm", "copy")
    banner = (f'<div style="display: flex; {layout}; background: {banner_surface("danger")}">'
              f'<div role="alert" style="display: flex; min-width: 0; gap: 8px; font-size: 14px; font-weight: 500; '
              f'color: {INK2}; overflow-wrap: anywhere; {lead}">{ic("alert", 16, DANGER)}<span>{warning}</span></div>{copy}</div>')
    return stack_(work_line(secs="5s", steps=2, phone=mobile), message, banner, gap=12 if mobile else 8)


def desktop_conversation():
    from approval_parts import inline_approval
    body = f"""<div style="padding: 40px 48px; display: flex; flex-direction: column; gap: 24px; box-sizing: border-box">
{h1("Conversation · desktop", "Messages, alpi’s process and the composer as ChatPane paints them. The user writes in a tinted bubble; alpi answers full width in sans. A turn’s work is one line above the answer: the profile’s mark, Working with the current step, or Worked for and its steps; it opens into the steps in order, and every row opens with one chevron after its label that turns 90°. Both footers keep a faint time, with the action row flush with the bubble edge; usage lives in a tooltip on the time. Turns sit 32 px apart. The header controls centre on the title line; a usage bar below 1 % is not drawn and its figure reads —.")}
{spec("Chat header · profile", d_header("profile", 1184), 1184, 0)}
{spec("Chat header · workgroup", d_header("workgroup", 1184), 1184, 0)}
{row(spec("User message · neutral selected tone, radius 4, faint time then actions flush with the bubble’s right edge, on hover or focus within", d_user("Can you summarize yesterday’s deploy logs and flag anything that failed?"), 580), spec("Peer reply · peer accent 11%, radius 6 14 14 14", d_peer(), 580))}
{spec("Alpi message · markdown body, actions flush with the left edge then the faint time, on hover or focus within and at rest on the last message, usage in a tooltip on the time", d_assistant("<strong>Deploy summary</strong>: 14 jobs ran; 2 failed.<ul style='margin: 8px 0; padding-left: 22px'><li>" + code_inline("api-migrate") + " timed out after 300s</li><li>" + code_inline("web-build") + " hit a lint error</li></ul>" + d_code_block("bash", "alpi logs api-migrate --tail 50") + d_table() + "Want me to open a fix?"), 1184)}
{row(spec("Work line · after the answer: the profile’s mark at the 24 px row size, how long the turn worked, its steps and any failures, one chevron after the label", process(work_line("done", secs="34s", steps=6, failed=1)), 380), spec("Work line · while it works: the mark working, the newest step in plain words, a clock at the right (still under reduced motion)", process(work_line("running", action="Fetching status.example.com", secs="8s")), 380), spec("Work line · opened: every step in the order it happened, indented under the mark, each still closed", process(work_line("done", secs="34s", steps=4, open_=True), work_steps(d_thought(secs="3s"), d_step("read_file", "deploy.log · first 200 lines", "0.2s"), d_thought(secs="2s"), d_step("grep", "3 matches for exit=1", "0.1s"))), 380))}
{row(spec("Work line · a step opens to its arguments and output", process(work_line("done", secs="34s", steps=6, failed=1, open_=True), work_steps(d_step("shell", "npm run lint", "4.1s", "failed", step_body(["$ npm run lint", '<span style="color: #c14545">src/app.ts:14  no-unused-vars</span>', "1 error, 0 warnings"])), d_step("grep", "3 matches for exit=1", "0.1s"))), 580), spec("Inline approval · the open chat asks in the flow: who, the command, its folder and why, then Deny and Allow once; Stop asking opens a menu with Until alpi restarts and From now on; a question uses the same card", inline_approval() + inline_ask(), 580))}
{row(spec("Work line · a sentence alpi writes before its next tool call is the running step, never an answer; it joins the steps when the tool starts", stack_(d_user("How many force reviews in the last 30 days, by user and project?"), process(work_line("running", action="Sweeping Bitbucket now", secs="1m 54s"))), 580), spec("Unsaved answer · the warning stays after copying", answer_with_warning(), 580))}
{row(spec("Load skeleton · after 450 ms", d_skeleton(), 580), spec("Empty thread · the profile’s bio, three lines at most with the full text on hover, and Continue into its latest chat session; each only when there is one", d_empty(), 580))}
{row(spec("Attachments · composer and message variants", d_attachment("deploy-report.pdf", "1.2 MB") + d_attachment("chart.png", "png · 240 KB", "message"), 380), spec("Produced images · 2-column grid, 4:3", d_images(), 380), spec("Ask user · answered and unanswered", d_ask_answered() + d_ask_missing(), 380))}
{row(spec("Composer · idle", d_composer(), 580), spec("Composer · ready to send", d_composer("Open a fix for the lint error", "ready"), 580))}
{row(spec("Composer · busy (Stop): the edge lights while a turn runs, an arc travelling round it in the profile’s colour (neutral ink for alpi itself)", d_composer("Open a fix for the lint error", "busy"), 580), spec("Composer · a question or approval waits: the edge holds orange and does not travel", d_composer(needs=True), 580))}
{row(spec("Mention popover · peer alias caption, 1 px edge ring · jump to latest", row(d_mention(), d_jump()), 580))}
{row(spec("Composer · the trigger names only the model, capped with an ellipsis; the effort lives in the open menu", d_composer(model_name="claude-sonnet-4-5-20251001-extended"), 580), spec("Composer · paused: grey only here, with no edge; the input dims and the banner above is the one place that says it and offers Resume", d_composer(name="doc", dim=True, placeholder="Paused — resume to chat"), 580))}
{row(spec("Composer · first dictation: the speech model downloads once, with its progress; ✕ cancels it", _dictation("desktop_downloading"), 580), spec("Composer · dictating with words: they take the field’s place as they are spoken, the unsettled tail in grey, the wave shrunk to a small meter", _dictation("desktop_live"), 580))}
{row(spec("Composer · dictating, before the first words: cancel on the left, the level wave scrolling across the whole pill (silence as dots), stop beside a held-off Send, the edge breathing", _dictation("desktop_listening"), 580), spec("Composer · transcribing: the recorded wave stays, dimmed, under a band of light sweeping left to right; Send steps away, the spinner takes Stop’s slot, ✕ drops it; after 5 s one quiet line with the recording’s length", _dictation("desktop_transcribing"), 580))}
{row(spec("Composer · landed: the field returns and the new words sit under the selected fill, which fades out in about a second, the caret after them; never sent", _dictation("desktop_landed"), 580))}
{row(spec("Composer · offline: the placeholder stays normal, the reason line is the only offline text", d_composer(name="doc", dim=True, reason="Daemon offline — sending paused"), 580), spec("Mention popover · empty rows: no peers, no match", d_mention(empty="No peers yet. Add one in Connections.") + d_mention(empty="No peer matches @zz"), 580))}
</div>"""
    return page("System · desktop conversation", 1280, 4300, body)



def d_post(name, color, text, seq, side="left", cost="1.2K · $0.01"):
    radius = f"{R_SURFACE}px"
    meta_items = [f'<span style="display: inline-flex; align-items: center; gap: 8px">{profile_mark(color)}<span style="font-weight: 600; color: {INK}">{name}</span></span>', mono(f"#{seq}", 11), mono(cost, 11)]
    meta = "".join(meta_items if side == "left" else list(reversed(meta_items)))
    align = "flex-start" if side == "left" else "flex-end"
    return (f'<div style="display: flex; flex-direction: column; align-items: {align}; gap: 8px"><div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: {INK3}">{meta}</div>'
            f'<div style="max-width: 76%; padding: 12px 16px; border-radius: {radius}; background: {tint(color, 0.11)}; font-size: 16px; line-height: 1.65">{text}</div></div>')


def d_marker(variant, color, body, side="right"):
    tints = {"task": (tint(color, 0.18), color), "working": (tint(color, 0.14), color), "done": (tint(color, 0.18), color), "blocked": (mix(DANGER_FILL, 0.12), DANGER), "skipped": (mix(WARNING, 0.12), WARNING_TEXT), "skip": (tint(color, 0.11), color)}
    bg, ey = tints[variant]
    icon = {"task": dot(ey), "working": dot(ey, ring=True), "done": ic("check", 11, ey), "blocked": ic("x", 11, ey), "skipped": ic("x", 11, ey), "skip": ic("x", 11, ey)}[variant]
    radius = f"{R_SURFACE}px"
    align = "flex-end" if side == "right" else "flex-start"
    eyebrow_color = ey if variant in ("blocked", "skipped") else f"color-mix(in srgb, {ey} 75%, {INK})"
    return (f'<div style="display: flex; flex-direction: column; align-items: {align}"><div style="max-width: 76%; min-width: 320px; padding: 16px; border-radius: {radius}; background: {bg}">'
            f'<div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-family: {MONO}; font-size: 12px; font-weight: 600; letter-spacing: 0.08em; color: {eyebrow_color}">{icon}{variant.upper()}</div>'
            f'<div style="font-size: 16px; line-height: 1.5; color: {INK}">{body}</div></div></div>')


def d_pipeline():
    from wg_strip_studies import d_proposed
    return d_proposed()


def d_before_run():
    from wg_strip_studies import d_before_run as drawn
    return drawn()


def m_before_run():
    from wg_strip_studies import m_before_run as drawn
    return drawn()


def d_pipeline_detail():
    from wg_strip_studies import BLOCKED, STATES, blocked_trigger, excerpt, hover_pair, repair_trigger
    from wg_settings_studies import labelled
    from notif_studies import stack
    return stack(
        labelled("Hover a phase · task, owner, cost; click jumps", hover_pair()),
        labelled("Routed repair · owner, then → the member the hub added", stack(excerpt(STATES, "vr", "lingua"), repair_trigger("vrh"), gap=8)),
        labelled("Blocked · the word in red, nothing ripples", stack(excerpt(BLOCKED, "vb"), blocked_trigger(), gap=8)),
        gap=18,
    )


def d_wg_composer():
    hint = f'<span style="font-size: 12px; color: {INK3}"><span style="color: {INK3}">→</span> {identity_glyph("alpi", AMBER, 16)} {mono("@alpi", 11, INK2)} formulates as {mono("#task #&lt;slug&gt;", 11, INK2)}</span>'
    return (f'<div style="display: flex; flex-direction: column; gap: 8px; padding: 16px 16px 12px; border-radius: {R_SURFACE}px; {WELL}">'
            f'<span style="font-size: 15px; color: {INK3}">Send a message — use @&lt;peer&gt; or #task #&lt;slug&gt; to open</span>'
            f'<div style="display: flex; align-items: center; gap: 6px">{hint}<span style="flex: 1"></span>{kbd("⌘")}{kbd("↵")}{d_send()}</div></div>')


def desktop_workgroup():
    body = f"""<div style="padding: 40px 48px; display: flex; flex-direction: column; gap: 24px; box-sizing: border-box">
{h1("Workgroups · desktop", "Posts from members sit on the left, the hub on the right, each tinted with its speaker's accent at 11%. Marker cards record the #task lifecycle; the pipeline strip under the header names who owns and works each phase.")}
{spec("Pipeline strip · each phase with its owner, the header counts the same phases", d_pipeline(), 1184)}
{spec("Pipeline strip · detail, routed repair and block", d_pipeline_detail(), 1184)}
{spec("Pipeline strip · before the run: with one pipeline the chain is drawn from the row at once; with several, skeleton chips until the run arrives", d_before_run(), 1184)}
{spec("Posts · member (left) and hub (right)", d_post("builder", BUILDER, "Patched the retry loop; tests green locally.", 57) + d_post("alpi", AMBER, "Good. Ship it behind the flag and report back.", 58, "right"), 1184)}
{row(spec("Marker · task", d_marker("task", AMBER, "<strong>#onboarding-friction</strong> Find the top 3 drop-off points<br>Use last week’s funnel data."), 580), spec("Marker · working (pulsing dot)", d_marker("working", AMBER, "Pulling funnel events…", "left"), 580))}
{row(spec("Marker · done", d_marker("done", AMBER, "Top 3: email verify, workspace invite, first prompt."), 580), spec("Marker · skip", d_marker("skip", AMBER, "Out of scope for this sprint.", "left"), 580))}
{row(spec("Marker · done → blocked", d_marker("blocked", AMBER, "Needs a production API key nobody has."), 580), spec("Marker · done → skipped", d_marker("skipped", AMBER, "Preempted by the incident review."), 580))}
{spec("Workgroup composer · no attach, no model picker", d_wg_composer(), 1184)}
</div>"""
    return page("System · desktop workgroups", 1280, 2260, body)



def phone(inner, w=390):
    return f'<div style="width: {w}px; box-sizing: border-box; display: flex; flex-direction: column; gap: 14px">{inner}</div>'


def m_stamp(text="2m"):
    return f'<span style="font-size: 12px; font-weight: 400; line-height: 1; color: {INK3}">{text}</span>'


def m_user(text, accent=AMBER, pane=False):
    return (f'<div style="display: flex; flex-direction: column; align-items: flex-end; gap: 4px; padding: 0 16px">'
            f'<div style="max-width: {76 if pane else 82}%; padding: 10px 16px; box-sizing: border-box; border-radius: {R_SURFACE}px; background: #f2f2f2; font-size: 16px; line-height: 1.6">{text}</div>'
            f'<span style="padding-right: 6px">{m_stamp()}</span></div>')


def m_assistant():
    code = (f'<div style="margin: 8px 0; border-radius: {R_SURFACE}px; background: {HOVER}; overflow: hidden"><div style="padding: 6px 10px">{mono("bash", 11)}</div>'
            f'<div style="padding: 12px; font-family: {MONO}; font-size: 15px; line-height: 21px">alpi logs api-migrate</div></div>')
    quote = f'<div style="margin: 6px 0; padding-left: 10px; border-left: 3px solid {INK}; opacity: 0.85">Two jobs failed overnight.</div>'
    lst = "".join(f'<div style="display: flex; gap: 8px"><span>•</span><span>{t}</span></div>' for t in ("api-migrate timed out", "web-build hit a lint error"))
    return (f'<div style="padding: 0 16px; font-size: 16px; line-height: 26.4px; color: {INK}"><div style="font-weight: 600; margin-top: 4px; margin-bottom: 4px">Deploy summary</div>'
            f'{quote}<div style="display: flex; flex-direction: column; gap: 4px; margin: 6px 0; padding-left: 20px">{lst}</div>{code}Want me to open a fix?'
            f'<div style="margin-top: 4px; display: flex; gap: 10px; align-items: center">{m_stamp()}{mono("⇢ sonnet-4", 11)}</div></div>')


def m_more_button():
    return f'<span role="button" aria-label="Message actions" style="width: 44px; height: 44px; display: inline-flex; align-items: center; justify-content: center">{mi("more", 16, INK3)}</span>'


def m_agent_text(text, stamp="2m", more=False):
    foot = f'<div style="display: flex; align-items: center; justify-content: space-between">{m_stamp(stamp)}{m_more_button()}</div>' if more else m_stamp(stamp)
    return f'<div style="padding: 0 16px; display: flex; flex-direction: column; gap: 4px"><div style="font-size: 16px; line-height: 1.6; color: {INK}">{text}</div>{foot}</div>'


def m_reasoning(open_=False, secs="7s"):
    return thought(open_, 12, 20, secs, INK3, 16, 12, (1, 23, 12), label=12)


def m_tool(name, args, state="done"):
    color = {"running": BRAND, "done": INK3, "failed": DANGER_FILL}[state]
    return (f'<div style="display: flex; align-items: center; gap: 8px; height: 28px; padding: 0 16px">{mi(TOOL_ICONS.get(name, "chip"), 16, color)}<span style="font-family: {MONO}; font-size: 13px; color: {DANGER if state == "failed" else INK2}">{name}</span>'
            f'<span style="flex: 1; min-width: 0; font-size: 14px; color: {DANGER if state == "failed" else INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{args}</span>{mi("chev-r", 16, INK3)}</div>')


def m_process(*rows):
    return f'<div style="display: flex; flex-direction: column; gap: 4px">{"".join(rows)}</div>'


def m_bucket(text, failed=0, open_=False):
    chev = mi("chev-d", 12, INK3) if open_ else mi("chev-d", 12, INK3).replace("style=" + chr(34), "style=" + chr(34) + "transform: rotate(-90deg); ", 1)
    fail = f'<span style="display: inline-flex; align-items: center; gap: 4px">{mi("alert", 12, DANGER_FILL)}{mono(f"{failed} failed", 12, DANGER)}</span>' if failed else ""
    return f'<div style="display: flex; align-items: center; gap: 8px; height: 20px; padding: 0 16px">{chev}{mono(text, 12)}{fail}</div>'


CHIP = "display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 12px; border-radius: 999px; background: #ffffff; box-sizing: border-box"


def m_model_chip(text="sonnet-4 · medium"):
    model, _, effort = text.partition(" · ")
    tail = f'<span style="flex-shrink: 0; white-space: pre">{" · " + effort}</span>' if effort else ""
    return (f'<span role="button" aria-label="Model and effort: {text}" style="{CHIP}; min-width: 0">{mi("sparkle", 12, INK3)}<span style="display: inline-flex; min-width: 0; font-size: 15px; color: {INK2}">'
            f'<span style="min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{model}</span>{tail}</span>{mi("chev-d", 12, INK3)}</span>')


def m_mention_chip():
    return f'<span role="button" aria-label="Mention a peer" style="{CHIP}; flex-shrink: 0"><span style="font-family: {MONO}; font-size: 15px; color: {INK3}">@</span><span style="font-size: 15px; color: {INK2}">mention</span></span>'


def m_attachment(name, sub, variant="composer"):
    bg = SELECTED if variant == "composer" else HOVER
    remove = mi("x", 14, INK3) if variant == "composer" else ""
    return (f'<div style="display: inline-flex; align-items: center; gap: 8px; padding: 6px 10px; border-radius: {R_CONTROL}px; background: {bg}; max-width: 240px">'
            f'<span style="width: 32px; height: 32px; border-radius: {R_CHIP}px; background: {HOVER}; display: inline-flex; align-items: center; justify-content: center">{mi("copy", 16, INK3)}</span>'
            f'<span style="display: flex; flex-direction: column"><span style="font-size: 14px">{name}</span>{mono(sub, 11)}</span>{remove}</div>')


def m_composer(text="", state="idle", workgroup=False, name="alpi", chip="", accent=AMBER, placeholder="", mention=None, resume=False, needs=False):
    paused = state in ("offline", "paused")
    shown = placeholder or {"offline": "Daemon unreachable — sending paused", "paused": "Paused — resume to chat"}.get(state, f"Message {name}")
    value = f'<span style="font-size: 16px; line-height: 24px">{text}</span>' if text else f'<span style="font-size: 16px; line-height: 24px; color: {INK2 if paused else INK3}">{shown}</span>'
    dim = (lambda inner: f'<span style="display: inline-flex; min-width: 0; opacity: 0.45">{inner}</span>') if paused else (lambda inner: inner)
    box = lambda inner, bg: f'<span style="width: 40px; height: 40px; border-radius: 999px; background: {bg}; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{inner}</span>'
    if state == "busy":
        send = box('<span style="width: 12px; height: 12px; background: #ffffff; border-radius: 3px"></span>', AMBER)
    elif state == "ready":
        send = box(mi("up", 20, "#ffffff"), AMBER)
    else:
        send = box(mi("up", 20, INK3), PANE)
    plus = dim(f'<span role="button" aria-label="Attach" style="width: 40px; height: 40px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">{mi("plus", 20, INK2)}</span>')
    model = dim(m_model_chip(chip)) if chip and not workgroup else ""
    mention_html = dim(m_mention_chip()) if (workgroup if mention is None else mention) else ""
    resume_html = f'<div style="display: flex; justify-content: flex-end; padding-top: 8px">{m_button("Resume profile", "secondary", "lg")}</div>' if resume else ""
    fade = f'<div style="height: 20px; margin-top: -20px; background: linear-gradient(transparent, {PANE})"></div>'
    pill = (f'<div style="display: flex; align-items: center; gap: 8px; min-height: 56px; padding: 8px; box-sizing: border-box; border-radius: {R_SHEET}px; background: #f2f2f2">'
            f'{plus}{mention_html}<span style="flex: 1; min-width: 0; padding-left: 2px">{value}</span>{model}{dim(send)}</div>')
    pill = lit(pill, None if accent == AMBER else accent, state, needs)
    return f'<div style="position: relative; padding: 0 16px 16px; background: {PANE}">{fade}{pill}{resume_html}</div>'


def m_header(kind="profile", compact=False):
    from brand_boards import app_name
    from desktop_boards import wg_mark
    from gen import m_phone_header
    more = f'<button aria-label="More" class="m-chrome">{mi("more", 20, INK)}</button>'
    if kind == "profile":
        sessions = f'<button aria-label="Sessions" class="m-chrome">{mi("history", 20, INK2)}</button>'
        return m_phone_header(identity_glyph("alpi", AMBER, 28 if compact else 40), app_name("alpi", 16, None, "#f2f2f2"), sessions + more, "alpi, profile details", compact=compact)
    tasks = (f'<span role="button" aria-label="#qa · @lens · 7 of 8" style="display: inline-flex; align-items: center; gap: 6px; height: 44px; padding: 0 12px; border-radius: 999px; background: #f2f2f2">'
             f'{profile_mark(BUILDER, 14)}<span style="font-weight: 600; font-size: 12px; color: {INK}; white-space: nowrap">7 of 8</span></span>')
    return m_phone_header(wg_mark(AMBER, 28 if compact else 40), app_name("launch-crew", 16, None, "#f2f2f2"), tasks + more, "launch-crew, workgroup details", compact=compact, side=134)


def m_jump():
    return (f'<span role="button" aria-label="Jump to latest" style="display: inline-flex; align-items: center; justify-content: center; '
            f'width: 44px; height: 44px; border-radius: 999px; background: var(--bg-elev, #ffffff); {FLOAT_EDGE}">{mi("chev-d", 16, INK2)}</span>')


def m_reading_header():
    from brand_boards import app_name
    pill = "display: flex; align-items: center; border-radius: 999px; background: #f2f2f2"
    button = lambda icon, label: f'<button class="m-chrome" aria-label="{label}">{mi(icon, 20, INK2)}</button>'
    return (f'<div style="position: relative; display: flex; justify-content: space-between; padding: 2px 16px">'
            f'<div style="{pill}">{button("back", "Back")}</div>'
            f'<div role="button" aria-label="alpi, profile details" style="{pill}; position: absolute; left: 50%; transform: translateX(-50%); '
            f'top: 8px; padding: 0 4px; height: 32px; gap: 4px">{app_name("alpi", 16, None, "#f2f2f2")}'
            f'<span aria-label="Working" style="width: 8px; height: 8px; border-radius: 50%; background: {INK}"></span></div>'
            f'<div style="{pill}">{button("history", "Sessions")}{button("more", "More")}</div></div>')


def m_wide_draft():
    def control(icon):
        return (f'<span style="display: grid; place-items: center; width: 40px; height: 40px; border-radius: 999px; '
                f'background: {INK if icon == "up" else "transparent"}">{mi(icon, 20, "#ffffff" if icon == "up" else INK2)}</span>')

    return (f'<div style="margin: 8px 16px; padding: 8px; border-radius: {R_SHEET}px; background: #f2f2f2">'
            f'<div style="padding: 0 8px 8px; font-size: 16px; line-height: 26px; color: {INK}">'
            'Compare both versions and keep my notes. Flag any changes to the saved drafts.</div>'
            f'<div style="display: flex; align-items: center; gap: 8px">{control("plus")}<span style="flex: 1"></span>'
            f'{control("mic")}{control("up")}</div></div>')


EMPTY_BIO = "Keeps the team’s knowledge base current and answers from it, with sources."
EMPTY_LAST = ("Can we modify a booking after an early check-out?", "1w")


def thread_bio(lines, w):
    return (f'<span style="max-width: {w}px; font-size: 15px; line-height: 1.45; color: {INK2}; text-align: center; display: -webkit-box; -webkit-box-orient: vertical; '
            f'-webkit-line-clamp: {lines}; overflow: hidden">{EMPTY_BIO}</span>')


def thread_continue(phone):
    title, when = EMPTY_LAST
    glyph = mi("history", 16, INK2) if phone else ic("history", 16, INK2)
    edge = f"background: {FILL}"
    return (f'<span role="button" style="display: inline-flex; align-items: center; gap: 8px; height: {44 if phone else 32}px; max-width: {300 if phone else 440}px; padding: 0 {16 if phone else 12}px; '
            f'box-sizing: border-box; border-radius: 999px; {edge}; font-size: 14px; font-weight: 500; color: {INK}">{glyph}'
            f'<span style="min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">Continue “{title}”</span><span style="font-size: 12px; font-weight: 400; color: {INK3}">{when}</span></span>')


def d_empty():
    import marks
    hero = marks.shape_mark("arch", "#f05940", 72, seed="empty-d")
    return (f'<div style="display: flex; flex-direction: column; align-items: center; gap: 16px; padding: 32px 0">{hero}'
            f'<span style="font-size: 20px; font-weight: 600; letter-spacing: -0.018em; line-height: 1.3; color: {INK}">Start a new thread</span>'
            f'{thread_bio(3, 520)}{mono("deepseek-v4.1-flash", 12)}{thread_continue(False)}</div>')


def m_empty():
    from gen import m_empty_state
    import marks
    drawn = m_empty_state("Start a new thread", "deepseek-v4.1-flash", mark=marks.shape_mark("arch", "#f05940", 72, seed="empty-m"), mono_detail=True, hero=True)
    head = '<span style="font-weight: 600; font-size: 20px;'
    at = drawn.index("</span>", drawn.index(head)) + len("</span>")
    drawn = drawn[:at] + thread_bio(5, 280) + drawn[at:]
    tail = "</div></div>"
    assert drawn.endswith(tail)
    return drawn[: -len(tail)] + f'<div style="margin-top: 8px">{thread_continue(True)}</div>' + tail


def m_mention_popover(items=(), token="zz"):
    from gen import pill
    rows = "".join(
        f'<div style="display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 10px; border-radius: {R_CONTROL}px">'
        f'{profile_mark(c, 16)}<span style="flex: 1; font-family: {MONO}; font-size: 15px; color: {INK}">@{n}</span>{pill("hub", tone="success") if hub else ""}'
        f'<span style="font-family: {MONO}; font-size: 14px; color: {INK3}">{model}</span></div>' for i, (n, c, hub, model) in enumerate(items))
    if not items:
        rows = f'<div style="min-height: 44px; padding: 0 16px; display: flex; align-items: center; font-size: 15px; color: {INK3}">No peer matches “{token}”</div>'
    return f'<div style="margin: 0 16px 8px; padding: {NEST}px; border-radius: {R_SURFACE}px; background: var(--bg-elev, #ffffff); {FLOAT_EDGE}; overflow: hidden">{rows}</div>'


def m_failure_row(label, action=""):
    act = f'<span role="button" style="min-width: 44px; min-height: 44px; padding: 0 10px; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; font-weight: 600; font-size: 14px; color: #b73737">{action}</span>' if action else ""
    return (f'<div style="display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 16px">{mi("alert", 14, DANGER_FILL)}'
            f'<span style="flex: 1; font-size: 14px; color: #b73737">{label}</span>{act}</div>')


def m_chat_states():
    from gen import m_banner
    sentence = lambda inner: f'<div style="padding-bottom: 8px">{inner}</div>'
    failures = m_failure_row("Message failed to send.", "Retry") + m_failure_row("@alpi didn’t respond in 60s.", "Retry") + m_failure_row("shell · exit 1")
    paused = m_banner("<b style=\"font-weight: 600; color: #141414\">This profile is paused.</b> You can read the history.", "Resume", "warning")
    offline = m_banner("Daemon unreachable. Reconnecting…", "Retry", "danger")
    return phone(paused + offline + failures + m_composer(state="paused", mention=True), 390)


def mobile_conversation():
    from gen import m_chat_details
    narrow = m_chat_details(long=True)
    large = m_chat_details(long=True, large=True)
    body = f"""<div style="padding: 40px 48px; display: flex; flex-direction: column; gap: 24px; box-sizing: border-box">
{h1("Conversation · phone and Fold", "The phone draws the same conversation with touch rules: bubbles at radius 4, chat text at 16, actions behind a long press (with Select text), steps that open into a sheet, and a composer where Return adds a line and the model chip sits beside attach.")}
{row(spec("Chat header · profile: Back in a disc, Sessions and More in one capsule, the 40 pt mark over the name pill, one button for details", m_header("profile"), 420, 0), spec("Chat header · while the keyboard is up, in landscape and at accessibility text sizes: one 44 pt row, the 28 pt mark inside the name pill", m_header("profile", compact=True), 420, 0), spec("Chat header · workgroup: the tasks button joins the capsule; hub, members, status and budget open from the pill", m_header("workgroup"), 420, 0), spec("Chat header · workgroup while typing: the pill takes the span between Back and the capsule", m_header("workgroup", compact=True), 420, 0), spec("Empty thread · bio up to five lines and Continue into the latest chat session, each only when there is one", m_empty(), 300))}
{row(spec("Profile details · 320 pt phone, full model name", narrow, 322, 8), spec("Profile details · 390 pt phone, largest text", large, 392, 15))}
{row(spec("User message · neutral selected tone, radius 4, long press for actions", phone(m_user("Can you summarize yesterday’s deploy logs?")), 420, 16), spec("Alpi message · rich text: heading, quote, list, code, routed model", phone(m_assistant()), 420, 16))}
{row(spec("Work line · one 36 pt line with the 24 pt mark; a tap opens the steps in place and a step still opens its sheet", phone(work_line("done", secs="34s", steps=5, failed=1, open_=True, phone=True) + work_steps(m_reasoning(secs="3s"), m_tool("read_file", "deploy.log · 200 lines"), m_tool("shell", "npm run lint", "failed"), m_reasoning(True, "2s"), phone=True) + work_line("running", action="Reading deploy.log", secs="6s", phone=True)), 420, 16), spec("Attachments · composer and message", m_attachment("deploy-report.pdf", "1.2 MB") + m_attachment("chart.png", "png · 240 KB", "message"), 420))}
{row(spec("Work line · the sentence alpi writes before its next tool call is the running step, never an answer", phone(m_user("How many force reviews in the last 30 days?") + work_line("running", action="Sweeping Bitbucket now", secs="1m 54s", phone=True)), 420, 16), spec("Recovered answer · the warning stays after copying", answer_with_warning(mobile=True), 392, 0))}
{row(spec("Composer · idle", phone(m_composer()), 420, 0), spec("Composer · ready", phone(m_composer("Open a fix", "ready")), 420, 0))}
{row(spec("Composer · busy (Stop on the accent): the edge lights while a turn runs", phone(m_composer("Open a fix", "busy")), 420, 0), spec("Composer · a question or approval waits: the edge holds orange", phone(m_composer(needs=True)), 420, 0))}
{row(spec("Jump to latest · centered after one screen", m_jump(), 300), spec("Reading history · working", m_reading_header(), 390, 0), spec("Composer · multiline draft", m_wide_draft(), 390, 0))}
{row(spec("Composer · first dictation: the speech model downloads once, with its progress", phone(_dictation("phone_downloading")), 420, 0), spec("Composer · dictating with words: they take the field’s place as they are spoken, the unsettled tail in grey over a small meter", phone(_dictation("phone_live")), 420, 0))}
{row(spec("Composer · dictating, before the first words (the phone transcribes; the mic hides where the engine is not built)", phone(_dictation("phone_listening")), 420, 0), spec("Composer · transcribing: the recorded wave dims under a moving band; Send steps away; after 5 s the recording’s length", phone(_dictation("phone_transcribing")), 420, 0))}
{row(spec("Composer · daemon unreachable (controls dim, the reason stays readable on an edged well)", phone(m_composer(state="offline")), 420, 0), spec("Composer · paused (no Resume here; the banner above is the one place that offers it)", phone(m_composer(state="paused")), 420, 0))}
{row(spec("Mention · 44 pt rows on the composer’s 16 pt edge, scrolls past four", phone(m_mention_popover((("mira", AMBER, True, "deepseek-v4.1"), ("morpheus", BUILDER, False, "sonnet-4"), ("maya", DOC_ACCENT, False, "gpt-5")), "m") + m_composer(workgroup=True, text="@m", mention=True)), 420, 0), spec("Mention · no match says so", phone(m_mention_popover() + m_composer(workgroup=True, text="@zz", mention=True)), 420, 0))}
{row(spec("Banners and failures · paused is the warning banner with Resume; each failure is one row: icon, sentence, Retry", m_chat_states(), 420, 0), spec("Last agent message · the visible ‘…’ opens the same actions as a long press", phone(m_agent_text("Triglycerides moved most: <strong>142 → 88 mg/dL</strong> since March.", more=True)), 420, 16))}
</div>"""
    return page("System · mobile conversation", 1280, 3800, body)


def m_post(name, color, text, seq, side="left"):
    radius = f"{R_SURFACE}px"
    align = "flex-start" if side == "left" else "flex-end"
    return (f'<div style="display: flex; flex-direction: column; align-items: {align}; gap: 6px; padding: 0 16px"><div style="display: flex; align-items: center; gap: 6px">{profile_mark(color)}{mono(name, 12, INK3, 500)}{mono(f"#{seq}", 12, INK3, 500)}{mono("1.2K · $0.01", 12, INK3, 500)}</div>'
            f'<div style="max-width: 90%; padding: 14px 16px; border-radius: {radius}; background: {tint(color, 0.11)}; font-size: 16px; line-height: 26.4px">{text}</div></div>')


def m_marker(variant, color, body, side="left"):
    base = WARNING if variant == "skip" else color
    pct = {"task": 0.10, "working": 0.10, "done": 0.10, "skip": 0.12}[variant]
    skip = f'<span style="position: relative; width: 10px; height: 10px; box-sizing: border-box; border-radius: 999px; border: 1.5px solid {base}; overflow: hidden; display: inline-block"><span style="position: absolute; width: 14px; height: 1.5px; top: 3.5px; left: -2.5px; transform: rotate(45deg); background: {base}"></span></span>'
    icon = {"task": dot(base, 6), "working": dot(base, 6), "done": mi("check", 12, base), "skip": skip}[variant]
    return (f'<div style="display: flex; flex-direction: column; align-items: flex-start; padding: 0 16px"><div style="max-width: 90%; padding: 14px 16px; border-radius: {R_SURFACE}px; background: {mix(base, pct) if variant == "skip" else tint(color, pct)}">'
            f'<div style="display: flex; align-items: center; gap: 6px; margin-bottom: 6px; font-family: {MONO}; font-size: 14px; font-weight: 600; letter-spacing: 0.1em; color: {base}"><span style="width: 14px; display: inline-flex; justify-content: center">{icon}</span>{variant.upper()}</div>'
            f'<div style="font-size: 15px; line-height: 21px">{body}</div></div></div>')


def m_pipeline():
    from wg_strip_studies import m_proposed, m_sheet_phone
    return f'<div style="display: flex; gap: 24px; align-items: flex-start">{m_proposed()}{m_sheet_phone()}</div>'


def mobile_workgroup():
    body = f"""<div style="padding: 40px 48px; display: flex; flex-direction: column; gap: 24px; box-sizing: border-box">
{h1("Workgroups · phone and Fold", "Member posts left, hub right, tinted with the speaker accent. Meta is mono on the phone. Marker cards keep the four lifecycle states on one left lane, calm at a 10 % tint (skip 12 % in the warning colour); the state is the eyebrow word and its icon.")}
{spec("Pipeline strip · centred on the live phase; a tap opens its detail", m_pipeline(), 760, 0)}
{spec("Pipeline strip · before the run: one pipeline draws its pending phases with their owners still; several draw placeholder chips", m_before_run(), 760, 0)}
{row(spec("Posts · member and hub", phone(m_post("builder", BUILDER, "Patched the retry loop; tests green locally.", 57) + m_post("alpi", AMBER, "Ship it behind the flag.", 58, "right")), 420, 16), spec("Markers · task and working", phone(m_marker("task", AMBER, "<strong>#onboarding-friction</strong> Find the top 3 drop-off points") + m_marker("working", AMBER, "Pulling funnel events…", "left")), 420, 16))}
{row(spec("Markers · done and skip", phone(m_marker("done", AMBER, "Top 3: email verify, invite, first prompt.") + m_marker("skip", AMBER, "Out of scope for this sprint.", "left")), 420, 16), spec("Workgroup composer · @ mention, no attach", phone(m_composer(workgroup=True)), 420, 0))}
</div>"""
    return page("System · mobile workgroups", 1280, 1560, body)


CONVERSATION = {"desktop": desktop_conversation, "desktop_wg": desktop_workgroup, "mobile": mobile_conversation, "mobile_wg": mobile_workgroup}


def work_mark(state="idle", px=24):
    import marks
    return marks.shape_mark("bell", DOC_ACCENT, px, state=state, seed=f"work-{state}")


def work_line(state="done", action="Reading deploy.log", secs="12s", steps=6, failed=0, open_=False, phone=False):
    h, size, pad = (36, 16, 16) if phone else (32, 15, 0)
    glyph = (mi("chev-r", 16, INK3) if phone else ic("chev-r", 14, INK3))
    glyph = glyph.replace('style="', 'style="margin-left: -4px; transform: rotate(90deg); ', 1) if open_ else glyph.replace('style="', 'style="margin-left: -4px; ', 1)
    if state == "running":
        lead = f'<span style="font-size: {size}px; font-weight: 500; color: {INK}; flex: none">Working</span>'
        detail = f'<span style="min-width: 0; font-size: {size}px; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{action}…</span>'
        tail = f'<span style="margin-left: auto; font-size: 14px; font-variant-numeric: tabular-nums; color: {INK3}">{secs}</span>'
        mark = work_mark("working")
    else:
        lead = f'<span style="font-size: {size}px; font-weight: 500; color: {INK2}; flex: none">Worked for {secs}</span>'
        fail = (f'<span style="display: inline-flex; align-items: center; gap: 4px">{ic("alert", 14, DANGER_FILL)}<span style="color: {DANGER}">{failed} failed</span></span>' if failed else "")
        detail = f'<span style="min-width: 0; display: inline-flex; align-items: center; gap: 8px; font-size: {size}px; color: {INK3}; white-space: nowrap">· {steps} {"step" if steps == 1 else "steps"}{fail}</span>'
        tail = ""
        mark = work_mark("idle")
    return (f'<div role="button" aria-expanded="{"true" if open_ else "false"}" style="display: flex; align-items: center; gap: {12 if phone else 8}px; height: {h}px; padding: 0 {pad}px">'
            f'{mark}{lead}{detail}{glyph}{tail}</div>')


def work_steps(*rows, phone=False):
    inset = "0 0 0 52px" if phone else "2px 0 0 24px"
    return f'<div style="padding: {inset}; display: flex; flex-direction: column; gap: 2px">{"".join(rows)}</div>'
