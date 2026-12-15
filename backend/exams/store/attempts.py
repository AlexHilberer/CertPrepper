from exams.store.backend import Where
from exams.store.clients import table
from exams.store.documents import decode
from exams.store.records import Attempt
from exams.store.tables import delete_partition, delete_row, delete_rows, save_record

ATTEMPTS = "attempts"


def row_key(user_id, attempt_id):
    return f"{user_id}|{attempt_id}"


def save_attempt(attempt):
    save_record(ATTEMPTS, attempt.exam, row_key(attempt.user, attempt.id), attempt)


def list_attempts(user_id, exam_slug):
    """The user's attempts at an exam, newest first (rows are `<user>|<id>`; `}` sorts right after `|`)."""
    rows = table(ATTEMPTS).query(Where(partition=exam_slug, row_from=f"{user_id}|", row_to=f"{user_id}}}"))
    return sorted((Attempt.from_dict(decode(row)) for row in rows), key=lambda attempt: attempt.id, reverse=True)


def all_attempts():
    return (Attempt.from_dict(decode(row)) for row in table(ATTEMPTS).query(Where()))


def attempts_of_user(user_id):
    """One person's attempts at every exam (a range over the `<user>|` row-key prefix across the partitions)."""
    rows = table(ATTEMPTS).query(Where(row_from=f"{user_id}|", row_to=f"{user_id}}}"))
    found = (Attempt.from_dict(decode(row)) for row in rows)
    return [attempt for attempt in found if attempt.user == user_id]


def delete_attempt(user_id, exam_slug, attempt_id):
    delete_row(ATTEMPTS, exam_slug, row_key(user_id, attempt_id))


def delete_attempts(user_id, exam_slug):
    for attempt in list_attempts(user_id, exam_slug):
        delete_attempt(user_id, exam_slug, attempt.id)


def delete_for_user(user_id):
    """Every attempt of one person at any exam (a range over the `<user>|` row-key prefix across the partitions)."""
    rows = table(ATTEMPTS).query(
        Where(row_from=f"{user_id}|", row_to=f"{user_id}}}"), select=["PartitionKey", "RowKey"]
    )
    by_exam = {}
    for row in rows:
        by_exam.setdefault(row["PartitionKey"], []).append(row["RowKey"])
    for exam_slug, keys in by_exam.items():
        delete_rows(ATTEMPTS, exam_slug, keys)


def delete_for_exam(exam_slug):
    delete_partition(ATTEMPTS, exam_slug)
