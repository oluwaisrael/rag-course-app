"""The web server: a small JSON API, plus the pages in public/."""

import base64
import hmac
import io
import json
import logging
import threading
import time
from collections import defaultdict, deque
from functools import cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

import config
import questions
import quiz
import teach
import whatsapp
from agent import Tutor, should_switch
from extract import extract_and_chunk_all, file_id, read_file
from retrieval import Embedder, Library, pack, unpack
from solver import calculate
from wiki_fallback import wikipedia_search

log = logging.getLogger("unirag")
app = FastAPI(title="UniRAG", docs_url=None, redoc_url=None, openapi_url=None)
ROOT = Path(__file__).parent
UPLOADS = "Your uploads"

_course_library = None
_lock = threading.Lock()
_recent = defaultdict(deque)
_busy_at = {}  # model name -> when it last let us down


def gemini():
    """Fail fast: another model or word search takes over, so don't sit retrying."""
    return genai.Client(http_options=types.HttpOptions(
        timeout=config.MODEL_TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)))


def models():
    """Usual order, but a model that was busy in the last 5 minutes goes last."""
    names = [config.GEMINI_MODEL, *config.BACKUP_MODELS]
    return sorted(names, key=lambda n: time.monotonic() - _busy_at.get(n, float("-inf")) < 300)


def embedder():
    return Embedder(gemini()) if config.ai_ready() else None


def try_embedding(action):
    """Meaning search is a bonus. If Gemini is down, word search still works."""
    try:
        return action()
    except Exception as error:
        log.warning("Embedding failed, using word search only: %s", str(error)[:300])
        return None


def course_library():
    """Course files, read once per server and shared by everybody."""
    global _course_library
    with _lock:
        lacks_vectors = _course_library and _course_library.chunks and _course_library.vectors[0] is None
        if _course_library is None or (config.ai_ready() and lacks_vectors):
            chunks = (_course_library.chunks if _course_library
                      else extract_and_chunk_all(str(ROOT / "data")))
            vectors = None
            if chunks and config.ai_ready():
                vectors = try_embedding(lambda: embedder().notes(chunks))
            _course_library = Library(chunks, vectors)
        return _course_library


def limit(request: Request):
    """Slows down one visitor. Each server counts on its own, so it's a brake, not a wall."""
    who = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    now, seen = time.monotonic(), _recent[who]
    while seen and now - seen[0] > 60:
        seen.popleft()
    if len(seen) >= config.REQUESTS_PER_MINUTE:
        raise HTTPException(429, "That's a lot of questions at once. Wait a minute and try again.")
    seen.append(now)
    if len(_recent) > 5000:
        _recent.clear()


@cache
def calculator_works():
    """Checked once per server: it runs as a separate program, which some hosts block."""
    return calculate("comb(5, 2)").get("output", "").endswith("= 10")


@app.get("/api/status")
def status():
    chunks = course_library().chunks
    return {"ai": config.ai_ready(), "files": sorted({file_id(c) for c in chunks}),
            "whatsapp": whatsapp.settings() is not None}


@app.get("/api/health")
def health():
    return {"calculator": calculator_works()}


@app.get("/api/questions")
def get_questions():
    return JSONResponse(questions.BANK, headers={"Cache-Control": "public, s-maxage=3600"})


@app.get("/api/results")
def get_results():
    return {"results": questions.results(), "questions": len(questions.BANK["questions"]),
            "courses": len(questions.BANK["courses"]), "status": questions.BANK["status"]}


@app.post("/api/files")
def upload(request: Request, file: UploadFile):
    """Reads a file and hands the passages back. Nothing is kept on the server."""
    limit(request)
    data = file.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "That file is over 4 MB. Split it or compress it first.")
    try:
        chunks = read_file(io.BytesIO(data), file.filename or "", UPLOADS)
    except ValueError as error:
        raise HTTPException(415, f"This file can't be read: {error}.") from None
    except Exception:
        raise HTTPException(422, "This file can't be opened. It may be damaged or locked.") from None
    if not chunks:
        raise HTTPException(422, "No text was found. If it's a scan or photo, it can't be read yet.")
    kept = chunks[:config.MAX_UPLOAD_CHUNKS]
    vectors = try_embedding(lambda: embedder().notes(kept)) if config.ai_ready() else None
    return {
        "name": file.filename, "cut": len(chunks) > len(kept),
        "passages": [{"text": c["text"], "page": c["metadata"]["page"],
                      "vector": pack(vectors[i]) if vectors is not None else None}
                     for i, c in enumerate(kept)],
    }


class Passage(BaseModel):
    text: str = Field(max_length=2000)
    page: int | None = None
    vector: str | None = Field(default=None, max_length=400)


class Upload(BaseModel):
    name: str = Field(max_length=300)
    passages: list[Passage] = Field(max_length=config.MAX_UPLOAD_CHUNKS)


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=20000)


class Notes(BaseModel):
    files: list[str] = Field(default=[], max_length=200)
    uploads: list[Upload] = Field(default=[], max_length=30)


