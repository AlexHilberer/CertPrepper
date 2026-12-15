"""The cleaned text of a question: the pieces it is compared and searched by."""

import hashlib
import json
import re

from exams.core.boilerplate import strip_boilerplate
from exams.store.records import full_payload

SEARCH_CHARS = 4000
IMAGE = re.compile(r"!\[[^\]]{0,300}\]\([^)\[]{0,2000}\)")
HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
URL = re.compile(r"(?:https?://|www\.)\S+")
NON_WORD = re.compile(r"[\W_]+")


def strings_of(value):
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def dicts_of(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def text_of(value):
    return value if isinstance(value, str) else ""


def clean(text):
    for pattern in (IMAGE, HTML_TAG, URL):
        text = pattern.sub(" ", text)
    return " ".join(NON_WORD.sub(" ", text).lower().split())


def similarity_parts(question_type, stem, answer_text, payload):
    """The raw pieces a question is compared by (the stem first), never the explanation or case study."""
    payload = full_payload(payload if isinstance(payload, dict) else {})
    blanks = dicts_of(payload["blanks"])
    return [
        strip_boilerplate(text_of(stem)),
        *sorted(text_of(item.get("text")) for item in dicts_of(payload["choices"])),
        *sorted(text_of(item.get("text")) for item in dicts_of(payload["statements"])),
        *(text_of(blank.get("label")) for blank in blanks),
        *sorted(option for blank in blanks for option in strings_of(blank.get("options"))),
        *sorted(strings_of(payload["items"])),
        *(text_of(slot.get("label")) for slot in dicts_of(payload["slots"])),
        text_of(payload["template"]),
        text_of(answer_text) if question_type == "answer_reveal" else "",
    ]


def search_text(question):
    """The lowercase stem and answers a text search matches; cut at SEARCH_CHARS, so a long one is marked incomplete."""
    parts = similarity_parts(question.type, "", question.answer_text, question.payload)[1:]
    return clean(" ".join([question.stem, *parts]))[:SEARCH_CHARS]


def content_hash(question):
    """A short fingerprint of everything of a question that a PDF shows, so a PDF can tell whether it is still current."""
    shown = [
        question.type,
        question.status,
        question.stem,
        question.explanation,
        question.answer_text,
        question.payload,
        question.area_id,
        question.panel_id,
    ]
    return hashlib.sha1(json.dumps(shown, sort_keys=True, default=str).encode()).hexdigest()[:16]
