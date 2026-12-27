import base64
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from google.genai import errors

import app as server
from tests.fakes import FakeClient, call_turn, text_turn


@pytest.fixture
def web(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(server, "_course_library", None)
    server._recent.clear()
    server._busy_at.clear()
    return TestClient(server.app)


@pytest.fixture
def gemini(monkeypatch, web):
    def start(turns):
        client = FakeClient(turns)
        monkeypatch.setenv("GEMINI_API_KEY", "fake")
        monkeypatch.setattr(server.genai, "Client", lambda **options: client)
        return client
    return start


def lines(reply):
    return [json.loads(text) for text in reply.text.splitlines()]


def test_pages_and_data_load_without_a_key(web):
    assert "UniRAG" in web.get("/").text
    assert web.get("/api/status").json()["ai"] is False
    assert web.get("/api/health").json() == {"calculator": True}
    assert len(web.get("/api/questions").json()["questions"]) == 48
    assert web.get("/api/results").status_code == 200


def test_asking_without_a_key_is_explained(web):
    reply = web.post("/api/ask", json={"question": "hi"})
    assert reply.status_code == 503 and "isn't connected" in reply.json()["detail"]


def test_upload_then_ask_uses_the_upload(web, gemini):
    gemini([call_turn(("search_notes", {"query": "zebra theorem"})),
            text_turn("It says 42 [S1].\nCONFIDENCE: 90")])
    read = web.post("/api/files", files={"file": ("mine.md", b"The zebra theorem equals 42.")}).json()
    assert read["passages"][0]["vector"]
    events = lines(web.post("/api/ask", json={
        "question": "zebra?", "uploads": [{"name": read["name"], "passages": read["passages"]}]}))
    assert events[0]["step"]["output"]["results"][0]["text"] == "The zebra theorem equals 42."
    assert events[1]["answer"] == "It says 42 [S1]." and events[1]["confidence"] == 90
    assert events[1]["sources"][0]["title"] == "Your uploads / mine.md"


def test_a_photo_reaches_the_model(web, gemini):
    client = gemini([text_turn("Line 2 is wrong.")])
    jpeg = b"\xff\xd8\xff" + b"0" * 50
    reply = web.post("/api/ask", json={"question": "mark", "photo": base64.b64encode(jpeg).decode()})
    assert lines(reply)[0]["answer"] == "Line 2 is wrong."
    assert client.requests[0]["contents"][0].parts[0].inline_data.data == jpeg


@pytest.mark.parametrize("photo", ["not base64!", base64.b64encode(b"<svg>").decode()])
def test_a_bad_photo_is_refused(web, gemini, photo):
    gemini([])
    assert web.post("/api/ask", json={"question": "mark", "photo": photo}).status_code == 415


def test_the_same_server_answers_twice(web, gemini):
    gemini([text_turn("One."), text_turn("Two.")])
    body = {"question": "hi", "files": web.get("/api/status").json()["files"]}
    assert [lines(web.post("/api/ask", json=body))[0].get("answer") for _ in range(2)] == ["One.", "Two."]


def test_uploads_are_not_kept_on_the_server(web):
    web.post("/api/files", files={"file": ("private.md", b"secret")})
    assert not any("private" in name for name in web.get("/api/status").json()["files"])


def test_uploads_work_without_a_key(web):
    read = web.post("/api/files", files={"file": ("a.txt", b"hello")}).json()
    assert read["passages"] == [{"text": "hello", "page": None, "vector": None}]


@pytest.mark.parametrize("name,data,code", [
    ("a.exe", b"x", 415), ("a.pdf", b"not a pdf", 422), ("a.txt", b"  ", 422),
    ("a.txt", b"x" * 4_000_001, 413)])
def test_bad_files_are_refused(web, name, data, code):
    assert web.post("/api/files", files={"file": (name, data)}).status_code == code


def test_a_busy_model_is_replaced(web, gemini):
    busy = errors.ServerError(503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}})
    client = gemini([busy, text_turn("Backup here."), text_turn("Again.")])
    events = lines(web.post("/api/ask", json={"question": "hi"}))
    assert events[0] == {"restart": True} and events[1]["answer"] == "Backup here."
    web.post("/api/ask", json={"question": "hi"})  # goes straight to the one that worked
    assert [r["model"] for r in client.requests] == [
        "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.1-flash-lite"]


