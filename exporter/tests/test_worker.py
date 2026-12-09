import json

import httpx
import pytest
from app import worker
from app.storage import RecordMissing, Storage

from .conftest import FakeBackend

REQUEST = {"exam": "demo-100", "provider": "microsoft", "key": "k1", "options": {"solutions": True, "unverified": True}}


class FakeSite:
    """The site's export-service API in memory, plus the read API of `FakeBackend`."""

    def __init__(self, backend=None):
        self.backend = backend or FakeBackend()
        self.queue, self.leased, self.records, self.pdfs, self.deliveries = [], {}, {}, {}, {}
        self.patches = []

    def send(self, content):
        self.queue.append(content)

    def lease(self):
        content = self.queue.pop(0)
        self.deliveries[content] = self.deliveries.get(content, 0) + 1
        self.leased[str(len(self.leased))] = content
        return {"handle": str(len(self.leased) - 1), "content": content, "dequeue_count": self.deliveries[content]}

    def __call__(self, request):
        path = request.url.path
        if not path.startswith("/api/export-service/"):
            return self.backend(request)
        action = path.removeprefix("/api/export-service/").strip("/").split("/")
        if action[0] == "next":
            return httpx.Response(200, json=self.lease()) if self.queue else httpx.Response(204)
        if action[0] == "done":
            self.leased.pop(json.loads(request.content)["handle"])
            return httpx.Response(204)
        if action[0] == "records":
            if (action[1], action[2]) not in self.records:
                return httpx.Response(404)
            self.patches.append(json.loads(request.content))
            self.records[(action[1], action[2])].update(self.patches[-1])
            return httpx.Response(204)
        self.pdfs["/".join(action[1:])] = request.content
        return httpx.Response(204)


def make_site(backend=None):
    site = FakeSite(backend)
    return site, httpx.Client(base_url="http://backend", transport=httpx.MockTransport(site))


@pytest.fixture
def site():
    return make_site()


def storage_of(pair):
    return Storage(pair[1])


def seed_record(site, **fields):
    site.records[("demo-100", "k1")] = {"status": "queued", "size": 0, "error": "", **fields}


def record_of(site):
    return site.records[("demo-100", "k1")]


def test_a_request_is_built_stored_and_recorded(site):
    seed_record(site[0])
    site[0].send(json.dumps(REQUEST))
    assert worker.run_once(storage_of(site), site[1]) is True
    record = record_of(site[0])
    assert (record["status"], record["size"] > 0, record["error"]) == ("ready", True, "")
    assert site[0].pdfs["microsoft/demo-100/k1"].startswith(b"%PDF")
    assert site[0].leased == {}
    assert worker.run_once(storage_of(site), site[1]) is False


def test_a_failed_request_is_recorded_and_removed_from_the_queue():
    site = make_site(FakeBackend(questions=[]))
    seed_record(site[0])
    site[0].send(json.dumps(REQUEST))
    worker.run_once(storage_of(site), site[1])
    assert record_of(site[0])["status"] == "failed"
    assert (site[0].leased, site[0].queue) == ({}, [])


def test_a_long_failure_reason_is_kept_up_to_two_thousand_characters(monkeypatch):
    site = make_site()
    monkeypatch.setattr(worker, "build_pdf", lambda *args: (_ for _ in ()).throw(worker.CompileError("x" * 5000)))
    seed_record(site[0])
    site[0].send(json.dumps(REQUEST))
    worker.run_once(storage_of(site), site[1])
    assert len(record_of(site[0])["error"]) == 2000


def test_a_request_that_keeps_killing_the_worker_is_dropped_after_three_attempts(site):
    seed_record(site[0])
    content = json.dumps(REQUEST)
    for _ in range(3):
        site[0].send(content)
        site[0].lease()
    site[0].send(content)
    assert worker.run_once(storage_of(site), site[1]) is True
    assert record_of(site[0])["status"] == "failed" and "Gave up" in record_of(site[0])["error"]
    assert worker.run_once(storage_of(site), site[1]) is False


@pytest.mark.parametrize("content", ["not json", "{}", '{"exam": "demo-100"}', "[]"])
def test_a_malformed_message_is_dropped_and_the_worker_continues(site, content):
    site[0].send(content)
    assert worker.run_once(storage_of(site), site[1]) is True
    assert worker.run_once(storage_of(site), site[1]) is False


def test_a_request_without_a_record_is_dropped(site):
    site[0].send(json.dumps(REQUEST))
    assert worker.run_once(storage_of(site), site[1]) is True
    assert (site[0].leased, site[0].queue) == ({}, [])


def test_updating_a_missing_record_names_it(site):
    with pytest.raises(RecordMissing, match="demo-100/k1"):
        storage_of(site).update_record("demo-100", "k1", status="ready")


def test_the_worker_asks_for_the_next_request_and_acknowledges_it(site):
    seed_record(site[0])
    site[0].send(json.dumps(REQUEST))
    message = storage_of(site).receive()
    assert json.loads(message.content)["key"] == "k1" and message.dequeue_count == 1
    storage_of(site).delete_message(message)
    assert site[0].leased == {}


def test_the_polling_loop_survives_an_unreachable_site(monkeypatch):
    calls = []

    def run_once(storage, client):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("down")
        raise KeyboardInterrupt

    monkeypatch.setattr(worker, "run_once", run_once)
    monkeypatch.setattr(worker, "make_client", lambda token: None)
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("EXPORT_SERVICE_TOKEN", "t")
    with pytest.raises(KeyboardInterrupt):
        worker.main(["--forever"])
    assert len(calls) == 2
