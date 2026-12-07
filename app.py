r"""Quick Notes Flask application with SQLite (local/Vercel) and optional PostgreSQL persistence.

Run locally:
    Windows:        python -m venv .venv
                    .venv\Scripts\python -m pip install -r requirements.txt
                    .venv\Scripts\python app.py
    macOS / Linux:  python3 -m venv .venv
                    .venv/bin/python -m pip install -r requirements.txt
                    .venv/bin/python app.py
Then open http://127.0.0.1:5000  (another port: set PORT=5001 before starting).
"""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import ssl
from urllib.parse import parse_qs, parse_qsl, unquote, urlencode, urlparse

from flask import Flask, jsonify, request

DEFAULT_DB_PATH = Path(__file__).with_name("notes.db")
VERCEL_TMP_DB_PATH = Path("/tmp/notes.db")
MAX_LENGTH = 1000
ALLOWED_ORIGINS = {
    "https://quickk-notes.vercel.app",
    "http://127.0.0.1:5000",
    "http://localhost:5000",
    "http://127.0.0.1:5001",
    "http://localhost:5001",
    *{
        origin.strip().rstrip("/")
        for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    },
}

class VercelRewritePathMiddleware:
    """Restore original PATH_INFO when Vercel rewrites requests to /app.py."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        query_pairs = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        restored_path = None
        remaining_pairs = []

        for key, value in query_pairs:
            if key == "__vercel_path" and restored_path is None:
                restored_path = value
            else:
                remaining_pairs.append((key, value))

        if restored_path is not None:
            environ["QUERY_STRING"] = urlencode(remaining_pairs)
            if not restored_path.startswith("/"):
                restored_path = f"/{restored_path}"
            while restored_path.startswith("//"):
                restored_path = restored_path[1:]
            environ["PATH_INFO"] = restored_path
        elif environ.get("PATH_INFO") in {"/app.py", "/app"}:
            fallback = (
                environ.get("HTTP_X_VERCEL_MATCHED_PATH")
                or environ.get("REQUEST_URI", "")
            )
            fallback_path = fallback.split("?", 1)[0]
            if fallback_path and fallback_path not in {"/app.py", "/app"}:
                environ["PATH_INFO"] = (
                    fallback_path if fallback_path.startswith("/") else f"/{fallback_path}"
                )
            else:
                environ["PATH_INFO"] = "/"

        return self.wsgi_app(environ, start_response)


app = Flask(__name__)
app.wsgi_app = VercelRewritePathMiddleware(app.wsgi_app)


@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin", "").rstrip("/")
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Vary"] = "Origin"
    return response


def _database_url() -> str:
    for key in ("DATABASE_URL", "POSTGRES_URL"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""


def _sqlite_path() -> Path:
    custom = os.environ.get("NOTES_DB_PATH", "").strip()
    if custom:
        return Path(custom)
    if os.environ.get("VERCEL"):
        return VERCEL_TMP_DB_PATH
    return DEFAULT_DB_PATH


def _connect_postgres(db_url: str):
    import pg8000.dbapi  # Lazy import so local SQLite works even before pg8000 is needed

    parsed = urlparse(db_url)
    query = parse_qs(parsed.query)
    sslmode = (query.get("sslmode", [""])[0] or "").lower()
    ssl_param = (query.get("ssl", [""])[0] or "").lower()

    ssl_context = None
    if sslmode in {"require", "verify-ca", "verify-full", "prefer"} or ssl_param in {"true", "1", "require"}:
        ssl_context = ssl.create_default_context()
        if sslmode == "require":
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE

    return pg8000.dbapi.connect(
        user=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
        host=parsed.hostname or "localhost",
        port=parsed.port or 5432,
        database=(parsed.path or "/postgres").lstrip("/") or "postgres",
        ssl_context=ssl_context,
    )


@contextmanager
def get_db():
    """Yield (connection, placeholder, is_postgres) and handle commit/rollback/close."""
    db_url = _database_url()
    if db_url:
        conn = _connect_postgres(db_url)
        try:
            yield conn, "%s", True
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return

    db_path = _sqlite_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn, "?", False
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the notes table if it does not exist yet."""
    with get_db() as (conn, _ph, is_pg):
        if is_pg:
            cur = conn.cursor()
            cur.execute(
                """CREATE TABLE IF NOT EXISTS notes (
                    id SERIAL PRIMARY KEY,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')
                )"""
            )
            cur.close()
        else:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )


def _storage_info() -> dict:
    if _database_url():
        return {"storage": "postgres", "persistent": True}
    return {
        "storage": "sqlite",
        "persistent": not bool(os.environ.get("VERCEL")),
    }


def _row_to_note(row, columns) -> dict:
    if isinstance(row, sqlite3.Row):
        return dict(row)
    return dict(zip(columns, row))


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/health")
def health():
    init_db()
    return jsonify({"ok": True, **_storage_info()})


@app.get("/notes")
def list_notes():
    init_db()
    with get_db() as (conn, _ph, is_pg):
        cur = conn.cursor()
        cur.execute("SELECT id, text, created_at FROM notes ORDER BY created_at DESC, id DESC")
        rows = cur.fetchall()
        cols = [desc[0] for desc in cur.description] if is_pg else None
        if is_pg:
            cur.close()
    return jsonify([_row_to_note(row, cols) for row in rows])


@app.post("/notes")
def add_note():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": 'Send JSON like {"text": "..."}'}), 400

    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Write something before saving."}), 400

    cleaned = text.strip()
    if len(cleaned) > MAX_LENGTH:
        return jsonify({"error": f"Notes can be at most {MAX_LENGTH} characters."}), 400

    init_db()
    with get_db() as (conn, ph, is_pg):
        cur = conn.cursor()
        if is_pg:
            cur.execute(
                f"INSERT INTO notes (text) VALUES ({ph}) RETURNING id, text, created_at",
                (cleaned,),
            )
            row = cur.fetchone()
            cols = [desc[0] for desc in cur.description]
            cur.close()
        else:
            cur.execute(f"INSERT INTO notes (text) VALUES ({ph})", (cleaned,))
            row = conn.execute(
                f"SELECT id, text, created_at FROM notes WHERE id = {ph}",
                (cur.lastrowid,),
            ).fetchone()
            cols = None
    return jsonify(_row_to_note(row, cols)), 201


@app.delete("/notes/<int:note_id>")
def delete_note(note_id: int):
    init_db()
    with get_db() as (conn, ph, is_pg):
        cur = conn.cursor()
        cur.execute(f"DELETE FROM notes WHERE id = {ph}", (note_id,))
        deleted = cur.rowcount > 0
        if is_pg:
            cur.close()
    if not deleted:
        return jsonify({"error": "Note not found."}), 404
    return jsonify({"deleted_id": note_id}), 200


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", "5000")))
