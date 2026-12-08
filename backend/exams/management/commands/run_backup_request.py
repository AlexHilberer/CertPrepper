import json
import logging
import time

from django.core.management.base import BaseCommand

from config.system_config import setting
from exams.backup import export
from exams.backup.target import backup_container
from exams.core.clock import utc_now
from exams.store import backups
from exams.store.clients import queue

logger = logging.getLogger(__name__)
VISIBILITY_SECONDS = setting("backup", "request_visibility_seconds")
MAX_ATTEMPTS = setting("backup", "request_max_attempts")
POLL_SECONDS = setting("imports", "queue_poll_seconds")
FAILED_TEXT = "The backup failed; see the job log."


def finish(record, **changes):
    for name, value in {"finished_at": utc_now().isoformat(), **changes}.items():
        setattr(record, name, value)
    backups.save_request(record)


def run_request(record):
    record.status, record.started_at = "running", utc_now().isoformat()
    backups.save_request(record)
    try:
        container = backup_container()
        stamp = export.backup(container, keep=0, include_exports=record.include_exports, say=logger.info)
    except Exception:
        logger.exception("Backup request %s failed", record.id)
        finish(record, status="failed", error=FAILED_TEXT)
        return
    try:
        export.prune(container, setting("backup", "keep"), logger.info)
    except Exception:
        logger.warning("Backup %s was written but pruning old backups failed", stamp, exc_info=True)
    finish(record, status="done", stamp=stamp, error="")


def handle_message(message):
    try:
        record = backups.get_request(json.loads(message.content)["id"])
    except (ValueError, KeyError, TypeError, AttributeError):
        logger.warning("Dropped a malformed backup message: %r", message.content[:200])
        return
    if record is None:
        logger.warning("Dropped a backup message without a record: %r", message.content[:200])
    elif record.status not in backups.OPEN_STATUSES:
        logger.info("Backup request %s is already %s", record.id, record.status)
    elif message.dequeue_count > MAX_ATTEMPTS:
        finish(record, status="failed", error=f"Gave up after {MAX_ATTEMPTS} attempts; the job stopped each time.")
    else:
        try:
            run_request(record)
        except Exception:
            logger.exception("Backup request %s crashed", record.id)
            finish(record, status="failed", error=FAILED_TEXT)


class Command(BaseCommand):
    help = "Run the backups asked for in the admin page (--once for a queue-triggered job, --forever locally)"

    def add_arguments(self, parser):
        parser.add_argument("--forever", action="store_true")
        parser.add_argument("--once", action="store_true")

    def handle(self, forever=False, once=False, **options):
        client = queue(backups.QUEUE)
        while True:
            messages = list(client.receive(max_messages=1, visibility_timeout=VISIBILITY_SECONDS))
            for message in messages:
                try:
                    handle_message(message)
                finally:
                    try:
                        client.delete(message)
                    except Exception:
                        logger.warning("Could not delete backup message %s", message.id, exc_info=True)
            if not messages:
                if not forever:
                    return
                time.sleep(POLL_SECONDS)
