# Windows Setup Guide

Step-by-step instructions to get this project into **your own GitHub account** and running on a
Windows PC. Copy each command exactly as shown.

---

## 1. Install the tools (one time only)

| Tool | Download | Important during install |
|---|---|---|
| **Python 3.11 or newer** | https://www.python.org/downloads/ | ✅ Tick **"Add python.exe to PATH"** on the first screen |
| **Git** | https://git-scm.com/download/win | Keep all the default options |
| **VS Code** | https://code.visualstudio.com/ | Install the **Python** extension once it opens |

Check that they work. Open **Command Prompt** (press `Win`, type `cmd`, press Enter):

```bat
python --version
git --version
```

Both should print a version number. If `python` opens the Microsoft Store instead, see
[Troubleshooting](#7-troubleshooting).

Tell Git who you are (use the email on your GitHub account):

```bat
git config --global user.name "Ayush B K"
git config --global user.email "your-github-email@example.com"
```

---

## 2. Copy the repository into your own GitHub account

1. Sign in to GitHub and open **https://github.com/new/import**
2. **Your old repository's clone URL:** paste the repository link you were sent
3. **Repository name:** `exam-seating-system`
4. Choose **Public** (so the URL can be submitted), then click **Begin import**
5. Wait for the "Import complete" message. Both branches come across:
   `main` and `feature/seating-plan-export`

Your repository URL is now `https://github.com/<your-username>/exam-seating-system`.
**This is the URL you submit.**

> Prefer the command line? Instead of the importer:
> create an **empty** repo named `exam-seating-system` on GitHub (no README), then
> ```bat
> git clone --bare <link-you-were-sent> temp-repo
> cd temp-repo
> git push --mirror https://github.com/<your-username>/exam-seating-system.git
> cd ..
> rmdir /s /q temp-repo
> ```

---

## 3. Download your copy to your PC

```bat
cd %USERPROFILE%\Documents
git clone https://github.com/<your-username>/exam-seating-system.git
cd exam-seating-system
code .
```

`code .` opens the folder in VS Code. Use **Terminal → New Terminal** in VS Code for the
remaining steps; it opens already inside the project folder.

---

## 4. Create the virtual environment and install packages

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

After `activate`, the prompt starts with `(.venv)`. Run `.venv\Scripts\activate` again
whenever you open a new terminal.

> In **PowerShell**, if activation is blocked with *"running scripts is disabled"*, run this once,
> then activate again:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

## 5. Run the app

```bat
streamlit run app.py
```

Your browser opens **http://localhost:8501**. If Streamlit asks for an email, just press Enter.
Press `Ctrl + C` in the terminal to stop the app.

**Quick demo:**
1. **Halls** tab → add `BSN 308` (5 rows × 6 columns) and `BSN 309` (4 rows × 5 columns)
2. **Students** tab → *Bulk import* → choose `sample_students.csv` → **Import CSV**
3. **Allocate Seats** tab → pick a date → **Allocate seats**
4. **Search Student** tab → type `1BY25CS064`
5. **Seating Chart & Occupancy** tab → see the colour-coded hall layout

The database file `exam_seating.db` is created automatically in the project folder.

---

## 6. See the feature branch (Git work for the assignment)

```bat
git branch -a
git switch feature/seating-plan-export
streamlit run app.py
```

The feature branch adds the **seating plan export** (CSV download and printable hall notices).
Switch back with `git switch main`.

If you change something and want to save it to GitHub:

```bat
git add .
git commit -m "Describe what you changed"
git push
```

---

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| `python` opens the Microsoft Store or "not recognized" | Reinstall Python with **Add to PATH** ticked, or use `py` instead of `python` (e.g. `py -m venv .venv`). Also turn off *Settings → Apps → Advanced app settings → App execution aliases → python.exe* |
| `streamlit` is "not recognized" | The venv isn't active: run `.venv\Scripts\activate` first, or use `python -m streamlit run app.py` |
| PowerShell: "running scripts is disabled" | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again |
| `pip install` fails building pandas/pyarrow | Your Python is too new or too old for prebuilt packages. Install Python **3.12** and recreate the venv: `rmdir /s /q .venv` then step 4 |
| Port 8501 already in use | `streamlit run app.py --server.port 8502` |
| `git push` asks for a password | GitHub doesn't accept passwords. Sign in through the browser window that pops up (Git Credential Manager), or install GitHub Desktop and sign in there once |
| Want to start over with empty data | Stop the app and delete `exam_seating.db` |
