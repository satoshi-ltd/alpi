from gen import DANGER, DOC_ACCENT, FLOAT_EDGE, SHEET_EDGE, NEST, R_CONTROL, R_SURFACE, R_SHEET, M_RECESS, mi as ic, m_button, m_confirm_dialog, m_group, m_row, m_screen_header, m_section, mix, page, pill, switch

INK, INK2, INK3, INK4 = "#141414", "#454545", "#6b6b6b", "#b4b4b4"
LINE, LINE2, SELECTED, INPUT = "rgba(20,20,20,0.07)", "rgba(20,20,20,0.14)", "rgba(20,20,20,0.08)", "#f2f2f2"
ELEV = "var(--bg-elev, #ffffff)"
GROUP_GAP = '<div role="presentation" style="height: 8px"></div>'
MONO = "'Geist Mono', monospace"
BACKDROP = "var(--veil, rgba(255, 255, 255, 0.72))"


def stepped_back(inner):
    return (f'<div style="position: absolute; inset: 0; background: #f6f6f6"><div style="height: 100%; overflow: hidden; background: #ffffff; '
            f'transform: translateY(14px) scale(0.93); transform-origin: 50% 0; border-radius: {R_SHEET}px">{inner}</div></div>')


def backdrop(w, h):
    return f'<div style="position: absolute; inset: 0; width: {w}px; height: {h}px; background: {BACKDROP}"></div>'


def sheet_header(title, subtitle, dialog=False):
    grabber = "" if dialog else '<div style="display: flex; justify-content: center; padding-top: 8px"><span style="width: 36px; height: 4px; border-radius: 999px; background: {INK4}"></span></div>'
    sub = f'<span style="font-size: 14px; line-height: 1.3; color: {INK3}; margin-top: 8px">{subtitle}</span>' if subtitle else ""
    return f"""{grabber}
<div style="display: flex; align-items: flex-start; gap: 12px; padding: {16 if dialog else 12}px 12px 16px 16px">
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column"><span style="font-weight: 600; font-size: 20px; line-height: 1.3; color: {INK}">{title}</span>{sub}</div>
<button aria-label="Close" style="width: 44px; height: 44px; border: 0; border-radius: 999px; background: transparent; display: inline-flex; align-items: center; justify-content: center; margin-top: -6px; cursor: pointer">{ic("x", 20, INK3)}</button>
</div>"""


def primary_bar(label, variant="primary", second=None):
    btn = lambda t, v: f'<span style="flex: 1; display: flex">{m_button(t, v, "lg").replace("border-radius: 999px", "border-radius: 999px; width: 100%")}</span>'
    inner = (btn(second[0], second[1]) if second else "") + btn(label, variant)
    return f'<div style="display: flex; gap: 10px; padding: 20px 16px 24px; background: {ELEV}">{inner}</div>'


def sheet(w, h, title, subtitle, body, primary=None, variant="primary", dialog=False, second=None, top=None):
    bar = primary_bar(primary, variant, second) if primary else '<div style="height: 24px"></div>'
    if dialog:
        box = f'position: absolute; left: {(w - 560) // 2}px; top: 50%; transform: translateY(-50%); width: 560px; border-radius: {R_SHEET}px;'
    else:
        box = f'position: absolute; left: 0; right: 0; bottom: 0; border-radius: {R_SHEET}px {R_SHEET}px 0 0;'
    return f"""{backdrop(w, h)}
<div style="{box} background: {ELEV}; {FLOAT_EDGE if dialog else SHEET_EDGE}; overflow: hidden; display: flex; flex-direction: column">
{sheet_header(title, subtitle, dialog)}
{body}
{bar}
</div>"""


