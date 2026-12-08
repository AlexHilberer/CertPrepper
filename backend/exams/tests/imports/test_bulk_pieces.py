from unittest import mock

from django.test import override_settings
from rest_framework.exceptions import ValidationError

from exams.imports.jobs import processing, upload_views
from exams.store import files, imports
from exams.tests.support import StorageTestCase

MESSAGE = "Upload a PDF or a ZIP with the questions as JSON."


def put(client, url, data):
    return client.put(url, data, content_type="application/octet-stream")


@override_settings(FOUNDRY_ENDPOINT="fake")
class PieceUploadTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.bob = self.make_user("ann"), self.make_user("bob")
        self.login(self.ann)

    def create(self, size=20):
        response = self.client.post(
            "/api/imports/", {"filename": "dump.pdf", "size": size}, content_type="application/json"
        )
        return response, response.json().get("id")

    def test_pieces_become_one_pdf_that_waits_for_its_details(self):
        response, job_id = self.create()
        self.assertEqual(
            (response.status_code, response.json()["status"], response.json()["kind"]), (201, "uploading", "")
        )
        self.assertEqual(put(self.client, f"/api/imports/{job_id}/pieces/1/", b"second").status_code, 204)
        self.assertEqual(put(self.client, f"/api/imports/{job_id}/pieces/0/", b"%PDF-1.7 first ").status_code, 204)
        done = self.client.post(f"/api/imports/{job_id}/complete/", {"pieces": 2}, content_type="application/json")
        self.assertEqual((done.status_code, done.json()["status"], done.json()["kind"]), (200, "uploaded", "pdf"))
        self.assertEqual(files.get("imports", f"{job_id}/source"), b"%PDF-1.7 first second")

    def test_a_missing_piece_or_a_file_that_is_no_pdf_is_refused(self):
        _, job_id = self.create()
        put(self.client, f"/api/imports/{job_id}/pieces/0/", b"%PDF-1.7")
        self.assertEqual(
            self.client.post(
                f"/api/imports/{job_id}/complete/", {"pieces": 2}, content_type="application/json"
            ).status_code,
            400,
        )
        _, other = self.create()
        put(self.client, f"/api/imports/{other}/pieces/0/", b"hello world")
        refused = self.client.post(f"/api/imports/{other}/complete/", {"pieces": 1}, content_type="application/json")
        self.assertEqual(refused.status_code, 400)
        self.assertIsNone(files.get("imports", f"{other}/source"))

    def test_purging_an_interrupted_upload_removes_the_pieces_that_were_never_joined(self):
        _, job_id = self.create()
        put(self.client, f"/api/imports/{job_id}/pieces/0/", b"%PDF-1.7 first")
        put(self.client, f"/api/imports/{job_id}/pieces/1/", b"second")
        processing.purge(job_id)
        with self.assertRaises(ValueError):
            files.container("imports").commit(processing.source_name(job_id), 2, "application/pdf")
        self.assertIsNone(imports.get_job(job_id))

    def test_zip_and_pdf_files_use_the_same_upload_and_other_files_are_refused(self):
        self.login(self.make_user("boss", "admin"))
        for data, kind in ((b"PK\x03\x04 zip", "zip"), (b"%PDF-1.7 pdf", "pdf")):
            _, job_id = self.create()
            put(self.client, f"/api/imports/{job_id}/pieces/0/", data)
            done = self.client.post(f"/api/imports/{job_id}/complete/", {"pieces": 1}, content_type="application/json")
            self.assertEqual(done.json()["kind"], kind)
        for data in (b"plain text", b'{"questions": []}'):
            _, job_id = self.create()
            put(self.client, f"/api/imports/{job_id}/pieces/0/", data)
            done = self.client.post(f"/api/imports/{job_id}/complete/", {"pieces": 1}, content_type="application/json")
            self.assertEqual((done.status_code, done.json()["file"]), (400, MESSAGE))

    def test_detect_kind_accepts_zip_and_pdf_only(self):
        self.assertEqual(upload_views.detect_kind(b"PK\x03\x04"), "zip")
        self.assertEqual(upload_views.detect_kind(b"%PDF-1.7"), "pdf")
        for head, allow_pdf in ((b'{"a": 1}', True), (b"\xef\xbb\xbf {}", True), (b"%PDF-1.7", False), (b"", True)):
            with self.assertRaises(ValidationError) as caught:
                upload_views.detect_kind(head, allow_pdf=allow_pdf)
            self.assertEqual(caught.exception.detail["file"], MESSAGE)

    def test_bad_input_and_foreign_jobs_are_refused(self):
        self.assertEqual(
            self.client.post("/api/imports/", {"filename": "", "size": 5}, content_type="application/json").status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/imports/", {"filename": "a.pdf", "size": "x"}, content_type="application/json"
            ).status_code,
            400,
        )
        with mock.patch.object(upload_views, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(self.create(11)[0].status_code, 400)
        _, job_id = self.create()
        self.assertEqual(put(self.client, f"/api/imports/{job_id}/pieces/0/", b"").status_code, 400)
        with mock.patch.object(upload_views, "MAX_PIECE_BYTES", 3):
            self.assertEqual(put(self.client, f"/api/imports/{job_id}/pieces/0/", b"toolong").status_code, 400)
        self.login(self.bob)
        self.assertEqual(put(self.client, f"/api/imports/{job_id}/pieces/0/", b"x").status_code, 404)
