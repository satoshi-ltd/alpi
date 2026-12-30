from brand_boards import app_name
from conversation_boards import m_agent_text, m_user, work_line
from desktop_boards import INK, INK2, MONO
from gen import DOC_ACCENT, identity_glyph, m_chat_details, m_chat_header, meter, mi


def transcript():
    return (m_user("What changed in the release?", INK, False)
            + work_line("done", secs="8s", steps=3, phone=True)
            + m_agent_text("<strong>All three checks passed.</strong><br>The update keeps your saved chats and drafts. "
                           "You can switch profiles while a reply is running.<br><br>"
                           "<strong>Before rollout</strong><br>Open a saved conversation, rotate the phone and check the last message."))


def fold_details(width, proposed, opened):
    items = [f'<span style="font-family: {MONO}; font-size: 13px; color: {INK2}">studio-archive-instruct-32b-q4_k_m-2026-09-10</span>',
             meter("123K", "/128K", 0.96, label="Context window"), meter("$82.15", "/$100.00", 0.82, label="Daily budget")]
    header = m_chat_header("doc", DOC_ACCENT, items, two_pane=True, back=False)
    if proposed:
        name = app_name("doc", 20, DOC_ACCENT, "#ffffff")
        header = (f'<div style="display: flex; align-items: center; padding: 8px 16px; gap: 12px">'
                  f'{identity_glyph("doc", DOC_ACCENT, 28)}<span style="display: flex; align-items: center; gap: 8px; '
                  f'height: 44px">{name}{mi("chev-d", 14, INK2)}</span><span style="flex: 1"></span>{items[1]}'
                  f'<div style="display: flex"><button class="m-chrome">{mi("history", 20, INK2)}</button>'
                  f'<button class="m-chrome">{mi("more", 20, INK)}</button></div></div>')
    overlay = (f'<div style="position: absolute; left: 16px; top: 56px">{m_chat_details(long=True)}</div>'
               if proposed and opened else "")
    body = (f'<div style="position: relative; height: {340 if opened else 200}px; overflow: hidden">{header}'
            f'<div style="display: flex; flex-direction: column; gap: 10px; padding-top: 12px">{transcript()}</div>{overlay}</div>')
    return body, (("Tap the name for all four values, including the full model." if opened else "The tightest limit stays beside the name.")
                  if proposed else "The model leads a horizontal strip. Scroll sideways to check both limits.")
