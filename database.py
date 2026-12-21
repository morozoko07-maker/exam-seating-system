"""SQLite data layer for the Exam Hall Seating Arrangement System (exam_seating.db)."""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent / "exam_seating.db"

BRANCHES = ["CSE", "ISE", "ECE", "EEE", "ME", "CV", "AIML", "CSDS"]
USN_PATTERN = re.compile(r"^[1-4][A-Z]{2}\d{2}[A-Z]{2,4}\d{3}$")  # e.g. 1BY25CS064


def get_connection(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS halls (
                hall_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                hall_name TEXT    NOT NULL UNIQUE,
                "rows"    INTEGER NOT NULL CHECK ("rows" > 0),
                "columns" INTEGER NOT NULL CHECK ("columns" > 0),
                capacity  INTEGER NOT NULL CHECK (capacity > 0)
            );
            CREATE TABLE IF NOT EXISTS students (
                student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                usn        TEXT    NOT NULL UNIQUE,
                name       TEXT    NOT NULL,
                branch     TEXT    NOT NULL,
                semester   INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8)
            );
            CREATE TABLE IF NOT EXISTS seating (
                seating_id INTEGER PRIMARY KEY AUTOINCREMENT,
                hall_id    INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE CASCADE,
                student_id INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
                exam_date  TEXT    NOT NULL,
                row_no     INTEGER NOT NULL,
                column_no  INTEGER NOT NULL,
                -- Feature 4: a seat can never be assigned twice on the same date,
                -- and a student can only have one seat per exam date.
                UNIQUE (hall_id, exam_date, row_no, column_no),
                UNIQUE (student_id, exam_date)
            );
            """
        )


# ---------------------------------------------------------------- halls
def add_hall(hall_name, rows, columns, db_path=DB_PATH):
    hall_name = (hall_name or "").strip()
    if not hall_name:
        raise ValueError("Hall name cannot be empty.")
    rows, columns = int(rows), int(columns)
    if not (1 <= rows <= 50 and 1 <= columns <= 50):
        raise ValueError("Rows and columns must each be between 1 and 50.")
    try:
        with closing(get_connection(db_path)) as conn, conn:
            cur = conn.execute(
                'INSERT INTO halls (hall_name, "rows", "columns", capacity) VALUES (?, ?, ?, ?)',
                (hall_name, rows, columns, rows * columns),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError(f"A hall named '{hall_name}' already exists.") from None


def get_halls(db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn:
        return pd.read_sql_query('SELECT * FROM halls ORDER BY hall_name', conn)


def delete_hall(hall_id, db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM halls WHERE hall_id = ?", (int(hall_id),))


# ---------------------------------------------------------------- students
def validate_student(usn, name, branch, semester):
    errors = []
    usn = (usn or "").strip().upper()
    if not USN_PATTERN.match(usn):
        errors.append("USN must look like 1BY25CS064.")
    if not (name or "").strip():
        errors.append("Name cannot be empty.")
    if branch not in BRANCHES:
        errors.append("Invalid branch.")
    try:
        if not 1 <= int(semester) <= 8:
            errors.append("Semester must be between 1 and 8.")
    except (TypeError, ValueError):
        errors.append("Semester must be a number.")
    return errors


def add_student(usn, name, branch, semester, db_path=DB_PATH):
    errors = validate_student(usn, name, branch, semester)
    if errors:
        raise ValueError(" ".join(errors))
    usn = usn.strip().upper()
    try:
        with closing(get_connection(db_path)) as conn, conn:
            cur = conn.execute(
                "INSERT INTO students (usn, name, branch, semester) VALUES (?, ?, ?, ?)",
                (usn, name.strip().title(), branch, int(semester)),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError(f"Student with USN {usn} already exists.") from None


def import_students(df, db_path=DB_PATH):
    """Bulk add from a DataFrame with columns usn, name, branch, semester.
    Returns (added_count, list_of_error_strings)."""
    added, errors = 0, []
    cols = {c.lower().strip(): c for c in df.columns}
    missing = {"usn", "name", "branch", "semester"} - cols.keys()
    if missing:
        return 0, [f"Missing column(s): {', '.join(sorted(missing))}"]
    for i, r in df.iterrows():
        try:
            add_student(str(r[cols["usn"]]), str(r[cols["name"]]),
                        str(r[cols["branch"]]).strip().upper(), r[cols["semester"]], db_path)
            added += 1
        except ValueError as e:
            errors.append(f"Row {i + 2}: {e}")
    return added, errors


def get_students(db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn:
        return pd.read_sql_query("SELECT * FROM students ORDER BY usn", conn)


def delete_student(student_id, db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM students WHERE student_id = ?", (int(student_id),))


# ---------------------------------------------------------------- seating
def _pick_branch(queues, avoid):
    """Choose the branch with the most waiting students that is not in `avoid`;
    fall back to the largest branch if every branch clashes."""
    ranked = sorted((b for b in queues if queues[b]), key=lambda b: -len(queues[b]))
    for b in ranked:
        if b not in avoid:
            return b
    return ranked[0] if ranked else None


def allocate_seats(exam_date, db_path=DB_PATH):
    """Feature 3: allocate every not-yet-seated student a free seat for the date.

    Students of the same branch are spread apart so neighbours write
    different papers. Returns (allocated_count, unseated_count)."""
    if isinstance(exam_date, date):
        exam_date = exam_date.isoformat()
    with closing(get_connection(db_path)) as conn, conn:
        conn.row_factory = sqlite3.Row
        pending = conn.execute(
            """SELECT student_id, usn, branch FROM students
               WHERE student_id NOT IN (SELECT student_id FROM seating WHERE exam_date = ?)
               ORDER BY usn""", (exam_date,)).fetchall()
        taken = {(r["hall_id"], r["row_no"], r["column_no"]) for r in conn.execute(
            "SELECT hall_id, row_no, column_no FROM seating WHERE exam_date = ?", (exam_date,))}
        free = [(h["hall_id"], r, c)
                for h in conn.execute('SELECT hall_id, "rows", "columns" FROM halls ORDER BY hall_name')
                for r in range(1, h["rows"] + 1)
                for c in range(1, h["columns"] + 1)
                if (h["hall_id"], r, c) not in taken]
        branch_of = {sid: b for sid, b in conn.execute(
            "SELECT se.hall_id || ':' || row_no || ':' || column_no, st.branch "
            "FROM seating se JOIN students st USING (student_id) WHERE exam_date = ?",
            (exam_date,))}
        queues = defaultdict(list)
        for s in pending:
            queues[s["branch"]].append(s["student_id"])
        rows = []
        for hall_id, r, c in free:
            neighbours = {branch_of.get(f"{hall_id}:{r + dr}:{c + dc}")
                          for dr, dc in ((0, -1), (0, 1), (-1, 0), (1, 0))}
            b = _pick_branch(queues, neighbours)
            if b is None:
                break
            branch_of[f"{hall_id}:{r}:{c}"] = b
            rows.append((hall_id, queues[b].pop(0), exam_date, r, c))
        conn.executemany(
            "INSERT INTO seating (hall_id, student_id, exam_date, row_no, column_no) VALUES (?,?,?,?,?)",
            rows)
    return len(rows), len(pending) - len(rows)


def assign_seat(student_id, hall_id, exam_date, row_no, column_no, db_path=DB_PATH):
    """Manually seat one student. Raises ValueError if the seat or student is already taken."""
    if isinstance(exam_date, date):
        exam_date = exam_date.isoformat()
    with closing(get_connection(db_path)) as conn, conn:
        hall = conn.execute('SELECT "rows", "columns" FROM halls WHERE hall_id = ?', (hall_id,)).fetchone()
        if not hall:
            raise ValueError("Hall not found.")
        if not (1 <= row_no <= hall[0] and 1 <= column_no <= hall[1]):
            raise ValueError(f"Seat must be within {hall[0]} rows × {hall[1]} columns.")
        try:
            conn.execute(
                "INSERT INTO seating (hall_id, student_id, exam_date, row_no, column_no) VALUES (?,?,?,?,?)",
                (int(hall_id), int(student_id), exam_date, int(row_no), int(column_no)))
        except sqlite3.IntegrityError:
            raise ValueError("That seat is already assigned, or the student already has a seat "
                             "on this date.") from None


def clear_allocation(exam_date, db_path=DB_PATH):
    if isinstance(exam_date, date):
        exam_date = exam_date.isoformat()
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM seating WHERE exam_date = ?", (exam_date,))


def get_exam_dates(db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT exam_date FROM seating ORDER BY exam_date DESC")]


def get_seating(exam_date=None, db_path=DB_PATH):
    query = """SELECT se.seating_id, se.exam_date, h.hall_id, h.hall_name, se.row_no, se.column_no,
                      st.student_id, st.usn, st.name, st.branch, st.semester
               FROM seating se JOIN halls h USING (hall_id) JOIN students st USING (student_id)"""
    params = []
    if exam_date:
        query += " WHERE se.exam_date = ?"
        params.append(exam_date.isoformat() if isinstance(exam_date, date) else exam_date)
    query += " ORDER BY se.exam_date, h.hall_name, se.row_no, se.column_no"
    with closing(get_connection(db_path)) as conn:
        df = pd.read_sql_query(query, conn, params=params)
    df["seat"] = "R" + df["row_no"].astype(str) + "-C" + df["column_no"].astype(str)
    return df


def search_student(term, db_path=DB_PATH):
    """Feature 5: find a student's hall and seat by USN or (part of) name."""
    term = (term or "").strip()
    if not term:
        return get_seating(db_path=db_path).iloc[0:0]
    df = get_seating(db_path=db_path)
    mask = (df["usn"].str.upper() == term.upper()) | df["name"].str.contains(term, case=False, regex=False)
    return df[mask]


