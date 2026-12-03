import json
import re

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError

from exams.core.errors import QuestionChanged
from exams.store.clients import table
from exams.store.documents import decode, encode
from exams.store.memo import TtlCache
from exams.store.question_text import SEARCH_CHARS, content_hash, search_text
from exams.store.records import PANEL_KINDS, STATUS_UNVERIFIED, STATUS_VERIFIED, Question
from exams.store.tables import (
    BATCH_SIZE,
    FETCH_SIZE,
    delete_row,
    delete_rows,
    number_key,
    query_by_rows,
    upsert_batched,
)

QUESTIONS = "questions"

# The light rows of whole exams, for the reads of a request; anything that decides on them (numbering, counts) reads fresh.
_light_rows = TtlCache(list)
UPLOAD_LINK = re.compile(r"/api/uploads/([^\s)\"'<>]+)")
LIGHT_COLUMNS = [
    "number",
    "status",
    "type",
    "area_id",
    "panel_id",
    "panel_kind",
    "accepted",
    "retired",
    "deleted_at",
    "deleted_by",
    "created_by",
    "created_at",
    "verified_by",
    "verified_at",
    "content_hash",
]


class QuestionNumberTaken(Exception):
    pass


def entity_of(question):
    columns = {name: getattr(question, name) for name in LIGHT_COLUMNS if name != "content_hash"}
    columns["search"] = search_text(question)
    columns["content_hash"] = content_hash(question)
    return encode(question.exam, number_key(question.number), question.to_dict(), columns)


def forget_rows(exam_slug):
    _light_rows.forget_prefix(exam_slug)


def create_question(question):
    try:
        result = table(QUESTIONS).create_entity(entity_of(question))
    except ResourceExistsError as error:
        raise QuestionNumberTaken(f"{question.exam} already has question {question.number}") from error
    finally:
        forget_rows(question.exam)
    question.version = result["etag"]


def save_question(question):
    """Write the question; one that was read from the table (it has a `version`) is only written if
    nobody saved it since, else QuestionChanged.
    """
    version = getattr(question, "version", "")
    forget_rows(question.exam)
    if version:
        try:
            result = table(QUESTIONS).update_entity(
                entity_of(question), mode="replace", etag=version, match_condition=MatchConditions.IfNotModified
            )
        except ResourceModifiedError as error:
            raise QuestionChanged(f"{question.exam}.{question.number} was changed by someone else") from error
    else:
        result = table(QUESTIONS).upsert_entity(entity_of(question), mode="replace")
    question.version = result["etag"]


def save_questions(questions):
    """Upsert many questions of one exam, in transactions of at most 100 rows and about 3 MB."""
    questions = list(questions)
    for exam_slug in {question.exam for question in questions}:
        forget_rows(exam_slug)
    upsert_batched(QUESTIONS, (entity_of(question) for question in questions))


def search_texts(exam_slug=None):
    """{(exam, number): text} of the `search` column; None for a row saved before the column existed."""
    rows = table(QUESTIONS).query_entities(
        "PartitionKey eq @exam" if exam_slug else "PartitionKey ne ''",
        parameters={"exam": exam_slug} if exam_slug else None,
        select=["PartitionKey", "RowKey", "search"],
    )
    return {(row["PartitionKey"], int(row["RowKey"])): row.get("search") for row in rows}


def content_hashes_missing(exam_slug):
    """The numbers of the exam's questions saved before the `content_hash` column existed."""
    rows = table(QUESTIONS).query_entities(
        "PartitionKey eq @exam", parameters={"exam": exam_slug}, select=["RowKey", "content_hash"]
    )
    return [int(row["RowKey"]) for row in rows if not row.get("content_hash")]


def index_content_hashes(exam_slug, numbers):
    """Write only the `content_hash` column of these questions of one exam, leaving the documents untouched."""
    client = table(QUESTIONS)
    updates = [
        (
            "update",
            {"PartitionKey": exam_slug, "RowKey": number_key(number), "content_hash": content_hash(question)},
            {"mode": "merge"},
        )
        for number, question in sorted(fetch_exam(exam_slug, numbers).items())
    ]
    for start in range(0, len(updates), BATCH_SIZE):
        client.submit_transaction(updates[start : start + BATCH_SIZE])
    forget_rows(exam_slug)
    return len(updates)


def is_complete(text):
    """Whether a stored search text holds the whole question (a cut one may miss a match beyond the cut)."""
    return text is not None and len(text) < SEARCH_CHARS


def index_search(exam_slug, numbers):
    """Write only the `search` column of these questions of one exam, leaving the documents untouched."""
    client = table(QUESTIONS)
    updates = [
        (
            "update",
            {"PartitionKey": exam_slug, "RowKey": number_key(number), "search": search_text(question)},
            {"mode": "merge"},
        )
        for number, question in sorted(fetch_exam(exam_slug, numbers).items())
    ]
    for start in range(0, len(updates), BATCH_SIZE):
        client.submit_transaction(updates[start : start + BATCH_SIZE])
    return len(updates)


def delete_question(exam_slug, number):
    forget_rows(exam_slug)
    delete_row(QUESTIONS, exam_slug, number_key(number))


def delete_questions(exam_slug, numbers=None):
    forget_rows(exam_slug)
    wanted = None if numbers is None else set(numbers)
    keys = [
        row["RowKey"]
        for row in table(QUESTIONS).query_entities(
            "PartitionKey eq @exam", parameters={"exam": exam_slug}, select=["RowKey"]
        )
    ]
    keys = [key for key in keys if wanted is None or int(key) in wanted]
    delete_rows(QUESTIONS, exam_slug, keys)


RETIRED_MODES = ("hide", "show", "only")


