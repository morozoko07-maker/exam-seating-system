# Exam Hall Seating Arrangement System

AI-assisted Skill Lab assessment (1BCSK307 – AI Assisted Software Development).

Exam cells spend hours allocating students to halls and benches. This Streamlit + SQLite app does it
automatically: it never double-books a seat, and it keeps students of the same branch apart so
neighbours (side-by-side **and** front-to-back) write different papers.

## Tech stack
Python · Streamlit · SQLite · Python virtual environment · VS Code · Git & GitHub

## Database: `exam_seating.db`
Created automatically the first time the app runs.

| Table | Columns |
|---|---|
| `halls` | hall_id, hall_name, rows, columns, capacity |
| `students` | student_id, usn, name, branch, semester |
| `seating` | seating_id, hall_id, student_id, exam_date, row_no, column_no |

`seating` has two UNIQUE constraints: `(hall_id, exam_date, row_no, column_no)` stops a seat being
assigned twice, and `(student_id, exam_date)` stops a student getting two seats on one day.

## Features
1. Add exam halls with capacity (capacity = rows × columns)
2. Add student records (single form, USN format validated, or bulk CSV import)
3. Allocate seats automatically for an exam date (branch-aware)
4. Prevent a seat being assigned twice (database constraints + checks on manual assignment)
5. Search a student's hall and seat number by USN or name
6. Hall-wise seating charts (colour-coded by branch) and occupancy

### Additional feature (branch `feature/seating-plan-export`)
- Download the full seating plan for an exam date as CSV
- Download printable hall door notices: one page per hall, sorted by USN, with each student's row and column

## Real exam-cell situations (branch `feature/exam-cell-toolkit`)

| Situation | What the app does |
|---|---|
| Halls have single, double or three-seat benches | Pick the bench type; set rows and benches per row; live preview |
| Odd seat counts, broken benches, pillars | Tick seats on a grid to mark them unusable; capacity updates |
| A bench breaks after seats are out | Block it; students on it are moved to free seats automatically |
| Strict exams | "One per bench" mode, staggered row to row |
| Different papers in one hall | Keep neighbours apart by branch, semester, or both |
| Some halls unavailable / only some semesters writing | Choose halls (in fill order) and semesters per exam |
| Spread students evenly | Sequential or balanced fill across halls |
| Detained / debarred students | Mark ineligible; never seated |
| Injury, scribe, medical needs | Front-row flag; seated nearest the board first |
| Seat change requests | Swap two students' seats |
| Exam day | Invigilators per hall, attendance (present / absent / malpractice), answer-booklet numbers |
| Paperwork | Printable attendance sheets and hall door notices, absentee CSV |
| "Where do I sit?" | Search gives hall, floor, row from the board, bench and seat, plus a highlighted plan |

Extra tables (`hall_layout`, `student_flags`, `attendance`, `invigilation`) sit beside the
three tables the problem statement asks for, which stay unchanged.

## Run it

### Windows (Command Prompt or PowerShell)
```bat
git clone <your-repo-url>
cd exam-seating-system
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Full step-by-step instructions, including fixes for common errors: [SETUP_WINDOWS.md](SETUP_WINDOWS.md)

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. To try it quickly, add one or two halls, then import
`sample_students.csv` from the Students tab and press **Allocate seats**.

## Project structure
```
app.py               Streamlit user interface
intro.html           Opening animation (benches unfold, seats fill in)
database.py          SQLite schema, validation, allocation logic
seatplan.py          Seat plan drawing (benches, aisles, blocked seats)
ui.py                Look and feel: white paper, serif headlines, monospace data
.streamlit/          Theme config
requirements.txt     Python dependencies
sample_students.csv  20 sample students for testing
```

## Workflow followed
1. Requirement analysis → 2. Database design → 3. Virtual environment →
4. Application generation (AI-assisted) → 5. Run & test → 6. Debug with AI →
7. Additional feature on a `feature/...` branch → 8. Commit & push to GitHub