def occupancy(exam_date, db_path=DB_PATH):
    """Hall-wise occupancy for a date."""
    halls = get_halls(db_path)
    seated = get_seating(exam_date, db_path).groupby("hall_id").size()
    halls["occupied"] = halls["hall_id"].map(seated).fillna(0).astype(int)
    halls["vacant"] = halls["capacity"] - halls["occupied"]
    halls["occupancy_pct"] = (halls["occupied"] / halls["capacity"] * 100).round(1)
    return halls


def same_branch_neighbours(seating_df):
    """Count horizontally/vertically adjacent seat pairs where both students share a branch."""
    seat = {(r.hall_id, r.row_no, r.column_no): r.branch for r in seating_df.itertuples()}
    return sum(1 for (h, r, c), b in seat.items()
               for nb in ((h, r, c + 1), (h, r + 1, c)) if seat.get(nb) == b)


def hall_notice_html(seating_df, exam_date):
    """Printable per-hall notice (one page per hall) listing every student's seat,
    for pinning on the hall door."""
    from html import escape
    pages = []
    for hall, g in seating_df.groupby("hall_name", sort=True):
        g = g.sort_values("usn")
        rows = "".join(
            f"<tr><td>{escape(r.usn)}</td><td>{escape(r.name)}</td><td>{escape(r.branch)}</td>"
            f"<td>Row {r.row_no}</td><td>Col {r.column_no}</td></tr>" for r in g.itertuples())
        pages.append(
            f"<section><h1>Hall {escape(hall)}</h1><p>Exam date: <b>{escape(str(exam_date))}</b> · "
            f"{len(g)} students · USN {escape(g['usn'].iloc[0])} – {escape(g['usn'].iloc[-1])}</p>"
            f"<table><tr><th>USN</th><th>Name</th><th>Branch</th><th>Row</th><th>Column</th></tr>"
            f"{rows}</table></section>")
    css = ("body{font-family:Arial,sans-serif;margin:24px}h1{margin:0 0 4px}"
           "table{border-collapse:collapse;width:100%;margin-top:10px}"
           "td,th{border:1px solid #999;padding:6px 8px;text-align:left}th{background:#1f3864;color:#fff}"
           "section{page-break-after:always}")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Seating {exam_date}</title>"
            f"<style>{css}</style></head><body>{''.join(pages)}</body></html>")
