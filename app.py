"""Flask server: serves the web page and the JSON API under /api."""
import os
import sqlite3
import uuid
from pathlib import Path

from flask import Flask, jsonify, request

import db
from quiz import QuestionBank

BASE_DIR = Path(__file__).resolve().parent
LANGUAGES = ("en", "ta")
MAX_TIME_MS = 60 * 60 * 1000  # longer gaps are recorded as one hour


def error(message, status):
    return jsonify({"error": message}), status


def create_app(db_path=None):
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    path = str(db_path or os.environ.get("QUIZ_DB") or BASE_DIR / "quiz.db")
    bank = QuestionBank(BASE_DIR / "questions.json")
    db.init_db(path)

    # Quizzes started since the server was launched. Only these can be continued,
    # so restarting the server begins afresh. Saved answers stay in the database.
    active_sessions = set()

    def state(answers):
        """What the browser needs to draw the current step of the quiz."""
        question_id = bank.next_question_id(answers)
        if question_id is None:
            return {"done": True, "question": None, "previous_feedback": None}

        question = bank.public_question(question_id)
        previous = None
        if question["is_followup"]:
            # Re-send the explanation so it survives a page reload.
            main_id = bank.questions[question["number"] - 1]["id"]
            main = next(a for a in answers if a["question_id"] == main_id)
            previous = bank.feedback(main_id, main["option_id"])
        return {"done": False, "question": question, "previous_feedback": previous}

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.post("/api/sessions")
    def create_session():
        body = request.get_json(silent=True)
        lang = body.get("lang", "en") if isinstance(body, dict) else "en"
        if lang not in LANGUAGES:
            return error("lang must be 'en' or 'ta'", 400)

        session_id = uuid.uuid4().hex
        with db.connect(path) as conn:
            db.create_session(conn, session_id, lang)
        active_sessions.add(session_id)
        return jsonify({"session_id": session_id, **state([])}), 201

    @app.get("/api/sessions/<session_id>/next")
    def next_question(session_id):
        with db.connect(path) as conn:
            if session_id not in active_sessions:
                return error("session not found", 404)
            answers = db.get_answers(conn, session_id)
        return jsonify(state(answers))

    @app.post("/api/sessions/<session_id>/answers")
    def submit_answer(session_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return error("expected a JSON object", 400)
        question_id = body.get("question_id")
        option_id = body.get("option_id")
        lang = body.get("lang", "en")
        if not isinstance(question_id, str) or not isinstance(option_id, str):
            return error("question_id and option_id are required", 400)
        if lang not in LANGUAGES:
            return error("lang must be 'en' or 'ta'", 400)
        time_ms = body.get("time_ms")  # optional: time spent on this question
        if time_ms is not None:
            # type() rather than isinstance(), because True is also an int.
            if type(time_ms) is not int or time_ms < 0:
                return error("time_ms must be a whole number, 0 or more", 400)
            time_ms = min(time_ms, MAX_TIME_MS)

        with db.connect(path) as conn:
            if session_id not in active_sessions:
                return error("session not found", 404)

            expected = bank.next_question_id(db.get_answers(conn, session_id))
            if question_id != expected:
                return error("this is not the current question", 409)

            option = bank.option(question_id, option_id)
            if option is None:
                return error("invalid option", 400)

            try:
                db.add_answer(
                    conn, session_id, question_id,
                    is_followup=bank.items[question_id]["is_followup"],
                    option_id=option_id,
                    is_correct=bool(option.get("correct")),
                    misconception_id=option.get("misconception"),
                    lang=lang,
                    time_ms=time_ms,
                )
            except sqlite3.IntegrityError:
                # Two identical requests raced; the UNIQUE constraint caught it.
                return error("question already answered", 409)

            following = bank.next_question_id(db.get_answers(conn, session_id))
            if following is None:
                db.complete_session(conn, session_id)

        if following is None:
            next_type = "done"
        else:
            next_type = "followup" if bank.items[following]["is_followup"] else "main"
        return jsonify({**bank.feedback(question_id, option_id), "next_type": next_type})

    @app.get("/api/sessions/<session_id>/summary")
    def summary(session_id):
        with db.connect(path) as conn:
            if session_id not in active_sessions:
                return error("session not found", 404)
            answers = db.get_answers(conn, session_id)
        if bank.next_question_id(answers) is not None:
            return error("quiz is not finished yet", 409)
        return jsonify(bank.summary(answers))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
