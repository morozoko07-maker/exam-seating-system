"""Simple seat plan: desks in rows, board at the front, coloured by branch."""

from html import escape

import streamlit as st

BRANCH_COLORS = {
    "CSE": "#2f5d8a", "ISE": "#c8371e", "ECE": "#3c7a4a", "EEE": "#b5852b",
    "ME": "#6d4c8f", "CV": "#7a6a55", "AIML": "#1f8a8a", "CSDS": "#a0456e",
}

CSS = """
<style>
.sp { border: 1px solid rgba(128,128,128,.35); padding: 16px; overflow-x: auto; }
.sp .front { text-align: center; border: 1px solid rgba(128,128,128,.6); padding: 6px; margin: 0 auto 18px;
  max-width: 420px; font-size: .85rem; font-weight: 600; }
.sp .g { display: grid; gap: 12px 8px; width: max-content; margin: 0 auto; }
.sp .rl { align-self: center; font-size: .75rem; opacity: .6; text-align: right; padding-right: 4px; }
.sp .s { width: 96px; border: 1.5px solid var(--c); border-top-width: 5px; padding: 6px 7px; font-size: .74rem;
  line-height: 1.25; border-radius: 3px; }
.sp .s b { display: block; font-size: .78rem; }
.sp .s span { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; opacity: .8; }
.sp .s.e { --c: rgba(128,128,128,.35); opacity: .55; }
.sp .s.hit { box-shadow: 0 0 0 3px #ff4b4b; }
.sp .k { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 14px; font-size: .8rem; }
.sp .k i { display: inline-block; width: 11px; height: 11px; margin-right: 5px; background: var(--c); vertical-align: -1px; }
</style>
"""


def seat_plan(hall_name, n_rows, n_cols, seated, highlight_usn=None):
    by_seat = {(int(r.row_no), int(r.column_no)): r for r in seated.itertuples()}
    cells = []
    for r in range(1, n_rows + 1):
        cells.append(f'<div class="rl">Row {r}</div>')
        for c in range(1, n_cols + 1):
            s = by_seat.get((r, c))
            if s is None:
                cells.append(f'<div class="s e"><b>R{r}-C{c}</b><span>Empty</span></div>')
                continue
            hit = " hit" if highlight_usn and s.usn == highlight_usn else ""
            cells.append(
                f'<div class="s{hit}" style="--c:{BRANCH_COLORS.get(s.branch, "#888")}" title="{escape(s.name)}">'
                f'<b>{escape(s.usn)}</b><span>{escape(s.name)}</span><span>{escape(s.branch)}</span></div>')
    key = "".join(f'<span><i style="--c:{BRANCH_COLORS.get(b, "#888")}"></i>{escape(b)}</span>'
                  for b in sorted(seated["branch"].unique()))
    st.html(CSS + f"""
<div class="sp">
  <div class="front">Board · Invigilator desk · {escape(hall_name)}</div>
  <div class="g" style="grid-template-columns: auto repeat({n_cols}, 96px)">{''.join(cells)}</div>
  <div class="k">{key}</div>
</div>""")
