import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from backend import config


@contextmanager
def _conn():
    c = sqlite3.connect(config.SQLITE_PATH, timeout=10)
    try:
        with c:          # commit on success, roll back on error
            yield c
    finally:
        c.close()        # 'with c' alone does not close the connection


_initialized_path: str | None = None


def init() -> None:
    global _initialized_path
    with _conn() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS chats (owner TEXT, id TEXT, title TEXT, data TEXT, updated TEXT,"
            " PRIMARY KEY (owner, id))"
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS feedback (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   ts TEXT, question TEXT, answer TEXT, rating INTEGER, mode TEXT)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS query_log (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   ts TEXT, question TEXT, rewritten TEXT, mode TEXT,
                   n_hits INTEGER, latency_ms INTEGER)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS rate_limits (
                   ip TEXT, ts REAL)"""
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_rate_limits_ip_ts ON rate_limits (ip, ts)"
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS audit_log (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   ts TEXT, action TEXT, target TEXT, detail TEXT)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS users (
                   id TEXT PRIMARY KEY,
                   email TEXT UNIQUE,
                   name TEXT,
                   role TEXT,
                   department TEXT,
                   year TEXT,
                   pw_hash TEXT,
                   salt TEXT,
                   created TEXT)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                   token TEXT PRIMARY KEY,
                   user_id TEXT,
                   expires REAL,
                   created TEXT)"""
        )
    _initialized_path = config.SQLITE_PATH


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_feedback(question, answer, rating, mode) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO feedback (ts, question, answer, rating, mode) VALUES (?,?,?,?,?)",
            (_now(), question, answer, rating, mode),
        )


def log_query(question, rewritten, mode, n_hits, latency_ms) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO query_log (ts, question, rewritten, mode, n_hits, latency_ms)"
            " VALUES (?,?,?,?,?,?)",
            (_now(), question, rewritten, mode, n_hits, latency_ms),
        )


def list_chats(owner):
    with _conn() as c:
        rows = c.execute("SELECT id, title FROM chats WHERE owner=? ORDER BY updated DESC LIMIT 100", (owner,))
        return [{"id": r[0], "title": r[1]} for r in rows]


def get_chat(owner, cid):
    with _conn() as c:
        r = c.execute("SELECT id, title, data FROM chats WHERE owner=? AND id=?", (owner, cid)).fetchone()
    return {"id": r[0], "title": r[1], "msgs": json.loads(r[2])} if r else None


def save_chat(owner, cid, title, msgs):
    with _conn() as c:
        c.execute(
            "INSERT INTO chats (owner, id, title, data, updated) VALUES (?,?,?,?,?) "
            "ON CONFLICT(owner, id) DO UPDATE SET title=excluded.title, data=excluded.data, updated=excluded.updated",
            (owner, cid, title, json.dumps(msgs), _now()),
        )


def delete_chat(owner, cid):
    with _conn() as c:
        c.execute("DELETE FROM chats WHERE owner=? AND id=?", (owner, cid))


def check_rate_limit(ip: str, limit: int, window_sec: int = 60) -> bool:
    """Persistent SQLite sliding-window rate limit. Returns True if allowed."""
    if limit <= 0:
        return True
    if _initialized_path != config.SQLITE_PATH:
        init()
    now = datetime.now(timezone.utc).timestamp()
    cutoff = now - window_sec
    with _conn() as c:
        c.execute("DELETE FROM rate_limits WHERE ts < ?", (cutoff,))
        count = c.execute(
            "SELECT COUNT(*) FROM rate_limits WHERE ip=? AND ts >= ?", (ip, cutoff)
        ).fetchone()[0]
        if count >= limit:
            return False
        c.execute("INSERT INTO rate_limits (ip, ts) VALUES (?, ?)", (ip, now))
        return True


def add_audit(action: str, target: str, detail: str = "") -> None:
    if _initialized_path != config.SQLITE_PATH:
        init()
    with _conn() as c:
        c.execute(
            "INSERT INTO audit_log (ts, action, target, detail) VALUES (?,?,?,?)",
            (_now(), action, target, detail),
        )


