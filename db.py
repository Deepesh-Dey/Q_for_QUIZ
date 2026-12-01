"""SQLite storage. Plain sqlite3 from the standard library, no ORM."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id           TEXT PRIMARY KEY,
    lang         TEXT NOT NULL,
    started_at   TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS answers (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT NOT NULL REFERENCES sessions(id),
    question_id      TEXT NOT NULL,
    is_followup      INTEGER NOT NULL,
    option_id        TEXT NOT NULL,
    is_correct       INTEGER NOT NULL,
    misconception_id TEXT,
    lang             TEXT NOT NULL,
    answered_at      TEXT NOT NULL,
    time_ms          INTEGER,
    UNIQUE (session_id, question_id)
);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect(path):
    """Open a connection, commit if the block succeeds, and always close it."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:  # commits on success, rolls back on error
            yield conn
    finally:
        conn.close()


def init_db(path):
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        # Databases created before timing was added get the new column.
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(answers)")]
        if "time_ms" not in columns:
            conn.execute("ALTER TABLE answers ADD COLUMN time_ms INTEGER")


def create_session(conn, session_id, lang):
    conn.execute(
        "INSERT INTO sessions (id, lang, started_at) VALUES (?, ?, ?)",
        (session_id, lang, now()),
    )


def get_session(conn, session_id):
    return conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()


def get_answers(conn, session_id):
    return conn.execute(
        "SELECT * FROM answers WHERE session_id = ? ORDER BY id", (session_id,)
    ).fetchall()


def add_answer(conn, session_id, question_id, is_followup, option_id,
               is_correct, misconception_id, lang, time_ms=None):
    conn.execute(
        """INSERT INTO answers (session_id, question_id, is_followup, option_id,
                                is_correct, misconception_id, lang, answered_at, time_ms)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (session_id, question_id, int(is_followup), option_id,
         int(is_correct), misconception_id, lang, now(), time_ms),
    )


def complete_session(conn, session_id):
    conn.execute("UPDATE sessions SET completed_at = ? WHERE id = ?", (now(), session_id))
