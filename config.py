"""Settings shared by the web app and the command-line version."""

import os

# Change without touching code: export GEMINI_MODEL="gemini-3.5-flash-lite"
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

MAX_AGENT_STEPS = 6          # rounds of tool use before it must answer
MAX_CHUNKS = 1000            # per library, to stay light on small machines
MAX_UPLOAD_MB = 20           # per file
