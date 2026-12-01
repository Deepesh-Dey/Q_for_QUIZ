"""Quiz rules: which question comes next, and what the answers say about the student.

Nothing here touches the web or the database. Every function works from the
question bank plus a list of stored answers, which keeps it easy to test.
"""
import json

LIKELY = "likely"
POSSIBLE = "possible"
RECOVERED = "recovered"


class QuestionBank:
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.misconceptions = data["misconceptions"]
        self.questions = data["questions"]

        # Look up any question (main or follow-up) by its id.
        self.items = {}
        for number, question in enumerate(self.questions, start=1):
            self.items[question["id"]] = {
                "question": question, "number": number, "is_followup": False}
            followup = question["followup"]
            self.items[followup["id"]] = {
                "question": followup, "number": number, "is_followup": True}

    def option(self, question_id, option_id):
        for option in self.items[question_id]["question"]["options"]:
            if option["id"] == option_id:
                return option
        return None

    def correct_option(self, question_id):
        return next(o for o in self.items[question_id]["question"]["options"]
                    if o.get("correct"))

    def next_question_id(self, answers):
        """Return the id of the question the student should see now, or None.

        For each main question in order: if unanswered, ask it. If it was
        answered wrongly and its follow-up is unanswered, ask the follow-up.
        """
        by_id = {a["question_id"]: a for a in answers}
        for question in self.questions:
            main = by_id.get(question["id"])
            if main is None:
                return question["id"]
            followup_id = question["followup"]["id"]
            if not main["is_correct"] and followup_id not in by_id:
                return followup_id
        return None

    def public_question(self, question_id):
        """The question as sent to the browser: no correctness or misconception data."""
        item = self.items[question_id]
        question = item["question"]
        return {
            "id": question_id,
            "number": item["number"],
            "total": len(self.questions),
            "is_followup": item["is_followup"],
            "prompt": question["prompt"],
            "options": [{"id": o["id"], "text": o["text"]} for o in question["options"]],
        }

    def feedback(self, question_id, option_id):
        """What to tell the student about one answer."""
        item = self.items[question_id]
        question = item["question"]
        option = self.option(question_id, option_id)
        correct = bool(option.get("correct"))
        result = {
            "question_id": question_id,
            "option_id": option_id,
            "is_followup": item["is_followup"],
            "correct": correct,
            "misconception": None,
            "explanation": None,
        }
        if correct:
            # Follow-ups use a fixed "you've got it now" message in the UI.
            result["explanation"] = question.get("reinforce")
        else:
            mid = option["misconception"]
            result["misconception"] = {"id": mid, "name": self.misconceptions[mid]["name"]}
            result["explanation"] = option["explanation"]

        # A wrong main answer must not reveal the key: the follow-up comes next.
        if correct or item["is_followup"]:
            result["correct_option_id"] = self.correct_option(question_id)["id"]
        if item["is_followup"] and not correct:
            result["reveal"] = {
                "answer": self.correct_option(question_id)["text"],
                "reason": question["reveal"],
            }
        return result

    def summary(self, answers):
        """Score the quiz and classify each misconception that showed up.

        likely    : seen two or more times
        possible  : seen once and not fixed on the follow-up
        recovered : seen once on a main question, then the follow-up was right
        """
        by_id = {a["question_id"]: a for a in answers}
        evidence = {}
        for answer in answers:
            if answer["misconception_id"]:
                evidence.setdefault(answer["misconception_id"], []).append(answer)

        found = []
        for mid, rows in evidence.items():
            if len(rows) >= 2:
                status = LIKELY
            else:
                item = self.items[rows[0]["question_id"]]
                fixed = False
                if not item["is_followup"]:
                    followup_id = item["question"]["followup"]["id"]
                    followup = by_id.get(followup_id)
                    fixed = bool(followup and followup["is_correct"])
                status = RECOVERED if fixed else POSSIBLE

            info = self.misconceptions[mid]
            found.append({
                "id": mid,
                "name": info["name"],
                "description": info["description"],
                "tip": info["tip"],
                "status": status,
                "evidence_count": len(rows),
                "questions": [self._answer_detail(r) for r in rows],
            })

        order = {LIKELY: 0, POSSIBLE: 1, RECOVERED: 2}
        found.sort(key=lambda m: (order[m["status"]], m["questions"][0]["number"]))

        # Only report times if every answer has one, so a total is never partial.
        times = [a["time_ms"] for a in answers]
        timed = bool(times) and None not in times
        followups = [a for a in answers if a["is_followup"]]

        return {
            "total_time_ms": sum(times) if timed else None,
            "average_time_ms": round(sum(times) / len(times)) if timed else None,
            "followups": {
                "fixed": sum(1 for a in followups if a["is_correct"]),
                "total": len(followups),
            },
            "score": sum(1 for a in answers if a["is_correct"] and not a["is_followup"]),
            "total": len(self.questions),
            "misconceptions": found,
            "review": [self._answer_detail(a) for a in answers],
        }

    def _answer_detail(self, answer):
        question_id = answer["question_id"]
        item = self.items[question_id]
        return {
            "question_id": question_id,
            "number": item["number"],
            "is_followup": item["is_followup"],
            "prompt": item["question"]["prompt"],
            "chosen": self.option(question_id, answer["option_id"])["text"],
            "correct_answer": self.correct_option(question_id)["text"],
            "is_correct": bool(answer["is_correct"]),
            "time_ms": answer["time_ms"],
        }
