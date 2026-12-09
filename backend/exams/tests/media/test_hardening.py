import os
import subprocess
import sys

from django.test import SimpleTestCase

from exams.media.blobs import is_safe_path
from exams.store import files
from exams.tests.support import StorageTestCase


class BlobPathTests(StorageTestCase):
    def test_only_plain_relative_paths_reach_storage(self):
        for path in ("a/b.png", "microsoft/demo-100/images/q1.png"):
            self.assertTrue(is_safe_path(path), path)
        for path in ("", "../x", "a/../b", "/a", "a//b", "a/", "a\\b", "a/\x00b", "a/\nb", "a/\x7f"):
            self.assertFalse(is_safe_path(path), repr(path))

    def test_unsafe_urls_are_a_404_without_touching_storage(self):
        self.login(self.make_user("reader"))
        files.put("uploads", "ok.png", b"x", "image/png")
        self.assertEqual(self.client.get("/api/uploads/ok.png").status_code, 200)
        for url in (
            "/api/uploads/a/../ok.png",
            "/api/media//x.png",
            "/api/uploads/a%5Cb.png",
            "/api/uploads/a%00b.png",
            "/api/media/%2e%2e/x",
        ):
            self.assertEqual(self.client.get(url).status_code, 404, url)


class RestrictedUploadTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        files.put("uploads", "sources/demo-100/1/p0001.jpg", b"page", "image/jpeg")
        files.put("uploads", "questions/a.png.crop.json", b"{}", "application/json")
        files.put("uploads", "questions/a.png", b"x", "image/png")

    def status(self, user, path):
        self.logout()
        self.login(user)
        return self.client.get(f"/api/uploads/{path}").status_code

    def test_source_pages_and_crop_records_are_hidden_from_plain_users(self):
        user = self.make_user("reader")
        self.assertEqual(self.status(user, "questions/a.png"), 200)
        self.assertEqual(self.status(user, "sources/demo-100/1/p0001.jpg"), 404)
        self.assertEqual(self.status(user, "questions/a.png.crop.json"), 404)

    def test_source_pages_need_the_exams_maintainer_or_an_admin(self):
        path = "sources/demo-100/1/p0001.jpg"
        self.assertEqual(self.status(self.make_user("keeper", "maintainer", maintained=["demo-100"]), path), 200)
        self.assertEqual(self.status(self.make_user("other", "maintainer", maintained=["x"]), path), 404)
        self.assertEqual(self.status(self.make_user("boss", "admin"), path), 200)

    def test_crop_records_need_a_maintainer_or_an_admin(self):
        self.assertEqual(
            self.status(self.make_user("keeper", "maintainer", maintained=["x"]), "questions/a.png.crop.json"), 200
        )
        self.assertEqual(self.status(self.make_user("boss", "admin"), "questions/a.png.crop.json"), 200)


class SettingsTests(SimpleTestCase):
    def run_settings(self, **env):
        base = {"PATH": os.environ["PATH"], "POSTGRES_DSN": "postgresql://x"}
        return subprocess.run(
            [sys.executable, "-c", "import config.settings as s; print(s.DEBUG)"],
            env={**base, **env},
            capture_output=True,
            text=True,
        )

    def test_debug_is_off_by_default_and_a_secret_is_required(self):
        self.assertNotEqual(self.run_settings().returncode, 0)
        done = self.run_settings(DJANGO_SECRET_KEY="k")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "False"))
        self.assertEqual(self.run_settings(DJANGO_SECRET_KEY="k", DEBUG="1").stdout.strip(), "True")


class PersonVisibilityTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.add_question("demo-100", 10, created_by="author", verified_by="keeper", status="Verified")

    def fields(self, user):
        self.logout()
        self.login(user)
        data = self.client.get("/api/questions/demo-100.10/").json()
        return data["created_by"], data["verified_by"]

    def test_names_are_shown_to_maintainers_and_the_author_only(self):
        self.assertEqual(self.fields(self.make_user("reader")), (None, None))
        self.assertEqual(self.fields(self.make_user("author")), ("author", "keeper"))
        self.assertEqual(
            self.fields(self.make_user("keeper", "maintainer", maintained=["demo-100"])), ("author", "keeper")
        )
        self.assertEqual(self.fields(self.make_user("other", "maintainer", maintained=["x"])), (None, None))
        self.assertEqual(self.fields(self.make_user("boss", "admin")), ("author", "keeper"))
