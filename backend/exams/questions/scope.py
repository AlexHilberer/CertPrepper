"""The questions a person's study session may use, narrowed by what they did: tags, difficult mark, memory."""

from rest_framework.exceptions import ValidationError

MEMORY = {"new": (0,), "poor": (1, 2), "medium": (3,), "good": (4, 5)}
MARKED = ("1", "0")  # marked as difficult, not marked


def memory_of(study, number):
    return study.questions.get(str(number), {}).get("box", 0)


def is_personal(tags, marked, memory):
    return bool(tags or marked or memory)


def checked(tags, marked, memory):
    """The three filters as lists, or a 400 naming what is wrong."""
    unknown_marked = [value for value in marked if value not in MARKED]
    unknown_memory = [value for value in memory if value not in MEMORY]
    if unknown_marked:
        raise ValidationError({"marked": f"Unknown value {unknown_marked}; expected any of {list(MARKED)}"})
    if unknown_memory:
        raise ValidationError({"memory": f"Unknown value {unknown_memory}; expected any of {list(MEMORY)}"})
    return list(tags), list(marked), list(memory)


def without_hidden(rows, study):
    """The rows the person did not hide for themselves."""
    return [row for row in rows if str(row["number"]) not in study.hidden] if study.hidden else rows


def narrow(rows, study, tags=(), marked=(), memory=()):
    """Rows with any of the tags, any of the marked values ("1" marked, "0" not marked; both mean all) and a box in any
    of the memory groups.
    """
    wanted = {number for name in tags for number in study.tags.get(name, [])}
    boxes = {box for name in memory for box in MEMORY[name]}
    marks = set(marked)
    keep_marked = len(marks) == 1
    return [
        row
        for row in rows
        if (not tags or row["number"] in wanted)
        and (not keep_marked or (row["number"] in study.marked) == ("1" in marks))
        and (not memory or memory_of(study, row["number"]) in boxes)
    ]
