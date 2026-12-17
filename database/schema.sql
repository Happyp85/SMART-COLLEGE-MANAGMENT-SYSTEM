-- ============================================================
-- Smart College Management System  |  SQLite schema
-- Mirrors the tables used by the frontend (index.html)
-- ============================================================
PRAGMA foreign_keys = ON;

DROP VIEW  IF EXISTS v_fee_summary;
DROP VIEW  IF EXISTS v_attendance_summary;
DROP TABLE IF EXISTS marks;
DROP TABLE IF EXISTS fee_payment;
DROP TABLE IF EXISTS attendance;
DROP TABLE IF EXISTS enrollment;
DROP TABLE IF EXISTS event;
DROP TABLE IF EXISTS student;
DROP TABLE IF EXISTS course;
DROP TABLE IF EXISTS department;

-- ---------- Master tables ----------
CREATE TABLE department (
    dept_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    dept_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE course (
    course_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    course_name  TEXT NOT NULL,
    credits      INTEGER NOT NULL CHECK (credits BETWEEN 1 AND 10),
    dept_id      INTEGER NOT NULL,
    FOREIGN KEY (dept_id) REFERENCES department(dept_id) ON DELETE RESTRICT
);

CREATE TABLE student (
    student_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no     TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    email       TEXT,
    year        INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    total_fee   REAL NOT NULL DEFAULT 0 CHECK (total_fee >= 0),
    dept_id     INTEGER NOT NULL,
    FOREIGN KEY (dept_id) REFERENCES department(dept_id) ON DELETE RESTRICT
);

-- ---------- Relationship / transaction tables ----------
CREATE TABLE enrollment (
    student_id  INTEGER NOT NULL,
    course_id   INTEGER NOT NULL,
    PRIMARY KEY (student_id, course_id),
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id)  REFERENCES course(course_id)   ON DELETE CASCADE
);

CREATE TABLE attendance (
    att_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL,
    course_id   INTEGER NOT NULL,
    att_date    TEXT NOT NULL,                       -- YYYY-MM-DD
    status      TEXT NOT NULL CHECK (status IN ('Present','Absent','Late')),
    UNIQUE (student_id, course_id, att_date),        -- one entry per student/course/day
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id)  REFERENCES course(course_id)   ON DELETE CASCADE
);

CREATE TABLE fee_payment (
    pay_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL,
    amount      REAL NOT NULL CHECK (amount > 0),
    paid_on     TEXT NOT NULL DEFAULT (date('now')),
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE
);

CREATE TABLE marks (
    mark_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL,
    course_id       INTEGER NOT NULL,
    exam_type       TEXT NOT NULL
                    CHECK (exam_type IN ('Mid-Term','End-Sem','Internal Assessment','Lab Practical')),
    marks_obtained  REAL NOT NULL CHECK (marks_obtained >= 0),
    max_marks       REAL NOT NULL CHECK (max_marks > 0),
    CHECK (marks_obtained <= max_marks),
    UNIQUE (student_id, course_id, exam_type),
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id)  REFERENCES course(course_id)   ON DELETE CASCADE
);

CREATE TABLE event (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    event_date   TEXT NOT NULL,
    time_str     TEXT,
    category     TEXT NOT NULL,
    venue        TEXT NOT NULL,
    description  TEXT
);

-- ---------- Indexes ----------
CREATE INDEX idx_student_dept   ON student(dept_id);
CREATE INDEX idx_course_dept    ON course(dept_id);
CREATE INDEX idx_att_student    ON attendance(student_id);
CREATE INDEX idx_att_date       ON attendance(att_date);
CREATE INDEX idx_fee_student    ON fee_payment(student_id);
CREATE INDEX idx_marks_student  ON marks(student_id);

-- ---------- Views (used by dashboard / reports) ----------
CREATE VIEW v_fee_summary AS
SELECT s.student_id, s.roll_no, s.name, s.total_fee,
       COALESCE(SUM(p.amount), 0)                 AS paid,
       s.total_fee - COALESCE(SUM(p.amount), 0)   AS pending
FROM student s LEFT JOIN fee_payment p ON p.student_id = s.student_id
GROUP BY s.student_id;

