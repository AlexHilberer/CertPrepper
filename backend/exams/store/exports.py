import json

from exams.store.backend import Where
from exams.store.clients import queue, table
from exams.store.documents import decode
from exams.store.records import ExportRecord
from exams.store.tables import delete_partition, delete_row, get_record, save_record

EXPORTS = "exports"
QUEUE = "export-requests"


def get_export(exam_slug, key):
    return get_record(EXPORTS, exam_slug, key, ExportRecord)


def all_exports():
    """Every export record, keyed by (exam, key), in one query."""
    rows = table(EXPORTS).query(Where())
    records = [ExportRecord.from_dict(decode(row)) for row in rows]
    return {(record.exam, record.key): record for record in records}


def save_export(record):
    save_record(EXPORTS, record.exam, record.key, record)


def delete_export(exam_slug, key):
    delete_row(EXPORTS, exam_slug, key)


def enqueue(message):
    queue(QUEUE).send_message(json.dumps(message))


def pdf_name(provider_slug, exam_slug, key):
    return f"{provider_slug}/{exam_slug}/{key}.pdf"


def delete_for_exam(exam_slug):
    delete_partition(EXPORTS, exam_slug)
