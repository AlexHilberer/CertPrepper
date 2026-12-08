import json

from config.system_config import setting
from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.concurrency import modify_record
from exams.store.documents import decode
from exams.store.records import Progress, now_iso
from exams.store.tables import delete_row, get_record, list_records, save_record

PROGRESS = "progress"


def get_progress(user_id, exam_slug):
    return get_record(PROGRESS, user_id, exam_slug, Progress) or Progress(user=user_id, exam=exam_slug)


def save_progress(progress):
    save_record(PROGRESS, progress.user, progress.exam, progress)


MAX_RESPONSES_CHARS = setting("progress", "max_responses_chars")


def record_result(user_id, exam_slug, number, correct, total, response=None, forget_response=False):
    """Store one checked question; concurrent saves of other questions are kept."""

    def change(saved):
        saved.results[str(number)] = [correct, total]
        if forget_response:
            saved.responses.pop(str(number), None)
        elif (
            response is not None and len(json.dumps(saved.responses)) + len(json.dumps(response)) <= MAX_RESPONSES_CHARS
        ):
            saved.responses[str(number)] = response
        saved.last_number, saved.updated_at = number, now_iso()

    modify_record(
        table(PROGRESS), user_id, exam_slug, Progress, change, create=lambda: Progress(user=user_id, exam=exam_slug)
    )


def list_progress(user_id):
    """One person's progress in every exam they started."""
    return list_records(PROGRESS, user_id, Progress)


def delete_progress(user_id, exam_slug):
    delete_row(PROGRESS, user_id, exam_slug)


def delete_for_exam(exam_slug):
    """Every user's progress in one exam (rows are keyed by user, then exam)."""
    rows = table(PROGRESS).query(Where(row=exam_slug), select=["PartitionKey", "RowKey"])
    for row in list(rows):
        delete_progress(row["PartitionKey"], row["RowKey"])


def forget_question(exam_slug, number):
    """Drop one question from everybody's progress (rows are keyed by user, then exam)."""
    rows = table(PROGRESS).query(Where(row=exam_slug))

    def change(saved):
        saved.results.pop(str(number), None)
        saved.responses.pop(str(number), None)
        saved.last_number = 0 if saved.last_number == number else saved.last_number

    for row in list(rows):
        saved = Progress.from_dict(decode(row))
        if str(number) in saved.results or saved.last_number == number:
            try:
                modify_record(table(PROGRESS), row["PartitionKey"], row["RowKey"], Progress, change)
            except RowNotFound:
                pass  # the person's progress was removed meanwhile
