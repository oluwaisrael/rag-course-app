"""Stand-ins so tests need no internet, no API key and no model downloads."""

import numpy as np
from google.genai import types


class FakeEmbedder:
    """Counts words into buckets: shared words mean closer vectors."""

    def __init__(self, *args):
        pass

    def encode(self, texts, convert_to_numpy=True):
        vectors = np.zeros((len(texts), 64), "float32")
        for row, text in enumerate(texts):
            for word in text.lower().split():
                vectors[row, sum(map(ord, word)) % 64] += 1
        return vectors


class FakeReranker:
    def __init__(self, *args):
        pass

    def predict(self, pairs):
        return np.array([len(set(q.lower().split()) & set(t.lower().split())) - 1.0
                         for q, t in pairs])


def text_turn(text):
    return types.Content(role="model", parts=[types.Part(text=text)])


def call_turn(*calls):
    return types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(id=f"c{i}", name=name, args=args),
                   thought_signature=b"sig")
        for i, (name, args) in enumerate(calls)
    ])


class FakeClient:
    """Plays back scripted Gemini turns and records what it was sent."""

    def __init__(self, turns):
        self.turns, self.requests, self.models = list(turns), [], self

    def generate_content(self, *, model, contents, config):
        self.requests.append({"contents": list(contents), "config": config})
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=self.turns.pop(0))])