def _hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1).hex()


def _user_dict(row) -> dict:
    return {
        "id": row[0],
        "email": row[1],
        "name": row[2],
        "role": row[3],
        "department": row[4],
        "year": row[5],
    }


def create_user(
    email: str,
    password: str,
    name: str,
    role: str = "student",
    department: str = "",
    year: str = "",
) -> dict:
    if _initialized_path != config.SQLITE_PATH:
        init()
    norm_email = email.strip().lower()
    uid = secrets.token_hex(12)
    salt = os.urandom(16)
    pw_hash = _hash_password(password, salt)
    with _conn() as c:
        existing = c.execute("SELECT 1 FROM users WHERE email=?", (norm_email,)).fetchone()
        if existing:
            raise ValueError("An account with this email already exists.")
        c.execute(
            "INSERT INTO users (id, email, name, role, department, year, pw_hash, salt, created)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (uid, norm_email, name.strip(), role, department.strip(), year.strip(), pw_hash, salt.hex(), _now()),
        )
    return {"id": uid, "email": norm_email, "name": name.strip(), "role": role, "department": department.strip(), "year": year.strip()}


def authenticate_user(email: str, password: str) -> dict | None:
    if _initialized_path != config.SQLITE_PATH:
        init()
    with _conn() as c:
        r = c.execute(
            "SELECT id, email, name, role, department, year, pw_hash, salt FROM users WHERE email=?",
            (email.strip().lower(),),
        ).fetchone()
    if not r:
        return None
    expected = _hash_password(password, bytes.fromhex(r[7]))
    if not hmac.compare_digest(expected, r[6]):
        return None
    return _user_dict(r[:6])


def create_session(user_id: str, ttl_days: int = 7) -> str:
    if _initialized_path != config.SQLITE_PATH:
        init()
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc).timestamp() + ttl_days * 86400
    with _conn() as c:
        c.execute(
            "INSERT INTO sessions (token, user_id, expires, created) VALUES (?,?,?,?)",
            (token, user_id, expires, _now()),
        )
    return token


def get_session_user(token: str) -> dict | None:
    if not token:
        return None
    if _initialized_path != config.SQLITE_PATH:
        init()
    now = datetime.now(timezone.utc).timestamp()
    with _conn() as c:
        r = c.execute(
            """SELECT u.id, u.email, u.name, u.role, u.department, u.year, s.expires
               FROM sessions s JOIN users u ON s.user_id = u.id
               WHERE s.token=?""",
            (token,),
        ).fetchone()
        if not r:
            return None
        if r[6] < now:
            c.execute("DELETE FROM sessions WHERE token=?", (token,))
            return None
    return _user_dict(r[:6])


def delete_session(token: str) -> None:
    if not token:
        return
    if _initialized_path != config.SQLITE_PATH:
        init()
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token,))


def update_user_profile(user_id: str, name: str, role: str, department: str, year: str) -> dict | None:
    if _initialized_path != config.SQLITE_PATH:
        init()
    with _conn() as c:
        c.execute(
            "UPDATE users SET name=?, role=?, department=?, year=? WHERE id=?",
            (name.strip(), role, department.strip(), year.strip(), user_id),
        )
        r = c.execute(
            "SELECT id, email, name, role, department, year FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
    return _user_dict(r) if r else None


def stats():
    with _conn() as c:
        q = c.execute("SELECT COUNT(*), AVG(latency_ms), SUM(n_hits=0) FROM query_log").fetchone()
        f = c.execute("SELECT SUM(rating=1), SUM(rating=-1) FROM feedback").fetchone()
    return {"questions": q[0] or 0, "avg_latency_ms": int(q[1] or 0), "not_found": int(q[2] or 0),
            "helpful": int(f[0] or 0), "not_helpful": int(f[1] or 0)}
