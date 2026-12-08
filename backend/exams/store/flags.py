from exams.core.inputs import parse_int
from exams.store.backend import Where
from exams.store.clients import table
from exams.store.concurrency import modify_record
from exams.store.documents import decode
from exams.store.records import Flag
from exams.store.tables import delete_partition, delete_row, get_record, number_key, save_record

FLAGS = "flags"
STATUS_OPEN = "open"


def row_key(number, flag_id):
    return f"{number_key(number)}|{flag_id}"


def public_id(flag):
    return f"{flag.number}.{flag.id}"


def split_id(public):
    number, _, flag_id = public.partition(".")
    number = parse_int(number)
    return (number, flag_id) if number is not None and flag_id else None


def columns_of(flag):
    return {
        "user": flag.user,
        "status": flag.status,
        "kind": flag.kind,
        "number": flag.number,
        "created_at": flag.created_at,
    }


def save_flag(flag):
    save_record(FLAGS, flag.exam, row_key(flag.number, flag.id), flag, columns_of(flag))


def update_flag(flag, change):
    """Change the stored flag in place (`change(flag)`, which may raise to refuse); safe against concurrent changes."""
    return modify_record(table(FLAGS), flag.exam, row_key(flag.number, flag.id), Flag, change, columns=columns_of)


def get_flag(exam_slug, public):
    parts = split_id(public)
    if parts is None:
        return None
    return get_record(FLAGS, exam_slug, row_key(*parts), Flag)


def query(where):
    return sorted(
        (Flag.from_dict(decode(row)) for row in table(FLAGS).query(where)),
        key=lambda flag: flag.created_at,
        reverse=True,
    )


def all_rows():
    """Every flag of every exam, newest first."""
    return query(Where())


def list_for_user(user_id, exam_slug=None):
    """The user's own flags, newest first."""
    if exam_slug:
        return query(Where(partition=exam_slug, equals={"user": user_id}))
    return query(Where(equals={"user": user_id}))


def list_open(exam_slug, number=None):
    flags = query(Where(partition=exam_slug, equals={"status": STATUS_OPEN}))
    return [flag for flag in flags if number is None or flag.number == number]


def list_open_in(exam_slugs):
    """{slug: open flags, newest first} for these exams, with one query over all partitions (open flags are few)."""
    wanted = set(exam_slugs)
    found = {}
    for flag in query(Where(equals={"status": STATUS_OPEN})):
        if flag.exam in wanted:
            found.setdefault(flag.exam, []).append(flag)
    return found


def delete_flag(flag):
    delete_row(FLAGS, flag.exam, row_key(flag.number, flag.id))


def delete_for_question(exam_slug, number):
    for flag in query(Where(partition=exam_slug, equals={"number": number})):
        delete_flag(flag)


def delete_for_exam(exam_slug):
    delete_partition(FLAGS, exam_slug)
