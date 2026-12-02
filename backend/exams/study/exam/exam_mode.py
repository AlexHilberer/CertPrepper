import random
from collections import defaultdict

from config.system_config import setting
from exams.questions.lookups import verified_rows

PASS_PERCENT = setting("exam_mode", "pass_percent")
DEFAULT_COUNT = setting("exam_mode", "default_count")
CASE_STUDY_QUESTIONS = 5


def is_passed(points, max_points):
    return max_points > 0 and points * 100 >= PASS_PERCENT * max_points


def by_panel(rows, kind):
    groups = defaultdict(list)
    for row in rows:
        if row["panel_kind"] == kind:
            groups[row["panel_id"]].append(row)
    return groups


def allocate(slots, weights, capacity):
    """Split `slots` over the keys of `weights` by largest remainder, never above `capacity`; returns
    (counts, slots left over).
    """
    counts = dict.fromkeys(weights, 0)
    active = {key for key, weight in weights.items() if weight > 0 and capacity[key] > 0}
    remaining = slots
    while remaining and active:
        total = sum(weights[key] for key in active)
        shares = {key: remaining * weights[key] / total for key in active}
        for key in active:
            counts[key] += min(int(shares[key]), capacity[key] - counts[key], slots - sum(counts.values()))
        remaining = slots - sum(counts.values())
        for key in sorted(active, key=lambda key: shares[key] - int(shares[key]), reverse=True):
            if remaining and counts[key] < capacity[key]:
                counts[key] += 1
                remaining -= 1
        active = {key for key in active if counts[key] < capacity[key]}
    return counts, remaining


def pick(rows, count, favour, rng):
    """`count` random rows; with `favour` ({number: multiplier}) the favoured ones are likelier (weighted draw without replacement)."""
    if not favour:
        return rng.sample(rows, count)
    return sorted(rows, key=lambda row: rng.random() ** (1 / favour.get(row["number"], 1)), reverse=True)[:count]


def spread_over_areas(rows, slots, weights, rng, favour=None):
    """`slots` random rows, spread over areas by the wished weights (equal by default); areas that run
    out hand their share on.
    """
    by_area = defaultdict(list)
    for row in rows:
        by_area[row["area_id"]].append(row)
    areas = sorted(by_area)
    if not areas or slots <= 0:
        return []
    capacity = {area: len(by_area[area]) for area in areas}
    counts, left = allocate(slots, {area: weights.get(area, 0) if weights else 1 for area in areas}, capacity)
    if left:
        extra, _ = allocate(left, dict.fromkeys(areas, 1), {area: capacity[area] - counts[area] for area in areas})
        counts = {area: counts[area] + extra[area] for area in areas}
    return [row for area in areas for row in pick(by_area[area], counts[area], favour, rng)]


def build_exam(rows, count, weights=None, rng=random, own="", favour=None):
    """Question numbers of one exam and its group sizes: one case study first, a random middle, one scenario last."""
    candidates = verified_rows(rows, own)
    count = min(count, len(candidates))
    case_groups = by_panel(candidates, "case_study")
    case = []
    if case_groups:
        group = case_groups[rng.choice(sorted(case_groups))]
        case = sorted(rng.sample(group, min(CASE_STUDY_QUESTIONS, len(group), count)), key=lambda row: row["number"])
    fitting = [group for group in by_panel(candidates, "scenario").values() if len(group) <= count - len(case)]
    scenario = sorted(rng.choice(fitting), key=lambda row: row["number"]) if fitting else []
    slots = count - len(case) - len(scenario)
    taken = {row["number"] for row in [*case, *scenario]}
    free = [row for row in candidates if row["number"] not in taken]
    middle = spread_over_areas([row for row in free if not row["panel_kind"]], slots, weights, rng, favour)
    if len(middle) < slots:
        chosen = {row["number"] for row in middle}
        rest = [row for row in free if row["number"] not in chosen]
        middle += pick(rest, min(slots - len(middle), len(rest)), favour, rng)
    rng.shuffle(middle)
    return [row["number"] for row in [*case, *middle, *scenario]], {"case_study": len(case), "scenario": len(scenario)}
