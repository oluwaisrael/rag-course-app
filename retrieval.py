"""
Hybrid search over course notes.

Two rankings are made: exact words (BM25) and meaning (Gemini embeddings).
Reciprocal rank fusion joins them: a passage near the top of either list does
well, and a passage near the top of both does best.
"""

import base64
import re

import numpy as np
from google.genai import types
from rank_bm25 import BM25Okapi

from config import EMBEDDING_MODEL, EMBEDDING_SIZE
from extract import file_id

RRF_CONSTANT = 60  # the usual value from the original paper
BATCH = 50


def tokenize_text(text):
    return re.findall(r"\b\w+\b", text.lower())


class Embedder:
    """Turns text into small whole-number vectors (int8), 256 bytes each."""

    def __init__(self, client):
        self.client = client

    def notes(self, chunks):
        return self._embed([f"title: {c['metadata']['filename']} | text: {c['text']}" for c in chunks])

    def query(self, text):
        return self._embed([f"task: question answering | query: {text}"])[0]

    def _embed(self, texts):
        vectors = []
        for start in range(0, len(texts), BATCH):
            reply = self.client.models.embed_content(
                model=EMBEDDING_MODEL,
                # One Content each: a plain list would be merged into one vector.
                contents=[types.Content(parts=[types.Part(text=t)]) for t in texts[start:start + BATCH]],
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_SIZE),
            )
            vectors += [e.values for e in reply.embeddings]
        return quantise(np.array(vectors, "float32"))


def quantise(vectors):
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    unit = vectors / np.where(lengths == 0, 1, lengths)
    largest = np.abs(unit).max(axis=1, keepdims=True)
    return np.round(unit / np.where(largest == 0, 1, largest) * 127).astype("int8")


def pack(vector):
    return base64.b64encode(vector.tobytes()).decode()


def unpack(text):
    vector = np.frombuffer(base64.b64decode(text, validate=True), "int8")
    if len(vector) != EMBEDDING_SIZE:
        raise ValueError("wrong vector size")
    return vector


class Library:
    """Chunks plus their vectors. A vector may be None: words still work."""

    def __init__(self, chunks, vectors=None):
        self.chunks = list(chunks)
        self.vectors = list(vectors) if vectors is not None else [None] * len(self.chunks)

    def __add__(self, other):
        return Library(self.chunks + other.chunks, self.vectors + other.vectors)

    def only(self, files):
        """Filter BEFORE searching, so other files can't crowd out the answer."""
        keep = [i for i, chunk in enumerate(self.chunks) if file_id(chunk) in files]
        return Library([self.chunks[i] for i in keep], [self.vectors[i] for i in keep])

    def by_words(self, query):
        """Chunk positions, best first."""
        if not self.chunks:
            return []
        index = BM25Okapi([tokenize_text(c["text"]) or [""] for c in self.chunks])
        words = tokenize_text(query)
        scores = index.get_scores(words)
        order = np.argsort(-scores, kind="stable")
        return [int(i) for i in order
                if set(words) & set(tokenize_text(self.chunks[i]["text"]))]

    def by_meaning(self, query_vector):
        have = [i for i, v in enumerate(self.vectors) if v is not None]
        if not have or query_vector is None:
            return []
        matrix = np.stack([self.vectors[i] for i in have]).astype("float32")
        target = query_vector.astype("float32")
        scores = matrix @ target / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(target) + 1e-9)
        return [have[int(i)] for i in np.argsort(-scores, kind="stable")]

    def search(self, query, query_vector=None, top=5, pool=20):
        scores = {}
        for ranking in (self.by_words(query), self.by_meaning(query_vector)):
            for place, i in enumerate(ranking[:pool], start=1):
                scores[i] = scores.get(i, 0) + 1 / (RRF_CONSTANT + place)
        best = sorted(scores, key=lambda i: (-scores[i], i))[:top]
        return [self.chunks[i] for i in best]
