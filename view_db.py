"""Print the latest quiz session and its stored answers.

Usage: python view_db.py
"""
import os
import sys
from pathlib import Path

import db

path = os.environ.get("QUIZ_DB") or Path(__file__).resolve().parent / "quiz.db"

if not Path(path).exists():
    sys.exit("No database yet. Run the app and answer a question first.")


def print_table(rows, columns):
    widths = [max([len(c)] + [len(str(r[c] if r[c] is not None else "-")) for r in rows])
              for c in columns]
    print("  ".join(c.ljust(w) for c, w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(str(row[c] if row[c] is not None else "-").ljust(w)
                        for c, w in zip(columns, widths)))


with db.connect(path) as conn:
    session = conn.execute("SELECT * FROM sessions ORDER BY rowid DESC LIMIT 1").fetchone()
    if session is None:
        sys.exit("No sessions yet.")
    print("Latest session")
    print_table([session], ["id", "lang", "started_at", "completed_at"])
    print("\nAnswers")
    print_table(db.get_answers(conn, session["id"]),
                ["id", "question_id", "is_followup", "option_id", "is_correct",
                 "misconception_id", "lang", "time_ms", "answered_at"])
