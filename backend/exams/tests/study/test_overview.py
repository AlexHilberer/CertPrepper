from django.test import Client

from exams.tests.support import StorageTestCase

BASE = "/api/exams/demo-100/"


class OverviewTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def get(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return response.json()

    def test_it_equals_the_separate_reads(self):
        self.client.put(BASE + "progress/", {"number": 1, "correct": 1, "total": 1}, content_type="application/json")
        self.client.put(BASE + "study/hidden/", {"number": 2, "hidden": True}, content_type="application/json")
        overview = self.get(BASE + "overview/?size=5&verified_only=1&exam_verified_only=1")
        self.assertEqual(overview["exam"], self.get(BASE + "?verified_only=1"))
        self.assertEqual(overview["progress"], self.get(BASE + "progress/?size=5&verified_only=1"))
        self.assertEqual(overview["study"], self.get(BASE + "study/"))
        self.assertEqual(overview["attempts"], self.get(BASE + "attempts/"))

    def test_the_defaults_match_the_plain_reads(self):
        overview = self.get(BASE + "overview/")
        self.assertEqual(overview["exam"], self.get(BASE))
        self.assertEqual(overview["progress"], self.get(BASE + "progress/"))

    def test_parts_limit_the_answer(self):
        overview = self.get(BASE + "overview/?parts=exam,study,nonsense")
        self.assertEqual(sorted(overview), ["exam", "study"])

    def test_a_bad_size_or_unknown_exam_is_refused(self):
        self.assertEqual(self.client.get(BASE + "overview/?size=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/exams/nope/overview/").status_code, 404)

    def test_it_needs_a_signed_in_person(self):
        self.assertEqual(Client().get(BASE + "overview/").status_code, 403)
