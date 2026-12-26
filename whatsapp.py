"""
WhatsApp practice quiz, through Meta's WhatsApp Cloud API.

This is a fixed quiz with a list of answers, not an AI chat: Meta does not allow
general-purpose AI assistants on the WhatsApp Business Platform.

Nothing is stored. Each answer button carries its question id, so a tap has
everything needed to mark it.
"""

import hashlib
import hmac
import os
import random

import requests

from questions import BANK, BY_ID

API = "https://graph.facebook.com/{version}/{phone}/messages"
LETTERS = "ABCD"


def settings():
    names = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET")
    values = {name: os.environ.get(name) for name in names}
    return values if all(values.values()) else None


def genuine(body, signature, secret):
    """Meta signs every message. Anything unsigned is ignored."""
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (signature or "").encode())


def incoming(payload):
    """Yield (sender, typed text, tapped row id) for each message."""
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for message in (change.get("value") or {}).get("messages") or []:
                text = (message.get("text") or {}).get("body", "")
                tapped = ((message.get("interactive") or {}).get("list_reply") or {}).get("id", "")
                yield message.get("from"), text, tapped


def replies(text, tapped, choose=random.choice):
    """Decide what to send back. No network here, so it is easy to test."""
    if tapped.startswith("a:"):
        return _mark(tapped, choose)
    if tapped.startswith("c:"):
        return _ask(tapped[2:], choose)
    course = text.strip().upper().replace(" ", "")
    if course in BANK["courses"]:
        return _ask(course, choose)
    return [_menu()]


def _menu():
    return _list("Pick a course and I'll ask you a question.", "Choose a course", [
        {"id": f"c:{code}", "title": code, "description": name[:72]}
        for code, name in BANK["courses"].items()
    ])


def _ask(course, choose, avoid=None):
    pool = [q for q in BANK["questions"] if q["course"] == course and q["id"] != avoid]
    if not pool:
        return [_menu()]
    question = choose(pool)
    options = "\n".join(f"{LETTERS[i]}. {o['text']}" for i, o in enumerate(question["options"]))
    return [_list(f"{question['question']}\n\n{options}", "Choose an answer", [
        {"id": f"a:{question['id']}:{i}", "title": LETTERS[i], "description": option["text"][:72]}
        for i, option in enumerate(question["options"])
    ])]


def _mark(tapped, choose):
    _, question_id, picked = (tapped.split(":") + ["", ""])[:3]
    question = BY_ID.get(question_id)
    if not question or not picked.isdecimal() or int(picked) >= len(question["options"]):
        return [_menu()]
    picked = int(picked)
    if picked == question["answer"]:
        verdict = "Correct ✅"
    else:
        verdict = (f"Not quite. {question['options'][picked]['mistake']}\n\n"
                   f"The answer is {LETTERS[question['answer']]}.")
    return [{"type": "text", "text": {"body": f"{verdict}\n\n{question['explanation']}"}},
            *_ask(question["course"], choose, avoid=question_id)]


def _list(body, button, rows):
    return {"type": "interactive", "interactive": {
        "type": "list", "body": {"text": body},
        "action": {"button": button, "sections": [{"title": "Options", "rows": rows}]},
    }}


def send(to, message, config):
    url = API.format(version=os.environ.get("WHATSAPP_API_VERSION", "v23.0"),
                     phone=config["WHATSAPP_PHONE_ID"])
    response = requests.post(
        url, timeout=10,
        headers={"Authorization": f"Bearer {config['WHATSAPP_TOKEN']}"},
        json={"messaging_product": "whatsapp", "to": to, **message},
    )
    response.raise_for_status()
