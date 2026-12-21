"""Exam Hall Seating Arrangement System - Streamlit UI."""

from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

import database as db

st.set_page_config(page_title="Exam Seating Allocation", page_icon="🏫", layout="wide")
db.init_db()

st.title("🏫 Exam Hall Seating Arrangement System")
st.caption("Allocate students to halls and benches automatically, without double-booking a seat "
           "and keeping students of the same branch apart.")

halls, students = db.get_halls(), db.get_students()
m1, m2, m3, m4 = st.columns(4)
m1.metric("Exam halls", len(halls))
m2.metric("Total seats", int(halls["capacity"].sum()) if len(halls) else 0)
m3.metric("Students", len(students))
m4.metric("Exam dates scheduled", len(db.get_exam_dates()))

tab_halls, tab_students, tab_alloc, tab_search, tab_chart = st.tabs(
    ["🏛️ Halls", "🎓 Students", "🪑 Allocate Seats", "🔍 Search Student", "📊 Seating Chart & Occupancy"])

# ---------- Feature 1: add exam halls with capacity ----------
with tab_halls:
    left, right = st.columns([1, 2])
    with left:
        st.subheader("Add exam hall")
        with st.form("hall_form", clear_on_submit=True):
            hall_name = st.text_input("Hall name", placeholder="e.g. BSN 308")
            r = st.number_input("Rows (benches front to back)", 1, 50, 5)
            c = st.number_input("Columns (seats per row)", 1, 50, 6)
            st.caption("Capacity = rows × columns")
            if st.form_submit_button("Add hall", width="stretch"):
                try:
                    db.add_hall(hall_name, r, c)
                    st.success(f"Hall '{hall_name.strip()}' added with capacity {r * c}.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    with right:
        st.subheader("Halls")
        if halls.empty:
            st.info("No halls yet.")
        else:
            st.dataframe(halls, hide_index=True, width="stretch", column_config={
                "hall_id": "ID", "hall_name": "Hall", "rows": "Rows", "columns": "Columns",
                "capacity": "Capacity"})
            with st.expander("Delete a hall"):
                hid = st.selectbox("Hall", halls["hall_id"], key="del_hall",
                                   format_func=lambda i: halls.set_index("hall_id").at[i, "hall_name"])
                if st.button("Delete hall", type="primary"):
                    db.delete_hall(hid)
                    st.rerun()

# ---------- Feature 2: add student records ----------
with tab_students:
    left, right = st.columns([1, 2])
    with left:
        st.subheader("Add student")
        with st.form("student_form", clear_on_submit=True):
            usn = st.text_input("USN", placeholder="1BY25CS064")
            name = st.text_input("Name")
            branch = st.selectbox("Branch", db.BRANCHES)
            sem = st.number_input("Semester", 1, 8, 3)
            if st.form_submit_button("Add student", width="stretch"):
                try:
                    db.add_student(usn, name, branch, sem)
                    st.success(f"Added {usn.strip().upper()}.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        st.subheader("Bulk import (CSV)")
        up = st.file_uploader("Columns: usn, name, branch, semester", type="csv")
        if up is not None and st.button("Import CSV"):
            added, errs = db.import_students(pd.read_csv(up))
            st.success(f"Imported {added} students.")
            for e in errs[:10]:
                st.warning(e)
    with right:
        st.subheader("Students")
        if students.empty:
            st.info("No students yet.")
        else:
            bf = st.multiselect("Filter by branch", sorted(students["branch"].unique()))
            view = students[students["branch"].isin(bf)] if bf else students
            st.dataframe(view, hide_index=True, width="stretch", column_config={
                "student_id": "ID", "usn": "USN", "name": "Name", "branch": "Branch",
                "semester": "Sem"})

# ---------- Features 3 & 4: automatic allocation, no double booking ----------
with tab_alloc:
    st.subheader("Allocate seats automatically")
    exam_date = st.date_input("Exam date", value=date.today(), key="alloc_date")
    seated_now = db.get_seating(exam_date)
    cap = int(halls["capacity"].sum()) if len(halls) else 0
    a1, a2, a3 = st.columns(3)
    a1.metric("Already seated", len(seated_now))
    a2.metric("Waiting for a seat", len(students) - len(seated_now))
    a3.metric("Free seats", cap - len(seated_now))
    if len(students) > cap:
        st.warning(f"Only {cap} seats for {len(students)} students. Add more halls to seat everyone.")
    b1, b2 = st.columns(2)
    if b1.button("Allocate seats", type="primary", width="stretch",
                 disabled=halls.empty or students.empty):
        n, left_out = db.allocate_seats(exam_date)
        msg = f"Allocated {n} seats for {exam_date:%d %b %Y}."
        if left_out:
            msg += f" {left_out} students could not be seated (not enough seats)."
        st.success(msg) if not left_out else st.warning(msg)
        st.rerun()
    if b2.button("Clear allocation for this date", width="stretch", disabled=seated_now.empty):
        db.clear_allocation(exam_date)
        st.rerun()
    st.caption("Each seat can be assigned only once per date, and each student gets only one seat "
               "per date. The database enforces both with UNIQUE constraints.")

    with st.expander("Assign a seat manually"):
        if halls.empty or students.empty:
            st.info("Add halls and students first.")
        else:
            with st.form("manual_form"):
                sid = st.selectbox("Student", students["student_id"], key="manual_student", format_func=lambda i:
                                   " · ".join(students.set_index("student_id").loc[i, ["usn", "name"]]))
                hid = st.selectbox("Hall", halls["hall_id"], key="manual_hall",
                                   format_func=lambda i: halls.set_index("hall_id").at[i, "hall_name"])
                rr, cc = st.columns(2)
                row_no = rr.number_input("Row", 1, 50, 1)
                col_no = cc.number_input("Column", 1, 50, 1)
                if st.form_submit_button("Assign"):
                    try:
                        db.assign_seat(sid, hid, exam_date, row_no, col_no)
                        st.success("Seat assigned.")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))

    if not seated_now.empty:
        st.dataframe(seated_now[["hall_name", "seat", "usn", "name", "branch", "semester"]],
                     hide_index=True, width="stretch", column_config={
                         "hall_name": "Hall", "seat": "Seat", "usn": "USN", "name": "Name",
                         "branch": "Branch", "semester": "Sem"})

