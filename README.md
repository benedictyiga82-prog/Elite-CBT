# MedCBT — Full-Control CBT Platform

A self-hosted CBT exam website for a private study group.

## Features
- Admin and student accounts
- PDF upload/library
- Question bank with subjects/topics
- Manual MCQ creation
- Exam builder
- Timed CBT interface
- Automatic marking
- Results and answer review
- SQLite database
- Mobile-friendly UI
- All data stays on your server/computer

## 1. Install
Python 3.10+ is recommended.

Windows:
    py -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    python app.py

Linux/macOS:
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    python app.py

Open:
    http://127.0.0.1:5000

## Default admin
Username: admin
Password: admin123

CHANGE THIS PASSWORD before using the system with real users.

## PDF workflow
Admin → Upload PDF.
The current version stores PDFs safely in /uploads. PDF text extraction is included as a dependency for the next upgrade: automatic conversion of lecture PDFs into a draft question bank. Manual question entry is already available.

## Put it online
You can deploy this app to a VPS/cloud server running Python. Use a production WSGI server, HTTPS, a strong SECRET_KEY, and regular backups of cbt.db and uploads/.

## Full-control roadmap
1. PDF-to-MCQ extraction with editable drafts
2. Bulk question import/export (CSV)
3. Question images and diagrams
4. Exam scheduling and access codes
5. Anti-cheating controls
6. Student profile pages
7. Detailed analytics
8. Leaderboards
9. Backup/restore
10. PostgreSQL for larger groups
