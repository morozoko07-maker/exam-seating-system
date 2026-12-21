"""Exam Hall Seating Arrangement System - Streamlit UI."""

from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import database as db
import ui
from seatplan import BRANCH_COLORS, seat_plan

st.set_page_config(page_title="exam-seating", layout="wide")
db.init_db()
ui.apply()

# Opening: the hall's benches unfold and the seats fill in. Once per browser session.
if not st.session_state.get("intro_played"):
    st.session_state.intro_played = True
    st.iframe(Path(__file__).parent / "intro.html", height=1)
alt.theme.register("term", enable=True)(lambda: alt.theme.ThemeConfig(ui.altair_theme()))

BENCH_LABELS = {1: "single", 2: "double", 3: "three-seat"}
halls, students = db.get_halls(), db.get_students()
eligible = students[students["eligible"] == 1]
HALL_ID = dict(zip(halls["hall_name"], halls["hall_id"]))
FRONT = set(students.loc[students["front_row"] == 1, "student_id"])

ui.header("exam-seating", "allocate halls and benches · no double booking · neighbours write different papers")
ui.status_bar([
    ("halls", len(halls), ""),
    ("seats", int(halls["capacity"].sum()) if len(halls) else 0, ""),
    ("students", len(students), ""),
    ("detained", int((students["eligible"] == 0).sum()), "warn" if (students["eligible"] == 0).any() else ""),
    ("front-row", len(FRONT), ""),
    ("exam dates", len(db.get_exam_dates()), ""),
], head="NORMAL")

if "flash" in st.session_state:
    kind, msg = st.session_state.pop("flash")
    getattr(st, kind)(msg)


def flash(msg, kind="success"):
    st.session_state.flash = (kind, msg)


def grid_frame(n_rows, n_cols, blocked=()):
    """A rows × seats grid of checkboxes; ticked = unusable seat."""
    return pd.DataFrame([[(r, c) in blocked for c in range(1, n_cols + 1)] for r in range(1, n_rows + 1)],
                        index=[f"r{r:02d}" for r in range(1, n_rows + 1)],
                        columns=[f"c{c:02d}" for c in range(1, n_cols + 1)])


def blocked_from(grid):
    return [(r + 1, c + 1) for r in range(grid.shape[0]) for c in range(grid.shape[1]) if grid.iat[r, c]]


def usable_seats(hall_rows, one_per_bench):
    n = 0
    for h in hall_rows.itertuples():
        b = int(h.bench_size)
        n += sum(1 for r in range(1, h.rows + 1) for c in range(1, h.columns + 1)
                 if (r, c) not in h.blocked and not (one_per_bench and b > 1 and (c - 1) % b != (r - 1) % b))
    return n


def hall_by_name(name):
    return halls.set_index("hall_name").loc[name].to_dict() | {"hall_name": name}


tabs = st.tabs(["1:halls", "2:students", "3:allocate", "4:exam-day", "5:find-seat", "6:plans"])

