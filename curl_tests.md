# Testing by hand

check_notes.py runs all of these for you. Use these lines when you want to see the raw replies.

## macOS / Linux, or Git Bash on Windows (it comes with Git for Windows)
```
curl http://127.0.0.1:5000/notes
curl -i -X POST http://127.0.0.1:5000/notes -H "Content-Type: application/json" -d '{"text": "hello"}'
curl -i -X POST http://127.0.0.1:5000/notes -H "Content-Type: application/json" -d '{"text": "   "}'
```
-i shows the status line: expect 201 for the first POST and 400 for the second.

## Windows PowerShell
```
Invoke-RestMethod http://127.0.0.1:5000/notes
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/notes -ContentType "application/json" -Body '{"text": "hello"}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/notes -ContentType "application/json" -Body '{"text": "   "}'
```
The last line should end in a red error that mentions 400 (Bad Request): the server refused the empty note,
as it should.

## What to expect
| Request | Status |
|---|---|
| GET /notes | 200 and a JSON list |
| POST with text | 201 and the new note |
| POST with only spaces | 400 and {"error": "..."} |
