from conversation_boards import d_code_block, work_line, work_mark
from desktop_boards import HOVER, INK, INK2, INK3
from gen import DANGER, R_SURFACE, di
from notif_studies import flex, spacer, stack
from panel_kit import span


def stream(width, proposed, kind):
    writing = work_line("running", "Writing")
    if kind == "code":
        lines = "\n".join(f"  await validateGroup({{workspace: '{region}', release: 'stable', checks: 32, owner: '{owner}', result: 'Completed'}});"
                          for region, owner in (("east", "Marta"), ("west", "Alex"), ("north", "Jo"), ("south", "Ali")))
        code = (f'<span style="display: block; width: max-content; position: relative; left: {-220 if proposed else 0}px; '
                f'font-size: var(--text-mono, 12.88px); padding-left: 4px">{lines}</span>')
        note = ("Workspace values and owners stay in view at the chosen 220 px offset." if proposed else
                "The next line resets the view to the start of each call. The result disappears.")
        return writing + d_code_block("javascript", code), note

    def row(values, heading=False):
        tag = "th" if heading else "td"
        cells = "".join(f'<{tag} style="padding: 0 16px">{v}</{tag}>' for v in values)
        return f'<tr style="height: 46px; background: {HOVER if heading else "transparent"}; color: {INK2 if heading else INK}">{cells}</tr>'

    columns = "".join(f'<col style="width: {w}px">' for w in (81, 89, 138, 165, 116, 117, 95))
    header = row(("Region", "Pipeline", "Execution time", "Completed checks", "Build status", "Last update", "Artifacts"), True)
    rows = "".join(row((region, "release", duration, "32 of 32", "Completed", stamp, "Available"))
                   for region, duration, stamp in (("East", "2m 03s", "09:27"), ("West", "1m 57s", "09:29"),
                                                   ("North", "2m 11s", "09:32"), ("South", "1m 51s", "09:34")))
    table = (f'<div style="border-radius: {R_SURFACE}px; overflow: hidden; margin: 12px 0">'
             f'<table style="width: 801px; table-layout: fixed; border-collapse: collapse; text-align: left; font-size: 15px; '
             f'white-space: nowrap; margin-left: {width - 801 if proposed else 0}px">{columns}{header}{rows}</table></div>')
    return writing + table, ("The table stays 177 px to the right. The new row appears under the same headings." if proposed else
                             "The fourth row brings Region back into view and pushes Artifacts off the right edge.")


def work(width, proposed, mobile):
    size, small, height = (21, 18, 44) if mobile else (15, 14, 32)
    padding = "padding: 0 16px" if mobile else ""
    chevron = di("chev-r", 16 if mobile else 14, INK3)

    def line(*parts):
        return flex(*parts, extra=f"min-height: {height}px; white-space: nowrap")

    def running(clock):
        lead = span("Working", size, INK, 500)
        phrase = span("Reading deployment.log…", size, INK3, extra="flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis")
        time = span(clock, small, INK3, extra="text-align: right")
        if proposed:
            return line(work_mark("working"), lead, phrase, time, chevron)
        return line(work_mark("working"), lead, phrase, chevron, time)

    failure = flex(di("alert", 16 if mobile else 14, DANGER), span("2 failed", size, DANGER), gap=4, extra="flex: none")
    if proposed:
        result = flex(span("12 steps", size, INK, 500), failure, gap=12)
        summary = stack(result, span("Worked for 8m 25s", small, INK3), gap=2)
        done = line(work_mark(), summary, spacer(), chevron)
    else:
        count = span("· 12 steps", size, INK3, extra="min-width: 0; overflow: hidden; text-overflow: ellipsis")
        done = line(work_mark(), span("Worked for 8m 25s", size, INK2, 500), count, failure, chevron)
    body = stack(running("59s"), running("1m 1s"), done, gap=12, extra=padding)
    return body, ("The clock ends at the same edge. The finished row keeps one tap target." if proposed else
                  "The chevron moves as the clock grows. At the end the step count loses space.")