CREATE VIEW v_attendance_summary AS
SELECT s.student_id, s.roll_no, s.name,
       COUNT(a.att_id)                                                    AS total_classes,
       SUM(CASE WHEN a.status IN ('Present','Late') THEN 1 ELSE 0 END)    AS attended,
       ROUND(100.0 * SUM(CASE WHEN a.status IN ('Present','Late') THEN 1 ELSE 0 END)
             / NULLIF(COUNT(a.att_id), 0), 1)                             AS attendance_pct
FROM student s LEFT JOIN attendance a ON a.student_id = s.student_id
GROUP BY s.student_id;

-- ============================================================
-- Sample data (same as the frontend's demo data)
-- ============================================================
INSERT INTO department (dept_id, dept_name) VALUES
 (1,'Computer Science'),(2,'Electronics'),(3,'Mechanical Engineering');

INSERT INTO course (course_id, course_name, credits, dept_id) VALUES
 (1,'Database Management Systems',4,1),
 (2,'Data Structures & Algorithms',4,1),
 (3,'Digital Electronics',3,2),
 (4,'Thermodynamics',3,3),
 (5,'Operating Systems',4,1);

INSERT INTO student (student_id, roll_no, name, email, year, total_fee, dept_id) VALUES
 (1,'CS101','Aarav Sen','aarav@college.edu',1,60000,1),
 (2,'CS102','Priya Das','priya@college.edu',2,60000,1),
 (3,'EC201','Rahul Roy','rahul@college.edu',3,55000,2),
 (4,'ME301','Ananya Chatterjee','ananya@college.edu',3,55000,3),
 (5,'CS103','Vikram Aditya','vikram@college.edu',2,60000,1);

INSERT INTO enrollment (student_id, course_id) VALUES
 (1,1),(1,2),(1,5),(2,1),(2,2),(3,3),(4,4),(5,1),(5,5);

INSERT INTO attendance (student_id, course_id, att_date, status) VALUES
 (1,1,'2026-11-01','Present'),(1,2,'2026-11-01','Present'),
 (2,1,'2026-11-01','Absent'), (3,3,'2026-11-01','Present'),
 (1,1,'2026-11-02','Present'),(2,1,'2026-11-02','Present'),
 (4,4,'2026-11-02','Present'),(5,1,'2026-11-02','Late'),
 (1,1,'2026-11-03','Present'),(2,1,'2026-11-03','Present');

INSERT INTO fee_payment (student_id, amount, paid_on) VALUES
 (1,60000,'2026-10-12'),(2,35000,'2026-10-19'),(3,55000,'2026-10-25'),
 (4,25000,'2026-11-01'),(5,40000,'2026-11-02');

INSERT INTO marks (student_id, course_id, exam_type, marks_obtained, max_marks) VALUES
 (1,1,'Mid-Term',45,50),(1,1,'End-Sem',91,100),(1,2,'Mid-Term',43,50),
 (2,1,'Mid-Term',38,50),(2,1,'End-Sem',78,100),
 (3,3,'Mid-Term',46,50),(3,3,'Lab Practical',94,100),
 (4,4,'Mid-Term',39,50),(5,1,'Mid-Term',41,50);

INSERT INTO event (title, event_date, time_str, category, venue, description) VALUES
 ('Mid-Term DBMS & Data Structures Exam','2026-11-12','10:00 AM - 01:00 PM','Exam','Academic Block 2, Exam Hall B','Compulsory pen-and-paper theory assessment for all enrolled 1st and 2nd year CSE students.'),
 ('Innovate 2026: Annual Tech Symposium','2026-11-18','09:30 AM onwards','Tech Symposium','University Main Auditorium','24-hour Hackathon, robotics arena, project exhibits, and keynote sessions from tech leaders.'),
 ('Workshop: Cloud & Full-Stack Engineering','2026-11-24','02:00 PM - 05:00 PM','Workshop','Central Computing Lab 4','Hands-on developer bootcamp covering Docker, REST APIs, Flask, and relational database indexing.'),
 ('Winter Cultural Fest & Alumni Meet','2026-12-10','04:00 PM - 09:00 PM','Cultural','Open Air Amphitheatre','Annual musical evening, drama performances, and felicitation of distinguished alumni.');
