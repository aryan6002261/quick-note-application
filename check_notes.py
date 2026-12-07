"""Checks your Quick Notes API (Task 1). Needs only Python: nothing to install.

    python check_notes.py                          your server on http://127.0.0.1:5000
    python check_notes.py --base http://127.0.0.1:5001
    python check_notes.py --after-restart          after you restart your server

It adds two test notes whose text starts with "check-"."""
import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:5000"
if "--base" in sys.argv:
    BASE = sys.argv[sys.argv.index("--base") + 1].rstrip("/")

PASSED = FAILED = TIPS = 0


def call(method, path, body=None, raw=None, timeout=15):
    """Sends one request. Returns (status, parsed JSON or None). HTTP errors are returned, not raised."""
    data, headers = None, {}
    if raw is not None:
        data, headers = raw.encode("utf-8"), {"Content-Type": "application/json"}
    elif body is not None:
        data, headers = json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"}
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            status, text = res.status, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as err:
        print(f"Cannot reach {BASE} ({err}).")
        print("Start your server first, or give its address: --base http://127.0.0.1:5001")
        sys.exit(2)
    try:
        return status, json.loads(text)
    except ValueError:
        return status, None


def as_list(data, key):
    """Accepts a JSON list, or an object that holds the list under key."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get(key), list):
        return data[key]
    return None


def check(name, ok, detail=""):
    global PASSED, FAILED
    if ok:
        PASSED += 1
        print(f"PASS  {name}")
    else:
        FAILED += 1
        print(f"FAIL  {name}" + (f"  -> {detail}" if detail else ""))


def tip(name, ok, detail=""):
    """Good practice that the task does not strictly require: shown, but not counted as a failure."""
    global TIPS
    if ok:
        print(f"PASS  {name}")
    else:
        TIPS += 1
        print(f"TIP   {name}" + (f"  -> {detail}" if detail else ""))


def summary():
    print()
    print(f"{PASSED} passed, {FAILED} failed" + (f", {TIPS} tips" if TIPS else ""))
    sys.exit(1 if FAILED else 0)


import time
import uuid
from pathlib import Path

MARKER = Path(__file__).with_name(".notes_check_marker")


def notes():
    status, data = call("GET", "/notes")
    return status, as_list(data, "notes")


def main():
    if "--after-restart" in sys.argv:
        if not MARKER.exists():
            sys.exit("Run python check_notes.py first (without --after-restart).")
        marker = MARKER.read_text(encoding="utf-8").strip()
        status, items = notes()
        check("GET /notes answers 200 with a list", status == 200 and items is not None, f"status {status}")
        texts = [n.get("text") for n in items or [] if isinstance(n, dict)]
        check("the note saved before the restart is still there", marker in texts,
              "not found: is the database a file next to app.py (not :memory:), and is it committed?")
        summary()

    status, items = notes()
    check("GET /notes answers 200 with a JSON list", status == 200 and items is not None, f"status {status}")
    for label, body in [("empty text", {"text": ""}), ("only spaces", {"text": "   "}), ("no text field", {})]:
        status, _ = call("POST", "/notes", body)
        check(f"POST /notes with {label} is refused with 400", status == 400, f"got {status}")
    status, _ = call("POST", "/notes", {"text": 123})
    tip("POST /notes with a number instead of text is refused with 400", status == 400, f"got {status}")
    status, _ = call("POST", "/notes", raw="this is not JSON")
    tip("POST /notes with a body that is not JSON is refused with 400", status == 400, f"got {status}")

    run = uuid.uuid4().hex[:8]
    first, second = f"check-{run} first", f"check-{run} second"
    s1, _ = call("POST", "/notes", {"text": first})
    time.sleep(1.1)   # different seconds in created_at
    s2, saved = call("POST", "/notes", {"text": second})
    check("POST /notes with text is accepted (200 or 201)", s1 in (200, 201) and s2 in (200, 201), f"got {s1} and {s2}")
    tip("POST /notes replies 201 with the saved note (api_contract.md)",
        s2 == 201 and isinstance(saved, dict) and saved.get("text") == second, f"got {s2}")
    status, items = notes()
    texts = [n.get("text") for n in items or [] if isinstance(n, dict)]
    check("both new notes are in GET /notes", first in texts and second in texts)
    if first in texts and second in texts:
        check("newest first: the second note comes before the first", texts.index(second) < texts.index(first))
    tip("every note has id, text and created_at", bool(items) and all(isinstance(n, dict) and {"id", "text", "created_at"} <= set(n) for n in items))
    MARKER.write_text(second, encoding="utf-8")
    print()
    print("Next: stop your server, start it again, then run:  python check_notes.py --after-restart")
    summary()


main()
