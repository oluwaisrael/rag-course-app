"""The practice questions, which are also the public benchmark."""

import json
from pathlib import Path

FOLDER = Path(__file__).parent / "benchmark"
BANK = json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))
BY_ID = {question["id"]: question for question in BANK["questions"]}


def results():
    """Latest evaluation results, or None if it has never been run."""
    file = FOLDER / "results.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None
