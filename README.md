# QuickNote — Single-Page Python Notes App

A clean single-page application (SPA) where users write and save notes through a Python (Flask) REST API backed by SQLite locally and ready for one-click deployment on Vercel (with optional PostgreSQL persistence).

## Project Structure

- `public/` — Static SPA frontend (`index.html`, `styles.css`, `app.js`) served directly by Vercel's CDN in production and by Flask locally.
- `api/index.py` — Flask API entry point (`GET/POST /api/notes`, `PATCH/DELETE /api/notes/<id>`, `GET /api/health`).
- `backend/db.py` — Database repository supporting SQLite and PostgreSQL.
- `vercel.json` — Routes `/api/*` requests to `api/index.py` while serving `public/` statically.
- `tests/test_api.py` — Automated API & persistence tests.

## Run Locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python api/index.py
```

Then open [http://127.0.0.1:5000](http://127.0.0.1:5000). Notes are stored persistently in `data/notes.db`.

## Run Tests

```powershell
python -m unittest discover -s tests -v
```

## Deploy to Vercel

1. Push this repository to GitHub.
2. Import the repository in [Vercel](https://vercel.com/new) (no custom build command or output directory override needed).
3. Deploy!

### Database Persistence on Vercel

- **Zero-config default:** Without environment variables, Vercel serverless functions have a read-only filesystem except `/tmp`, so the app automatically stores SQLite at `/tmp/notes.db`. It works immediately for trying out the site, though `/tmp` resets on cold starts.
- **Persistent production database:** Add a free PostgreSQL database (e.g., Neon, Supabase, or Vercel Postgres) and set `DATABASE_URL` (or `POSTGRES_URL`) in your Vercel project Environment Variables. The backend detects it automatically and stores notes in PostgreSQL.
