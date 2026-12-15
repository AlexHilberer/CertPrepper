from exams.core.clock import utc_now
from exams.store import attempts as attempt_store
from exams.store import study as study_store
from exams.store.records import Attempt
from exams.study.record import memory
from exams.tests.support import StorageTestCase

LIST, DETAIL = "/api/admin/user-analysis/", "/api/admin/user-analysis/{}/"


class UserAnalysisTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.admin = self.make_user("boss", "admin")
        self.learner = self.make_user("lena", display_name="Lena Learner", email="lena@example.org")
        self.idle = self.make_user("ida")
        self.login(self.admin)

    def study(self, user, exam="demo-100"):
        def change(saved):
            memory.record(saved, "practice", 1, memory.GOOD)
            memory.record(saved, "practice", 2, memory.WRONG)
            memory.record(saved, "cards", 1, memory.PARTIAL)
            saved.hidden = {"3": "2025-12-31T23:30:00+00:00", "2": "2026-01-02T08:00:00+00:00"}

        study_store.modify_study(user.id, exam, change)

    def attempt(self, user, attempt_id, taken_at, exam="demo-100"):
        attempt_store.save_attempt(Attempt(user.id, exam, attempt_id, taken_at, 3, 4, 4, 60, 30, "user"))

    def test_the_list_has_totals_per_person(self):
        self.study(self.learner)
        self.attempt(self.learner, "a1", "2026-01-05T10:00:00+00:00")
        people = {person["id"]: person for person in self.client.get(LIST).json()["results"]}
        lena = people[self.learner.id]
        self.assertEqual(lena["answers"], {"practice": 2, "exam": 0, "cards": 1})
        self.assertEqual((lena["exams_count"], lena["attempts"], lena["hidden"]), (1, 1, 2))
        self.assertEqual((lena["name"], lena["email"]), ("Lena Learner", "lena@example.org"))
        self.assertEqual(people[self.idle.id]["answers"], {"practice": 0, "exam": 0, "cards": 0})
        self.assertEqual(people[self.idle.id]["exams_count"], 0)

    def test_the_detail_buckets_hidden_and_attempts_by_utc_month(self):
        self.study(self.learner)
        self.attempt(self.learner, "a1", "2026-01-05T10:00:00+00:00")
        self.attempt(self.learner, "a2", "2026-01-20T10:00:00+00:00")
        detail = self.client.get(DETAIL.format(self.learner.id)).json()
        self.assertEqual(len(detail["months"]), 12)
        self.assertEqual(detail["months"][0]["month"], utc_now().strftime("%Y-%m"))
        exam = detail["exams"][0]
        self.assertEqual(
            (exam["exam"], exam["answers"]["practice"], exam["answers"]["cards"]), ("demo-100", [1, 0, 1], [0, 1, 0])
        )
        self.assertEqual(exam["attempts"], 2)

    def test_months_carry_the_counts(self):
        self.study(self.learner)
        self.attempt(self.learner, "a1", utc_now().isoformat())
        detail = self.client.get(DETAIL.format(self.learner.id)).json()
        current = detail["months"][0]
        self.assertEqual((current["attempts"], current["last_active_exams"]), (1, 1))

    def test_a_person_without_data_has_empty_months(self):
        detail = self.client.get(DETAIL.format(self.idle.id)).json()
        self.assertEqual(detail["exams"], [])
        self.assertTrue(all(month["attempts"] == month["hidden"] == 0 for month in detail["months"]))

    def test_exams_that_are_gone_are_left_out(self):
        self.study(self.learner, "gone-exam")
        self.assertEqual(self.client.get(DETAIL.format(self.learner.id)).json()["exams"], [])

    def test_an_unknown_person_is_a_404(self):
        self.assertEqual(self.client.get(DETAIL.format("nobody")).status_code, 404)

    def test_only_admins_may_look(self):
        for user in (self.learner, self.make_user("kim", "maintainer")):
            self.as_user(user)
            self.assertEqual(self.client.get(LIST).status_code, 403)
            self.assertEqual(self.client.get(DETAIL.format(self.idle.id)).status_code, 403)
        self.client.cookies.clear()
        self.assertIn(self.client.get(LIST).status_code, (401, 403))
