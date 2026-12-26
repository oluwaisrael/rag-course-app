"""Hybrid search: meaning (FAISS) + exact words (BM25), then re-ranking."""

import re

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from extract import file_id


def tokenize_text(text):
    return re.findall(r"\b\w+\b", text.lower())


class Library:
    """A searchable set of chunks. Cheap to extend with a student's uploads."""

    def __init__(self, chunks, vectors):
        self.chunks = chunks
        self.vectors = np.asarray(vectors, dtype="float32")
        self.index = faiss.IndexFlatL2(self.vectors.shape[1])
        self.index.add(self.vectors)

    @classmethod
    def build(cls, chunks, embedder):
        texts = [chunk["text"] for chunk in chunks]
        return cls(chunks, embedder.encode(texts, convert_to_numpy=True))

    def plus(self, other):
        """A new library with both sets. Neither original changes."""
        return Library(self.chunks + other.chunks, np.vstack([self.vectors, other.vectors]))

    @property
    def files(self):
        return sorted({file_id(chunk) for chunk in self.chunks})

    def search(self, query, embedder, reranker, files=None, top=5, pool=15):
        """
        Best chunks as [(chunk, score)]. Unticked files are removed BEFORE
        searching, so they can't push the right answer out of the results.
        """
        allowed = [i for i, chunk in enumerate(self.chunks)
                   if files is None or file_id(chunk) in files]
        if not allowed or not query.strip():
            return []
        pool = min(pool, len(allowed))

        only = faiss.SearchParameters(sel=faiss.IDSelectorBatch(allowed))
        query_vector = np.asarray(embedder.encode([query], convert_to_numpy=True), "float32")
        _, found = self.index.search(query_vector, pool, params=only)
        candidates = {int(i) for i in found[0] if i != -1}

        words = BM25Okapi([tokenize_text(self.chunks[i]["text"]) or [""] for i in allowed])
        scores = words.get_scores(tokenize_text(query))
        candidates |= {allowed[int(i)] for i in np.argsort(scores)[::-1][:pool]}

        candidates = sorted(candidates)
        ranked = reranker.predict([[query, self.chunks[i]["text"]] for i in candidates])
        order = np.argsort(ranked)[::-1][:top]
        return [(self.chunks[candidates[i]], float(ranked[i])) for i in order]
