VirtualWorks Full Stack Development internship
Task 1: Quick Note Application
============================================================

A starter project with the routes and page to complete, an API contract, a checker script
for your server, a SQLite guide and a README template.

WHAT IS INSIDE
--------------
- README_template.md
    A README to fill: setup, run steps, the API table, how you tested, and a screenshot.
- api_contract.md
    The two routes, the JSON your server should send back, and the status codes (201, 400).
- check_notes.py
    Tests your running server: empty notes refused with 400, notes saved, newest first, and
    still there after a restart.
- curl_tests.md
    The same tests by hand with curl, for PowerShell and for macOS / Linux.
- request_flow.png
    What happens between clicking Save and the note appearing, without a page reload.
- sqlite_guide.md
    SQLite in Python the safe way (with an example for a DIFFERENT app: bookmarks):
    parameterised queries, commits, newest first, where the file lives.
- starter/
    A Flask + SQLite starter: app.py with the routes to complete, the page, a fetch() helper
    that never crashes on errors, and CSS. Each TODO says what to write.

USEFUL LINKS
------------
- Flask quickstart: https://flask.palletsprojects.com/en/stable/quickstart/
- MDN: Using the Fetch API: https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch
- Python sqlite3 documentation: https://docs.python.org/3/library/sqlite3.html
- DB Browser for SQLite: https://sqlitebrowser.org/
    Look inside your .db file

HOW TO USE THESE FILES
----------------------
1. Copy the starter folder into your repository and follow the run steps at the top of
   app.py.
2. Complete the TODOs in app.py, then in static/app.js.
3. Start your server and run: python check_notes.py  (it needs nothing to install).
4. Restart the server and run: python check_notes.py --after-restart
5. Fill README_template.md, rename it README.md and add a screenshot.

GOOD TO KNOW
------------
- The checker adds two test notes whose text starts with "check-". Delete them if you like.
- If port 5000 is busy (common on macOS), start with PORT=5001 and run the checker with
  --base http://127.0.0.1:5001

These files were made by VirtualWorks for internship practice. You may use them in this
task and show your finished work in your portfolio.
