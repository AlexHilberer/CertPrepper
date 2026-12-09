import logging
from datetime import datetime, timezone

log = logging.getLogger("storage")


class RecordMissing(Exception):
    pass


class Message:
    def __init__(self, handle, content, dequeue_count):
        self.handle, self.content, self.dequeue_count = handle, content, dequeue_count


class Storage:
    """The few storage operations the worker needs, answered by the site's export-service API."""

    def __init__(self, client):
        self.client = client

    def receive(self):
        response = self.client.post("/api/export-service/next/")
        if response.status_code == 204:
            return None
        response.raise_for_status()
        found = response.json()
        return Message(found["handle"], found["content"], found["dequeue_count"])

    def delete_message(self, message):
        self.client.post("/api/export-service/done/", json={"handle": message.handle}).raise_for_status()

    def update_record(self, exam, key, **changes):
        response = self.client.patch(f"/api/export-service/records/{exam}/{key}/", json=changes)
        if response.status_code == 404:
            log.error("Export record %s/%s does not exist", exam, key)
            raise RecordMissing(f"The export record {exam}/{key} does not exist.")
        response.raise_for_status()

    def upload_pdf(self, provider, exam, key, pdf):
        response = self.client.put(
            f"/api/export-service/pdf/{provider}/{exam}/{key}/",
            content=pdf,
            headers={"Content-Type": "application/pdf"},
        )
        response.raise_for_status()


def now_iso():
    return datetime.now(timezone.utc).isoformat()
