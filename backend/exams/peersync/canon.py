"""Content that means the same on both systems: upload links become the hash of the picture they show."""

import hashlib
import json
import re

from exams.store import files
from exams.store.question_text import clean, similarity_parts

UPLOAD = re.compile(r"/api/uploads/([^\s)\"'<>]+)")
PLACEHOLDER = re.compile(r"sync-image:([0-9a-f]{64})\.(\w{1,5})")
CONTENT = ("type", "stem", "explanation", "answer_text", "payload")
STATE = ("status", "retired", "retired_reason", "deleted_at")
KEPT = (
    *CONTENT,
    *STATE,
    "retired_by",
    "retired_at",
    "created_by",
    "created_at",
    "verified_by",
    "verified_at",
    "accepted",
    "panel_kind",
    "source_url",
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def walk(value, change):
    """`value` with `change` applied to every string in it."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [walk(item, change) for item in value]
    if isinstance(value, dict):
        return {key: walk(item, change) for key, item in value.items()}
    return value


class Pictures:
    """Hashes of the uploaded pictures a system holds, found by name and read once."""

    def __init__(self):
        self.found = {}

    def of(self, name):
        if name not in self.found:
            data = files.get("uploads", name)
            extension = name.rsplit(".", 1)[-1] if "." in name else "bin"
            self.found[name] = (hashlib.sha256(data).hexdigest(), extension) if data else None
        return self.found[name]

    def canonical(self, value):
        def swap(match):
            picture = self.of(match.group(1))
            return f"sync-image:{picture[0]}.{picture[1]}" if picture else match.group(0)

        return walk(value, lambda text: UPLOAD.sub(swap, text))


def placeholders_in(value):
    """{(hash, extension)} of the pictures a canonical value shows."""
    found = set()
    walk(value, lambda text: found.update(PLACEHOLDER.findall(text)) or text)
    return found


def materialised(value, link_of):
    """`value` with every picture placeholder replaced by `link_of(hash, extension)`."""
    return walk(value, lambda text: PLACEHOLDER.sub(lambda match: link_of(*match.groups()), text))


def identity_of(fields):
    """What makes two questions the same one: type, cleaned text with pictures by hash, and the answer key."""
    pieces = similarity_parts(
        fields["type"], fields["stem"] or "", fields["answer_text"] or "", fields["payload"] or {}
    )
    pictures = sorted(placeholders_in(fields))
    return digest([fields["type"], clean(" ".join(pieces)), answer_marks(fields["payload"]), pictures])


def answer_marks(payload):
    found = []

    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("answers", "answer", "correct") and item not in ("", [], {}, None):
                    found.append([key, item])
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(payload or {})
    return found


def body_hash(fields, area, panel):
    return digest([{name: fields.get(name) for name in (*CONTENT, *STATE)}, area, panel])
