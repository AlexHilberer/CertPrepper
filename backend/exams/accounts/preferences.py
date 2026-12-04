import hashlib
import re

from rest_framework.exceptions import ValidationError

from exams.core.inputs import body
from exams.store import catalog

# Allowed values per preference; the first entry of each is the default.
CHOICES = {
    "page_size": [25, 1, 5, 10, 50],
    "verified_only": [True, False],
    "own_unverified_practice": [True, False],
    "own_unverified_exam": [True, False],
    "own_unverified_cards": [True, False],
    "reveal_solutions": [False, True],
    "random_cards": [True, False],
    "track_practice": [True, False],
    "track_exam": [True, False],
    "track_cards": [True, False],
    "show_number_practice": [False, True],
    "show_number_exam": [False, True],
    "show_number_cards": [False, True],
}
# Shuffle seeds: digits when the shuffle is on (the same seed gives the same order again), empty when it is off.
# A person who never chose gets the shuffle on, with a seed that is theirs and stays the same until they change it.
SEEDS = ("random_practice", "mix_practice", "mix_cards", "mix_exam")
SEED = re.compile(r"^\d{0,9}$")
# Preferences that are a list of exam slugs, with the most they may hold.
SLUG_LISTS = {"pinned_exams": 50}
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,119}$")
# Area weights chosen in exam mode: exam slug -> {area id -> weight}.
WEIGHT_MAPS = {"exam_weights": (200, 60)}
AREA_ID = re.compile(r"^\d{1,9}$")
MAX_WEIGHT = 1_000_000
# Before each study mode had its own switch there was one, "track_progress"; it stays the answer until a mode is set.
LEGACY_TRACKING = "track_progress"
TRACKING = ("track_practice", "track_exam", "track_cards")
DEFAULT_PREFERENCES = {
    **{key: values[0] for key, values in CHOICES.items()},
    **{key: "" for key in SEEDS},
    **{key: [] for key in SLUG_LISTS},
    **{key: {} for key in WEIGHT_MAPS},
}


def default_seed(user_id, key):
    return str(int(hashlib.sha256(f"{user_id}:{key}".encode()).hexdigest(), 16) % 10**9)


def preferences_of(user):
    stored = {key: value for key, value in user.preferences.items() if key in CHOICES}
    legacy = user.preferences.get(LEGACY_TRACKING)
    if isinstance(legacy, bool):
        stored = {**{key: legacy for key in TRACKING}, **stored}
    lists = {key: list(user.preferences.get(key) or []) for key in SLUG_LISTS}
    seeds = {
        key: str(user.preferences[key] or "") if key in user.preferences else default_seed(user.id, key)
        for key in SEEDS
    }
    seeds = {key: value if SEED.match(value) else "" for key, value in seeds.items()}
    maps = {key: weight_map_of(user.preferences.get(key)) for key in WEIGHT_MAPS}
    return {**{key: values[0] for key, values in CHOICES.items()}, **stored, **seeds, **lists, **maps}


def weight_map_of(value):
    return value if isinstance(value, dict) else {}


def validate_slug_list(key, value):
    """(the slugs without those of exams that no longer exist, an error message or None)."""
    if (
        not isinstance(value, list)
        or len(set(value)) != len(value)
        or not all(isinstance(item, str) and SLUG.match(item) for item in value)
    ):
        return value, f"Send a list of different exam slugs, at most {SLUG_LISTS[key]}."
    live = {exam.slug for exam in catalog.list_exams()}
    kept = [item for item in value if item in live]
    if len(kept) > SLUG_LISTS[key]:
        return kept, f"Send a list of different exam slugs, at most {SLUG_LISTS[key]}."
    return kept, None


def is_weight(value):
    return type(value) in (int, float) and 0 <= value <= MAX_WEIGHT


def validate_weight_map(key, value):
    """(the map without empty exams, an error message or None)."""
    most_exams, most_areas = WEIGHT_MAPS[key]
    message = (
        f"Send at most {most_exams} exams with at most {most_areas} areas each and weights from 0 to {MAX_WEIGHT}."
    )
    if not isinstance(value, dict) or len(value) > most_exams:
        return value, message
    for slug, areas in value.items():
        if (
            not SLUG.match(slug)
            or not isinstance(areas, dict)
            or len(areas) > most_areas
            or not all(AREA_ID.match(area) and is_weight(weight) for area, weight in areas.items())
        ):
            return value, message
    return {slug: areas for slug, areas in value.items() if areas}, None


def validate_preferences(request):
    changes = body(request)
    errors = {}
    for key, value in changes.items():
        if key in SLUG_LISTS:
            changes[key], message = validate_slug_list(key, value)
            if message:
                errors[key] = message
        elif key in WEIGHT_MAPS:
            changes[key], message = validate_weight_map(key, value)
            if message:
                errors[key] = message
        elif key in SEEDS:
            if not isinstance(value, str) or not SEED.match(value):
                errors[key] = "Send up to nine digits, or an empty text to switch it off."
        elif key not in CHOICES:
            errors[key] = "Unknown preference."
        elif type(value) is not type(CHOICES[key][0]) or value not in CHOICES[key]:
            errors[key] = f"Choose one of {CHOICES[key]}."
    if errors:
        raise ValidationError(errors)
    return changes
