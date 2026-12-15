from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.concurrency import modify_record
from exams.store.documents import decode
from exams.store.records import Study, now_iso
from exams.store.tables import delete_row, get_record, list_records

STUDY = "study"


def get_study(user_id, exam_slug):
    return get_record(STUDY, user_id, exam_slug, Study) or Study(user=user_id, exam=exam_slug)


def modify_study(user_id, exam_slug, change):
    """Let `change(study)` edit the person's record of one exam; concurrent edits of other questions are kept."""

    def edit(saved):
        change(saved)
        saved.updated_at = now_iso()

    return modify_record(
        table(STUDY), user_id, exam_slug, Study, edit, create=lambda: Study(user=user_id, exam=exam_slug)
    )


def delete_study(user_id, exam_slug):
    delete_row(STUDY, user_id, exam_slug)


def rows_of_exam(exam_slug):
    return list(table(STUDY).query(Where(row=exam_slug)))


def delete_for_exam(exam_slug):
    """Every person's record of one exam (rows are keyed by person, then exam)."""
    for row in rows_of_exam(exam_slug):
        delete_study(row["PartitionKey"], row["RowKey"])


def forget_question(exam_slug, number):
    """Drop one question from everybody's record: its results, tags and mark."""
    key = str(number)

    def change(saved):
        saved.questions.pop(key, None)
        saved.marked = [item for item in saved.marked if item != number]
        saved.hidden.pop(key, None)
        saved.tags = {name: [item for item in numbers if item != number] for name, numbers in saved.tags.items()}
        saved.tags = {name: numbers for name, numbers in saved.tags.items() if numbers}

    for row in rows_of_exam(exam_slug):
        saved = Study.from_dict(decode(row))
        if (
            key in saved.questions
            or number in saved.marked
            or key in saved.hidden
            or any(number in numbers for numbers in saved.tags.values())
        ):
            try:
                modify_study(row["PartitionKey"], row["RowKey"], change)
            except RowNotFound:
                pass  # the person's record was removed meanwhile


def all_studies():
    """Every person's record of every exam."""
    return (Study.from_dict(decode(row)) for row in table(STUDY).query(Where()))


def studies_of_user(user_id):
    return list_records(STUDY, user_id, Study)


def hidden_rows():
    """(person id, exam slug, {"number": when}) of every record that hides at least one question."""
    for row in table(STUDY).query(Where()):
        saved = Study.from_dict(decode(row))
        if saved.hidden:
            yield saved.user, saved.exam, saved.hidden
