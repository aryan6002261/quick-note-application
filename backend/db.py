"""Database layer for Quick Note Application.

Supports SQLite (default for local development and zero-config Vercel /tmp)
and PostgreSQL (automatically enabled when DATABASE_URL or POSTGRES_URL is set).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import ssl
from typing import Any, Iterator
from urllib.parse import parse_qs, unquote, urlparse

ALLOWED_TAGS = ("general", "idea", "work", "personal", "todo")
MAX_TITLE_LENGTH = 120
MAX_CONTENT_LENGTH = 10_000

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_LOCAL_DB = _PROJECT_ROOT / "data" / "notes.db"
_VERCEL_TMP_DB = Path("/tmp/notes.db")


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get_database_url() -> str | None:
    """Return configured PostgreSQL connection URL if present."""
    for key in ("DATABASE_URL", "POSTGRES_URL"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return None


def get_storage_info() -> dict[str, Any]:
    """Describe the active database backend and persistence mode."""
    db_url = get_database_url()
    if db_url:
        return {
            "storage": "postgres",
            "persistent": True,
            "location": "PostgreSQL (DATABASE_URL)",
        }

    if os.environ.get("NOTES_DB_PATH"):
        db_path = Path(os.environ["NOTES_DB_PATH"])
        return {
            "storage": "sqlite",
            "persistent": True,
            "location": str(db_path),
        }

    if os.environ.get("VERCEL"):
        return {
            "storage": "sqlite",
            "persistent": False,
            "location": str(_VERCEL_TMP_DB),
        }

    return {
        "storage": "sqlite",
        "persistent": True,
        "location": str(_DEFAULT_LOCAL_DB),
    }


def _sqlite_db_path() -> Path:
    custom = os.environ.get("NOTES_DB_PATH", "").strip()
    if custom:
        return Path(custom)
    if os.environ.get("VERCEL"):
        return _VERCEL_TMP_DB
    return _DEFAULT_LOCAL_DB


def _row_to_note(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "title": str(row["title"] or ""),
        "content": str(row["content"]),
        "tag": str(row["tag"] or "general"),
        "pinned": bool(row["pinned"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _connect_postgres(db_url: str):
    import pg8000.dbapi  # Lazy import so local SQLite works without pg8000 installed

    parsed = urlparse(db_url)
    query = parse_qs(parsed.query)
    sslmode = (query.get("sslmode", [""])[0] or "").lower()
    ssl_param = (query.get("ssl", [""])[0] or "").lower()

    ssl_context = None
    if sslmode in {"require", "verify-ca", "verify-full", "prefer"} or ssl_param in {"true", "1", "require"}:
        ssl_context = ssl.create_default_context()
        if sslmode == "require":
            # Match libpq sslmode=require behavior (encrypt without strict CA check unless verify-*)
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


class NotesRepository:
    """Thin data access layer for notes across SQLite and PostgreSQL."""

    def _is_postgres(self) -> bool:
        return get_database_url() is not None

    @contextmanager
    def _connection(self) -> Iterator[tuple[Any, bool]]:
        db_url = get_database_url()
        if db_url:
            conn = _connect_postgres(db_url)
            try:
                yield conn, True
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return

        db_path = _sqlite_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn, False
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Create the notes table if it does not already exist."""
        with self._connection() as (conn, is_pg):
            cur = conn.cursor()
            if is_pg:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS notes (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL DEFAULT '',
                        content TEXT NOT NULL,
                        tag TEXT NOT NULL DEFAULT 'general',
                        pinned INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
            else:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS notes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL DEFAULT '',
                        content TEXT NOT NULL,
                        tag TEXT NOT NULL DEFAULT 'general',
                        pinned INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )

    def _fetchall_dicts(self, cursor: Any, is_pg: bool) -> list[dict[str, Any]]:
        rows = cursor.fetchall()
        if not is_pg:
            return [dict(r) for r in rows]
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in rows]

    def _fetchone_dict(self, cursor: Any, is_pg: bool) -> dict[str, Any] | None:
        row = cursor.fetchone()
        if row is None:
            return None
        if not is_pg:
            return dict(row)
        columns = [desc[0] for desc in cursor.description]
        return dict(zip(columns, row))

    def list_notes(self, query_text: str = "", tag: str = "") -> list[dict[str, Any]]:
        """Return all notes matching optional search text and tag filters."""
        self.init_db()
        with self._connection() as (conn, is_pg):
            ph = "%s" if is_pg else "?"
            clauses: list[str] = []
            params: list[Any] = []

            clean_tag = tag.strip().lower()
            if clean_tag and clean_tag != "all":
                clauses.append(f"tag = {ph}")
                params.append(clean_tag)

            clean_query = query_text.strip()
            if clean_query:
                like_term = f"%{clean_query}%"
                op = "ILIKE" if is_pg else "LIKE"
                clauses.append(f"(title {op} {ph} OR content {op} {ph})")
                params.extend([like_term, like_term])

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            sql = (
                "SELECT id, title, content, tag, pinned, created_at, updated_at "
                f"FROM notes {where_sql} "
                "ORDER BY pinned DESC, updated_at DESC, id DESC"
            )
            cur = conn.cursor()
            cur.execute(sql, tuple(params))
            return [_row_to_note(r) for r in self._fetchall_dicts(cur, is_pg)]

    def count_notes(self) -> int:
        """Return total number of saved notes."""
        self.init_db()
        with self._connection() as (conn, _is_pg):
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM notes")
            row = cur.fetchone()
            return int(row[0]) if row else 0

    def get_note(self, note_id: int) -> dict[str, Any] | None:
        """Fetch a single note by ID, or None if not found."""
        self.init_db()
        with self._connection() as (conn, is_pg):
            ph = "%s" if is_pg else "?"
            cur = conn.cursor()
            cur.execute(
                f"SELECT id, title, content, tag, pinned, created_at, updated_at FROM notes WHERE id = {ph}",
                (note_id,),
            )
            row = self._fetchone_dict(cur, is_pg)
            return _row_to_note(row) if row else None

    def create_note(self, title: str, content: str, tag: str = "general") -> dict[str, Any]:
        """Insert a new note and return the stored record."""
        self.init_db()
        now = utc_now_iso()
        with self._connection() as (conn, is_pg):
            ph = "%s" if is_pg else "?"
            cur = conn.cursor()
            if is_pg:
                cur.execute(
                    f"""
                    INSERT INTO notes (title, content, tag, pinned, created_at, updated_at)
                    VALUES ({ph}, {ph}, {ph}, 0, {ph}, {ph})
                    RETURNING id, title, content, tag, pinned, created_at, updated_at
                    """,
                    (title, content, tag, now, now),
                )
                row = self._fetchone_dict(cur, is_pg)
                assert row is not None
                return _row_to_note(row)

            cur.execute(
                f"""
                INSERT INTO notes (title, content, tag, pinned, created_at, updated_at)
                VALUES ({ph}, {ph}, {ph}, 0, {ph}, {ph})
                """,
                (title, content, tag, now, now),
            )
            note_id = cur.lastrowid
            cur.execute(
                f"SELECT id, title, content, tag, pinned, created_at, updated_at FROM notes WHERE id = {ph}",
                (note_id,),
            )
            row = self._fetchone_dict(cur, False)
            assert row is not None
            return _row_to_note(row)

    def update_note(
        self,
        note_id: int,
        *,
        title: str | None = None,
        content: str | None = None,
        tag: str | None = None,
        pinned: bool | None = None,
    ) -> dict[str, Any] | None:
        """Update specified fields of an existing note and return it, or None if missing."""
        self.init_db()
        with self._connection() as (conn, is_pg):
            ph = "%s" if is_pg else "?"
            cur = conn.cursor()
            cur.execute(
                f"SELECT id, title, content, tag, pinned, created_at, updated_at FROM notes WHERE id = {ph}",
                (note_id,),
            )
            existing = self._fetchone_dict(cur, is_pg)
            if existing is None:
                return None

            new_title = title if title is not None else existing["title"]
            new_content = content if content is not None else existing["content"]
            new_tag = tag if tag is not None else existing["tag"]
            new_pinned = (1 if pinned else 0) if pinned is not None else int(existing["pinned"])
            now = utc_now_iso()

            cur.execute(
                f"""
                UPDATE notes
                SET title = {ph}, content = {ph}, tag = {ph}, pinned = {ph}, updated_at = {ph}
                WHERE id = {ph}
                """,
                (new_title, new_content, new_tag, new_pinned, now, note_id),
            )
            cur.execute(
                f"SELECT id, title, content, tag, pinned, created_at, updated_at FROM notes WHERE id = {ph}",
                (note_id,),
            )
            updated = self._fetchone_dict(cur, is_pg)
            return _row_to_note(updated) if updated else None

    def delete_note(self, note_id: int) -> bool:
        """Delete a note by ID. Returns True if a row was deleted."""
        self.init_db()
        with self._connection() as (conn, is_pg):
            ph = "%s" if is_pg else "?"
            cur = conn.cursor()
            cur.execute(f"DELETE FROM notes WHERE id = {ph}", (note_id,))
            return cur.rowcount > 0


repo = NotesRepository()
