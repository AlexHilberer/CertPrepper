from random import Random

from rest_framework.exceptions import ValidationError

from exams.core.inputs import parse_int


def choice(request, name, allowed, default):
    value = request.query_params.get(name, default)
    if value not in allowed:
        raise ValidationError({name: f"Choose one of {list(allowed)}."})
    return value


def seeded(request, rows):
    """`?seed=<n>` puts the rows in a random order that stays the same for that seed, so paging works."""
    seed = request.query_params.get("seed")
    if seed is None:
        return rows
    value = parse_int(seed)
    if value is None or len(seed) > 12:
        raise ValidationError({"seed": "Send a whole number."})
    rows = list(rows)
    Random(value).shuffle(rows)
    return rows