class Question(Notes):
    question: str = Field(min_length=1, max_length=4000)
    history: list[Message] = Field(default=[], max_length=6)
    photo: str | None = Field(default=None, max_length=config.MAX_PHOTO_BYTES * 4 // 3 + 4)


def read_uploads(uploads):
    chunks, vectors = [], []
    for item in uploads:
        for passage in item.passages:
            chunks.append({"text": passage.text, "metadata": {
                "course": UPLOADS, "filename": item.name, "page": passage.page}})
            try:
                vectors.append(unpack(passage.vector) if passage.vector else None)
            except ValueError:
                vectors.append(None)
    if len(chunks) > config.MAX_QUESTION_CHUNKS:
        raise HTTPException(413, "Too many uploaded notes at once. Untick some files and ask again.")
    return Library(chunks, vectors)


class QuizRequest(Notes):
    topic: str = Field(default="", max_length=200)
    count: int = Field(default=5, ge=1, le=8)


class TeachRequest(Notes):
    topic: str = Field(min_length=1, max_length=200)
    talk: list[Message] = Field(min_length=1, max_length=30)
    finish: bool = False


def library_for(notes):
    return course_library().only(set(notes.files)) + read_uploads(notes.uploads)


def search(library, query, top=5):
    return library.search(query, try_embedding(lambda: embedder().query(query)), top=top)


def need_ai(request):
    if not config.ai_ready():
        raise HTTPException(503, "The tutor isn't connected yet. Practice and your exam plan still work.")
    limit(request)


def note_busy(model):
    _busy_at[model] = time.monotonic()
    log.warning("%s is busy, trying the next model", model)


def friendly(error):
    """What the student sees. The real reason goes in the log."""
    log.error("Gemini request failed: %s", str(error)[:500], exc_info=error)
    if should_switch(error):
        return "Google's AI is busy or out of free use for now. Try again in a few minutes."
    return "The tutor couldn't answer that. Try again in a moment."


@app.post("/api/quiz")
def make_quiz(request: Request, body: QuizRequest):
    need_ai(request)
    library = library_for(body)
    topic = body.topic.strip()
    chunks = search(library, topic, top=quiz.PASSAGES) if topic else quiz.spread(library.chunks)
    if not chunks:
        raise HTTPException(422, f"Nothing about \"{topic}\" was found in your notes." if topic
                            else "Add or tick some notes first.")
    try:
        made = quiz.make(gemini(), models(), chunks, body.count, note_busy)
    except Exception as error:
        raise HTTPException(502, friendly(error)) from None
    if not made:
        raise HTTPException(502, "No question passed the checks against your notes. Try another topic.")
    return {"questions": made}


@app.post("/api/teach")
def teach_back(request: Request, body: TeachRequest):
    need_ai(request)
    talk = [m.model_dump() for m in body.talk]
    chunks = search(library_for(body), body.topic)
    try:
        if body.finish:
            return {"report": teach.report(gemini(), models(), body.topic, talk, chunks, note_busy)}
        return {"question": teach.next_question(gemini(), models(), body.topic, talk, chunks, note_busy)}
    except Exception as error:
        raise HTTPException(502, friendly(error)) from None


def read_photo(text):
    if not text:
        return None
    try:
        data = base64.b64decode(text, validate=True)
    except ValueError:
        data = b""
    if not data.startswith(b"\xff\xd8\xff"):  # how every JPEG begins
        raise HTTPException(415, "That photo can't be read. Try taking it again.")
    return data


@app.post("/api/ask")
def ask(request: Request, body: Question):
    """Streams one JSON object per line: steps as they happen, then the answer."""
    need_ai(request)
    photo = read_photo(body.photo)
    library = library_for(body)
    tutor = Tutor(gemini(), models(), lambda query: search(library, query), calculate, wikipedia_search)

    def stream():
        try:
            for kind, value in tutor.run(body.question, [m.model_dump() for m in body.history], photo):
                if kind == "step":
                    yield line({"step": value})
                elif kind == "restart":
                    note_busy(value)
                    yield line({"restart": True})
                else:
                    yield line({"answer": value.text, "sources": value.sources,
                                "confidence": value.confidence})
        except Exception as error:
            yield line({"error": friendly(error)})

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def line(data):
    return json.dumps(data, ensure_ascii=False) + "\n"


@app.get("/api/whatsapp")
def whatsapp_check(request: Request):
    """Meta calls this once, to prove the address is ours."""
    setup, query = whatsapp.settings(), request.query_params
    if (setup and query.get("hub.mode") == "subscribe" and hmac.compare_digest(
            query.get("hub.verify_token", "").encode(), setup["WHATSAPP_VERIFY_TOKEN"].encode())):
        return PlainTextResponse(query.get("hub.challenge", ""))
    raise HTTPException(403)


@app.post("/api/whatsapp")
async def whatsapp_message(request: Request):
    setup, body = whatsapp.settings(), await request.body()
    if not setup or not whatsapp.genuine(
            body, request.headers.get("x-hub-signature-256"), setup["WHATSAPP_APP_SECRET"]):
        raise HTTPException(403)
    for sender, text, tapped in whatsapp.incoming(json.loads(body)):
        if not sender:
            continue
        try:
            for message in whatsapp.replies(text, tapped):
                await run_in_threadpool(whatsapp.send, sender, message, setup)
        except Exception as error:  # an error here would make Meta resend it for days
            log.warning("WhatsApp reply failed: %s", type(error).__name__)
    return {"ok": True}


# On Vercel the pages are served by its CDN, and this folder isn't on the server.
if (ROOT / "public").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="pages")
