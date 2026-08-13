import os, sqlite3, secrets, hashlib, re
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, abort, jsonify
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "cbt.db")
UPLOAD_DIR = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "CHANGE_THIS_SECRET_KEY_IN_PRODUCTION")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
ALLOWED = {"pdf"}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def hash_pw(p):
    return hashlib.sha256(p.encode()).hexdigest()

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      username TEXT UNIQUE NOT NULL,
      password_hash TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'student',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS pdfs(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      filename TEXT NOT NULL,
      original_name TEXT NOT NULL,
      uploaded_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS questions(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      subject TEXT NOT NULL,
      topic TEXT,
      question TEXT NOT NULL,
      a TEXT NOT NULL,
      b TEXT NOT NULL,
      c TEXT NOT NULL,
      d TEXT NOT NULL,
      correct TEXT NOT NULL,
      explanation TEXT,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS exams(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      title TEXT NOT NULL,
      subject TEXT,
      duration INTEGER NOT NULL DEFAULT 30,
      pass_mark INTEGER NOT NULL DEFAULT 50,
      question_count INTEGER NOT NULL DEFAULT 20,
      shuffle INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS exam_questions(
      exam_id INTEGER NOT NULL,
      question_id INTEGER NOT NULL,
      PRIMARY KEY(exam_id, question_id),
      FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE,
      FOREIGN KEY(question_id) REFERENCES questions(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS attempts(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL,
      exam_id INTEGER NOT NULL,
      score INTEGER NOT NULL DEFAULT 0,
      total INTEGER NOT NULL,
      started_at TEXT NOT NULL,
      submitted_at TEXT,
      FOREIGN KEY(user_id) REFERENCES users(id),
      FOREIGN KEY(exam_id) REFERENCES exams(id)
    );
    CREATE TABLE IF NOT EXISTS answers(
      attempt_id INTEGER NOT NULL,
      question_id INTEGER NOT NULL,
      selected TEXT,
      correct INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(attempt_id, question_id),
      FOREIGN KEY(attempt_id) REFERENCES attempts(id) ON DELETE CASCADE,
      FOREIGN KEY(question_id) REFERENCES questions(id)
    );
    """)
    if not con.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
        con.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                    ("admin", hash_pw("admin123"), "admin", datetime.now().isoformat()))
    con.commit()
    con.close()

def login_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if not session.get("user_id"): return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrap

def admin_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if session.get("role") != "admin": abort(403)
        return f(*args, **kwargs)
    return wrap

@app.context_processor
def globals():
    return {"current_user": session.get("username"), "role": session.get("role")}

@app.route("/")
def home():
    if session.get("user_id"): return redirect(url_for("dashboard"))
    return render_template("home.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u=request.form.get("username","").strip()
        p=request.form.get("password","")
        con=db(); row=con.execute("SELECT * FROM users WHERE username=?",(u,)).fetchone(); con.close()
        if row and secrets.compare_digest(row["password_hash"], hash_pw(p)):
            session.update(user_id=row["id"], username=row["username"], role=row["role"])
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/dashboard")
@login_required
def dashboard():
    con=db()
    exams=con.execute("SELECT * FROM exams ORDER BY id DESC").fetchall()
    attempts=con.execute("""SELECT a.*,e.title FROM attempts a JOIN exams e ON e.id=a.exam_id
                            WHERE a.user_id=? ORDER BY a.id DESC""",(session["user_id"],)).fetchall()
    stats=con.execute("SELECT COUNT(*) n FROM questions").fetchone()["n"]
    users=con.execute("SELECT COUNT(*) n FROM users WHERE role='student'").fetchone()["n"]
    con.close()
    return render_template("dashboard.html", exams=exams, attempts=attempts, stats=stats, users=users)

@app.route("/admin")
@login_required
@admin_required
def admin():
    con=db()
    q=con.execute("SELECT * FROM questions ORDER BY id DESC").fetchall()
    pdfs=con.execute("SELECT * FROM pdfs ORDER BY id DESC").fetchall()
    exams=con.execute("SELECT * FROM exams ORDER BY id DESC").fetchall()
    users=con.execute("SELECT id,username,role,created_at FROM users ORDER BY id DESC").fetchall()
    con.close()
    return render_template("admin.html", questions=q,pdfs=pdfs,exams=exams,users=users)

@app.route("/admin/upload-pdf", methods=["POST"])
@login_required
@admin_required
def upload_pdf():
    f=request.files.get("pdf")
    if not f or not f.filename.lower().endswith(".pdf"):
        flash("Please select a PDF file.", "error"); return redirect(url_for("admin"))
    safe=secure_filename(f.filename)
    stored=f"{secrets.token_hex(8)}_{safe}"
    f.save(os.path.join(UPLOAD_DIR, stored))
    con=db(); con.execute("INSERT INTO pdfs(filename,original_name,uploaded_at) VALUES(?,?,?)",
                          (stored,f.filename,datetime.now().isoformat())); con.commit(); con.close()
    flash("PDF uploaded successfully. You can keep it as a reference or use the optional extractor.", "ok")
    return redirect(url_for("admin"))

@app.route("/uploads/<path:name>")
@login_required
@admin_required
def uploads(name):
    return send_from_directory(UPLOAD_DIR, name, as_attachment=False)

@app.route("/admin/delete-pdf/<int:pid>", methods=["POST"])
@login_required
@admin_required
def delete_pdf(pid):
    con=db(); row=con.execute("SELECT * FROM pdfs WHERE id=?",(pid,)).fetchone()
    if row:
        try: os.remove(os.path.join(UPLOAD_DIR,row["filename"]))
        except FileNotFoundError: pass
        con.execute("DELETE FROM pdfs WHERE id=?",(pid,)); con.commit()
    con.close(); return redirect(url_for("admin"))

@app.route("/admin/question", methods=["POST"])
@login_required
@admin_required
def add_question():
    f=request.form
    vals=[f.get("subject","General"),f.get("topic",""),f.get("question","").strip(),
          f.get("a","").strip(),f.get("b","").strip(),f.get("c","").strip(),f.get("d","").strip(),
          f.get("correct","A"),f.get("explanation","").strip(),datetime.now().isoformat()]
    if not all(vals[2:7]):
        flash("Question and all four options are required.", "error"); return redirect(url_for("admin"))
    con=db(); con.execute("""INSERT INTO questions(subject,topic,question,a,b,c,d,correct,explanation,created_at)
                             VALUES(?,?,?,?,?,?,?,?,?,?)""",vals); con.commit(); con.close()
    flash("Question added.", "ok"); return redirect(url_for("admin"))

@app.route("/admin/delete-question/<int:qid>", methods=["POST"])
@login_required
@admin_required
def delete_question(qid):
    con=db(); con.execute("DELETE FROM questions WHERE id=?",(qid,)); con.commit(); con.close()
    return redirect(url_for("admin"))

@app.route("/admin/user", methods=["POST"])
@login_required
@admin_required
def add_user():
    u=request.form.get("username","").strip()
    p=request.form.get("password","")
    role=request.form.get("role","student")
    if not u or not p: flash("Username and password are required.","error")
    else:
        con=db()
        try:
            con.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                        (u,hash_pw(p),role,datetime.now().isoformat())); con.commit(); flash("User created.","ok")
        except sqlite3.IntegrityError: flash("Username already exists.","error")
        con.close()
    return redirect(url_for("admin"))

@app.route("/admin/exam", methods=["POST"])
@login_required
@admin_required
def create_exam():
    f=request.form
    title=f.get("title","").strip()
    subject=f.get("subject","").strip()
    duration=int(f.get("duration",30)); pass_mark=int(f.get("pass_mark",50))
    count=int(f.get("question_count",20)); shuffle=1 if f.get("shuffle") else 0
    con=db()
    cur=con.execute("""INSERT INTO exams(title,subject,duration,pass_mark,question_count,shuffle,created_at)
                      VALUES(?,?,?,?,?,?,?)""",(title,subject,duration,pass_mark,count,shuffle,datetime.now().isoformat()))
    eid=cur.lastrowid
    qs=con.execute("SELECT id FROM questions WHERE subject=? ORDER BY RANDOM() LIMIT ?",(subject,count)).fetchall() if subject else con.execute("SELECT id FROM questions ORDER BY RANDOM() LIMIT ?",(count,)).fetchall()
    con.executemany("INSERT INTO exam_questions(exam_id,question_id) VALUES(?,?)",[(eid,x["id"]) for x in qs])
    con.commit(); con.close()
    flash(f"Exam created with {len(qs)} questions.", "ok"); return redirect(url_for("admin"))

@app.route("/exam/<int:eid>")
@login_required
def take_exam(eid):
    con=db(); exam=con.execute("SELECT * FROM exams WHERE id=?",(eid,)).fetchone()
    if not exam: abort(404)
    qs=con.execute("""SELECT q.* FROM questions q JOIN exam_questions eq ON eq.question_id=q.id
                      WHERE eq.exam_id=? ORDER BY q.id""",(eid,)).fetchall()
    con.close()
    if not qs: flash("This exam has no questions yet.","error"); return redirect(url_for("dashboard"))
    return render_template("exam.html",exam=exam,questions=qs)

@app.route("/exam/<int:eid>/submit", methods=["POST"])
@login_required
def submit_exam(eid):
    con=db(); exam=con.execute("SELECT * FROM exams WHERE id=?",(eid,)).fetchone()
    qs=con.execute("""SELECT q.* FROM questions q JOIN exam_questions eq ON eq.question_id=q.id
                      WHERE eq.exam_id=? ORDER BY q.id""",(eid,)).fetchall()
    if not exam: abort(404)
    score=0
    answers=[]
    for q in qs:
        sel=request.form.get(f"q{q['id']}")
        ok=1 if sel and sel.upper()==q["correct"].upper() else 0
        score+=ok; answers.append((q["id"],sel,ok))
    cur=con.execute("""INSERT INTO attempts(user_id,exam_id,score,total,started_at,submitted_at)
                       VALUES(?,?,?,?,?,?)""",(session["user_id"],eid,score,len(qs),
                       request.form.get("_started",datetime.now().isoformat()),datetime.now().isoformat()))
    aid=cur.lastrowid
    con.executemany("INSERT INTO answers(attempt_id,question_id,selected,correct) VALUES(?,?,?,?)",
                    [(aid,*x) for x in answers])
    con.commit(); con.close()
    return redirect(url_for("result",aid=aid))

@app.route("/result/<int:aid>")
@login_required
def result(aid):
    con=db()
    a=con.execute("""SELECT a.*,e.title,e.pass_mark FROM attempts a JOIN exams e ON e.id=a.exam_id
                     WHERE a.id=? AND a.user_id=?""",(aid,session["user_id"])).fetchone()
    if not a: abort(404)
    rows=con.execute("""SELECT q.*,an.selected,an.correct FROM answers an JOIN questions q ON q.id=an.question_id
                        WHERE an.attempt_id=? ORDER BY q.id""",(aid,)).fetchall()
    con.close()
    pct=round(100*a["score"]/a["total"],1) if a["total"] else 0
    return render_template("result.html",a=a,rows=rows,pct=pct)

@app.route("/api/questions")
@login_required
@admin_required
def api_questions():
    con=db(); rows=con.execute("SELECT * FROM questions ORDER BY id DESC").fetchall(); con.close()
    return jsonify([dict(r) for r in rows])

init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)), debug=True)
