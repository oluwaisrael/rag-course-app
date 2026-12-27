"""Settings, all changeable through environment variables."""

import os

# The light model comes first: on the free tier the bigger ones often time out,
# and the calculator does the hard maths whichever model is talking.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Tried in order when a model is overloaded or out of free quota: another fast
# one, the first again (a "busy" often clears in seconds), then a bigger one.
BACKUP_MODELS = ["gemini-3.1-flash-lite", GEMINI_MODEL, "gemini-3.6-flash"]
MODEL_TIMEOUT_MS = 20_000
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "gemini-embedding-2")
EMBEDDING_SIZE = 256         # small vectors: quick to send, enough for lecture notes

MAX_AGENT_STEPS = 6          # rounds of tool use before it must answer
MAX_ANSWER_TOKENS = 8000     # includes the model's hidden thinking
MAX_CHUNKS = 1000            # course files loaded on the server
MAX_UPLOAD_CHUNKS = 400      # per uploaded file
MAX_QUESTION_CHUNKS = 800    # uploaded passages sent with one question
MAX_UPLOAD_BYTES = 4_000_000  # Vercel refuses requests above 4.5 MB
MAX_PHOTO_BYTES = 1_500_000  # the browser shrinks photos before sending
REQUESTS_PER_MINUTE = 12     # per visitor, for anything that calls Gemini


def ai_ready():
    return bool(os.environ.get("GEMINI_API_KEY"))
