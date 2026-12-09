"""Builds the PDFs requested on the export queue. `--once` handles one request (queue-triggered job);
`--forever` polls (local development).
"""

import json
import logging
import os
import sys
import time

import httpx

from .builder import NoQuestions, build_pdf
from .compile import CompileError
from .convert import ConvertError
from .fetch import BackendError, fetch_fingerprint, make_client
from .storage import RecordMissing, Storage, now_iso

POLL_SECONDS = 5
MAX_ATTEMPTS = 3
ERROR_LIMIT = 2000
log = logging.getLogger("worker")


def process(storage, client, request):
    exam, provider, key = request["exam"], request["provider"], request["key"]
    storage.update_record(exam, key, status="building")
    try:
        version = fetch_fingerprint(client, exam, key)
        pdf = build_pdf(client, provider, exam, request["options"])
        storage.upload_pdf(provider, exam, key, pdf)
        storage.update_record(
            exam, key, status="ready", source_version=version, generated_at=now_iso(), size=len(pdf), error=""
        )
        log.info("Built %s/%s %s (%d bytes)", provider, exam, key, len(pdf))
    except (BackendError, CompileError, ConvertError, NoQuestions) as error:
        storage.update_record(exam, key, status="failed", error=str(error)[:ERROR_LIMIT])
        log.warning("Export %s/%s %s failed: %s", provider, exam, key, error)
    except Exception:  # noqa: BLE001 - one bad request must not stop the worker
        storage.update_record(exam, key, status="failed", error="Unexpected error; see the exporter log.")
        log.exception("Export %s/%s %s crashed", provider, exam, key)


def run_once(storage, client):
    message = storage.receive()
    if message is None:
        return False
    try:
        request = json.loads(message.content)
        request["exam"], request["provider"], request["key"], request["options"]
    except (ValueError, TypeError, KeyError) as error:
        log.error("Dropping a malformed queue message (%s: %s)", type(error).__name__, error)
        storage.delete_message(message)
        return True
    try:
        if message.dequeue_count > MAX_ATTEMPTS:
            storage.update_record(
                request["exam"],
                request["key"],
                status="failed",
                error=f"Gave up after {MAX_ATTEMPTS} attempts; the worker stopped each time.",
            )
            log.error(
                "Dropping %s/%s %s after %d attempts",
                request["provider"],
                request["exam"],
                request["key"],
                MAX_ATTEMPTS,
            )
        else:
            process(storage, client, request)
    except RecordMissing as error:
        log.error("Dropping the request: %s", error)
    storage.delete_message(message)
    return True


def main(arguments):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    client = make_client(os.environ["EXPORT_SERVICE_TOKEN"])
    storage = Storage(client)
    if "--forever" not in arguments:
        run_once(storage, client)
        return
    while True:
        try:
            if run_once(storage, client):
                continue
        except httpx.TransportError as error:
            log.warning("The site is not reachable (%s); trying again", error)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main(sys.argv[1:])
