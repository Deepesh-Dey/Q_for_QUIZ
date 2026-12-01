import db
from app import create_app


def start(client, lang="en"):
    response = client.post("/api/sessions", json={"lang": lang})
    assert response.status_code == 201
    return response.get_json()


def answer(client, sid, question_id, option_id, lang="en"):
    return client.post(f"/api/sessions/{sid}/answers",
                       json={"question_id": question_id, "option_id": option_id, "lang": lang})


def wrong_option(bank, question_id, misconception=None):
    for option in bank.items[question_id]["question"]["options"]:
        if not option.get("correct") and misconception in (None, option["misconception"]):
            return option["id"]
    raise AssertionError("no matching wrong option")


def play(client, bank, choices=None):
    """Finish a quiz. `choices` maps question id to an option id; others are correct."""
    choices = choices or {}
    data = start(client)
    sid = data["session_id"]
    while not data["done"]:
        qid = data["question"]["id"]
        option = choices.get(qid, bank.correct_option(qid)["id"])
        assert answer(client, sid, qid, option).status_code == 200
        data = client.get(f"/api/sessions/{sid}/next").get_json()
    return sid


def statuses(client, sid):
    summary = client.get(f"/api/sessions/{sid}/summary").get_json()
    return {m["id"]: m["status"] for m in summary["misconceptions"]}


def test_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    response.close()


def test_new_session_returns_first_question_without_answers(client):
    data = start(client)
    assert data["question"]["id"] == "q1"
    for option in data["question"]["options"]:
        assert set(option) == {"id", "text"}


def test_happy_path(client, bank):
    sid = play(client, bank)
    summary = client.get(f"/api/sessions/{sid}/summary").get_json()
    assert summary["score"] == 5
    assert summary["total"] == 5
    assert summary["misconceptions"] == []
    assert len(summary["review"]) == 5


def test_wrong_answer_leads_to_followup_without_revealing_key(client, bank):
    sid = start(client)["session_id"]
    result = answer(client, sid, "q1", wrong_option(bank, "q1", "BIGGER_DENOMINATOR")).get_json()
    assert result["correct"] is False
    assert result["misconception"]["id"] == "BIGGER_DENOMINATOR"
    assert result["explanation"]["en"] and result["explanation"]["ta"]
    assert result["next_type"] == "followup"
    assert "correct_option_id" not in result

    data = client.get(f"/api/sessions/{sid}/next").get_json()
    assert data["question"]["id"] == "q1f"
    assert data["question"]["is_followup"] is True
    # The explanation is re-sent so a reload does not lose it.
    assert data["previous_feedback"]["misconception"]["id"] == "BIGGER_DENOMINATOR"
    assert "correct_option_id" not in data["previous_feedback"]

    followup = answer(client, sid, "q1f", bank.correct_option("q1f")["id"]).get_json()
    assert followup["correct"] is True
    assert followup["next_type"] == "main"


def test_wrong_followup_reveals_correct_answer(client, bank):
    sid = start(client)["session_id"]
    answer(client, sid, "q1", wrong_option(bank, "q1"))
    result = answer(client, sid, "q1f", wrong_option(bank, "q1f")).get_json()
    assert result["correct_option_id"] == bank.correct_option("q1f")["id"]
    assert result["reveal"]["answer"]


def test_last_answer_reports_done(client, bank):
    sid = start(client)["session_id"]
    for qid in ("q1", "q2", "q3", "q4", "q5"):
        result = answer(client, sid, qid, bank.correct_option(qid)["id"]).get_json()
    assert result["next_type"] == "done"


def test_out_of_order_and_duplicate_answers_are_rejected(client, bank):
    sid = start(client)["session_id"]
    assert answer(client, sid, "q2", "a").status_code == 409
    assert answer(client, sid, "q1f", "a").status_code == 409
    assert answer(client, sid, "q1", "a").status_code == 200
    assert answer(client, sid, "q1", "a").status_code == 409


def test_invalid_input_is_rejected(client):
    sid = start(client)["session_id"]
    assert answer(client, sid, "q1", "z").status_code == 400
    assert answer(client, sid, "q1", "a", lang="fr").status_code == 400
    assert client.post(f"/api/sessions/{sid}/answers", json=["q1"]).status_code == 400
    assert client.post(f"/api/sessions/{sid}/answers",
                       json={"question_id": "q1"}).status_code == 400
    assert client.post("/api/sessions", json={"lang": "fr"}).status_code == 400


def test_unknown_session(client):
    assert client.get("/api/sessions/nope/next").status_code == 404
    assert client.get("/api/sessions/nope/summary").status_code == 404
    assert answer(client, "nope", "q1", "a").status_code == 404


def test_summary_is_blocked_until_finished(client):
    sid = start(client)["session_id"]
    assert client.get(f"/api/sessions/{sid}/summary").status_code == 409


