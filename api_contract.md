# API contract: Quick Notes

## GET /notes
Returns every note, newest first.

    200 OK
    [
      {"id": 2, "text": "Buy notebook", "created_at": "2026-12-07 10:16:02"},
      {"id": 1, "text": "Call Riya",    "created_at": "2026-12-07 10:15:40"}
    ]

## POST /notes
Body (JSON): `{"text": "Buy notebook"}`

| Situation | Status | Body |
|---|---|---|
| Saved | 201 Created | the new note: `{"id": 3, "text": "...", "created_at": "..."}` |
| Body is not JSON, or not an object | 400 | `{"error": "Send JSON like {\"text\": \"...\"}"}` |
| No text, not a string, or only spaces | 400 | `{"error": "Write something before saving."}` |
| Longer than 1000 characters | 400 | `{"error": "Notes can be at most 1000 characters."}` |

Notes
- Strip spaces from both ends before saving and before checking for empty text.
- CURRENT_TIMESTAMP in SQLite is UTC. Show it as it is, or convert it in the browser; say which in your README.
- Order by id DESC (always increases) or by created_at DESC, id DESC (two notes in the same second keep their order).
