"""Pools the per-range scores of a model, measures the run-to-run flips and judges the difference of two models."""

import math

from exams.imports.evaluation.gold import SAME, letters, similarity

NOISE = 0.05  # a difference inside this band is neither better nor worse
RATES = ["stem_exact", "options", "answer_site", "answer_community", "community_share", "explanation", "question_type"]


def verdict(difference, band=NOISE):
    """1 better, -1 worse, 0 no difference."""
    return 0 if difference is None or math.isnan(difference) or abs(difference) <= band else (1 if difference > 0 else -1)


def pooled(rows):
    """One model's rows (the scores of its ranges for one repeat) as recall, precision and field rates."""
    found, gold, predicted = (sum(row[key] for row in rows) for key in ("found", "gold", "predicted"))
    result = {"n": gold, "recall": found / gold if gold else None, "precision": found / predicted if predicted else None}
    for field in RATES:
        weight = "found" if field == "stem_exact" else f"{field}_n"
        counted = [(row[field], row[weight]) for row in rows if row.get(field) is not None]
        total = sum(n for _, n in counted)
        result[field] = sum(value * n for value, n in counted) / total if total else None
    for key in ("failed_windows", "cut_off", "prompt", "completion", "seconds"):
        result[key] = sum(row[key] for row in rows)
    return result


def flips(repeats):
    """Share of the questions found in every repeat whose answer key, option count or text differ between repeats;
    `repeats` is a list of stitched question lists.
    """
    if len(repeats) < 2:
        return None
    by_number = [{q["number"]: q for q in questions if q["number"] is not None} for questions in repeats]
    shared = set.intersection(*(set(found) for found in by_number))
    changed = 0
    for number in shared:
        first = by_number[0][number]
        for other in (found[number] for found in by_number[1:]):
            if (
                letters(first["answer_site"]) != letters(other["answer_site"])
                or len(first["options"]) != len(other["options"])
                or similarity(first["stem"], other["stem"]) < SAME
            ):
                changed += 1
                break
    return changed / len(shared) if shared else None


def compare(candidate, reference):
    """{metric: {reference, candidate, difference, verdict}} for two pooled results (candidate minus reference)."""
    table = {}
    for key in ("recall", "precision", *RATES):
        a, b = candidate.get(key), reference.get(key)
        difference = None if a is None or b is None else a - b
        table[key] = {"reference": b, "candidate": a, "difference": difference, "verdict": verdict(difference)}
    return table


def mean_of(rounds, key):
    values = [row[key] for row in rounds if row.get(key) is not None]
    return sum(values) / len(values) if values else None


def steps_summary(stored, models):
    """Per model: the converter's results and the picture step's results over all ranges, and agreement with the
    first model; `stored` maps model -> list of {"convert": [...], "pictures": [...]} (one per range, same order).
    """
    reference = models[0]
    table = {}
    for model in models:
        converted = [item for part in stored[model] for item in part["convert"]]
        pictures = [item for part in stored[model] for item in part["pictures"]]
        row = {
            "converted": len(converted),
            "failed": sum(bool(item["error"]) for item in converted),
            "reveal_only": sum(bool(item["built"]) and item["built"]["type"] == "reveal" for item in converted),
            "convert_tokens": sum(item["prompt"] + item["completion"] for item in converted),
            "pictures": len(pictures),
            "pictures_accepted": sum(item["accepted"] for item in pictures),
            "picture_tokens": sum(item["prompt"] + item["completion"] for item in pictures),
        }
        if model != reference:
            pairs = list(zip([i for p in stored[reference] for i in p["convert"]], converted))
            row["type_agreement"] = sum(
                bool(a["built"] and b["built"]) and a["built"]["type"] == b["built"]["type"] for a, b in pairs
            )
            row["text_agreement"] = sum(
                bool(a["built"] and b["built"]) and similarity(a["built"]["text"], b["built"]["text"]) >= SAME
                for a, b in pairs
            )
            both = list(zip([i for p in stored[reference] for i in p["pictures"]], pictures))
            row["picture_accept_agreement"] = sum(a["accepted"] == b["accepted"] for a, b in both)
            row["picture_text_agreement"] = sum(
                a["accepted"] and b["accepted"] and similarity(a["result"]["markdown"], b["result"]["markdown"]) >= SAME
                for a, b in both
            )
        table[model] = row
    return table
