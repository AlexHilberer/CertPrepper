import json

from exams.store import exports as export_store
from exams.store import files
from exams.store.clients import queue
from exams.store.records import ExportRecord
from exams.tests.support import StorageTestCase

TOKEN = "worker-secret-token"
SERVICE = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}


class ExportServiceTests(StorageTestCase):
    extra_settings = {"EXPORT_SERVICE_TOKEN": TOKEN}

    def call(self, method, path, data=None, content_type="application/json", **headers):
        payload = json.dumps(data) if data is not None and content_type == "application/json" else data
        return getattr(self.client, method)(path, payload, content_type=content_type, **{**SERVICE, **headers})

    def test_a_request_is_leased_then_acknowledged(self):
        export_store.enqueue({"exam": "e", "provider": "p", "key": "k", "options": {}})
        first = self.call("post", "/api/export-service/next/")
        self.assertEqual(json.loads(first.json()["content"])["exam"], "e")
        self.assertEqual(self.call("post", "/api/export-service/next/").status_code, 204)
        done = self.call("post", "/api/export-service/done/", {"handle": first.json()["handle"]})
        self.assertEqual((done.status_code, queue(export_store.QUEUE).length()), (204, 0))

    def test_an_empty_queue_answers_204(self):
        self.assertEqual(self.call("post", "/api/export-service/next/").status_code, 204)

    def test_changes_are_merged_into_the_record(self):
        export_store.save_export(ExportRecord(exam="e", key="k", options={"a": 1}))
        response = self.call("patch", "/api/export-service/records/e/k/", {"status": "ready", "size": 12, "error": ""})
        record = export_store.get_export("e", "k")
        self.assertEqual(
            (response.status_code, record.status, record.size, record.options), (204, "ready", 12, {"a": 1})
        )

    def test_unknown_fields_and_missing_records_are_refused(self):
        export_store.save_export(ExportRecord(exam="e", key="k", options={}))
        self.assertEqual(self.call("patch", "/api/export-service/records/e/k/", {"options": {}}).status_code, 400)
        self.assertEqual(self.call("patch", "/api/export-service/records/e/none/", {"status": "x"}).status_code, 404)

    def test_a_pdf_is_stored_under_its_name(self):
        response = self.call("put", "/api/export-service/pdf/microsoft/e/k/", b"%PDF-1.7 big", "application/pdf")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(files.get("exports", export_store.pdf_name("microsoft", "e", "k")), b"%PDF-1.7 big")

    def test_without_the_service_token_nothing_works(self):
        self.login(self.make_user("boss", "admin"))
        for method, path in (("post", "next/"), ("post", "done/"), ("patch", "records/e/k/"), ("put", "pdf/p/e/k/")):
            response = getattr(self.client, method)(
                f"/api/export-service/{path}",
                "{}",
                content_type="application/json",
                HTTP_X_REQUESTED_WITH="CertPrepper",
            )
            self.assertEqual(response.status_code, 403, path)
        self.assertEqual(
            self.client.post("/api/export-service/next/", HTTP_AUTHORIZATION="Bearer nope").status_code, 403
        )
