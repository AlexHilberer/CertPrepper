import json
from dataclasses import dataclass, field

from exams.store.backend import Where
from exams.store.clients import queue, table
from exams.store.concurrency import modify_record
from exams.store.documents import decode, encode
from exams.store.records import Record, now_iso
from exams.store.tables import (
    delete_partition,
    delete_row,
    get_record,
    list_records,
    number_key,
    query_by_rows,
    upsert_batched,
)

# How many items callers read per request.
FETCH_SIZE = 40
IMPORTS = "imports"
JOBS_QUEUE = "import-jobs"
COMMIT_QUEUE = "import-commit"
EMBED_QUEUE = "import-embed"
QUEUES = (COMMIT_QUEUE, JOBS_QUEUE, EMBED_QUEUE)  # the order a worker looks in
ITEMS = "importitems"
JOBS = "job"
JOB_COLUMNS = ["user", "status", "exam", "created_at"]
ITEM_COLUMNS = ["category", "decision", "top_score", "type", "incomplete"]
REVEAL = "answer_reveal"
CATEGORIES = ["clean", "attention", "duplicate"]
DECISIONS = ["pending", "accepted", "discarded", "added"]
MODES = ["add", "replace"]
ACTIVE = ["created", "uploaded", "processing", "committing"]


@dataclass
class ImportJob(Record):
    id: str
    user: str
    kind: str = ""  # json, zip or pdf
    filename: str = ""
    status: str = "created"
    exam: str = ""  # slug of the exam the questions are added to ("" while a new exam is proposed)
    new_exam: dict = field(
        default_factory=dict
    )  # provider, code, title, level, official_url and area names of a proposed exam
    stage: str = ""
    error: str = ""
    reason: str = ""  # why a failed job failed when the cause is known: "budget" (the model cost control)
    counts: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)  # things a reviewer should know, e.g. pages that could not be read
    committer: str = ""  # username of the person whose commit the worker carries out
    mode: str = "add"  # "replace" (admins only) deletes every question of the exam before loading the file
    no_match: bool = False  # skip duplicate detection (a bank load into an empty store)
    only_new: bool = (
        False  # questions the exam already has (found by the duplicate check) are skipped, the rest are added
    )
    cleared: bool = False  # a replace commit has emptied the exam, so a resumed commit must not do it again
    replace_areas: list = field(default_factory=list)  # a replace load gives the exam these area names (the file's)
    auto_approve: bool = False  # admins only: every valid candidate is accepted and committed without review
    auto_reject: bool = False  # admins only, with auto_approve: the candidates it leaves pending are discarded
    done: int = 0  # progress of the current step, 0 of 0 while it has no countable parts
    total: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)


@dataclass
class ImportItem(Record):
    job: str
    index: int
    data: dict  # the submission as the editor sends it (type, stem, payload, new_panel, ...); area_id is 0 for an unknown area
    area_name: str = ""
    panel_key: str = ""
    source_url: str = ""
    retired: bool = False
    source_number: int = 0  # the question's number in the source file or dump
    errors: dict = field(default_factory=dict)  # message by field path
    issues: list = field(default_factory=list)  # short notes for the reviewer
    pages: list = field(default_factory=list)  # pages of the source PDF the question was read from
    twin_score: float = 0.0  # similarity to an earlier candidate of the same file that this one repeats
    matches: list = field(default_factory=list)  # [{number, score}] the closest questions of the exam
    check: str = ""  # why the completeness check discarded the question ("" when nothing is missing)
    category: str = "clean"
    decision: str = "pending"
    edited: bool = False
    number: int = 0  # the question number once added

    @property
    def top_score(self):
        return max([match["score"] for match in self.matches] + [self.twin_score])


def job_columns(job):
    return {name: getattr(job, name) for name in JOB_COLUMNS}


def item_columns(item):
    return {
        "category": item.category,
        "decision": item.decision,
        "top_score": float(item.top_score),
        "type": str(item.data.get("type") or ""),
        "incomplete": bool(item.check),
    }


def item_entity(item):
    return encode(item.job, number_key(item.index), item.to_dict(), item_columns(item))


def create_job(job):
    table(IMPORTS).create(encode(JOBS, job.id, job.to_dict(), job_columns(job)))
    return job


def get_job(job_id):
    return get_record(IMPORTS, JOBS, job_id, ImportJob)


def update_job(job_id, change):
    """Apply `change(job)` to the stored job without losing a concurrent write."""

    def touch(job):
        change(job)
        job.updated_at = now_iso()

    return modify_record(table(IMPORTS), JOBS, job_id, ImportJob, touch, columns=job_columns)


def list_jobs(user=None):
    """Newest first; every job when `user` is None."""
    jobs = list_records(IMPORTS, JOBS, ImportJob, Where(equals={"user": user}) if user else None)
    return sorted(jobs, key=lambda job: job.created_at, reverse=True)


def delete_job(job_id):
    delete_partition(ITEMS, job_id)
    delete_row(IMPORTS, JOBS, job_id)


def save_items(items):
    """Upsert candidates in transactions of at most 100 rows and about 3 MB (all of one job)."""
    upsert_batched(ITEMS, (item_entity(item) for item in items))


def get_item(job_id, index):
    return get_record(ITEMS, job_id, number_key(index), ImportItem)


def update_item(job_id, index, change):
    return modify_record(table(ITEMS), job_id, number_key(index), ImportItem, change, columns=item_columns)


def scan_items(job_id):
    """Light rows (index, category, decision, top_score, type) of a job in order."""
    rows = table(ITEMS).query(Where(partition=job_id), select=["RowKey", *ITEM_COLUMNS])
    found = sorted(
        ({"index": int(row["RowKey"]), **{name: row.get(name) for name in ITEM_COLUMNS}} for row in rows),
        key=lambda row: row["index"],
    )
    unknown = [row for row in found if row["type"] is None]  # rows saved before the type became a column
    if unknown:
        fetched = fetch_items(job_id, [row["index"] for row in unknown])
        for row in unknown:
            item = fetched.get(row["index"])
            row["type"] = str(item.data.get("type") or "") if item else ""
            if item:
                update_item(job_id, item.index, lambda stored: None)  # saving writes the new column
    return found


def fetch_items(job_id, indexes):
    items = (ImportItem.from_dict(decode(row)) for row in query_by_rows(ITEMS, job_id, map(number_key, indexes)))
    return {item.index: item for item in items}


def summary(job_id):
    """Counts for the review screen: every category among the undecided, and every decision."""
    rows = scan_items(job_id)
    pending = [row for row in rows if row["decision"] == "pending"]
    return {
        "total": len(rows),
        **{category: sum(row["category"] == category for row in pending) for category in CATEGORIES},
        **{decision: sum(row["decision"] == decision for row in rows) for decision in DECISIONS},
        "incomplete": sum(bool(row["incomplete"]) and row["decision"] != "added" for row in rows),
        "reveal": sum(row["type"] == REVEAL and row["decision"] in ("pending", "accepted") for row in rows),
    }


def queue_of(action):
    """Each kind of work has its own queue, so a flood of one never waits behind another."""
    return {"commit": COMMIT_QUEUE, "embed": EMBED_QUEUE}.get(action, JOBS_QUEUE)


def enqueue(job_id, action="process", **extra):
    queue(queue_of(action)).send(json.dumps({"job": job_id, "action": action, **extra}))


def set_progress(job_id, stage, done=0, total=0):
    update_job(
        job_id,
        lambda stored: (
            setattr(stored, "stage", stage),
            setattr(stored, "done", done),
            setattr(stored, "total", total),
        ),
    )
