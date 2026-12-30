"""Gold questions of a page range from two independent labellers: a field counts only where they agree."""

import re
from difflib import SequenceMatcher

LIMIT = 3000  # characters compared; longer texts are cut so the comparison stays quick
SAME = 0.9  # text similarity at which two readings of one text count as the same
SHARE_TOLERANCE = 0.05


def normal(text):
    return re.sub(r"\s+", " ", re.sub(r"[*_`#|>]+", " ", text or "")).strip().lower()


def similarity(first, second):
    first, second = normal(first)[:LIMIT], normal(second)[:LIMIT]
    if not first and not second:
        return 1.0
    return SequenceMatcher(None, first, second, autojunk=False).ratio()


def letters(answer):
    """The option letters of an answer such as "AC" or "Correct Answer: B", else its normal text (hotspot, drag and drop)."""
    rest = re.sub(r"(?i)correct|answer|selected|[:.,\s]", "", answer or "")
    return "".join(sorted(set(rest))) if re.fullmatch(r"[A-F]{1,6}", rest) else normal(answer)


def options_text(options):
    return " | ".join(f"{normal(option['label'])[:1]} {normal(option['text'])}" for option in options)


FIELDS = {
    "stem": lambda a, b: similarity(a["stem"], b["stem"]) >= SAME,
    "options": lambda a, b: similarity(options_text(a["options"]), options_text(b["options"])) >= SAME,
    "answer_site": lambda a, b: letters(a["answer_site"]) == letters(b["answer_site"]),
    "answer_community": lambda a, b: letters(a["answer_community"]) == letters(b["answer_community"]),
    "community_share": lambda a, b: (a["community_share"] is None) == (b["community_share"] is None)
    and (a["community_share"] is None or abs(a["community_share"] - b["community_share"]) <= SHARE_TOLERANCE),
    "explanation": lambda a, b: similarity(a["explanation"], b["explanation"]) >= SAME,
    "question_type": lambda a, b: a["question_type"] == b["question_type"],
}


def merge(first, second):
    """{number: question with "disputed": [fields]} for the questions both labellers found (edge questions
    only when both marked them so); a question one labeller missed is returned under "single".
    """
    by_first = {q["number"]: q for q in first["questions"]}
    by_second = {q["number"]: q for q in second["questions"]}
    both, single = {}, sorted(set(by_first) ^ set(by_second))
    for number in sorted(set(by_first) & set(by_second)):
        a, b = by_first[number], by_second[number]
        disputed = [field for field, same in FIELDS.items() if not same(a, b)]
        both[number] = {**a, "disputed": disputed, "edge": a.get("edge", False) or b.get("edge", False)}
    return both, single


def agreement(both):
    """{field: share of the merged questions on which the labellers agree}."""
    return {
        field: round(sum(field not in q["disputed"] for q in both.values()) / max(len(both), 1), 3)
        for field in FIELDS
    }