def picker_row(label, helper="", selected=False, accent=DOC_ACCENT, meta=""):
    dot = f'<span style="width: 8px; height: 8px; border-radius: 999px; background: {accent}"></span>' if selected else ""
    m = f'{pill(meta, tone="neutral")}' if meta else ""
    help_ = f'<span style="font-size: 14px; line-height: 1.45; color: {INK3}">{helper}</span>' if helper else ""
    return f"""<div style="display: flex; align-items: center; gap: 12px; min-height: 56px; margin: 0; padding: 16px; box-sizing: border-box; border-radius: 0; background: {SELECTED if selected else "transparent"}">
<span style="width: 14px; display: inline-flex; justify-content: center">{dot}</span>
<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px"><span style="font-weight: 500; font-size: 15px; line-height: 1.4; color: {INK}">{label}</span>{help_}</div>
{m}
</div>"""


def separator(inset=42):
    return ""


def action_item(icon, label, detail="", danger=False, toggle=None, pressed=False, inset=8):
    color = DANGER if danger else INK
    det = f'<span style="font-weight: 500; font-size: 14px; color: {INK3}">{detail}</span>' if detail else ""
    if toggle is not None:
        det = switch(toggle, DOC_ACCENT, label)
    return f"""<div role="button" style="display: flex; align-items: center; gap: 12px; min-height: 56px; margin: 0 {inset}px; padding: 0 8px; box-sizing: border-box; border-radius: {R_CONTROL}px; background: {SELECTED if pressed else "transparent"}">
<span style="width: 24px; display: inline-flex; justify-content: center">{ic(icon, 20, DANGER if danger else INK2)}</span>
<span style="flex: 1; font-size: 15px; color: {color}">{label}</span>{det}
</div>"""


def typed_confirm(w, h, title, body, code, confirm):
    return f"""{backdrop(w, h)}
<div style="position: absolute; left: 24px; right: 24px; top: 50%; transform: translateY(-50%)">{m_confirm_dialog(title, body, confirm, typed=code)}</div>"""


def settings_backdrop_rows():
    return f"""{m_screen_header("doc", "Profile · settings", named=True)}
{m_section("Model")}
{m_group(m_row("Default model", "", "deepseek-v4.1-flash"), m_row("Reasoning effort", "how hard the model thinks", "Medium"), m_row("Fast model", "", "deepseek-v4.1-flash", sep=False))}
{m_section("Budget")}
{m_group(m_row("Daily cap", "$0.00 of $1.00 today", "$1.00", sep=False))}
{m_section("Danger zone")}
{m_group(m_row("Delete profile", "removes everything under ~/.alpi/profiles/doc", danger=True, sep=False))}"""


def effort_rows(model_row="", w=358):
    from desktop_overlays import effort_block
    slider = f'{effort_block("Medium", w=w, pad="8px 16px 4px")}<div style="padding: 8px 16px 16px; font-size: 14px; color: {INK3}">balanced</div>'
    more = picker_row("Change model…", model_row) if model_row else ""
    return f'<div style="padding: 4px 0 8px">{slider}{more}</div>'


def phone_sheet():
    page_body = f"""{stepped_back(chat_backdrop())}
{sheet(390, 844, "Reasoning effort", "", effort_rows("deepseek-v4.1-flash"))}
"""
    return page("Phone · reasoning effort sheet with its slider", 390, 844, page_body)


def _schedule_item():
    import mobile_attention_studies as ms
    from gen import DANGER
    return ms.chat_menu_row("clock", "Schedule", "1 failed", DANGER)


def phone_action_sheet():
    divider = GROUP_GAP
    items = (action_item("settings", "Profile settings") + action_item("pause", "Pause profile", pressed=True) + action_item("volume-2", "Auto-read replies", toggle=False) + divider
             + action_item("sparkle", "Skills") + action_item("archive", "Memory") + action_item("cpu", "Tools") + _schedule_item() + divider
             + action_item("refresh-cw", "Refresh thread"))
    body = f'<div style="padding-bottom: 24px">{items}</div>'
    page_body = f"""{stepped_back(f'<div style="display: flex; flex-direction: column">{settings_backdrop_rows()}</div>')}
{sheet(390, 844, "doc", "profile · deepseek-v4.1-flash", body)}
"""
    return page("Phone · action sheet", 390, 844, page_body)


