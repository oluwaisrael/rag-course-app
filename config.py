"""Settings, all changeable through environment variables."""

import os

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "gemini-embedding-2")
EMBEDDING_SIZE = 256         # small vectors: quick to send, enough for lecture notes

MAX_AGENT_STEPS = 6          # rounds of tool use before it must answer
MAX_ANSWER_TOKENS = 8000     # includes the model's hidden thinking
MAX_CHUNKS = 1000            # course files loaded on the server
MAX_UPLOAD_CHUNKS = 400      # per uploaded file
MAX_QUESTION_CHUNKS = 800    # uploaded passages sent with one question
MAX_UPLOAD_BYTES = 4_000_000  # Vercel refuses requests above 4.5 MB
REQUESTS_PER_MINUTE = 12     # per visitor, for anything that calls Gemini


def ai_ready():
    return bool(os.environ.get("GEMINI_API_KEY"))
