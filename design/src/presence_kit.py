from desktop_boards import INK3, LINE, MONO, PANE


def tag(text, colour=INK3):
    return f'<span style="font-family: {MONO}; font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: {colour}">{text}</span>'


def note(text, size=12, colour=INK3, width=None):
    cap = f"max-width: {width}px; " if width else ""
    return f'<span style="{cap}font-size: {size}px; line-height: 1.5; color: {colour}">{text}</span>'


def column(*items, gap=14, width=None):
    cap = f"width: {width}px; " if width else ""
    return f'<div style="{cap}display: flex; flex-direction: column; gap: {gap}px; min-width: 0">{"".join(items)}</div>'


def phone(inner, w=390, bg=PANE):
    return (f'<div style="width: {w}px; box-sizing: border-box; border-radius: 16px; background: {bg}; border: 0.5px solid {LINE}; overflow: hidden; '
            f'display: flex; flex-direction: column; flex-shrink: 0">{inner}</div>')
