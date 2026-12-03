import json
import os
import time
from uuid import uuid4

import pytest
from app import worker
from app.storage import CHUNK_CHARS, RecordMissing, Storage
from azure.data.tables import TableServiceClient
from azure.storage.blob import BlobServiceClient
from azure.storage.queue import QueueServiceClient

from .conftest import FakeBackend, mock_client

CONNECTION = os.environ["STORAGE_CONNECTION_STRING"]
REQUEST = {"exam": "demo-100", "provider": "microsoft", "key": "k1", "options": {"solutions": True, "unverified": True}}


@pytest.fixture
def storage(monkeypatch):
    prefix = f"w{uuid4().hex[:10]}"
    monkeypatch.setenv("STORAGE_PREFIX", prefix)
    queues, tables, blobs = (
        client.from_connection_string(CONNECTION)
        for client in (QueueServiceClient, TableServiceClient, BlobServiceClient)
    )
    queues.create_queue(f"{prefix}export-requests")
    tables.create_table(f"{prefix}exports")
    blobs.create_container(f"{prefix}exports")
    yield Storage()
    queues.delete_queue(f"{prefix}export-requests")
    tables.delete_table(f"{prefix}exports")
    blobs.delete_container(f"{prefix}exports")


def seed_record(storage, **fields):
    record = {
        "exam": "demo-100",
        "key": "k1",
        "options": REQUEST["options"],
        "status": "queued",
        "source_version": "",
        "generated_at": "",
        "size": 0,
        "error": "",
    }
    storage.table.upsert_entity({"PartitionKey": "demo-100", "RowKey": "k1", "d00": json.dumps({**record, **fields})})


def record_of(storage):
    entity = storage.table.get_entity("demo-100", "k1")
    return json.loads("".join(entity[name] for name in sorted(entity) if name.startswith("d") and name[1:].isdigit()))


def test_a_request_is_built_stored_and_recorded(storage):
    seed_record(storage)
    storage.queue.send_message(json.dumps(REQUEST))
    assert worker.run_once(storage, mock_client(FakeBackend())) is True
    record = record_of(storage)
    assert (record["status"], record["source_version"], record["size"] > 1000) == ("ready", "fp-v1", True)
    assert storage.container.download_blob("microsoft/demo-100/k1.pdf").readall().startswith(b"%PDF")
    assert worker.run_once(storage, mock_client(FakeBackend())) is False


def test_a_failed_request_is_recorded_and_removed_from_the_queue(storage):
    seed_record(storage)
    storage.queue.send_message(json.dumps(REQUEST))
    worker.run_once(storage, mock_client(FakeBackend(questions=[])))
    record = record_of(storage)
    assert (record["status"], record["error"]) == ("failed", "No questions match these filters.")
    assert worker.run_once(storage, mock_client(FakeBackend())) is False


def test_a_long_failure_reason_is_kept_up_to_two_thousand_characters(storage, monkeypatch):
    from app.compile import CompileError

    def fail(*args, **kwargs):
        raise CompileError("! " + "y" * 3000)

    monkeypatch.setattr(worker, "build_pdf", fail)
    seed_record(storage)
    storage.queue.send_message(json.dumps(REQUEST))
    worker.run_once(storage, mock_client(FakeBackend()))
    record = record_of(storage)
    assert (record["status"], len(record["error"])) == ("failed", 2000)


def test_a_large_record_survives_the_round_trip(storage):
    seed_record(storage, error="x" * 10)
    storage.update_record("demo-100", "k1", options={"area": ["1"] * (CHUNK_CHARS // 2)})
    assert len(record_of(storage)["options"]["area"]) == CHUNK_CHARS // 2


def test_a_request_that_keeps_killing_the_worker_is_dropped_after_three_attempts(storage):
    seed_record(storage)
    storage.queue.send_message(json.dumps(REQUEST))
    for _ in range(worker.MAX_ATTEMPTS):
        list(storage.queue.receive_messages(max_messages=1, visibility_timeout=1))
        time.sleep(1.2)
    assert worker.run_once(storage, mock_client(FakeBackend())) is True
    assert record_of(storage)["status"] == "failed" and "Gave up" in record_of(storage)["error"]
    assert worker.run_once(storage, mock_client(FakeBackend())) is False


@pytest.mark.parametrize("content", ["not json", "[1]", json.dumps({"exam": "demo-100"})])
def test_a_malformed_message_is_dropped_and_the_worker_continues(storage, content):
    storage.queue.send_message(content)
    assert worker.run_once(storage, mock_client(FakeBackend())) is True
    assert worker.run_once(storage, mock_client(FakeBackend())) is False


def test_a_request_without_a_record_is_dropped(storage):
    storage.queue.send_message(json.dumps(REQUEST))
    assert worker.run_once(storage, mock_client(FakeBackend())) is True
    assert worker.run_once(storage, mock_client(FakeBackend())) is False


def test_updating_a_missing_record_names_it(storage):
    with pytest.raises(RecordMissing, match="demo-100/k1"):
        storage.update_record("demo-100", "k1", status="ready")


def test_an_update_retries_when_the_record_changed_in_between(storage, monkeypatch):
    seed_record(storage)
    real = storage.table.get_entity

    def get_then_interfere(*args, **kwargs):
        entity = real(*args, **kwargs)
        if not interfered:
            interfered.append(1)
            seed_record(storage, size=99)
        return entity

    interfered = []
    monkeypatch.setattr(storage.table, "get_entity", get_then_interfere)
    storage.update_record("demo-100", "k1", status="building")
    assert (record_of(storage)["status"], record_of(storage)["size"]) == ("building", 99)