def fallback_entry(i, model, last):
    def act(name, label, off=False):
        return (f'<button aria-label="{label}" style="width: 44px; height: 44px; border: 0; border-radius: {R_CONTROL}px; background: transparent; padding: 0; '
                f'display: inline-flex; align-items: center; justify-content: center; opacity: {0.35 if off else 1}">{ic(name, 20, INK2)}</button>')
    name = model.split("/")[-1]
    return (f'<div style="display: flex; align-items: center; padding: 0 6px 0 16px; min-height: 56px">'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px"><span style="font-weight: 500; font-size: 15px; color: {INK}">{i} · {name}</span>'
            f'<span style="font-family: {MONO}; font-size: 12px; color: {INK3}">{model}</span></div>'
            f'{act("chevron-up", f"Move {name} up", i == 1)}{act("chevron-down", f"Move {name} down", last)}{act("x", f"Remove {name}")}</div>')


def phone_fallbacks_sheet():
    models = ("anthropic/claude-sonnet-5-5", "openai/gpt-6.1-sol")
    rows = separator(16).join(fallback_entry(i, m, i == len(models)) for i, m in enumerate(models, 1))
    body = f'<div style="padding: 12px 0">{rows}{separator(16)}{picker_row("Add model…", "any model of this profile except the main one")}</div>'
    page_body = f"""{stepped_back(f'<div style="display: flex; flex-direction: column">{settings_backdrop_rows()}</div>')}
{sheet(390, 844, "Fallbacks", "@doc · tried in order when the main model&#39;s provider fails", body, primary="Done")}
"""
    return page("Phone · fallback models sheet", 390, 844, page_body)


def phone_typed_confirm():
    page_body = f"""<div style="display: flex; flex-direction: column">{settings_backdrop_rows()}</div>
{typed_confirm(390, 844, "Delete profile @doc", "Permanently removes <span style='font-family: " + MONO + "'>~/.alpi/profiles/doc/</span> — identity, memory, skills, schedule and chat history. <b>This action cannot be undone.</b>", "doc", "Delete profile")}
"""
    return page("Phone · confirm dialog", 390, 844, page_body)


def fold_sheet():
    from gen import carded, m_sidebar, m_wide_row, m_wide_section
    detail = f"""<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff">
{m_screen_header("doc", "Settings", wide=True, back=False, named=True)}
<div style="padding: 0 24px">{carded(m_wide_section("Model", first=True) + m_wide_row("Default model", value="deepseek-v4.1-flash") + m_wide_row("Reasoning effort", "how hard the model thinks", "Medium") + m_wide_section("Budget") + m_wide_row("Daily cap", "$0.00 of $1.00 today", "$1.00"))}</div>
</div>"""
    body = effort_rows(w=528)
    page_body = f"""<div style="display: flex; height: 100%">{m_sidebar(884)}{detail}</div>
{sheet(852, 884, "Reasoning effort", "", body, dialog=True)}
"""
    return page("Fold · sheet as a centred dialog", 852, 884, page_body)


def fold_popover():
    from gen import fold_chat
    item = lambda *a, **k: action_item(*a, inset=0, **k)
    items = item("settings", "Profile settings") + item("pause", "Pause profile") + item("volume-2", "Auto-read replies", toggle=False) + GROUP_GAP + item("sparkle", "Skills") + item("archive", "Memory") + GROUP_GAP + item("refresh-cw", "Refresh thread")
    pop = f'<div style="position: absolute; right: 8px; top: 62px; width: 280px; padding: {NEST}px; box-sizing: border-box; border-radius: {R_SURFACE}px; background: {ELEV}; overflow: hidden; {FLOAT_EDGE}">{items}</div>'
    return _inject(fold_chat(), pop)


def _inject(html, extra):
    marker = "\n</div>\n</x-dc>"
    return html.replace(marker, "\n" + extra + marker, 1)


