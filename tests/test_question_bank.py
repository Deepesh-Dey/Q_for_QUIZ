"""The question content is data, so these tests guard against editing mistakes."""
import re

FRACTION = re.compile(r"\{\d+/\d+\}")


def all_items(bank):
    return [item["question"] for item in bank.items.values()]


def assert_bilingual(text):
    for lang in ("en", "ta"):
        assert text.get(lang, "").strip(), f"missing {lang} text in {text}"
    # Both languages must show the same fractions.
    assert sorted(FRACTION.findall(text["en"])) == sorted(FRACTION.findall(text["ta"])), text


def test_five_questions_each_with_a_followup(bank):
    assert len(bank.questions) == 5
    assert len(bank.items) == 10
    assert all(q["followup"]["id"] for q in bank.questions)


def test_each_question_has_three_options_and_one_correct(bank):
    for question in all_items(bank):
        assert len(question["options"]) == 3
        assert len({o["id"] for o in question["options"]}) == 3
        assert sum(bool(o.get("correct")) for o in question["options"]) == 1


def test_every_wrong_option_is_mapped_and_explained(bank):
    for question in all_items(bank):
        for option in question["options"]:
            assert_bilingual(option["text"])
            if option.get("correct"):
                assert "misconception" not in option
            else:
                assert option["misconception"] in bank.misconceptions
                assert_bilingual(option["explanation"])


def test_followup_tests_the_same_misconceptions(bank):
    for question in bank.questions:
        main = {o.get("misconception") for o in question["options"]}
        followup = {o.get("misconception") for o in question["followup"]["options"]}
        assert main == followup, question["id"]


def test_prompts_and_misconceptions_are_bilingual(bank):
    for question in bank.questions:
        assert_bilingual(question["prompt"])
        assert_bilingual(question["reinforce"])
        assert_bilingual(question["followup"]["prompt"])
        assert_bilingual(question["followup"]["reveal"])
    for info in bank.misconceptions.values():
        for field in ("name", "description", "tip"):
            assert_bilingual(info[field])


def test_every_misconception_is_used(bank):
    used = {o["misconception"] for q in all_items(bank)
            for o in q["options"] if not o.get("correct")}
    assert used == set(bank.misconceptions)


def test_correct_option_position_varies(bank):
    positions = {bank.correct_option(q["id"])["id"] for q in bank.questions}
    assert len(positions) == 3