# ---------- Feature 5: search a student's hall and seat ----------
with tab_search:
    st.subheader("Find my seat")
    term = st.text_input("Enter USN or name", placeholder="1BY25CS064 or Ayush")
    if term:
        res = db.search_student(term)
        if res.empty:
            st.warning("No seat found. Check the USN, or seats may not be allocated yet.")
        else:
            for r in res.itertuples():
                st.success(f"**{r.name}** ({r.usn}, {r.branch}) — {r.exam_date}: "
                           f"Hall **{r.hall_name}**, Row **{r.row_no}**, Column **{r.column_no}**")

# ---------- Feature 6: hall-wise seating charts and occupancy ----------
with tab_chart:
    dates = db.get_exam_dates()
    if not dates:
        st.info("No seats allocated yet. Use the Allocate Seats tab first.")
    else:
        d = st.selectbox("Exam date", dates, key="chart_date")
        seating = db.get_seating(d)
        occ = db.occupancy(d)

        st.subheader("Hall occupancy")
        o1, o2 = st.columns([2, 1])
        bars = (alt.Chart(occ.melt(id_vars="hall_name", value_vars=["occupied", "vacant"],
                                   var_name="status", value_name="seats"))
                .mark_bar()
                .encode(y=alt.Y("hall_name:N", title=None),
                        x=alt.X("seats:Q", stack="zero", title="Seats"),
                        color=alt.Color("status:N", title=None,
                                        scale=alt.Scale(domain=["occupied", "vacant"],
                                                        range=["#2e6fb7", "#d6dde6"])),
                        tooltip=["hall_name", "status", "seats"]))
        o1.altair_chart(bars, width="stretch")
        o2.dataframe(occ[["hall_name", "capacity", "occupied", "occupancy_pct"]], hide_index=True,
                     width="stretch", column_config={
                         "hall_name": "Hall", "capacity": "Capacity", "occupied": "Occupied",
                         "occupancy_pct": st.column_config.ProgressColumn(
                             "Occupancy", format="%.0f%%", min_value=0, max_value=100)})
        clashes = db.same_branch_neighbours(seating)
        (st.success if clashes == 0 else st.info)(
            f"Same-branch neighbours (side-by-side or front-to-back): {clashes}")

        st.subheader("Seating chart")
        hall_pick = st.selectbox("Hall", occ["hall_name"], key="chart_hall")
        h = occ.set_index("hall_name").loc[hall_pick]
        n_rows, n_cols = int(h["rows"]), int(h["columns"])
        grid = pd.DataFrame([(r, c) for r in range(1, n_rows + 1)
                             for c in range(1, n_cols + 1)], columns=["row_no", "column_no"])
        grid = grid.merge(seating[seating["hall_name"] == hall_pick], how="left",
                          on=["row_no", "column_no"])
        grid["branch"] = grid["branch"].fillna("Empty")
        grid["label"] = grid["usn"].fillna("—")
        base = alt.Chart(grid).encode(
            x=alt.X("column_no:O", title="Column", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("row_no:O", title="Row (1 = front)"))
        heat = base.mark_rect(stroke="white", strokeWidth=3, cornerRadius=4).encode(
            color=alt.Color("branch:N", title="Branch"),
            tooltip=["usn", "name", "branch", "row_no", "column_no"])
        text = base.mark_text(fontSize=11, color="white", fontWeight="bold").encode(text="label:N")
        st.altair_chart((heat + text).properties(height=max(220, 48 * n_rows)),
                        width="stretch")
        st.caption("Front of the hall (invigilator desk) is at Row 1.")

        # ---------- Enhancement: export the seating plan ----------
        st.subheader("Export seating plan")
        e1, e2 = st.columns(2)
        export = seating[["exam_date", "hall_name", "row_no", "column_no", "usn", "name",
                          "branch", "semester"]]
        e1.download_button("⬇️ Download seating plan (CSV)", export.to_csv(index=False),
                           file_name=f"seating_plan_{d}.csv", mime="text/csv", width="stretch")
        e2.download_button("🖨️ Download hall door notices (printable)",
                           db.hall_notice_html(seating, d),
                           file_name=f"hall_notices_{d}.html", mime="text/html", width="stretch")
        st.caption("Open the notices file in a browser and press Ctrl+P: one page per hall, "
                   "sorted by USN, ready to pin on each hall door.")
