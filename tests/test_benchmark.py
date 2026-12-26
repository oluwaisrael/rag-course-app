import json

import pytest
from sympy import sympify

from evals.run import VERSIONS, read_reply, squash, summarise
from evals.stats import brier, calibration, mcnemar, wilson
from extract import extract_and_chunk_all
from questions import BANK, FOLDER
from solver import evaluate


def test_every_question_is_well_formed():
    for q in BANK["questions"]:
        assert q["course"] in BANK["courses"] and len({o["text"] for o in q["options"]}) == 4
        assert [i for i, o in enumerate(q["options"]) if "mistake" not in o] == [q["answer"]]


@pytest.mark.parametrize("q", [q for q in BANK["questions"] if "check" in q], ids=lambda q: q["id"])
def test_numeric_answers_are_computed_not_trusted(q):
    result = evaluate(q["check"]["code"]).splitlines()[-1].split(" = ", 1)[1]
    assert float(sympify(result)) == pytest.approx(q["check"]["expected"], abs=1e-3)


def test_search_evidence_exists_in_the_notes():
    passages = [squash(c["text"]) for c in extract_and_chunk_all()]
    for item in json.loads((FOLDER / "retrieval.json").read_text()):
        assert any(squash(item["evidence"]) in p for p in passages), item


def test_statistics_by_hand():
    assert wilson(8, 10) == pytest.approx([0.4902, 0.9433], abs=1e-3)
    # second version gains 7, loses 2: the sign test with n = 9
    first, second = [0] * 7 + [1] * 2 + [1] * 5, [1] * 7 + [0] * 2 + [1] * 5
    assert mcnemar(first, second) == pytest.approx(92 / 512)
    assert mcnemar([1, 1], [1, 1]) == 1
    assert brier([0.8, 0.6], [1, 0]) == pytest.approx(0.2)
    perfect = calibration([0.75] * 4, [1, 1, 1, 0])
    assert perfect["ece"] == pytest.approx(0)
    assert calibration([1.0] * 4, [1, 1, 0, 0])["ece"] == pytest.approx(0.5)


def test_reply_reading_and_summary():
    assert read_reply("so\nANSWER: C", 80) == (2, 80)
    assert read_reply("no idea", None) == (None, None)
    done = {(v, i): {"correct": v == "Full UniRAG", "confidence": 100} for v in VERSIONS for i in "abc"}
    summary = summarise(done, list("abc"))
    assert summary["rows"][0]["accuracy"] == 1 and summary["rows"][3]["p_value"] == 0.25
    assert summary["calibration"]["ece"] == 0
