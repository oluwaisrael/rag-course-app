"""Runs the real Streamlit page with fake models."""

import google.genai
import pytest
import sys
import types as pytypes
from streamlit.testing.v1 import AppTest

from tests.fakes import FakeClient, FakeEmbedder, FakeReranker, call_turn, text_turn


@pytest.fixture
def page(monkeypatch):
    models = pytypes.ModuleType("sentence_transformers")
    models.SentenceTransformer, models.CrossEncoder = FakeEmbedder, FakeReranker
    monkeypatch.setitem(sys.modules, "sentence_transformers", models)
    monkeypatch.setenv("GEMINI_API_KEY", "fake")

    def start(turns=()):
        client = FakeClient(turns)
        monkeypatch.setattr(google.genai, "Client", lambda: client)
        app = AppTest.from_file("../app.py", default_timeout=60).run()
        assert not app.exception
        return app
    return start


def test_upload_is_searchable_and_cited(page):
    app = page([call_turn(("search_notes", {"query": "zebra theorem"})),
                text_turn("It says 42 [S1].")])
    app.file_uploader[0].upload("mine.md", b"The zebra theorem equals 42.", "text/markdown").run()
    assert not app.exception
    assert "Your uploads / mine.md" in [box.label for box in app.checkbox]
    app.chat_input[0].set_value("What is the zebra theorem?").run()
    assert not app.exception and not app.error
    assert "It says 42 [S1]." in [m.value for m in app.markdown]
    assert "The zebra theorem equals 42." in [t.value for t in app.text]


def test_one_students_upload_is_not_in_another_session(page):
    first = page()
    first.file_uploader[0].upload("private.md", b"secret", "text/markdown").run()
    second = page()
    assert not any("private.md" in box.label for box in second.checkbox)


def test_missing_key_is_explained(page, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    assert "Missing Gemini API Key" in page().error[0].value