def test_a_short_busy_spell_is_survived(web, gemini):
    busy = errors.ServerError(503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}})
    client = gemini([busy, busy, text_turn("Back.")])
    assert lines(web.post("/api/ask", json={"question": "hi"}))[-1]["answer"] == "Back."
    assert client.requests[2]["model"] == client.requests[0]["model"]


def test_all_models_busy_is_explained(web, gemini):
    busy = errors.ServerError(503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}})
    gemini([busy] * 4)
    events = lines(web.post("/api/ask", json={"question": "hi"}))
    assert "busy" in events[-1]["error"] and "overloaded" not in events[-1]["error"]


def test_gemini_failure_does_not_leak_details(web, gemini):
    gemini([])  # no scripted turns, so the fake breaks
    events = lines(web.post("/api/ask", json={"question": "hi"}))
    assert list(events[0]) == ["error"] and "pop" not in events[0]["error"]


def test_too_many_requests_are_slowed(web):
    codes = [web.post("/api/files", files={"file": ("a.txt", b"x")}).status_code for _ in range(13)]
    assert codes[:12] == [200] * 12 and codes[12] == 429


@pytest.fixture
def whatsapp(monkeypatch, web):
    for name in ("TOKEN", "PHONE_ID", "VERIFY_TOKEN", "APP_SECRET"):
        monkeypatch.setenv(f"WHATSAPP_{name}", name.lower())
    sent = []
    monkeypatch.setattr(server.whatsapp, "send", lambda to, message, setup: sent.append((to, message)))

    def post(message, secret="app_secret"):
        body = json.dumps({"entry": [{"changes": [{"value": {"messages": [
            {"from": "234", **message}]}}]}]}).encode()
        mark = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return web.post("/api/whatsapp", content=body, headers={"x-hub-signature-256": mark}).status_code
    return post, sent, web


def test_whatsapp_quiz_from_start_to_marking(whatsapp):
    post, sent, _ = whatsapp
    assert post({"text": {"body": "hi"}}) == 200
    rows = sent[0][1]["interactive"]["action"]["sections"][0]["rows"]
    assert rows[1]["id"] == "c:STA323"
    post({"interactive": {"list_reply": {"id": "c:STA323"}}})
    answers = sent[1][1]["interactive"]["action"]["sections"][0]["rows"]
    question = server.questions.BY_ID[answers[0]["id"].split(":")[1]]
    wrong = (question["answer"] + 1) % 4
    post({"interactive": {"list_reply": {"id": answers[wrong]["id"]}}})
    assert question["options"][wrong]["mistake"] in sent[2][1]["text"]["body"]
    assert sent[3][1]["type"] == "interactive"


def test_whatsapp_rejects_forgeries_and_survives_nonsense(whatsapp):
    post, sent, web = whatsapp
    assert post({"text": {"body": "hi"}}, secret="wrong") == 403 and not sent
    assert post({"interactive": {"list_reply": {"id": "a:nope:9"}}}) == 200
    assert web.get("/api/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "bad"}).status_code == 403
    good = web.get("/api/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify_token", "hub.challenge": "77"})
    assert good.text == "77"


def test_whatsapp_messages_fit_metas_limits():
    for question in server.questions.BANK["questions"]:
        [message] = server.whatsapp._ask(question["course"], lambda pool: question)
        part = message["interactive"]
        assert len(part["body"]["text"]) <= 1024 and len(part["action"]["button"]) <= 20
        for row in part["action"]["sections"][0]["rows"]:
            assert len(row["title"]) <= 24 and len(row["description"]) <= 72 and len(row["id"]) <= 200
