"""
Smart College Management System - Flask + SQLite backend
Run from project root: python -m pip install -r requirements.txt && python backend/app.py
Open: http://127.0.0.1:5000
"""
import os
import sqlite3
from datetime import date
from flask import Flask, g, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "database", "college.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "..", "database", "schema.sql")
FRONTEND_DIR = os.path.join(BASE_DIR, "..", "frontend")

TABLES = ["department", "course", "student", "enrollment",
          "attendance", "fee_payment", "marks", "event"]
EXAM_PRESETS = {"Mid-Term": 50, "End-Sem": 100, "Internal Assessment": 25, "Lab Practical": 100}

app = Flask(__name__, static_folder=None)


# ----------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(force=False):
    if force or not os.path.exists(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        with open(SCHEMA_PATH, encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.commit()
        conn.close()


def rows(sql, args=()):
    return [dict(r) for r in get_db().execute(sql, args).fetchall()]


def one(sql, args=()):
    r = get_db().execute(sql, args).fetchone()
    return dict(r) if r else None


def error(msg, code=400):
    return jsonify({"error": msg}), code


def body():
    return request.get_json(silent=True) or {}


def grade_info(pct):
    """Same grade scale as the frontend."""
    for limit, grade, pts, label in [(90, "O", 10, "Outstanding"), (80, "A+", 9, "Excellent"),
                                     (70, "A", 8, "Very Good"), (60, "B+", 7, "Good"),
                                     (50, "B", 6, "Above Average"), (40, "P", 5, "Pass")]:
        if pct >= limit:
            return {"grade": grade, "points": pts, "label": label}
    return {"grade": "F", "points": 0, "label": "Fail"}


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
    return resp


@app.errorhandler(sqlite3.IntegrityError)
def integrity(e):
    return error(f"Database constraint failed: {e}", 409)


# ----------------------------------------------------------------- whole DB
@app.get("/api/db")
def dump_db():
    """Every table as JSON - same shape as the frontend table state."""
    return jsonify({t: rows(f"SELECT * FROM {t}") for t in TABLES})


@app.put("/api/db")
def replace_db():
    """Replace all tables with the frontend's state (used by the HTML bridge)."""
    data = body()
    db = get_db()
    db.commit()
    db.execute("PRAGMA foreign_keys = OFF")
    try:
        for t in reversed(TABLES):
            db.execute(f"DELETE FROM {t}")
        for t in TABLES:
            cols = [r["name"] for r in db.execute(f"PRAGMA table_info({t})")]
            for row in data.get(t, []):
                use = [c for c in cols if c in row]
                db.execute(f"INSERT INTO {t} ({','.join(use)}) VALUES ({','.join('?' * len(use))})",
                           [row[c] for c in use])
        # drop orphans (e.g. fee/marks rows of a student deleted on the frontend)
        for t in ("enrollment", "attendance", "fee_payment", "marks"):
            db.execute(f"DELETE FROM {t} WHERE student_id NOT IN (SELECT student_id FROM student)")
        for t in ("enrollment", "attendance", "marks"):
            db.execute(f"DELETE FROM {t} WHERE course_id NOT IN (SELECT course_id FROM course)")
        db.commit()
    except sqlite3.Error as e:
        db.rollback()
        return error(f"Sync failed: {e}", 400)
    finally:
        db.execute("PRAGMA foreign_keys = ON")
    return jsonify({"message": "saved"})


@app.post("/api/reset")
def reset_db():
    init_db(force=True)
    return jsonify({"message": "Database restored to sample data"})


# ----------------------------------------------------------------- departments / courses
@app.get("/api/departments")
def list_departments():
    return jsonify(rows("SELECT * FROM department ORDER BY dept_id"))


@app.get("/api/courses")
def list_courses():
    return jsonify(rows("""
        SELECT c.*, d.dept_name,
               (SELECT COUNT(*) FROM enrollment e WHERE e.course_id = c.course_id) AS enrolled
        FROM course c JOIN department d ON d.dept_id = c.dept_id ORDER BY c.course_id"""))


@app.post("/api/courses")
def add_course():
    d = body()
    name = (d.get("course_name") or "").strip()
    if not name:
        return error("course_name is required")
    cur = get_db().execute("INSERT INTO course (course_name, credits, dept_id) VALUES (?,?,?)",
                           (name, int(d.get("credits", 3)), int(d.get("dept_id", 0))))
    get_db().commit()
    return jsonify(one("SELECT * FROM course WHERE course_id=?", (cur.lastrowid,))), 201


# ----------------------------------------------------------------- students
@app.get("/api/students")
def list_students():
    sql = """SELECT s.*, d.dept_name FROM student s
             JOIN department d ON d.dept_id = s.dept_id WHERE 1=1"""
    args = []
    q = request.args.get("q", "").strip()
    if q:
        sql += " AND (s.name LIKE ? OR s.roll_no LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if request.args.get("dept_id"):
        sql += " AND s.dept_id = ?"
        args.append(request.args["dept_id"])
    if request.args.get("year"):
        sql += " AND s.year = ?"
        args.append(request.args["year"])
    return jsonify(rows(sql + " ORDER BY s.student_id", args))


@app.post("/api/students")
def add_student():
    d = body()
    roll, name = (d.get("roll_no") or "").strip().upper(), (d.get("name") or "").strip()
    if not roll or not name:
        return error("roll_no and name are required")
    if one("SELECT 1 FROM student WHERE roll_no = ?", (roll,)):
        return error(f'Roll number "{roll}" is already assigned!', 409)
    cur = get_db().execute(
        "INSERT INTO student (roll_no, name, email, year, total_fee, dept_id) VALUES (?,?,?,?,?,?)",
        (roll, name, d.get("email", ""), int(d.get("year", 1)),
         float(d.get("total_fee", 0)), int(d.get("dept_id", 0))))
    get_db().commit()
    return jsonify(one("SELECT * FROM student WHERE student_id=?", (cur.lastrowid,))), 201


@app.delete("/api/students/<int:sid>")
def delete_student(sid):
    # enrollment, attendance, fees and marks are removed by ON DELETE CASCADE
    cur = get_db().execute("DELETE FROM student WHERE student_id = ?", (sid,))
    get_db().commit()
    return jsonify({"deleted": cur.rowcount})


@app.get("/api/students/<int:sid>/report")
def report_card(sid):
    s = one("""SELECT s.*, d.dept_name FROM student s
               JOIN department d ON d.dept_id = s.dept_id WHERE student_id = ?""", (sid,))
    if not s:
        return error("Student not found", 404)
    marks = rows("""SELECT m.*, c.course_name, c.credits FROM marks m
                    JOIN course c ON c.course_id = m.course_id WHERE m.student_id = ?""", (sid,))
    for m in marks:
        m["percentage"] = round(100 * m["marks_obtained"] / m["max_marks"], 1)
        m.update(grade_info(m["percentage"]))
    avg = round(sum(m["percentage"] for m in marks) / len(marks), 1) if marks else 0
    return jsonify({"student": s, "marks": marks, "average_percentage": avg,
                    "overall": grade_info(avg) if marks else None,
                    "attendance": one("SELECT * FROM v_attendance_summary WHERE student_id = ?", (sid,)),
                    "courses": rows("""SELECT c.* FROM enrollment e
                                       JOIN course c ON c.course_id = e.course_id
                                       WHERE e.student_id = ?""", (sid,))})


# ----------------------------------------------------------------- enrollment
@app.get("/api/enrollments")
def list_enrollments():
    return jsonify(rows("""SELECT e.student_id, e.course_id, s.name, s.roll_no, c.course_name
                           FROM enrollment e JOIN student s USING (student_id)
                           JOIN course c USING (course_id)"""))


@app.post("/api/enroll")
def enroll():
    d = body()
    sid, cid = int(d.get("student_id", 0)), int(d.get("course_id", 0))
    if one("SELECT 1 FROM enrollment WHERE student_id=? AND course_id=?", (sid, cid)):
        return error("Student is already enrolled in this course!", 409)
    get_db().execute("INSERT INTO enrollment (student_id, course_id) VALUES (?,?)", (sid, cid))
    get_db().commit()
    return jsonify({"student_id": sid, "course_id": cid}), 201


# ----------------------------------------------------------------- attendance
@app.get("/api/attendance")
def list_attendance():
    sql, args = """SELECT a.*, s.name, s.roll_no, c.course_name FROM attendance a
                   JOIN student s USING (student_id) JOIN course c USING (course_id) WHERE 1=1""", []
    for key, col in (("student_id", "a.student_id"), ("course_id", "a.course_id"), ("date", "a.att_date")):
        if request.args.get(key):
            sql += f" AND {col} = ?"
            args.append(request.args[key])
    return jsonify(rows(sql + " ORDER BY a.att_date DESC, a.att_id DESC", args))


@app.post("/api/attendance")
def mark_attendance():
    """Insert, or update if that student/course/date already has an entry."""
    d = body()
    sid, cid = int(d.get("student_id", 0)), int(d.get("course_id", 0))
    att_date, status = d.get("att_date") or date.today().isoformat(), d.get("status", "Present")
    if status not in ("Present", "Absent", "Late"):
        return error("status must be Present, Absent or Late")
    existed = one("SELECT 1 FROM attendance WHERE student_id=? AND course_id=? AND att_date=?",
                  (sid, cid, att_date))
    get_db().execute("""INSERT INTO attendance (student_id, course_id, att_date, status) VALUES (?,?,?,?)
                        ON CONFLICT(student_id, course_id, att_date) DO UPDATE SET status = excluded.status""",
                     (sid, cid, att_date, status))
    get_db().commit()
    return jsonify({"message": "updated" if existed else "logged"}), 200 if existed else 201


@app.post("/api/attendance/bulk-present")
def bulk_present():
    """Mark every enrolled student Present for today (if not already marked)."""
    today = date.today().isoformat()
    cur = get_db().execute("""
        INSERT OR IGNORE INTO attendance (student_id, course_id, att_date, status)
        SELECT student_id, course_id, ?, 'Present' FROM enrollment""", (today,))
    get_db().commit()
    return jsonify({"marked": cur.rowcount, "date": today})


# ----------------------------------------------------------------- marks
@app.get("/api/marks")
def list_marks():
    sql, args = """SELECT m.*, s.name, s.roll_no, c.course_name FROM marks m
                   JOIN student s USING (student_id) JOIN course c USING (course_id) WHERE 1=1""", []
    if request.args.get("student_id"):
        sql += " AND m.student_id = ?"
        args.append(request.args["student_id"])
    if request.args.get("exam_type"):
        sql += " AND m.exam_type = ?"
        args.append(request.args["exam_type"])
    out = rows(sql + " ORDER BY m.mark_id", args)
    for m in out:
        m["percentage"] = round(100 * m["marks_obtained"] / m["max_marks"], 1)
        m.update(grade_info(m["percentage"]))
    return jsonify(out)


@app.post("/api/marks")
def record_marks():
    d = body()
    got, mx = float(d.get("marks_obtained", -1)), float(d.get("max_marks", EXAM_PRESETS.get(d.get("exam_type"), 0)))
    if got < 0 or mx <= 0 or got > mx:
        return error("Marks obtained cannot exceed Maximum Marks!")
    get_db().execute("""INSERT INTO marks (student_id, course_id, exam_type, marks_obtained, max_marks)
                        VALUES (?,?,?,?,?)
                        ON CONFLICT(student_id, course_id, exam_type)
                        DO UPDATE SET marks_obtained = excluded.marks_obtained, max_marks = excluded.max_marks""",
                     (int(d["student_id"]), int(d["course_id"]), d["exam_type"], got, mx))
    get_db().commit()
    return jsonify({"message": "Examination marks saved"}), 201


@app.delete("/api/marks/<int:mid>")
def delete_marks(mid):
    cur = get_db().execute("DELETE FROM marks WHERE mark_id = ?", (mid,))
    get_db().commit()
    return jsonify({"deleted": cur.rowcount})


# ----------------------------------------------------------------- fees
@app.get("/api/fees")
def fee_ledger():
    return jsonify({"summary": rows("SELECT * FROM v_fee_summary ORDER BY student_id"),
                    "payments": rows("""SELECT p.*, s.name, s.roll_no FROM fee_payment p
                                        JOIN student s USING (student_id) ORDER BY p.pay_id DESC""")})


@app.get("/api/fees/<int:sid>")
def fee_receipt(sid):
    summary = one("SELECT * FROM v_fee_summary WHERE student_id = ?", (sid,))
    if not summary:
        return error("Student not found", 404)
    return jsonify({"summary": summary,
                    "payments": rows("SELECT * FROM fee_payment WHERE student_id = ? ORDER BY paid_on", (sid,))})


@app.post("/api/fees")
def pay_fee():
    d = body()
    amount = float(d.get("amount", 0))
    if amount <= 0:
        return error("Enter a valid positive installment amount.")
    cur = get_db().execute("INSERT INTO fee_payment (student_id, amount, paid_on) VALUES (?,?,?)",
                           (int(d["student_id"]), amount, date.today().isoformat()))
    get_db().commit()
    return jsonify(one("SELECT * FROM fee_payment WHERE pay_id = ?", (cur.lastrowid,))), 201


# ----------------------------------------------------------------- events
@app.get("/api/events")
def list_events():
    sql, args = "SELECT * FROM event", []
    if request.args.get("category") and request.args["category"] != "All":
        sql += " WHERE category = ?"
        args.append(request.args["category"])
    return jsonify(rows(sql + " ORDER BY event_date", args))


@app.post("/api/events")
def add_event():
    d = body()
    for f in ("title", "event_date", "category", "venue"):
        if not (d.get(f) or "").strip():
            return error(f"{f} is required")
    cur = get_db().execute(
        "INSERT INTO event (title, event_date, time_str, category, venue, description) VALUES (?,?,?,?,?,?)",
        (d["title"], d["event_date"], d.get("time_str", ""), d["category"], d["venue"], d.get("description", "")))
    get_db().commit()
    return jsonify(one("SELECT * FROM event WHERE event_id = ?", (cur.lastrowid,))), 201


@app.delete("/api/events/<int:eid>")
def delete_event(eid):
    cur = get_db().execute("DELETE FROM event WHERE event_id = ?", (eid,))
    get_db().commit()
    return jsonify({"deleted": cur.rowcount})


# ----------------------------------------------------------------- dashboard
@app.get("/api/dashboard")
def dashboard():
    fee = one("""SELECT COALESCE(SUM(total_fee),0) AS billed,
                        (SELECT COALESCE(SUM(amount),0) FROM fee_payment) AS collected FROM student""")
    att = one("""SELECT COUNT(*) AS total,
                        SUM(CASE WHEN status IN ('Present','Late') THEN 1 ELSE 0 END) AS attended
                 FROM attendance""")
    return jsonify({
        "total_students": one("SELECT COUNT(*) AS n FROM student")["n"],
        "total_courses": one("SELECT COUNT(*) AS n FROM course")["n"],
        "total_departments": one("SELECT COUNT(*) AS n FROM department")["n"],
        "fees": {"billed": fee["billed"], "collected": fee["collected"],
                 "pending": max(0, fee["billed"] - fee["collected"])},
        "attendance_pct": round(100 * (att["attended"] or 0) / att["total"], 1) if att["total"] else 0,
        "students_by_department": rows("""SELECT d.dept_name, COUNT(s.student_id) AS students
                                          FROM department d LEFT JOIN student s USING (dept_id)
                                          GROUP BY d.dept_id"""),
        "attendance_by_status": rows("SELECT status, COUNT(*) AS count FROM attendance GROUP BY status"),
        "upcoming_events": rows("SELECT * FROM event WHERE event_date >= date('now') ORDER BY event_date LIMIT 5"),
    })


# ----------------------------------------------------------------- frontend
@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
