"""Joining one person's documents from two systems: the later entry wins per question, nothing is lost."""

import json

LATE = ""


def later(first, second, key):
    """The entry with the later `key` time; on a tie the larger text, so both systems settle on the same one."""
    a, b = first.get(key) or LATE, second.get(key) or LATE
    if a != b:
        return first if a > b else second
    return first if json.dumps(first, sort_keys=True) >= json.dumps(second, sort_keys=True) else second


def remap_numbers(numbers, change):
    return sorted({new for number in numbers if (new := change(int(number))) is not None})


def remap_keys(items, change):
    mapped = {}
    for key, value in items.items():
        new = change(int(key))
        if new is not None:
            mapped[str(new)] = value
    return mapped


def remap(kind, doc, change):
    """The document with its question numbers translated by `change(number)`; numbers without a counterpart drop out."""
    if kind == "progress":
        last = change(doc.get("last_number") or 0) if doc.get("last_number") else 0
        return {
            **doc,
            "results": remap_keys(doc["results"], change),
            "responses": remap_keys(doc["responses"], change),
            "last_number": last or 0,
        }
    if kind == "study":
        return {
            **doc,
            "questions": remap_keys(doc["questions"], change),
            "tags": {tag: remap_numbers(numbers, change) for tag, numbers in doc["tags"].items()},
            "marked": remap_numbers(doc["marked"], change),
            "hidden": remap_keys(doc["hidden"], change),
        }
    if kind == "notes":
        return remap_keys(doc, change)
    if kind == "flags":
        return {
            flag_id: {**flag, "number": change(flag["number"])}
            for flag_id, flag in doc.items()
            if change(flag["number"]) is not None
        }
    return doc


def join_keyed(first, second, key):
    return {
        name: later(first[name], second[name], key)
        if name in first and name in second
        else (first.get(name) or second[name])
        for name in {*first, *second}
    }


def join_progress(first, second):
    newest = later(first, second, "updated_at")
    oldest = second if newest is first else first
    return {
        **newest,
        "results": {**oldest["results"], **newest["results"]},
        "responses": {**oldest["responses"], **newest["responses"]},
    }


def join_study(first, second):
    newest = later(first, second, "updated_at")
    tags = {
        name: sorted({*first["tags"].get(name, []), *second["tags"].get(name, [])})
        for name in {*first["tags"], *second["tags"]}
    }
    hidden = {
        name: min(first["hidden"].get(name) or "~", second["hidden"].get(name) or "~")
        for name in {*first["hidden"], *second["hidden"]}
    }
    return {
        **newest,
        "questions": join_keyed(first["questions"], second["questions"], "last_at"),
        "tags": tags,
        "marked": sorted({*first["marked"], *second["marked"]}),
        "hidden": hidden,
    }


def join_flag(first, second):
    """One flag from its two copies: an answer beats an open flag, the later answer beats an earlier one."""
    if bool(first["resolved_at"]) != bool(second["resolved_at"]):
        chosen = first if first["resolved_at"] else second
    else:
        chosen = later(first, second, "resolved_at" if first["resolved_at"] else "edited_at")
    seen, messages = set(), []
    for message in sorted([*first["messages"], *second["messages"]], key=lambda item: (item["at"], item["id"])):
        if message["id"] not in seen:
            seen.add(message["id"])
            messages.append(message)
    return {**chosen, "messages": messages}


def join(kind, first, second):
    if kind == "progress":
        return join_progress(first, second)
    if kind == "study":
        return join_study(first, second)
    if kind == "notes":
        return join_keyed(first, second, "updated_at")
    if kind == "attempts":
        return {**second, **first}
    return {
        name: join_flag(first[name], second[name])
        if name in first and name in second
        else (first.get(name) or second[name])
        for name in {*first, *second}
    }


def is_empty(kind, doc):
    if kind == "progress":
        return not doc["results"] and not doc["responses"]
    if kind == "study":
        return not (doc["questions"] or doc["tags"] or doc["marked"] or doc["hidden"])
    return not doc