def test_answers_are_stored_in_the_database(client, bank, db_path):
    sid = start(client)["session_id"]
    option = wrong_option(bank, "q1", "BIGGER_DENOMINATOR")
    answer(client, sid, "q1", option, lang="ta")
    answer(client, sid, "q1f", bank.correct_option("q1f")["id"])

    with db.connect(db_path) as conn:
        rows = db.get_answers(conn, sid)
        session = db.get_session(conn, sid)
    assert [r["question_id"] for r in rows] == ["q1", "q1f"]
    assert rows[0]["option_id"] == option
    assert rows[0]["is_correct"] == 0
    assert rows[0]["misconception_id"] == "BIGGER_DENOMINATOR"
    assert rows[0]["lang"] == "ta"
    assert rows[0]["answered_at"]
    assert rows[1]["is_followup"] == 1
    assert rows[1]["misconception_id"] is None
    assert session["completed_at"] is None


def test_completed_time_is_saved(client, bank, db_path):
    sid = play(client, bank)
    with db.connect(db_path) as conn:
        assert db.get_session(conn, sid)["completed_at"]


def test_summary_recovered(client, bank):
    sid = play(client, bank, {"q2": wrong_option(bank, "q2", "ADD_ACROSS")})
    assert statuses(client, sid) == {"ADD_ACROSS": "recovered"}
    assert client.get(f"/api/sessions/{sid}/summary").get_json()["score"] == 4


def test_summary_likely_when_repeated_on_followup(client, bank):
    sid = play(client, bank, {
        "q2": wrong_option(bank, "q2", "ADD_ACROSS"),
        "q2f": wrong_option(bank, "q2f", "ADD_ACROSS"),
    })
    assert statuses(client, sid) == {"ADD_ACROSS": "likely"}


def test_summary_likely_across_two_questions(client, bank):
    sid = play(client, bank, {
        "q1": wrong_option(bank, "q1", "BIGGER_DENOMINATOR"),
        "q5": wrong_option(bank, "q5", "BIGGER_DENOMINATOR"),
    })
    assert statuses(client, sid) == {"BIGGER_DENOMINATOR": "likely"}


def test_summary_possible_when_followup_shows_a_different_mistake(client, bank):
    sid = play(client, bank, {
        "q2": wrong_option(bank, "q2", "ADD_ACROSS"),
        "q2f": wrong_option(bank, "q2f", "MULTIPLY_INSTEAD_OF_ADD"),
    })
    assert statuses(client, sid) == {
        "ADD_ACROSS": "possible", "MULTIPLY_INSTEAD_OF_ADD": "possible"}


def timed_answer(client, sid, question_id, option_id, time_ms):
    return client.post(f"/api/sessions/{sid}/answers",
                       json={"question_id": question_id, "option_id": option_id,
                             "time_ms": time_ms})


def test_report_includes_times_and_followups(client, bank, db_path):
    sid = start(client)["session_id"]
    timed_answer(client, sid, "q1", wrong_option(bank, "q1"), 9000)
    timed_answer(client, sid, "q1f", bank.correct_option("q1f")["id"], 3000)
    for qid in ("q2", "q3", "q4", "q5"):
        timed_answer(client, sid, qid, bank.correct_option(qid)["id"], 2000)

    summary = client.get(f"/api/sessions/{sid}/summary").get_json()
    assert summary["total_time_ms"] == 20000
    assert summary["average_time_ms"] == 3333
    assert summary["followups"] == {"fixed": 1, "total": 1}
    assert summary["review"][0]["time_ms"] == 9000
    with db.connect(db_path) as conn:
        assert db.get_answers(conn, sid)[0]["time_ms"] == 9000


def test_times_are_omitted_when_not_recorded(client, bank):
    sid = play(client, bank)  # sends no time_ms
    summary = client.get(f"/api/sessions/{sid}/summary").get_json()
    assert summary["total_time_ms"] is None
    assert summary["average_time_ms"] is None
    assert summary["followups"] == {"fixed": 0, "total": 0}


def test_invalid_time_is_rejected_and_long_time_is_capped(client, db_path):
    sid = start(client)["session_id"]
    for bad in (-1, 1.5, "10", True):
        assert timed_answer(client, sid, "q1", "a", bad).status_code == 400
    assert timed_answer(client, sid, "q1", "a", 10**12).status_code == 200
    with db.connect(db_path) as conn:
        assert db.get_answers(conn, sid)[0]["time_ms"] == 60 * 60 * 1000


def test_older_database_gets_the_time_column(tmp_path):
    path = tmp_path / "old.db"
    with db.connect(path) as conn:
        conn.executescript(db.SCHEMA.replace("    time_ms          INTEGER,\n", ""))
    db.init_db(path)
    db.init_db(path)  # running it again must be harmless
    with db.connect(path) as conn:
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(answers)")]
    assert columns.count("time_ms") == 1


def test_restarting_the_server_starts_afresh_but_keeps_answers(client, db_path):
    sid = start(client)["session_id"]
    answer(client, sid, "q1", "a")

    restarted = create_app(db_path).test_client()
    assert restarted.get(f"/api/sessions/{sid}/next").status_code == 404
    assert restarted.get(f"/api/sessions/{sid}/summary").status_code == 404
    assert answer(restarted, sid, "q2", "b").status_code == 404
    with db.connect(db_path) as conn:
        assert len(db.get_answers(conn, sid)) == 1
