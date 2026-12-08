import json
from datetime import datetime, timedelta
from uuid import uuid4

from config.system_config import setting
from exams.core.clock import utc_now
from exams.store.backend import RowChanged, RowExists, RowNotFound
from exams.store.clients import queue, table
from exams.store.records import BackupRequest
from exams.store.tables import get_record, list_records, save_record

TABLE = "backuprequests"
QUEUE = "backup-requests"
PARTITION = "req"
OPEN_STATUSES = ("queued", "running")
LOCK = ("lock", "open")


class BackupBusy(Exception):
    pass


def get_request(request_id):
    return get_record(TABLE, PARTITION, request_id, BackupRequest)


def save_request(record):
    save_record(TABLE, PARTITION, record.id, record)


def latest_request():
    records = list_records(TABLE, PARTITION, BackupRequest)
    return max(records, key=lambda record: record.requested_at, default=None)


def is_open(record):
    """Queued or running and young enough that it may still be going on."""
    if record.status not in OPEN_STATUSES:
        return False
    return utc_now() - datetime.fromisoformat(record.requested_at) < timedelta(
        seconds=setting("backup", "request_stale_seconds")
    )


def claim_lock(request_id):
    """Takes the single open-request row atomically; False while another request holds it."""
    entity = {"PartitionKey": LOCK[0], "RowKey": LOCK[1], "request_id": request_id, "claimed_at": utc_now().isoformat()}
    try:
        table(TABLE).create(entity)
        return True
    except RowExists:
        pass
    try:
        held = table(TABLE).get(*LOCK)
        holder = get_request(held["request_id"])
        claimed = datetime.fromisoformat(held["claimed_at"])
        if holder is None and utc_now() - claimed < timedelta(seconds=setting("backup", "request_stale_seconds")):
            return False
        if holder is not None and is_open(holder):
            return False
        table(TABLE).replace(entity, held.etag)
        return True
    except (RowChanged, RowNotFound):
        return False


def create_request(username, include_exports=False):
    record = BackupRequest(id=uuid4().hex, requested_by=username, include_exports=include_exports)
    if not claim_lock(record.id):
        raise BackupBusy
    save_request(record)
    queue(QUEUE).send_message(json.dumps({"id": record.id}))
    return record
