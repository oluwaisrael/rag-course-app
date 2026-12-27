"""Quizzes made from notes, and teach-it-back."""

import copy

import pytest

import quiz
from tests.fakes import json_turn
from tests.test_app import gemini, web  # noqa: F401  (shared fixtures)

NOTE = {"text": "A tie has no sign, so it is dropped and n is reduced by one. " * 4,
        "metadata": {"course": "C", "filename": "a.pdf", "page": 2}}
DRAFT = {"topic": "Ties", "question": "What happens to a tie?", "correct": "It is dropped",
         "wrong": [{"text": t, "mistake": "You mixed it up."} for t in ("Plus", "Minus", "Half")],
         "explanation": "It has no sign.", "passage": 0,
         "evidence": "a tie has no sign, so it is dropped"}
UPLOAD = [{"name": "a.md", "passages": [{"text": NOTE["text"]}]}]


def right_letter():
    return ["ABCD"[quiz.build(DRAFT, [NOTE])["answer"]]]


def sat(accepted):
    return json_turn({"answers": [{"question": 1, "accepted": accepted}]})


def test_a_good_draft_becomes_a_question():
    q = quiz.build(DRAFT, [NOTE])
    assert q["options"][q["answer"]]["text"] == "It is dropped"
    assert sum("mistake" in o for o in q["options"]) == 3
    assert q["source"] == "C / a.pdf, page 2"


@pytest.mark.parametrize("change", [
    {"evidence": "ties count as a plus sign in this test"},   # not in the notes
    {"evidence": "a tie"},                                    # too short to prove anything
    {"passage": 7}, {"passage": -1}, {"passage": None},
    {"wrong": DRAFT["wrong"][:2]},
    {"correct": "plus"},                                      # same as a wrong option
    {"question": " "}, {"explanation": None},
])
def test_bad_drafts_are_thrown_away(change):
    assert quiz.build({**copy.deepcopy(DRAFT), **change}, [NOTE]) is None


def test_quiz_keeps_only_proven_questions(web, gemini):  # noqa: F811
    invented = {**DRAFT, "question": "Made up?", "evidence": "this sentence is nowhere in the notes"}
    gemini([json_turn({"questions": [invented, DRAFT, DRAFT]}), sat(right_letter())])
    reply = web.post("/api/quiz", json={"uploads": UPLOAD}).json()
    assert [q["question"] for q in reply["questions"]] == ["What happens to a tie?"]


@pytest.mark.parametrize("accepted", [[], ["A", "B"], None])
def test_unclear_questions_fail_the_blind_check(web, gemini, accepted):  # noqa: F811
    wrong = [x for x in "ABCD" if x != right_letter()[0]][:1]
    gemini([json_turn({"questions": [DRAFT]}), sat(wrong if accepted is None else accepted)])
    assert web.post("/api/quiz", json={"uploads": UPLOAD}).status_code == 502


def test_quiz_problems_are_explained(web, gemini):  # noqa: F811
    gemini([json_turn({"questions": []})])
    assert web.post("/api/quiz", json={}).status_code == 422
    assert web.post("/api/quiz", json={"uploads": UPLOAD}).status_code == 502


def test_quiz_passages_come_from_all_over():
    chunks = [{"text": "x" * 200, "n": i} for i in range(80)]
    picked = [c["n"] for c in quiz.spread(chunks)]
    assert len(set(picked)) == 8 and picked[0] < 10 and picked[-1] >= 70


TALK = [{"role": "user", "content": "You count signs."}]


def test_classmate_asks_then_reports(web, gemini):  # noqa: F811
    client = gemini([json_turn({"question": "What about ties?"}),
                     json_turn({"clear": ["Signs"], "missing": ["Ties"], "next": "Read ties.",
                                "wrong": [{"said": "n is 10", "correct": "n is 9"}, "junk"]})])
    body = {"topic": "sign test", "talk": TALK, "uploads": UPLOAD}
    assert web.post("/api/teach", json=body).json() == {"question": "What about ties?"}
    report = web.post("/api/teach", json={**body, "finish": True}).json()["report"]
    assert report["wrong"] == [{"said": "n is 10", "correct": "n is 9"}]
    prompt = client.requests[0]["contents"][0].parts[0].text
    assert "STUDENT: You count signs." in prompt and "dropped" in prompt


def test_broken_json_moves_to_the_next_model(web, gemini):  # noqa: F811
    from tests.fakes import text_turn
    client = gemini([text_turn("not json"), json_turn({"question": "Why?"})])
    assert web.post("/api/teach", json={"topic": "x", "talk": TALK}).json() == {"question": "Why?"}
    assert client.requests[0]["model"] != client.requests[1]["model"]
