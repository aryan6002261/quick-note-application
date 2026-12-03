"""Flask backend entry point for Quick Note Application (local + Vercel)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlencode

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

# Ensure project root is importable when Vercel executes api/index.py directly
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.db import (
    ALLOWED_TAGS,
    MAX_CONTENT_LENGTH,
    MAX_TITLE_LENGTH,
    get_storage_info,
    repo,
)

PUBLIC_DIR = PROJECT_ROOT / "public"


class VercelRewritePathMiddleware:
    """Restore original /api/... PATH_INFO when Vercel rewrites to /api/index.py."""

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
            environ["PATH_INFO"] = restored_path
        elif environ.get("PATH_INFO") in {"/api/index.py", "/api/index"}:
            fallback = (
                environ.get("HTTP_X_VERCEL_MATCHED_PATH")
                or environ.get("REQUEST_URI", "")
            )
            fallback_path = fallback.split("?", 1)[0]
            if fallback_path.startswith("/api/") and fallback_path not in {
                "/api/index.py",
                "/api/index",
            }:
                environ["PATH_INFO"] = fallback_path

        return self.wsgi_app(environ, start_response)


# Disable Flask's implicit /<path:filename> catch-all so unknown/API routes never
# turn into 405 Method Not Allowed on POST/PATCH/DELETE.
app = Flask(__name__, static_folder=None)
app.wsgi_app = VercelRewritePathMiddleware(app.wsgi_app)


def _validate_tag(raw_tag: object) -> str:
    if raw_tag is None:
        return "general"
    if not isinstance(raw_tag, str):
        raise ValueError("Tag must be a string.")
    tag = raw_tag.strip().lower() or "general"
    if tag not in ALLOWED_TAGS:
        raise ValueError(f"Tag must be one of: {', '.join(ALLOWED_TAGS)}.")
    return tag


def _validate_title(raw_title: object) -> str:
    if raw_title is None:
        return ""
    if not isinstance(raw_title, str):
        raise ValueError("Title must be a string.")
    title = raw_title.strip()
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"Title cannot exceed {MAX_TITLE_LENGTH} characters.")
    return title


def _validate_content(raw_content: object) -> str:
    if not isinstance(raw_content, str):
        raise ValueError("Note content must be a string.")
    content = raw_content.strip()
    if not content:
        raise ValueError("Note content cannot be empty.")
    if len(content) > MAX_CONTENT_LENGTH:
        raise ValueError(f"Note content cannot exceed {MAX_CONTENT_LENGTH} characters.")
    return content


@app.errorhandler(HTTPException)
def handle_http_exception(err: HTTPException):
    """Return JSON errors for HTTP exceptions on API routes."""
    if request.path.startswith("/api/"):
        return jsonify({"error": err.description or err.name}), err.code
    return err


@app.errorhandler(Exception)
def handle_unexpected_exception(err: Exception):
    """Return structured JSON errors for unexpected server errors on API routes."""
    if request.path.startswith("/api/"):
        return jsonify({"error": "Internal server error."}), 500
    raise err


@app.route("/")
def serve_index():
    """Serve the single-page application entrypoint for local development."""
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.route("/styles.css")
def serve_styles():
    """Serve SPA stylesheet for local development."""
    return send_from_directory(PUBLIC_DIR, "styles.css")


@app.route("/app.js")
def serve_script():
    """Serve SPA client script for local development."""
    return send_from_directory(PUBLIC_DIR, "app.js")


@app.route("/api/health", methods=["GET"], strict_slashes=False)
def health():
    """Report backend status, active database engine, and note count."""
    storage = get_storage_info()
    return jsonify(
        {
            "ok": True,
            "storage": storage["storage"],
            "persistent": storage["persistent"],
            "note_count": repo.count_notes(),
        }
    )


@app.route("/api/notes", methods=["GET"], strict_slashes=False)
def list_notes():
    """Fetch stored notes ordered with pinned and most recently updated first."""
    query_text = request.args.get("q", "")
    tag = request.args.get("tag", "")
    notes = repo.list_notes(query_text=query_text, tag=tag)
    storage = get_storage_info()
    return jsonify(
        {
            "notes": notes,
            "count": len(notes),
            "storage": storage["storage"],
            "persistent": storage["persistent"],
        }
    )


@app.route("/api/notes", methods=["POST"], strict_slashes=False)
def create_note():
    """Validate and save a new note in the database, then return the saved note."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    try:
        title = _validate_title(payload.get("title", ""))
        content = _validate_content(payload.get("content", ""))
        tag = _validate_tag(payload.get("tag", "general"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    note = repo.create_note(title=title, content=content, tag=tag)
    return jsonify({"note": note}), 201


@app.route("/api/notes/<int:note_id>", methods=["PATCH"], strict_slashes=False)
def update_note(note_id: int):
    """Update an existing note's title, content, tag, or pinned status."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    try:
        title = _validate_title(payload["title"]) if "title" in payload else None
        content = _validate_content(payload["content"]) if "content" in payload else None
        tag = _validate_tag(payload["tag"]) if "tag" in payload else None
        pinned = None
        if "pinned" in payload:
            if not isinstance(payload["pinned"], bool):
                raise ValueError("Pinned must be a boolean.")
            pinned = payload["pinned"]
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if title is None and content is None and tag is None and pinned is None:
        return jsonify({"error": "Provide at least one field to update."}), 400

    note = repo.update_note(
        note_id,
        title=title,
        content=content,
        tag=tag,
        pinned=pinned,
    )
    if note is None:
        return jsonify({"error": "Note not found."}), 404

    return jsonify({"note": note}), 200


@app.route("/api/notes/<int:note_id>", methods=["DELETE"], strict_slashes=False)
def delete_note(note_id: int):
    """Delete a note from the database by ID."""
    deleted = repo.delete_note(note_id)
    if not deleted:
        return jsonify({"error": "Note not found."}), 404
    return jsonify({"deleted_id": note_id}), 200


if __name__ == "__main__":
    repo.init_db()
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
