"""Stand-ins so tests need no internet and no API key."""

import json

import numpy as np
from google.genai import types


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
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return types.GenerateContentResponse(candidates=[types.Candidate(content=turn)])

    def embed_content(self, *, model, contents, config):
        """Counts words into buckets: shared words mean closer vectors."""
        vectors = []
        for content in contents:
            vector = np.zeros(config.output_dimensionality)
            for word in content.parts[0].text.lower().split():
                vector[sum(map(ord, word)) % len(vector)] += 1
            vectors.append(types.ContentEmbedding(values=vector.tolist()))
        return types.EmbedContentResponse(embeddings=vectors)


def json_turn(data):
    return text_turn(json.dumps(data))