def chat_backdrop():
    from gen import m_chat_header, m_composer, m_thread, meter
    meta = f'<span style="font-family: {MONO}; font-size: 12px; color: {INK2}">deepseek-v4.1-flash</span>{meter("24K", "/1.0M", 0.024, DOC_ACCENT, False)}'
    return f'<div style="display: flex; flex-direction: column; height: 100%">{m_chat_header("doc", DOC_ACCENT, meta)}{m_thread(DOC_ACCENT)}{m_composer()}</div>'


def tool_block(label, text, tag="", danger=False):
    t = f'<span style="font-family: {MONO}; font-size: 14px; color: {INK3}">{tag}</span>' if tag else ""
    return (f'<div style="display: flex; flex-direction: column; gap: 8px"><div style="display: flex; align-items: center; gap: 8px"><span style="font-weight: 500; font-size: 14px; color: {INK3}">{label}</span>{t}</div>'
            f'<div style="border-radius: {R_SURFACE}px; {M_RECESS}; padding: 12px 14px"><pre style="margin: 0; white-space: pre-wrap; font-family: {MONO}; font-size: 15px; line-height: 23.1px; color: {DANGER if danger else INK}">{text}</pre></div></div>')


def phone_tool_sheet():
    body = (f'<div style="padding: 0 16px 16px; display: flex; flex-direction: column; gap: 16px">'
            f'{tool_block("Arguments", "{" + chr(10) + "  &quot;command&quot;: &quot;npm run lint&quot;," + chr(10) + "  &quot;cwd&quot;: &quot;~/web&quot;" + chr(10) + "}")}'
            f'{tool_block("Output", "src/app.ts:14  no-unused-vars" + chr(10) + "src/app.ts:31  no-console" + chr(10) + "2 errors, 0 warnings", danger=True)}</div>')
    page_body = f"""{stepped_back(chat_backdrop())}
{sheet(390, 844, "shell · failed in 4.1s", "", body, primary="Copy command", variant="ghost", second=("Copy output", "secondary"))}
"""
    return page("Phone · tool step sheet", 390, 844, page_body)


def phone_select_text():
    hl = mix(DOC_ACCENT, 0.28)
    text = (f'Triglycerides moved most: 142 → 88 mg/dL since March, in step with the carb cut you started in June. '
            f'<span style="background: {hl}; border-radius: 2px">LDL-P eased from 1,420 to 1,180 nmol/L</span> and HDL held at 68. '
            f'Nothing here needs a change of plan; keep the draw in November and add ApoB so we can compare particle count directly.')
    body = f'<div style="padding: 0 16px 20px; font-size: 16px; line-height: 26.4px; color: {INK}">{text}</div>'
    page_body = f"""{stepped_back(chat_backdrop())}
{sheet(390, 844, "Select text", "", body)}
"""
    return page("Phone · select text", 390, 844, page_body)


def phone_message_actions():
    items = action_item("copy", "Copy") + action_item("file-text", "Select text") + action_item("download", "Download .md") + action_item("file-text", "Export PDF…") + action_item("refresh-cw", "Ask again")
    body = f'<div style="padding-bottom: 24px">{items}</div>'
    page_body = f"""{stepped_back(chat_backdrop())}
{sheet(390, 844, "Agent message", "", body)}
"""
    return page("Phone · message actions", 390, 844, page_body)


def connection_row(name, url, status, tag="", tag_tone="neutral", server=False):
    dot = {"online": "#3fb37a", "offline": "#c14545", "disabled": "#6b6b6b"}[status]
    tile = (f'<span style="position: relative; width: 40px; height: 40px; border-radius: {R_CONTROL}px; background: var(--card, #f4f4f4); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0">'
            f'{ic("server" if server else "cpu", 20, INK2)}<span style="position: absolute; right: 2px; bottom: 2px; width: 8px; height: 8px; border-radius: 999px; background: {dot}"></span></span>')
    return (f'<div style="display: flex; align-items: center; gap: 12px; padding: 14px 16px">{tile}'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 16px; line-height: 1.3; color: {INK}">{name}</span>'
            f'<span style="font-family: {MONO}; font-weight: 500; font-size: 12px; color: {INK3}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{url}</span></div>'
            f'{pill(tag, tone=tag_tone) if tag else ""}</div>')