# ============================================================ Feature 1: halls
with tabs[0]:
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.subheader("new hall")
        a, b = st.columns(2)
        hall_name = a.text_input("Hall name", placeholder="BSN-308")
        floor = b.text_input("Block / floor", placeholder="Main block, 3rd floor")
        bench = st.radio("Bench type", [1, 2, 3], index=1, horizontal=True,
                         format_func=lambda x: f"{BENCH_LABELS[x]} ({x} seat{'s' if x > 1 else ''})")
        a, b = st.columns(2)
        n_rows = int(a.number_input("Rows (front to back)", 1, 50, 6))
        n_benches = int(b.number_input("Benches per row", 1, 25, 3))
        n_cols = n_benches * bench
        st.caption(f"{n_rows} rows × {n_cols} seats across = {n_rows * n_cols} seats before blocking")
        st.markdown("**Unusable seats** · tick broken benches, pillars, or seats to leave empty")
        grid = st.data_editor(grid_frame(n_rows, n_cols), key=f"new_grid_{n_rows}_{n_cols}", width="stretch")
        blocked = blocked_from(grid)
        cap = n_rows * n_cols - len(blocked)
        q1, q2 = st.columns(2)
        q1.metric("Capacity", cap, delta=f"-{len(blocked)} blocked" if blocked else None, delta_color="off")
        q2.write("")
        if q2.button("add hall", type="primary", width="stretch"):
            try:
                db.add_hall(hall_name, n_rows, n_cols, bench, blocked, floor)
                flash(f"Added {hall_name.strip()}: {cap} seats.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    with right:
        st.subheader("preview")
        seat_plan({"hall_name": hall_name.strip() or "new hall", "rows": n_rows, "columns": n_cols,
                   "bench_size": bench, "blocked": set(blocked), "floor": floor,
                   "layout": db.BENCH_TYPES[bench]}, db.get_seating("1900-01-01"))
    st.subheader("halls")
    if halls.empty:
        st.info("No halls yet.")
    else:
        st.dataframe(halls[["hall_id", "hall_name", "floor", "layout", "rows", "columns", "capacity"]],
                     hide_index=True, width="stretch", column_config={
                         "hall_id": "id", "hall_name": "hall", "floor": "block/floor", "layout": "benches",
                         "columns": "seats across"})
        with st.expander("edit layout · a bench broke, a seat needs to stay empty"):
            pick = st.selectbox("Hall", halls["hall_name"], key="edit_hall")
            h = hall_by_name(pick)
            g = st.data_editor(grid_frame(h["rows"], h["columns"], h["blocked"]), key=f"edit_grid_{pick}",
                               width="stretch")
            st.caption("Students already sitting on a seat you block are moved to free seats automatically.")
            c1, c2 = st.columns(2)
            if c1.button("save layout", width="stretch"):
                try:
                    hit = db.set_blocked(h["hall_id"], blocked_from(g))
                    msg = "Layout saved."
                    if hit:
                        dates = db.unseat(h["hall_id"], hit)
                        moved = sum(db.allocate_seats(d)[0] for d in dates)
                        msg += f" {moved} student(s) on blocked seats were moved ({', '.join(dates)})."
                    flash(msg)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
            if c2.button(f"delete {pick}", width="stretch"):
                db.delete_hall(h["hall_id"])
                flash(f"Deleted {pick}.")
                st.rerun()

# ========================================================= Feature 2: students
with tabs[1]:
    left, right = st.columns([1, 2], gap="large")
    with left:
        st.subheader("add student")
        with st.form("student_form", clear_on_submit=True):
            usn = st.text_input("USN", placeholder="1BY25CS064")
            name = st.text_input("Name")
            a, b = st.columns(2)
            branch = a.selectbox("Branch", db.BRANCHES)
            sem = b.number_input("Semester", 1, 8, 3)
            if st.form_submit_button("add student", width="stretch"):
                try:
                    db.add_student(usn, name, branch, sem)
                    flash(f"Added {usn.strip().upper()}.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        st.subheader("bulk import")
        up = st.file_uploader("CSV with usn, name, branch, semester", type="csv")
        if up is not None and st.button("import csv"):
            added, errs = db.import_students(pd.read_csv(up))
            flash(f"Imported {added} students." + (f" {len(errs)} rows skipped." if errs else ""),
                  "warning" if errs else "success")
            st.session_state.import_errors = errs[:10]
            st.rerun()
        for e in st.session_state.pop("import_errors", []):
            st.caption(e)
    with right:
        st.subheader("students")
        if students.empty:
            st.info("No students yet.")
        else:
            f1, f2 = st.columns([2, 1])
            bf = f1.multiselect("Branch", sorted(students["branch"].unique()), placeholder="all branches")
            only = f2.selectbox("Show", ["everyone", "detained", "front-row"])
            view = students[students["branch"].isin(bf)] if bf else students
            view = view[view["eligible"] == 0] if only == "detained" else (
                view[view["front_row"] == 1] if only == "front-row" else view)
            view = view.assign(eligible=view["eligible"].astype(bool), front_row=view["front_row"].astype(bool))
            st.caption("eligible: untick for detained / debarred students, who are never seated · "
                       "front row: injury, scribe or medical need, seated nearest the board")
            ed = st.data_editor(view, hide_index=True, width="stretch", key="flags",
                                disabled=["student_id", "usn", "name", "branch", "semester"],
                                column_config={"student_id": None, "semester": "sem", "front_row": "front row",
                                               "note": st.column_config.TextColumn("note", width="medium")})
            if st.button("save flags"):
                n = 0
                for (_, o), (_, e) in zip(view.iterrows(), ed.iterrows()):
                    if (o.eligible, o.front_row, o.note) != (e.eligible, e.front_row, e.note):
                        db.set_student_flags(e.student_id, e.eligible, e.front_row, e.note or "")
                        n += 1
                flash(f"Updated {n} student(s).")
                st.rerun()

# ============================================ Features 3 & 4: allocation, no double booking
with tabs[2]:
    if halls.empty or students.empty:
        st.info("Add halls and students first.")
    else:
        left, right = st.columns([1, 2], gap="large")
        with left:
            st.subheader("exam")
            exam_date = st.date_input("Exam date", value=date.today(), key="alloc_date")
            use_halls = st.multiselect("Halls, in fill order", halls["hall_name"], default=list(halls["hall_name"]),
                                       help="Leave out halls that are unavailable that day.")
            sems = st.multiselect("Semesters writing", sorted(students["semester"].unique()),
                                  placeholder="all semesters")
            st.subheader("rules")
            mode = st.radio("Seating", ["every seat", "one per bench (strict)"], horizontal=True,
                            help="Strict: on double/three-seat benches only one student sits per bench, "
                                 "staggered row to row.")
            spread = st.radio("Neighbours must differ in", list(db.SPREAD_KEYS), horizontal=True,
                              help="Stands in for 'writing a different paper'.")
            fill = st.radio("Fill", ["sequential", "balanced"], horizontal=True,
                            help="Sequential fills one hall before the next; balanced spreads students "
                                 "evenly across halls.")
        with right:
            chosen = halls[halls["hall_name"].isin(use_halls)]
            seated_now = db.get_seating(exam_date)
            pool = eligible[eligible["semester"].isin(sems)] if sems else eligible
            waiting = int((~pool["student_id"].isin(seated_now["student_id"])).sum())
            free = (usable_seats(chosen, mode != "every seat")
                    - int(seated_now["hall_id"].isin(chosen["hall_id"]).sum()))
            ui.status_bar([("seated", len(seated_now), ""), ("waiting", waiting, ""),
                           ("free seats", max(free, 0), "bad" if free < waiting else ""),
                           ("detained", int((students["eligible"] == 0).sum()), "")], head=str(exam_date))
            if free < waiting:
                st.warning(f"{waiting - free} more seats needed. Add a hall, use every seat, or split the exam.")
            b1, b2 = st.columns(2)
            if b1.button("allocate", type="primary", width="stretch", disabled=not use_halls):
                n, left_out, skipped = db.allocate_seats(
                    exam_date, [HALL_ID[x] for x in use_halls], one_per_bench=mode != "every seat",
                    spread_by=spread, strategy=fill, semesters=sems)
                msg = f"Seated {n} students for {exam_date:%d %b %Y}."
                msg += f" {left_out} could not be seated (not enough seats)." if left_out else ""
                msg += f" {skipped} detained student(s) skipped." if skipped else ""
                flash(msg, "warning" if left_out else "success")
                st.rerun()
            if b2.button("clear this date", width="stretch", disabled=seated_now.empty):
                db.clear_allocation(exam_date)
                flash(f"Cleared {exam_date}.", "info")
                st.rerun()
            st.caption("A seat can be given out once per date and a student gets one seat per date. "
                       "Both are UNIQUE constraints in the database, so even a manual mistake is refused.")
            if not seated_now.empty:
                st.caption(f"neighbours sharing a {spread}: "
                           f"{db.same_branch_neighbours(seated_now, halls, spread)}")
                st.dataframe(seated_now[["hall_name", "seat", "usn", "name", "branch", "semester"]],
                             hide_index=True, width="stretch", height=300,
                             column_config={"hall_name": "hall", "semester": "sem"})
            with st.expander("assign a seat manually"):
                with st.form("manual_form"):
                    sid = st.selectbox("Student", eligible["student_id"], key="manual_student",
                                       format_func=lambda i: " · ".join(
                                           students.set_index("student_id").loc[i, ["usn", "name"]]))
                    hn = st.selectbox("Hall", halls["hall_name"], key="manual_hall")
                    rr, cc = st.columns(2)
                    row_no = rr.number_input("Row", 1, 50, 1)
                    col_no = cc.number_input("Seat across", 1, 50, 1)
                    if st.form_submit_button("assign"):
                        try:
                            db.assign_seat(sid, HALL_ID[hn], exam_date, row_no, col_no)
                            flash("Seat assigned.")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
            with st.expander("swap two students"):
                with st.form("swap_form"):
                    s1, s2 = st.columns(2)
                    ua = s1.text_input("USN 1")
                    ub = s2.text_input("USN 2")
                    if st.form_submit_button("swap"):
                        try:
                            db.swap_seats(exam_date, ua, ub)
                            flash(f"Swapped {ua.strip().upper()} and {ub.strip().upper()}.")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))

