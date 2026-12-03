import sqlite3
import threading

import numpy as np

from config import DB_PATH

_lock = threading.Lock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.executescript("""
CREATE TABLE IF NOT EXISTS students(
    student_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    uid        TEXT UNIQUE NOT NULL,
    embedding  BLOB NOT NULL,          -- 128 float64 face embedding, no photos stored
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS logs(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT DEFAULT (datetime('now','localtime')),
    uid        TEXT,
    student_id TEXT,
    name       TEXT,
    result     TEXT,                   -- granted / denied / unknown
    distance   REAL,
    device     TEXT
);
""")
_conn.commit()


def _q(sql, args=(), commit=False):
    with _lock:
        cur = _conn.execute(sql, args)
        if commit:
            _conn.commit()
        return [dict(r) for r in cur.fetchall()]


def add_student(student_id, name, uid, embedding):
    with _lock:
        # a card can belong to only one student: drop any old owner first
        _conn.execute("DELETE FROM students WHERE uid=? AND student_id<>?", (uid, student_id))
        _conn.execute(
            "INSERT OR REPLACE INTO students(student_id, name, uid, embedding) VALUES(?,?,?,?)",
            (student_id, name, uid, np.asarray(embedding, dtype=np.float64).tobytes()))
        _conn.commit()


def get_student_by_uid(uid):
    rows = _q("SELECT * FROM students WHERE uid=?", (uid,))
    if not rows:
        return None
    s = rows[0]
    s["embedding"] = np.frombuffer(s["embedding"], dtype=np.float64)
    return s


def list_students():
    return _q("SELECT student_id, name, uid, created_at FROM students ORDER BY name")


def delete_student(student_id):
    _q("DELETE FROM students WHERE student_id=?", (student_id,), commit=True)


def add_log(uid, student_id, name, result, distance, device):
    _q("INSERT INTO logs(uid, student_id, name, result, distance, device) VALUES(?,?,?,?,?,?)",
       (uid, student_id, name, result, distance, device), commit=True)


def get_logs(limit=50):
    return _q("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))


def attendance_on(date_str):
    """First successful check-in per student on a given YYYY-MM-DD."""
    return _q("""
        SELECT student_id, name, MIN(ts) AS first_seen
        FROM logs WHERE result='granted' AND date(ts)=?
        GROUP BY student_id ORDER BY first_seen""", (date_str,))
