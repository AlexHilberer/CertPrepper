from copy import deepcopy

from azure.core.exceptions import ResourceNotFoundError

from exams.store.clients import table
from exams.store.concurrency import modify_record
from exams.store.memo import TtlCache
from exams.store.records import Exam, Provider
from exams.store.tables import delete_row, get_record, list_records, save_record

PROVIDERS, EXAMS = "providers", "exams"
PROVIDER_PARTITION, EXAM_PARTITION = "p", "e"

# Every request lists the catalog, so the whole lists (deleted ones included) are kept for a moment.
_lists = TtlCache(deepcopy)


def forget():
    _lists.clear()


def visible(record, include_deleted):
    return record if record is not None and (include_deleted or not record.deleted_at) else None


def list_providers(include_deleted=False):
    providers = _lists.get_or_load("providers", lambda: list_records(PROVIDERS, PROVIDER_PARTITION, Provider))
    return sorted(
        (provider for provider in providers if include_deleted or not provider.deleted_at),
        key=lambda provider: provider.name.lower(),
    )


def get_provider(slug, include_deleted=False):
    return visible(get_record(PROVIDERS, PROVIDER_PARTITION, slug, Provider), include_deleted)


def save_provider(provider):
    save_record(PROVIDERS, PROVIDER_PARTITION, provider.slug, provider)
    forget()


def list_exams(provider=None, include_deleted=False):
    exams = _lists.get_or_load("exams", lambda: list_records(EXAMS, EXAM_PARTITION, Exam))
    return sorted(
        (exam for exam in exams if provider in (None, exam.provider) and (include_deleted or not exam.deleted_at)),
        key=lambda exam: exam.code,
    )


def get_exam(slug, include_deleted=False):
    return visible(get_record(EXAMS, EXAM_PARTITION, slug, Exam), include_deleted)


def save_exam(exam):
    save_record(EXAMS, EXAM_PARTITION, exam.slug, exam)
    forget()


def update_exam(slug, change):
    """Edit the stored exam in place with `change(exam)` (run again on a conflicting write, so keep it pure);
    returns the saved exam, or None when it does not exist.
    """
    try:
        return modify_record(table(EXAMS), EXAM_PARTITION, slug, Exam, change)
    except ResourceNotFoundError:
        return None
    finally:
        forget()


def remove_provider(slug):
    delete_row(PROVIDERS, PROVIDER_PARTITION, slug)
    forget()


def remove_exam(slug):
    delete_row(EXAMS, EXAM_PARTITION, slug)
    forget()