# ===================================================== exam day: invigilators, attendance
with tabs[3]:
    dates = db.get_exam_dates()
    if not dates:
        st.info("Allocate seats first.")
    else:
        a, b, c = st.columns([1, 1, 2])
        d = a.selectbox("Exam date", dates, key="day_date")
        day = db.get_attendance(d)
        hn = b.selectbox("Hall", sorted(day["hall_name"].unique()), key="day_hall")
        h = hall_by_name(hn)
        inv = db.get_invigilators(d)
        current = ", ".join(inv.get(h["hall_id"], []))
        names = c.text_input("Invigilators (comma separated)", current, key=f"inv_{d}_{hn}")
        if names != current:
            db.set_invigilators(h["hall_id"], d, names.split(","))
            st.rerun()
        here = day[day["hall_name"] == hn]
        counts = here["status"].value_counts()
        ui.status_bar([("present", counts.get("Present", 0), ""),
                       ("absent", counts.get("Absent", 0), "warn" if counts.get("Absent", 0) else ""),
                       ("malpractice", counts.get("Malpractice", 0), "bad" if counts.get("Malpractice", 0) else ""),
                       ("booklets", int((here["booklet"] != "").sum()), "")], head=hn)
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.subheader("attendance")
            ed = st.data_editor(here[["seating_id", "seat", "usn", "name", "status", "booklet"]], hide_index=True,
                                width="stretch", key=f"att_{d}_{hn}", disabled=["seat", "usn", "name"],
                                column_config={"seating_id": None, "status": st.column_config.SelectboxColumn(
                                    "status", options=["Present", "Absent", "Malpractice"], required=True),
                                    "booklet": "booklet no."})
            if st.button("save attendance", type="primary"):
                db.save_attendance(ed[["seating_id", "status", "booklet"]].itertuples(index=False))
                flash("Attendance saved.")
                st.rerun()
        with right:
            st.subheader("hall")
            seat_plan(h, here, status=dict(zip(here["seating_id"], here["status"])), front_ids=FRONT,
                      invigilators=inv.get(h["hall_id"], []))
        e1, e2 = st.columns(2)
        e1.download_button("attendance sheets (printable)", db.attendance_sheet_html(day, d, inv),
                           f"attendance_{d}.html", "text/html", width="stretch")
        absent = day[day["status"] != "Present"][["hall_name", "seat", "usn", "name", "branch", "status"]]
        e2.download_button(f"absentee / malpractice list ({len(absent)})", absent.to_csv(index=False),
                           f"absentees_{d}.csv", "text/csv", width="stretch")

