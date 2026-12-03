"""Unit and API integration tests for the QuickNote Flask backend."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

from api.index import app


class QuickNoteApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_path = Path(self._tmpdir.name) / "test_notes.db"
        self._prev_db_path = os.environ.get("NOTES_DB_PATH")
        self._prev_db_url = os.environ.pop("DATABASE_URL", None)
        self._prev_pg_url = os.environ.pop("POSTGRES_URL", None)
        os.environ["NOTES_DB_PATH"] = str(self._db_path)

        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self) -> None:
        if self._prev_db_path is None:
            os.environ.pop("NOTES_DB_PATH", None)
        else:
            os.environ["NOTES_DB_PATH"] = self._prev_db_path

        if self._prev_db_url is not None:
            os.environ["DATABASE_URL"] = self._prev_db_url
        if self._prev_pg_url is not None:
            os.environ["POSTGRES_URL"] = self._prev_pg_url

        self._tmpdir.cleanup()

    def test_serves_spa_index_and_health(self) -> None:
        with self.client.get("/") as index_res:
            self.assertEqual(index_res.status_code, 200)
            self.assertIn(b"QuickNote", index_res.data)

        with self.client.get("/styles.css") as css_res:
            self.assertEqual(css_res.status_code, 200)
            self.assertIn(b"--accent", css_res.data)

        with self.client.get("/app.js") as js_res:
            self.assertEqual(js_res.status_code, 200)
            self.assertIn(b"/api/notes", js_res.data)

        health_res = self.client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        data = health_res.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["storage"], "sqlite")
        self.assertTrue(data["persistent"])
        self.assertEqual(data["note_count"], 0)

    def test_create_list_search_update_and_delete_note(self) -> None:
        # Create two notes
        res1 = self.client.post(
            "/api/notes",
            json={"title": "First Note", "content": "Hello Python backend", "tag": "idea"},
        )
        self.assertEqual(res1.status_code, 201)
        note1 = res1.get_json()["note"]
        self.assertEqual(note1["title"], "First Note")
        self.assertEqual(note1["content"], "Hello Python backend")
        self.assertEqual(note1["tag"], "idea")
        self.assertFalse(note1["pinned"])

        res2 = self.client.post(
            "/api/notes",
            json={"title": "", "content": "Deploy to Vercel", "tag": "work"},
        )
        self.assertEqual(res2.status_code, 201)
        note2 = res2.get_json()["note"]

        # List all notes
        list_res = self.client.get("/api/notes")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.get_json()["count"], 2)

        # Search query
        search_res = self.client.get("/api/notes?q=Vercel")
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(search_res.get_json()["count"], 1)
        self.assertEqual(search_res.get_json()["notes"][0]["id"], note2["id"])

        # Filter by tag
        tag_res = self.client.get("/api/notes?tag=idea")
        self.assertEqual(tag_res.status_code, 200)
        self.assertEqual(tag_res.get_json()["count"], 1)
        self.assertEqual(tag_res.get_json()["notes"][0]["id"], note1["id"])

        # Pin and edit note1
        patch_res = self.client.patch(
            f"/api/notes/{note1['id']}",
            json={"pinned": True, "content": "Updated Python backend note"},
        )
        self.assertEqual(patch_res.status_code, 200)
        updated = patch_res.get_json()["note"]
        self.assertTrue(updated["pinned"])
        self.assertEqual(updated["content"], "Updated Python backend note")

        # Pinned note appears first
        ordered = self.client.get("/api/notes").get_json()["notes"]
        self.assertEqual(ordered[0]["id"], note1["id"])

        # Delete note2
        del_res = self.client.delete(f"/api/notes/{note2['id']}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.get_json()["deleted_id"], note2["id"])

        # Verify remaining count
        final_list = self.client.get("/api/notes").get_json()
        self.assertEqual(final_list["count"], 1)

    def test_validation_and_not_found_errors(self) -> None:
        empty_res = self.client.post("/api/notes", json={"title": "Empty", "content": "   "})
        self.assertEqual(empty_res.status_code, 400)
        self.assertIn("error", empty_res.get_json())

        bad_tag = self.client.post(
            "/api/notes", json={"content": "Valid", "tag": "invalid-tag"}
        )
        self.assertEqual(bad_tag.status_code, 400)

        missing_patch = self.client.patch("/api/notes/99999", json={"pinned": True})
        self.assertEqual(missing_patch.status_code, 404)

        missing_delete = self.client.delete("/api/notes/99999")
        self.assertEqual(missing_delete.status_code, 404)

    def test_vercel_rewrite_path_restoration(self) -> None:
        # Simulate Vercel rewriting /api/notes -> /api/index.py?__vercel_path=/api/notes
        post_res = self.client.post(
            "/api/index.py?__vercel_path=/api/notes",
            json={"title": "Vercel", "content": "Rewrite works", "tag": "work"},
        )
        self.assertEqual(post_res.status_code, 201)
        note_id = post_res.get_json()["note"]["id"]

        # Simulate client query string alongside __vercel_path
        get_res = self.client.get(
            "/api/index.py?__vercel_path=/api/notes&q=Rewrite&tag=work"
        )
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.get_json()["count"], 1)

        # Simulate PATCH and DELETE with multi-segment path
        patch_res = self.client.patch(
            f"/api/index.py?__vercel_path=/api/notes/{note_id}",
            json={"pinned": True},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertTrue(patch_res.get_json()["note"]["pinned"])

        del_res = self.client.delete(
            f"/api/index.py?__vercel_path=/api/notes/{note_id}"
        )
        self.assertEqual(del_res.status_code, 200)

        # Simulate fallback via X-Vercel-Matched-Path when __vercel_path is absent
        health_res = self.client.get(
            "/api/index.py",
            headers={"X-Vercel-Matched-Path": "/api/health"},
        )
        self.assertEqual(health_res.status_code, 200)
        self.assertTrue(health_res.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
