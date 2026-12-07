# SQLite in Python, the safe way

The example below is for a DIFFERENT app (saved bookmarks), so you can use the method without copying an answer.

## Create the table once
```python
import sqlite3
from contextlib import closing

with closing(sqlite3.connect("bookmarks.db")) as conn, conn:
    conn.execute("""CREATE TABLE IF NOT EXISTS bookmarks (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL,
        added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
```
`IF NOT EXISTS` makes it safe to run at every start. `closing(...)` closes the connection; using the
connection itself in `with` commits the changes (or rolls them back if an error happens).

## Insert with placeholders, never with f-strings
```python
cur = conn.execute("INSERT INTO bookmarks (url) VALUES (?)", (url,))
new_id = cur.lastrowid
```
The `?` keeps user text as data. Building SQL with f"... '{url}'" lets a quote character in the text change
your SQL (SQL injection), and breaks on names like O'Brien. Note the comma in `(url,)`: it makes a tuple.

## Read, newest first
```python
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT id, url, added_at FROM bookmarks ORDER BY id DESC").fetchall()
items = [dict(r) for r in rows]          # ready for jsonify(items)
```

## Where is the database file?
`sqlite3.connect("bookmarks.db")` creates the file in the folder you START the program from, which changes
if you start it from another folder. Build the path from the script's folder instead:
```python
from pathlib import Path
DB_PATH = Path(__file__).with_name("bookmarks.db")
```
Never use ":memory:" for this task: that database disappears when the server stops.

## Look inside
DB Browser for SQLite (https://sqlitebrowser.org/) opens the .db file. Close it before running your server,
or the file may be locked.