# ========================================================= Feature 5: find a seat
with tabs[4]:
    st.subheader("find my seat")
    term = st.text_input("USN or name", placeholder="1BY25CS064 or Ayush")
    if term:
        res = db.search_student(term)
        if res.empty:
            st.warning("No seat found. Check the USN, or seats may not be allocated yet.")
        else:
            for r in res.itertuples():
                h = hall_by_name(r.hall_name)
                b = int(h["bench_size"])
                pos = f", seat {(r.column_no - 1) % b + 1} on the bench" if b > 1 else ""
                where = f" ({h['floor']})" if h["floor"] else ""
                st.success(f"**{r.usn}** {r.name} · {r.exam_date} → hall **{r.hall_name}**{where}, "
                           f"row **{r.row_no}** from the board, bench **{(r.column_no - 1) // b + 1}** "
                           f"from the left{pos}")
            first = res.iloc[-1]
            day = db.get_seating(first["exam_date"])
            seat_plan(hall_by_name(first["hall_name"]), day[day["hall_id"] == first["hall_id"]],
                      highlight_usn=first["usn"])

# ================================================= Feature 6: occupancy and plans
with tabs[5]:
    dates = db.get_exam_dates()
    if not dates:
        st.info("No seats allocated yet.")
    else:
        d = st.selectbox("Exam date", dates, key="chart_date")
        seating = db.get_seating(d)
        occ = db.occupancy(d)
        st.subheader("occupancy")
        o1, o2 = st.columns([3, 2])
        bars = (alt.Chart(occ.melt(id_vars="hall_name", value_vars=["occupied", "vacant"],
                                   var_name="status", value_name="seats"))
                .mark_bar(height=16)
                .encode(y=alt.Y("hall_name:N", title=None), x=alt.X("seats:Q", stack="zero", title="seats"),
                        color=alt.Color("status:N", title=None, scale=alt.Scale(
                            domain=["occupied", "vacant"], range=[ui.ACCENT, ui.LINE])),
                        tooltip=["hall_name", "status", "seats"])
                .properties(height=40 + 34 * len(occ)))
        o1.altair_chart(bars, width="stretch")
        o2.dataframe(occ[["hall_name", "capacity", "occupied", "occupancy_pct"]], hide_index=True,
                     width="stretch", column_config={
                         "hall_name": "hall", "occupancy_pct": st.column_config.ProgressColumn(
                             "used", format="%.0f%%", min_value=0, max_value=100)})
        by_branch = seating.groupby(["hall_name", "branch"]).size().rename("students").reset_index()
        st.subheader("branches per hall")
        st.altair_chart(alt.Chart(by_branch).mark_bar(height=16, stroke=ui.BG, strokeWidth=2).encode(
            y=alt.Y("hall_name:N", title=None), x=alt.X("students:Q", stack="zero"),
            color=alt.Color("branch:N", title=None, scale=alt.Scale(
                domain=sorted(by_branch["branch"].unique()),
                range=[BRANCH_COLORS.get(x, ui.MUTED) for x in sorted(by_branch["branch"].unique())])),
            tooltip=["hall_name", "branch", "students"]).properties(height=40 + 34 * len(occ)), width="stretch")
        st.caption(f"same-branch neighbours (bench-mates, front/back): {db.same_branch_neighbours(seating, halls)}")

        st.subheader("seating plan")
        pick = st.selectbox("Hall", occ["hall_name"], key="chart_hall")
        h = hall_by_name(pick)
        seat_plan(h, seating[seating["hall_name"] == pick], front_ids=FRONT,
                  invigilators=db.get_invigilators(d).get(h["hall_id"], []))

        st.subheader("export")
        e1, e2, e3 = st.columns(3)
        export = seating[["exam_date", "hall_name", "row_no", "column_no", "usn", "name", "branch", "semester"]]
        e1.download_button("seating plan (csv)", export.to_csv(index=False), f"seating_plan_{d}.csv",
                           "text/csv", width="stretch")
        e2.download_button("hall door notices", db.hall_notice_html(seating, d), f"hall_notices_{d}.html",
                           "text/html", width="stretch")
        e3.download_button("attendance sheets", db.attendance_sheet_html(seating, d, db.get_invigilators(d)),
                           f"attendance_{d}.html", "text/html", width="stretch")
        st.caption("Open an .html file in a browser and press Ctrl+P: one page per hall.")
