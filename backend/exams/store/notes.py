"""A person's private note on one question: one row per note, keyed by person, then `<exam>|<number>`."""

from azure.core.exceptions import ResourceNotFoundError

from exams.store.clients import table
from exams.store.records import now_iso
from exams.store.tables import delete_row, delete_rows, number_key

NOTES = "notes"


def row_key(exam_slug, number):
    return f"{exam_slug}|{number_key(number)}"


def get_note(user_id, exam_slug, number):
    try:
        return table(NOTES).get_entity(user_id, row_key(exam_slug, number))["text"]
    except ResourceNotFoundError:
        return ""


def put_note(user_id, exam_slug, number, text):
    """Save the note; an empty text removes it."""
    if not text.strip():
        delete_row(NOTES, user_id, row_key(exam_slug, number))
        return ""
    entity = {"PartitionKey": user_id, "RowKey": row_key(exam_slug, number), "text": text, "updated_at": now_iso()}
    table(NOTES).upsert_entity(entity, mode="replace")
    return text


def numbers_of_exam(user_id, exam_slug):
    """The numbers of the questions this person wrote a note on."""
    rows = table(NOTES).query_entities(
        "PartitionKey eq @user and RowKey ge @low and RowKey lt @high",
        parameters={"user": user_id, "low": f"{exam_slug}|", "high": f"{exam_slug}}}"},
        select=["RowKey"],
    )
    return sorted(int(row["RowKey"].rsplit("|", 1)[1]) for row in rows)


def _delete_range(low, high, partition=None):
    where = "RowKey ge @low and RowKey lt @high"
    parameters = {"low": low, "high": high}
    if partition:
        where, parameters["user"] = f"PartitionKey eq @user and {where}", partition
    by_person = {}
    for row in table(NOTES).query_entities(where, parameters=parameters, select=["PartitionKey", "RowKey"]):
        by_person.setdefault(row["PartitionKey"], []).append(row["RowKey"])
    for person, keys in by_person.items():
        delete_rows(NOTES, person, keys)


def delete_for_exam(exam_slug):
    """Everybody's notes on one exam (a range over the `<exam>|` row-key prefix across the partitions)."""
    _delete_range(f"{exam_slug}|", f"{exam_slug}}}")


def forget_question(exam_slug, number):
    """Everybody's note on one question."""
    key = row_key(exam_slug, number)
    _delete_range(key, key + "\0")
