"""SQLite data layer for the Exam Hall Seating Arrangement System (exam_seating.db)."""

import json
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
            -- Extra tables for real exam-cell needs. The three tables above stay
            -- exactly as the problem statement specifies.
            CREATE TABLE IF NOT EXISTS hall_layout (
                hall_id    INTEGER PRIMARY KEY REFERENCES halls(hall_id) ON DELETE CASCADE,
                bench_size INTEGER NOT NULL DEFAULT 1 CHECK (bench_size BETWEEN 1 AND 3),
                blocked    TEXT    NOT NULL DEFAULT '[]',   -- JSON list of [row, column]
                floor      TEXT    NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS student_flags (
                student_id INTEGER PRIMARY KEY REFERENCES students(student_id) ON DELETE CASCADE,
                eligible   INTEGER NOT NULL DEFAULT 1,      -- 0 = detained / debarred
                front_row  INTEGER NOT NULL DEFAULT 0,      -- needs an accessible front seat
                note       TEXT    NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS attendance (
                seating_id INTEGER PRIMARY KEY REFERENCES seating(seating_id) ON DELETE CASCADE,
                status     TEXT NOT NULL CHECK (status IN ('Present', 'Absent', 'Malpractice')),
                booklet    TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS invigilation (
                hall_id   INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE CASCADE,
                exam_date TEXT    NOT NULL,
                name      TEXT    NOT NULL,
                PRIMARY KEY (hall_id, exam_date, name)
            );
            """
        )


# ---------------------------------------------------------------- halls
BENCH_TYPES = {1: "Single-seat benches", 2: "Double-seat benches", 3: "Three-seat benches"}


def _clean_blocked(blocked, rows, columns):
    return sorted({(int(r), int(c)) for r, c in (blocked or ()) if 1 <= int(r) <= rows and 1 <= int(c) <= columns})


def add_hall(hall_name, rows, columns, bench_size=1, blocked=(), floor="", db_path=DB_PATH):
    """Add a hall. `columns` counts seats across a row (benches per row × seats per bench).
    `blocked` lists (row, column) seats that can't be used: broken benches, pillars, a gap."""
    hall_name = (hall_name or "").strip()
    if not hall_name:
        raise ValueError("Hall name cannot be empty.")
    rows, columns, bench_size = int(rows), int(columns), int(bench_size)
    if not (1 <= rows <= 50 and 1 <= columns <= 50):
        raise ValueError("Rows and columns must each be between 1 and 50.")
    if bench_size not in BENCH_TYPES:
        raise ValueError("Bench size must be 1, 2 or 3 seats.")
    if columns % bench_size:
        raise ValueError(f"Seats across ({columns}) must be a multiple of the bench size ({bench_size}).")
    blocked = _clean_blocked(blocked, rows, columns)
    capacity = rows * columns - len(blocked)
    if capacity <= 0:
        raise ValueError("At least one seat must be usable.")
    try:
        with closing(get_connection(db_path)) as conn, conn:
            cur = conn.execute(
                'INSERT INTO halls (hall_name, "rows", "columns", capacity) VALUES (?, ?, ?, ?)',
                (hall_name, rows, columns, capacity),
            )
            conn.execute("INSERT INTO hall_layout (hall_id, bench_size, blocked, floor) VALUES (?, ?, ?, ?)",
                         (cur.lastrowid, bench_size, json.dumps(blocked), (floor or "").strip()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError(f"A hall named '{hall_name}' already exists.") from None


def set_blocked(hall_id, blocked, db_path=DB_PATH):
    """Change which seats are unusable. Returns seats now blocked that already
    have students allocated on some date (they keep their seat until reallocated)."""
    with closing(get_connection(db_path)) as conn, conn:
        h = conn.execute('SELECT "rows", "columns" FROM halls WHERE hall_id = ?', (int(hall_id),)).fetchone()
        if not h:
            raise ValueError("Hall not found.")
        blocked = _clean_blocked(blocked, *h)
        if h[0] * h[1] - len(blocked) <= 0:
            raise ValueError("At least one seat must be usable.")
        conn.execute("INSERT INTO hall_layout (hall_id, blocked) VALUES (?, ?) "
                     "ON CONFLICT(hall_id) DO UPDATE SET blocked = excluded.blocked",
                     (int(hall_id), json.dumps(blocked)))
        conn.execute("UPDATE halls SET capacity = ? WHERE hall_id = ?", (h[0] * h[1] - len(blocked), int(hall_id)))
        taken = {(r, c) for r, c in conn.execute(
            "SELECT row_no, column_no FROM seating WHERE hall_id = ?", (int(hall_id),))}
    return sorted(taken & set(blocked))


def get_halls(db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn:
        df = pd.read_sql_query(
            """SELECT h.*, COALESCE(l.bench_size, 1) AS bench_size, COALESCE(l.blocked, '[]') AS blocked,
                      COALESCE(l.floor, '') AS floor
               FROM halls h LEFT JOIN hall_layout l USING (hall_id) ORDER BY h.hall_name""", conn)
    df["blocked"] = df["blocked"].map(lambda b: {tuple(x) for x in json.loads(b)})
    df["layout"] = df["bench_size"].map(BENCH_TYPES)
    return df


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
        return pd.read_sql_query(
            """SELECT s.*, COALESCE(f.eligible, 1) AS eligible, COALESCE(f.front_row, 0) AS front_row,
                      COALESCE(f.note, '') AS note
               FROM students s LEFT JOIN student_flags f USING (student_id) ORDER BY s.usn""", conn)


def set_student_flags(student_id, eligible=True, front_row=False, note="", db_path=DB_PATH):
    """Eligible = may write the exam (not detained/debarred). Front row = needs an
    accessible seat near the door/front (injury, scribe, medical)."""
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("""INSERT INTO student_flags (student_id, eligible, front_row, note) VALUES (?,?,?,?)
                        ON CONFLICT(student_id) DO UPDATE SET eligible = excluded.eligible,
                        front_row = excluded.front_row, note = excluded.note""",
                     (int(student_id), int(bool(eligible)), int(bool(front_row)), (note or "").strip()))


def delete_student(student_id, db_path=DB_PATH):
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM students WHERE student_id = ?", (int(student_id),))


# ---------------------------------------------------------------- seating
SPREAD_KEYS = {
    "branch": lambda s: s["branch"],
    "semester": lambda s: f"Sem {s['semester']}",
    "branch and semester": lambda s: f"{s['branch']} S{s['semester']}",
}


def neighbours(r, c, bench_size):
    """Seats whose students could see each other's paper: bench-mates and the
    seats directly in front and behind. On single-seat benches, left and right too."""
    if bench_size == 1:
        return [(r, c - 1), (r, c + 1), (r - 1, c), (r + 1, c)]
    first = (c - 1) // bench_size * bench_size + 1
    mates = [(r, x) for x in range(first, first + bench_size) if x != c]
    return mates + [(r - 1, c), (r + 1, c)]


def _pick_group(queues, avoid):
    """The group with the most students still waiting that isn't in `avoid`;
    the largest group if every group clashes."""
    ranked = sorted((g for g in queues if queues[g]), key=lambda g: -len(queues[g]))
    for g in ranked:
        if g not in avoid:
            return g
    return ranked[0] if ranked else None


def allocate_seats(exam_date, hall_ids=None, one_per_bench=False, spread_by="branch",
                   strategy="sequential", semesters=None, db_path=DB_PATH):
    """Feature 3: seat every eligible, not-yet-seated student for an exam date.

    hall_ids       halls to use, in fill order (default: all, by name)
    one_per_bench  on 2- or 3-seat benches seat one student per bench, staggered
                   row to row, for stricter exams
    spread_by      'branch', 'semester' or 'branch and semester': neighbours
                   should differ in this (a stand-in for "writing a different paper")
    strategy       'sequential' fills halls one after another; 'balanced' spreads
                   students evenly across all chosen halls
    semesters      only seat students of these semesters (default: everyone)

    Students flagged front_row are seated first, nearest the front.
    Returns (allocated, unseated, ineligible)."""
    if isinstance(exam_date, date):
        exam_date = exam_date.isoformat()
    key = SPREAD_KEYS[spread_by]
    halls = get_halls(db_path)
    if hall_ids:
        rank = {int(h): i for i, h in enumerate(hall_ids)}
        halls = halls[halls["hall_id"].isin(rank)].assign(_r=lambda d: d["hall_id"].map(rank)).sort_values("_r")
    bench = dict(zip(halls["hall_id"], halls["bench_size"]))
    students = get_students(db_path)
    if semesters:
        students = students[students["semester"].isin([int(x) for x in semesters])]
    seating = get_seating(exam_date, db_path)
    seated_ids = set(seating["student_id"])
    ineligible = int(((students["eligible"] == 0) & ~students["student_id"].isin(seated_ids)).sum())
    pending = students[(students["eligible"] == 1) & ~students["student_id"].isin(seated_ids)]
    pending = [dict(r) for _, r in pending.iterrows()]

    taken = {(r.hall_id, r.row_no, r.column_no) for r in seating.itertuples()}
    group_at = {(r.hall_id, r.row_no, r.column_no): key(r._asdict()) for r in seating.itertuples()}
    free = []
    for h_rank, h in enumerate(halls.itertuples()):
        b = int(h.bench_size)
        for r in range(1, int(h.rows) + 1):
            for c in range(1, int(h.columns) + 1):
                if (r, c) in h.blocked or (h.hall_id, r, c) in taken:
                    continue
                if one_per_bench and b > 1 and (c - 1) % b != (r - 1) % b:
                    continue
                free.append((h_rank, h.hall_id, r, c))
    order = (lambda x: (x[0], x[2], x[3])) if strategy == "sequential" else (lambda x: (x[2], x[3], x[0]))
    free.sort(key=order)

    def clashes(hall_id, r, c):
        return {group_at.get((hall_id, rr, cc)) for rr, cc in neighbours(r, c, bench[hall_id])}

    out, used = [], set()
    # 1) students who need a front seat get the front-most suitable seats
    for s in [p for p in pending if p["front_row"]]:
        front = sorted((f for f in free if f not in used), key=lambda f: (f[2], f[0], f[3]))
        if not front:
            break
        pick = next((f for f in front if key(s) not in clashes(*f[1:])), front[0])
        used.add(pick)
        group_at[pick[1:]] = key(s)
        out.append((pick[1], s["student_id"], exam_date, pick[2], pick[3]))
    # 2) everyone else, seat by seat, keeping groups apart
    queues = defaultdict(list)
    for s in pending:
        if not s["front_row"]:
            queues[key(s)].append(s)
    for f in free:
        if f in used:
            continue
        g = _pick_group(queues, clashes(*f[1:]))
        if g is None:
            break
        s = queues[g].pop(0)
        group_at[f[1:]] = g
        out.append((f[1], s["student_id"], exam_date, f[2], f[3]))
    with closing(get_connection(db_path)) as conn, conn:
        conn.executemany(
            "INSERT INTO seating (hall_id, student_id, exam_date, row_no, column_no) VALUES (?,?,?,?,?)", out)
    return len(out), len(pending) - len(out), ineligible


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
        lay = conn.execute("SELECT blocked FROM hall_layout WHERE hall_id = ?", (hall_id,)).fetchone()
        if lay and [int(row_no), int(column_no)] in json.loads(lay[0]):
            raise ValueError("That seat is marked as unusable in this hall.")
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


def unseat(hall_id, seats, db_path=DB_PATH):
    """Free the given (row, column) seats in a hall on every date, e.g. after a bench
    breaks. Returns the exam dates affected so they can be re-allocated."""
    with closing(get_connection(db_path)) as conn, conn:
        dates = set()
        for r, c in seats:
            dates |= {d for (d,) in conn.execute(
                "SELECT exam_date FROM seating WHERE hall_id=? AND row_no=? AND column_no=?", (int(hall_id), r, c))}
            conn.execute("DELETE FROM seating WHERE hall_id=? AND row_no=? AND column_no=?", (int(hall_id), r, c))
    return sorted(dates)


def swap_seats(exam_date, usn_a, usn_b, db_path=DB_PATH):
    """Swap two students' seats on a date (e.g. a request to sit near the door)."""
    exam_date = exam_date.isoformat() if isinstance(exam_date, date) else exam_date
    if (usn_a or "").strip().upper() == (usn_b or "").strip().upper():
        raise ValueError("Pick two different students.")
    with closing(get_connection(db_path)) as conn, conn:
        rows = {u: conn.execute(
            """SELECT se.seating_id, hall_id, row_no, column_no FROM seating se JOIN students st USING (student_id)
               WHERE st.usn = ? AND exam_date = ?""", (u.strip().upper(), exam_date)).fetchone()
            for u in (usn_a, usn_b)}
        missing = [u for u, r in rows.items() if r is None]
        if missing:
            raise ValueError(f"No seat on {exam_date} for {', '.join(missing)}.")
        (ia, *sa), (ib, *sb) = rows.values()
        if ia == ib:
            raise ValueError("Pick two different students.")
        conn.execute("UPDATE seating SET row_no = -1 WHERE seating_id = ?", (ia,))
        conn.execute("UPDATE seating SET hall_id=?, row_no=?, column_no=? WHERE seating_id=?", (*sa, ib))
        conn.execute("UPDATE seating SET hall_id=?, row_no=?, column_no=? WHERE seating_id=?", (*sb, ia))


def same_branch_neighbours(seating_df, halls_df=None, spread_by="branch"):
    """Count neighbouring pairs (bench-mates, front/back, and left/right on single
    benches) that share the spread key."""
    key = SPREAD_KEYS[spread_by]
    bench = dict(zip(halls_df["hall_id"], halls_df["bench_size"])) if halls_df is not None else {}
    seat = {(r.hall_id, r.row_no, r.column_no): key(r._asdict()) for r in seating_df.itertuples()}
    pairs = set()
    for (h, r, c), g in seat.items():
        for nb in neighbours(r, c, bench.get(h, 1)):
            if seat.get((h, *nb)) == g:
                pairs.add(frozenset({(h, r, c), (h, *nb)}))
    return len(pairs)


# ---------------------------------------------------------------- exam day
def set_invigilators(hall_id, exam_date, names, db_path=DB_PATH):
    exam_date = exam_date.isoformat() if isinstance(exam_date, date) else exam_date
    names = [n.strip() for n in names if n and n.strip()]
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM invigilation WHERE hall_id = ? AND exam_date = ?", (int(hall_id), exam_date))
        conn.executemany("INSERT OR IGNORE INTO invigilation VALUES (?, ?, ?)",
                         [(int(hall_id), exam_date, n) for n in names])


def get_invigilators(exam_date, db_path=DB_PATH):
    exam_date = exam_date.isoformat() if isinstance(exam_date, date) else exam_date
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT hall_id, name FROM invigilation WHERE exam_date = ? ORDER BY name",
                            (exam_date,)).fetchall()
    out = defaultdict(list)
    for h, n in rows:
        out[h].append(n)
    return dict(out)


def get_attendance(exam_date, db_path=DB_PATH):
    """Seating for a date with attendance; unmarked students count as Present."""
    df = get_seating(exam_date, db_path)
    with closing(get_connection(db_path)) as conn:
        att = pd.read_sql_query("SELECT seating_id, status, booklet FROM attendance", conn)
    df = df.merge(att, on="seating_id", how="left")
    df["status"] = df["status"].fillna("Present")
    df["booklet"] = df["booklet"].fillna("")
    return df


def save_attendance(rows, db_path=DB_PATH):
    """rows: iterable of (seating_id, status, booklet)."""
    rows = [(int(i), s, (b or "").strip()) for i, s, b in rows]
    bad = [s for _, s, _ in rows if s not in ("Present", "Absent", "Malpractice")]
    if bad:
        raise ValueError(f"Unknown status: {bad[0]}")
    with closing(get_connection(db_path)) as conn, conn:
        conn.executemany("""INSERT INTO attendance (seating_id, status, booklet) VALUES (?,?,?)
                            ON CONFLICT(seating_id) DO UPDATE SET status = excluded.status,
                            booklet = excluded.booklet""", rows)


def attendance_sheet_html(seating_df, exam_date, invigilators=None):
    """Printable attendance sheet, one page per hall, with signature and booklet columns."""
    from html import escape
    invigilators = invigilators or {}
    pages = []
    for (hall_id, hall), g in seating_df.groupby(["hall_id", "hall_name"], sort=True):
        g = g.sort_values("usn")
        rows = "".join(
            f"<tr><td>{i}</td><td>{escape(r.usn)}</td><td>{escape(r.name)}</td><td>{escape(r.branch)}</td>"
            f"<td>R{r.row_no}-C{r.column_no}</td><td></td><td></td></tr>"
            for i, r in enumerate(g.itertuples(), 1))
        inv = ", ".join(escape(n) for n in invigilators.get(hall_id, [])) or "&nbsp;"
        pages.append(
            f"<section><h1>Attendance · {escape(hall)}</h1>"
            f"<p>Exam date: <b>{escape(str(exam_date))}</b> · Students: <b>{len(g)}</b> · "
            f"Invigilator(s): {inv}</p>"
            f"<table><tr><th>#</th><th>USN</th><th>Name</th><th>Branch</th><th>Seat</th>"
            f"<th>Booklet no.</th><th>Signature</th></tr>{rows}</table>"
            f"<p class='f'>Present: ______ &nbsp; Absent: ______ &nbsp; Invigilator signature: ____________________</p>"
            f"</section>")
    css = ("body{font-family:'JetBrains Mono',ui-monospace,monospace;margin:24px;font-size:12px}"
           "h1{font-size:18px;margin:0 0 4px}table{border-collapse:collapse;width:100%;margin-top:10px}"
           "td,th{border:1px solid #444;padding:6px 8px;text-align:left}td:nth-child(7){width:22%}"
           "section{page-break-after:always}.f{margin-top:18px}")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Attendance {exam_date}</title>"
            f"<style>{css}</style></head><body>{''.join(pages)}</body></html>")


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
    css = ("body{font-family:'JetBrains Mono',ui-monospace,monospace;margin:24px;font-size:12px}"
           "h1{margin:0 0 4px;font-size:20px}table{border-collapse:collapse;width:100%;margin-top:10px}"
           "td,th{border:1px solid #444;padding:6px 8px;text-align:left}th{background:#111;color:#fff}"
           "section{page-break-after:always}")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Seating {exam_date}</title>"
            f"<style>{css}</style></head><body>{''.join(pages)}</body></html>")
