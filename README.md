# Quick Notes

A responsive single-page note-taking web app built with Python (Flask), SQLite/PostgreSQL, Bootstrap 5, and `fetch()` — ready for local evaluation and serverless deployment on Vercel.

**Live Demo:** https://quickk-notes.vercel.app/

![Screenshot](screenshot.png)

## Built with
- **Backend**: Python, Flask (`app.py`)
- **Database**: SQLite locally (`notes.db`), SQLite (`/tmp/notes.db`) or PostgreSQL (`DATABASE_URL` / `pg8000`) on Vercel
- **Frontend**: HTML5, Bootstrap 5, custom CSS, Vanilla JavaScript (`fetch`)

## Features
- Create and save notes without reloading the page
- Server-side validation (refuses invalid JSON, empty/whitespace-only notes, and notes over 1000 characters with HTTP `400`)
- Notes displayed newest first with local timezone timestamps, note count badge, and live character counter
- Delete individual notes directly from the UI (`DELETE /notes/<id>`)
- Persistent local storage across server restarts (`notes.db`), plus Vercel-ready deployment configuration (`vercel.json`)

## Run it on your computer
Requirements: Python 3.10 or newer.

Windows (PowerShell):
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

macOS / Linux:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:5000 in your browser. If port 5000 is already in use, set `PORT=5001` before starting `app.py` (for example, `$env:PORT=5001` in PowerShell or `PORT=5001 .venv/bin/python app.py` on macOS/Linux).

## Deploy on Vercel
Live URL: https://quickk-notes.vercel.app/

This repository includes [vercel.json](vercel.json), which routes requests to [app.py](app.py) as a Python Serverless Function (`https://quickk-notes.vercel.app` is also included in `ALLOWED_ORIGINS` in [app.py](app.py)):

1. Push this repository to GitHub.
2. Open [Vercel](https://vercel.com), click **Add New → Project**, and import the repository.
3. Keep the root directory as `./` and click **Deploy** (Vercel detects `app.py` and `requirements.txt` automatically).
4. You can also verify the deployed API with:
   ```bash
   python check_notes.py --base https://quickk-notes.vercel.app
   ```

> **Database persistence on Vercel:**
> - **Zero-config**: When no environment variables are set, the app detects `VERCEL=1` and stores SQLite data in `/tmp/notes.db` (ephemeral across cold starts because Vercel's deployment filesystem is read-only).
> - **Persistent cloud database (recommended for production)**: Set `DATABASE_URL` (or `POSTGRES_URL`) in Vercel **Project Settings → Environment Variables** to any PostgreSQL database (such as Neon or Supabase). The app automatically switches to PostgreSQL using `pg8000`.

## API
| Method | Path | What it does |
|---|---|---|
| GET | `/notes` | Returns all notes as JSON, newest first (`200 OK`) |
| POST | `/notes` | Saves a note from `{"text": "..."}` (`201 Created`) or returns `400` JSON error on invalid JSON, empty/whitespace-only text, or text over 1000 characters |
| DELETE | `/notes/<id>` | Deletes a note by ID (`200 OK`) or returns `404` if not found |
| GET | `/health` | Returns `{"ok": true, "storage": ..., "persistent": ...}` |

Timestamps are stored in UTC (`YYYY-MM-DD HH:MM:SS`) and converted to the browser's local time zone in `static/app.js`.

## How I tested it
Start the server, then run `python check_notes.py` in another terminal, restart the server, and run `python check_notes.py --after-restart`:

```text
PASS  GET /notes answers 200 with a JSON list
PASS  POST /notes with empty text is refused with 400
PASS  POST /notes with only spaces is refused with 400
PASS  POST /notes with no text field is refused with 400
PASS  POST /notes with a number instead of text is refused with 400
PASS  POST /notes with a body that is not JSON is refused with 400
PASS  POST /notes with text is accepted (200 or 201)
PASS  POST /notes replies 201 with the saved note (api_contract.md)
PASS  both new notes are in GET /notes
PASS  newest first: the second note comes before the first
PASS  every note has id, text and created_at

7 passed, 0 failed
```

After restarting the server:
```text
PASS  GET /notes answers 200 with a list
PASS  the note saved before the restart is still there

2 passed, 0 failed
```

## Project structure
```text
app.py            Flask server, SQLite/PostgreSQL persistence, and API routes
vercel.json       Vercel routing and serverless function configuration
requirements.txt  Python dependencies (Flask, pg8000)
check_notes.py    Automated API and restart-persistence checker
static/           Bootstrap 5 index.html, app.js, style.css
screenshot.png    Screenshot of the running app
README.md         Setup, Vercel deployment, API, and testing documentation
```

## What I learned
- Building a responsive Bootstrap 5 UI with `fetch()` that updates the DOM safely (`textContent`, `replaceChildren`) without page reloads.
- Handling read-only serverless filesystems on Vercel (`/tmp/notes.db` fallback) while keeping local SQLite restart persistence and supporting PostgreSQL via `DATABASE_URL`.
- Validating and stripping input on the server (`POST /notes`) with parameterized SQL queries to keep data clean and prevent SQL injection.

## Credits
- Built from the VirtualWorks Full Stack Development internship Task 1 starter files.
- UI styled with [Bootstrap 5](https://getbootstrap.com/).