def phone_connection_sheet():
    rows = (connection_row("casa", "ws://100.99.29.84:49200 · v0.17.37", "online", "current")
            + separator(60) + connection_row("mirai", "wss://alpi.mirai.example · v0.17.36", "offline", "offline", "danger", True)
            + separator(60) + connection_row("satoshi-ltd", "ws://100.99.29.91:49202", "disabled", "disabled"))
    page_body = f"""{stepped_back(f'<div style="height: 100%">{_roster_backdrop()}</div>')}
{sheet(390, 844, "Connection", "where alpi runs", f'<div style="padding-bottom: 12px">{rows}</div>', primary="Pair this phone")}
"""
    return page("Phone · connection sheet", 390, 844, page_body)


def _roster_backdrop():
    from gen import m_conn_header, m_roster, m_shell_footer
    return (f'<div style="display: flex; flex-direction: column; height: 100%; background: #ffffff">{m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff")}'
            f'<div style="flex: 1; min-height: 0; overflow: hidden">{m_roster(compact=False)}</div>{m_shell_footer(ring="#ffffff", border=True)}</div>')


def phone_row_menu():
    from gen import m_conn_header, m_roster_row, m_shell_footer
    names = (("abby", "#df4b9d", "2m"), ("doc", DOC_ACCENT, "6w"), ("lingo", "#9b5ad9", "1h"), ("clonara", "#f05940", "3h"), ("yuri", "#f36a8a", "2d"),
             ("garage", "#3899e2", "4d"), ("boxster", "#e0a32e", "1w"))
    rows = []
    for name, colour, ts in names:
        row = m_roster_row(name, colour, ts=ts, compact=False)
        if name == "doc":
            row = f'<div style="position: relative; z-index: 2; border-radius: {R_CONTROL}px; background: {ELEV}; {FLOAT_EDGE}; transform: scale(1.02)">{row}</div>'
        rows.append(row)
    lifted_bottom = 52 + 8 + 64 * 2
    items = (action_item("pin", "Pin", inset=0) + action_item("pause", "Pause profile", inset=0) + action_item("settings", "Open settings", inset=0)
             + GROUP_GAP + action_item("trash-2", "Delete profile…", danger=True, inset=0))
    menu = (f'<div role="menu" style="position: absolute; z-index: 3; left: 12px; top: {lifted_bottom + 8}px; width: 280px; padding: {NEST}px; box-sizing: border-box; '
            f'border-radius: {R_SURFACE}px; background: {ELEV}; {FLOAT_EDGE}; transform-origin: top left">{items}</div>')
    dim = '<div style="position: absolute; inset: 0; z-index: 1; background: color-mix(in srgb, #ffffff 65%, transparent)"></div>'
    page_body = f"""<div style="position: relative; display: flex; flex-direction: column; height: 100%; background: #ffffff">{m_conn_header(ring="#ffffff", collapse=False, bg="#ffffff")}
<div style="position: relative; flex: 1; min-height: 0; overflow: hidden; padding-top: 8px">{"".join(rows)}</div>{m_shell_footer(ring="#ffffff", border=True)}{dim}{menu}</div>
"""
    return page("Phone · long-pressed row lifts with its menu", 390, 844, page_body)


MOBILE_OVERLAYS = {"fold_popover": fold_popover, "phone_connection": phone_connection_sheet, "phone_sheet": phone_sheet, "phone_action": phone_action_sheet, "phone_confirm": phone_typed_confirm, "fold_sheet": fold_sheet,
                   "phone_tool": phone_tool_sheet, "phone_select": phone_select_text, "phone_message": phone_message_actions,
                   "phone_fallbacks": phone_fallbacks_sheet, "phone_row_menu": phone_row_menu}
