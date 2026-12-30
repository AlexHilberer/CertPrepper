"""Scores one model's stitched read of a page range against the merged gold of two labellers."""

from exams.imports.evaluation.gold import FIELDS, SAME, similarity


def matches(gold, predicted):
    """{number: predicted question} choosing, per gold number, the copy with the most similar stem."""
    found = {}
    for number, question in gold.items():
        candidates = [item for item in predicted if item["number"] == number]
        if candidates:
            found[number] = max(candidates, key=lambda item: similarity(item["stem"], question["stem"]))
    return found



def score_read(gold, single, predicted):
    """Counts and rates of one read; `gold` is merge()'s first result, `single` the numbers only one labeller found."""
    wanted = {number: q for number, q in gold.items() if not q["edge"]}
    skipped = {number for number, q in gold.items() if q["edge"]} | set(single)
    found = matches(wanted, predicted)
    extra = [item for item in predicted if item["number"] is not None and item["number"] not in wanted]
    spurious = [item for item in extra if item["number"] not in skipped]
    result = {
        "gold": len(wanted),
        "found": len(found),
        "predicted": len(found) + len(spurious),
        "stem_similarity": mean(similarity(found[n]["stem"], wanted[n]["stem"]) for n in found),
        "stem_exact": rate(similarity(found[n]["stem"], wanted[n]["stem"]) >= SAME for n in found),
    }
    for field in FIELDS:
        if field == "stem":
            continue
        scored = [n for n in found if field not in wanted[n]["disputed"]]
        result[field] = rate(FIELDS[field](found[n], wanted[n]) for n in scored)
        result[f"{field}_n"] = len(scored)
    return result


def mean(values):
    values = list(values)
    return round(sum(values) / len(values), 3) if values else None


def rate(flags):
    flags = list(flags)
    return round(sum(flags) / len(flags), 3) if flags else None
