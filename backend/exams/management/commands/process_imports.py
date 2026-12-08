import json
import logging
import time
from types import SimpleNamespace

from django.core.management.base import BaseCommand

from config.system_config import setting
from exams.ai import embeddings
from exams.ai.budget import BudgetExhausted
from exams.imports.jobs import auto_approve, bulk, processing
from exams.imports.jobs import commit as committing
from exams.store import imports
from exams.store.clients import queue

logger = logging.getLogger(__name__)
VISIBILITY_SECONDS = setting("imports", "queue_visibility_seconds")
POLL_SECONDS = setting("imports", "queue_poll_seconds")
EMBEDS_PER_RUN = setting("imports", "embed_messages_per_run")


def is_embed(message):
    try:
        return json.loads(message.content).get("action") == "embed"
    except (ValueError, TypeError, AttributeError):
        return False


def handle_message(message):
    """Do what a message asks (an import job, or embedding one question); a job failure is stored on
    the job (processing is deterministic, so a message is never retried).
    """
    try:
        request = json.loads(message.content)
        action = request.get("action", "process")
        target = (request["exam"], request["number"]) if action == "embed" else request["job"]
    except (ValueError, KeyError, TypeError, AttributeError):
        logger.warning("Dropped a malformed import message: %r", message.content[:200])
        return
    if action == "embed":
        embeddings.refresh_queued(*target)  # best-effort and idempotent: a failure is logged inside
        return
    job_id = target
    try:
        if action == "bulk":
            bulk.run_bulk(job_id, request.get("operation"))
        else:
            {"commit": committing.run_commit, "delete": processing.purge}.get(action, processing.process_document)(
                job_id
            )
            job = imports.get_job(job_id) if action == "process" else None
            if job and job.auto_approve:
                auto_approve.run(job_id, job.committer)
    except BudgetExhausted as error:
        logger.warning("Import %s stopped: %s", job_id, error)
        if imports.get_job(job_id):
            processing.fail(job_id, str(error), reason="budget" if action == "process" else "")
    except Exception:
        logger.exception("Import %s failed", job_id)
        if imports.get_job(job_id):
            processing.fail(
                job_id, "Processing failed unexpectedly."
            )  # Workaround: a job whose deletion failed shows up again as failed so it can be deleted again. See backend/exams/imports/README.md


def handle_content(content):
    """Do what a request text asks, as the import worker does for a queue message."""
    handle_message(SimpleNamespace(content=content))


def next_messages(clients):
    """(queue, [message]) of the first queue that has one; commits come before new jobs, embeds last."""
    for client in clients:
        messages = list(client.receive(max_messages=1, visibility_timeout=VISIBILITY_SECONDS))
        if messages:
            return client, messages
    return clients[-1], []


class Command(BaseCommand):
    help = "Process uploaded import files from the import queues (--once for a queue-triggered job, --forever locally)"

    def add_arguments(self, parser):
        parser.add_argument("--forever", action="store_true")
        parser.add_argument("--once", action="store_true")

    def handle(self, forever=False, once=False, **options):
        clients = [queue(name) for name in imports.QUEUES]
        embeds = 0
        while True:
            client, messages = next_messages(clients)
            for message in messages:
                embeds = embeds + 1 if is_embed(message) else EMBEDS_PER_RUN
                try:
                    if message.dequeue_count > 1:
                        logger.warning(
                            "Dropped an import message that was handed out before and not finished: %r",
                            message.content[:200],
                        )
                    else:
                        handle_message(message)
                finally:
                    # after the work: a running job keeps counting in the queue, so the scaler starts a worker for the next message
                    client.delete(message)
            # a run takes one message, except that embeds are cheap: a run keeps going while they are what it finds
            if not forever and (not messages or (once and embeds >= EMBEDS_PER_RUN)):
                return
            if not messages:
                time.sleep(POLL_SECONDS)
