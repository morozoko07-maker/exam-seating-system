"""Seat plan: rows of benches facing the board, with an aisle between benches.

Each bench is a box holding 1, 2 or 3 seats. A seat shows the student's USN and
branch; empty seats show a dot, unusable seats are hatched."""

from html import escape

import streamlit as st

from ui import ACCENT, BG, INK, LINE, MUTED, RED, SURFACE, YELLOW

# black and white only: each branch gets its own grey for the seat's left edge
BRANCH_COLORS = {
    "CSE": "#111111", "ISE": "#555555", "ECE": "#888888", "EEE": "#b5b5b5",
    "ME": "#333333", "CV": "#9a9a9a", "AIML": "#6e6e6e", "CSDS": "#c8c8c8",
}

CSS = f"""
<style>
.sp {{ font-family: "JetBrains Mono", ui-monospace, monospace; color: {INK}; overflow-x: auto;
  border: 1px solid {LINE}; background: {BG}; padding: 14px 16px 12px; }}
.sp .top {{ display: flex; justify-content: space-between; font-size: 12px; color: {MUTED}; margin-bottom: 12px; }}
.sp .top b {{ color: {INK}; font-weight: 500; }}
.sp .board {{ border: 1px dashed {MUTED}; color: {MUTED}; text-align: center; font-size: 11px;
  letter-spacing: .3em; padding: 5px; margin: 0 auto 16px; max-width: 520px; }}
.sp .g {{ display: grid; gap: 8px 14px; width: max-content; margin: 0 auto; align-items: center; }}
.sp .rl {{ font-size: 11px; color: {MUTED}; text-align: right; }}
.sp .ch {{ display: flex; gap: 0; }}
.sp .ch span {{ width: 84px; text-align: center; font-size: 10px; color: {MUTED}; }}
.sp .bench {{ display: flex; border: 1px solid {LINE}; background: {SURFACE}; }}
.sp .s {{ width: 84px; height: 40px; padding: 4px 6px; font-size: 11px; line-height: 1.35;
  border-left: 3px solid var(--c, transparent); position: relative; }}
.sp .s + .s {{ box-shadow: inset 1px 0 0 {LINE}; }}
.sp .s b {{ display: block; font-weight: 500; white-space: nowrap; }}
.sp .s i {{ display: block; font-style: normal; color: {MUTED}; font-size: 10px; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }}
.sp .s.e {{ color: {MUTED}; opacity: .8; display: flex; align-items: center; justify-content: center; }}
.sp .s.x {{ background: repeating-linear-gradient(135deg, transparent 0 5px, {LINE} 5px 6px);
  color: {MUTED}; display: flex; align-items: center; justify-content: center; font-size: 10px; }}
.sp .s.hit {{ background: {ACCENT}; color: {BG}; }}
.sp .s.hit i {{ color: {BG}; }}
.sp .s.ab {{ opacity: .45; }} .sp .s.ab b {{ text-decoration: line-through; }}
.sp .s.mp {{ outline: 1px dashed {INK}; outline-offset: -2px; }}
.sp .s .fl {{ color: {INK}; font-weight: 700; }}
.sp .k {{ display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 14px; font-size: 11px; color: {MUTED}; }}
.sp .k i {{ display: inline-block; width: 3px; height: 10px; margin-right: 6px; background: var(--c);
  vertical-align: -1px; }}
</style>
"""


def seat_plan(hall, seated, highlight_usn=None, status=None, front_ids=(), invigilators=()):
    """hall: a row from database.get_halls(); seated: get_seating() rows for this hall and date;
    status: optional {seating_id: 'Present'|'Absent'|'Malpractice'}; front_ids: student_ids
    needing a front seat."""
    n_rows, n_cols, bench = int(hall["rows"]), int(hall["columns"]), int(hall["bench_size"])
    blocked = hall["blocked"]
    status = status or {}
    by_seat = {(int(r.row_no), int(r.column_no)): r for r in seated.itertuples()}
    n_bench = n_cols // bench

    cells = ['<div></div>'] + [
        f'<div class="ch">{"".join(f"<span>c{(b * bench) + k + 1:02d}</span>" for k in range(bench))}</div>'
        for b in range(n_bench)]
    for r in range(1, n_rows + 1):
        cells.append(f'<div class="rl">r{r:02d}</div>')
        for b in range(n_bench):
            seats = []
            for c in range(b * bench + 1, b * bench + bench + 1):
                s = by_seat.get((r, c))
                if (r, c) in blocked and s is None:
                    seats.append('<div class="s x">n/a</div>')
                elif s is None:
                    seats.append('<div class="s e">·</div>')
                else:
                    cls = "s"
                    if highlight_usn and s.usn == highlight_usn:
                        cls += " hit"
                    st_ = status.get(s.seating_id)
                    cls += " ab" if st_ == "Absent" else (" mp" if st_ == "Malpractice" else "")
                    flag = '<span class="fl">FR</span>' if s.student_id in front_ids else ""
                    who = escape(s.name.split()[0])
                    seats.append(
                        f'<div class="{cls}" style="--c:{BRANCH_COLORS.get(s.branch, MUTED)}" '
                        f'title="{escape(s.name)} · {escape(s.branch)} · sem {s.semester}">'
                        f'<b>{escape(s.usn)}</b><i>{escape(s.branch)} · {flag or who}</i></div>')
            cells.append(f'<div class="bench">{"".join(seats)}</div>')

    used = n_rows * n_cols - len(blocked)
    key = "".join(f'<span><i style="--c:{BRANCH_COLORS.get(b, MUTED)}"></i>{escape(b)}</span>'
                  for b in sorted(seated["branch"].unique()))
    key += ('<span>· empty</span><span>▨ n/a = unusable</span>'
            + ('<span><b style="color:#111">FR</b> front-row need</span><span>strikethrough = absent · dashed = malpractice</span>' if len(front_ids) else ""))
    inv = f" · invigilator: <b>{escape(', '.join(invigilators))}</b>" if invigilators else ""
    floor = f" · {escape(hall['floor'])}" if hall.get("floor") else ""
    st.html(CSS + f"""
<div class="sp">
  <div class="top"><span><b>{escape(hall['hall_name'])}</b>{floor} · {hall['layout'].lower()} · {n_rows}×{n_cols}{inv}</span>
  <span><b>{len(seated)}</b>/{used} seated</span></div>
  <div class="board">BOARD</div>
  <div class="g" style="grid-template-columns: 28px repeat({n_bench}, max-content)">{''.join(cells)}</div>
  <div class="k">{key}</div>
</div>""")