LEAN_COLUMNS = ["number", "status", "type", "area_id", "accepted", "retired", "deleted_at"]


def light_of(rows, include_deleted, retired):
    found = ({"exam": row["PartitionKey"], **{name: row.get(name) for name in LIGHT_COLUMNS}} for row in rows)
    shown = (row for row in found if include_deleted or not row["deleted_at"])
    if not include_deleted and retired != "show":
        shown = (row for row in shown if bool(row["retired"]) == (retired == "only"))
    return sorted(shown, key=lambda row: (row["exam"], row["number"]))


def query_light(where, parameters, include_deleted, retired, columns=LIGHT_COLUMNS):
    rows = table(QUESTIONS).query_entities(
        where or "PartitionKey ne ''", parameters=parameters, select=["PartitionKey", *columns]
    )
    return light_of(rows, include_deleted, retired)


def scan(
    exam_slug=None,
    include_deleted=False,
    retired="hide",
    *,
    status=None,
    created_by_set=False,
    verified_at_set=False,
    deleted_only=False,
    area_unset_or_type=None,
    columns=LIGHT_COLUMNS,
    cached=False,
):
    """Light rows (no content) of an exam or of every exam, ordered by exam and number; deleted ones
    only on request, retired ones only when `retired` is "show" or "only". The keywords narrow further:
    a `status`, a set created_by / verified_at, deleted rows only, or no area / the given type. With
    `columns` (e.g. LEAN_COLUMNS) the other columns are None, which transfers far less. `cached` lets a read
    of one whole exam use the copy kept for a moment (see `memo.py`); never ask for it when the rows decide a write.
    """
    if cached and exam_slug and not (status or created_by_set or verified_at_set or deleted_only or area_unset_or_type):
        rows = _light_rows.get_or_load(
            (exam_slug, tuple(columns)),
            lambda: list(
                table(QUESTIONS).query_entities(
                    "PartitionKey eq @exam", parameters={"exam": exam_slug}, select=["PartitionKey", *columns]
                )
            ),
        )
        return light_of(rows, include_deleted, retired)
    conditions, parameters = [], {}
    if exam_slug:
        conditions.append("PartitionKey eq @exam")
        parameters["exam"] = exam_slug
    if status is not None:
        conditions.append("status eq @status")
        parameters["status"] = status
    if created_by_set:
        conditions.append("created_by ne ''")
    if verified_at_set:
        conditions.append("verified_at ne ''")
    if deleted_only:
        conditions.append("deleted_at ne ''")
        include_deleted = True
    if area_unset_or_type is not None:
        conditions.append("( area_id eq 0 or type eq @type )")
        parameters["type"] = area_unset_or_type
    return query_light(" and ".join(conditions), parameters, include_deleted, retired, columns)


def fetch(refs):
    found = {}
    refs = list(refs)
    for start in range(0, len(refs), FETCH_SIZE):
        group = refs[start : start + FETCH_SIZE]
        parameters = {}
        terms = []
        for index, (exam, number) in enumerate(group):
            parameters[f"e{index}"], parameters[f"r{index}"] = exam, number_key(number)
            terms.append(f"( PartitionKey eq @e{index} and RowKey eq @r{index} )")
        for entity in table(QUESTIONS).query_entities(" or ".join(terms), parameters=parameters):
            question = Question.from_dict(decode(entity))
            question.version = entity.metadata["etag"]
            found[(question.exam, question.number)] = question
    return found


def fetch_exam(exam_slug, numbers):
    """{number: question} of these numbers of one exam, read with one partition query (cheaper than point
    lookups once most of the exam is wanted).
    """
    wanted = {number_key(number) for number in numbers}
    found = {}
    for entity in table(QUESTIONS).query_entities("PartitionKey eq @exam", parameters={"exam": exam_slug}):
        if entity["RowKey"] in wanted:
            question = Question.from_dict(decode(entity))
            question.version = entity.metadata["etag"]
            found[question.number] = question
    return found


def light_rows(exam_slug, numbers):
    """Light rows (deleted ones too) of just these questions of an exam, read without the documents."""
    keys = [number_key(number) for number in sorted(set(numbers))]
    return light_of(query_by_rows(QUESTIONS, exam_slug, keys, select=["PartitionKey", *LIGHT_COLUMNS]), True, "show")


def get_question(exam_slug, number):
    try:
        entity = table(QUESTIONS).get_entity(exam_slug, number_key(number))
    except ResourceNotFoundError:
        return None
    question = Question.from_dict(decode(entity))
    question.version = entity.metadata["etag"]
    return question


def next_number(exam_slug):
    return max((row["number"] for row in scan(exam_slug, include_deleted=True)), default=0) + 1


def counts_of(rows):
    kinds = {kind: sum(row["panel_kind"] == kind for row in rows) for kind in PANEL_KINDS}
    return {
        "questions": len(rows),
        STATUS_VERIFIED: sum(row["status"] == STATUS_VERIFIED for row in rows),
        STATUS_UNVERIFIED: sum(row["status"] == STATUS_UNVERIFIED for row in rows),
        **kinds,
    }


def uploaded_images(question):
    """Blob names of the images users uploaded into a question's text (stem, answers, explanation, payload)."""
    return set(UPLOAD_LINK.findall(json.dumps(question.to_dict())))


def uploaded_images_of_exam(exam_slug, except_number=None):
    """Uploaded images used by the exam's questions (deleted ones too), optionally leaving one question out."""
    rows = [row for row in scan(exam_slug, include_deleted=True) if row["number"] != except_number]
    names = set()
    for question in fetch((exam_slug, row["number"]) for row in rows).values():
        names |= uploaded_images(question)
    return names
