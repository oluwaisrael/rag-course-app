"""One structured question to Gemini, with a switch to another model if one is busy."""

import json

from google.genai import types

from agent import EmptyAnswer, should_switch
from config import MAX_ANSWER_TOKENS


def ask_json(client, models, instruction, prompt, schema, on_busy=lambda model: None):
    """Returns the reply as a dict that follows `schema`."""
    for tries_left, model in zip(range(len(models) - 1, -1, -1), models):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    system_instruction=instruction,
                    max_output_tokens=MAX_ANSWER_TOKENS,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                    response_mime_type="application/json",
                    response_json_schema=schema,
                ),
            )
            try:
                reply = json.loads(response.text or "")
            except ValueError:
                raise EmptyAnswer("The reply was not valid JSON") from None
            if not isinstance(reply, dict):
                raise EmptyAnswer("The reply was not an object")
            return reply
        except Exception as error:
            if not tries_left or not should_switch(error):
                raise
            on_busy(model)


def as_notes(chunks):
    """Passages with numbers, so a reply can point at one."""
    return "\n\n".join(f"<passage number=\"{i}\">\n{c['text']}\n</passage>" for i, c in enumerate(chunks))
