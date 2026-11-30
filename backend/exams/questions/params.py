from random import Random

from rest_framework.exceptions import ValidationError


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
    if not seed.isdigit() or len(seed) > 12:
        raise ValidationError({"seed": "Send a whole number."})
    rows = list(rows)
    Random(int(seed)).shuffle(rows)
    return rows
