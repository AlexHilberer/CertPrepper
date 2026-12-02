from unittest import mock

from exams.store import lifecycle
from exams.store import progress as progress_store
from exams.tests.support import StorageTestCase


class ProgressTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        for number in range(4, 11):
            self.add_question("demo-100", number)
        self.add_question("demo-100", 11, status="Unverified")
        self.user = self.make_user("tester")
        self.login(self.user)

    def get(self, query=""):
        return self.client.get(f"/api/exams/demo-100/progress/{query}").json()

    def record(self, number, correct=1, total=1):
        return self.client.put(
            "/api/exams/demo-100/progress/",
            {"number": number, "correct": correct, "total": total},
            content_type="application/json",
        )

    def test_a_new_user_has_no_progress(self):
        self.assertEqual(
            self.get(),
            {
                "enabled": True,
                "total": 11,
                "answered": 0,
                "correct": 0,
                "last_number": 0,
                "resume_number": 1,
                "resume_page": 1,
            },
        )

    def test_checked_answers_are_counted_and_partial_ones_are_not_correct(self):
        self.assertEqual(self.record(1).status_code, 204)
        self.record(2, correct=1, total=3)
        self.record(1, correct=1, total=1)
        body = self.get()
        self.assertEqual((body["answered"], body["correct"], body["last_number"]), (2, 1, 1))

    def test_continue_opens_the_page_of_the_first_unanswered_question(self):
        for number in (1, 2, 3):
            self.record(number)
        body = self.get("?size=2")
        self.assertEqual((body["resume_number"], body["resume_page"]), (4, 2))
        self.record(5)
        self.assertEqual(self.get("?size=2")["resume_number"], 4)
        self.record(4)
        self.assertEqual(self.get("?size=2")["resume_number"], 6)

    def test_continue_follows_the_random_order_of_the_seed(self):
        order = [
            item["number"]
            for item in self.client.get("/api/exams/demo-100/questions/?page_size=50&seed=42&verified_only=1").json()[
                "results"
            ]
        ]
        self.assertNotEqual(order, sorted(order))
        for number in order[:3]:
            self.record(number)
        body = self.get("?size=2&seed=42&verified_only=1")
        self.assertEqual((body["resume_number"], body["resume_page"]), (order[3], 2))
        overview = self.client.get("/api/exams/demo-100/overview/?parts=progress&size=2&seed=42&verified_only=1").json()
        self.assertEqual(overview["progress"]["resume_number"], order[3])
        self.assertEqual(self.client.get("/api/exams/demo-100/progress/?seed=x").status_code, 400)

    def test_continue_goes_back_to_a_question_that_was_skipped(self):
        self.record(4)
        body = self.get("?size=2")
        self.assertEqual((body["resume_number"], body["resume_page"]), (1, 1))

    def test_with_everything_answered_continue_opens_the_last_page(self):
        for number in range(1, 12):
            self.record(number)
        body = self.get("?size=5")
        self.assertEqual((body["resume_number"], body["resume_page"]), (None, 3))

    def test_continue_counts_only_the_verified_questions_when_asked(self):
        self.record(1)
        self.assertEqual(self.get("?size=5&verified_only=1")["resume_page"], 1)

    def test_verified_only_scopes_the_counts(self):
        self.record(11)
        self.record(1)
        self.assertEqual((self.get()["total"], self.get()["answered"]), (11, 2))
        scoped = self.get("?verified_only=1")
        self.assertEqual((scoped["total"], scoped["answered"]), (10, 1))

    def test_my_own_unverified_questions_can_be_counted_with_the_verified_ones(self):
        self.change_question("demo-100", 1, status="Unverified", created_by="someone-else")
        self.change_question("demo-100", 2, status="Unverified", created_by=self.user.username)
        self.assertEqual(self.get("?verified_only=1")["total"], 8)
        self.assertEqual(self.get("?verified_only=1&own_unverified=1")["total"], 9)

    def test_tracking_off_stores_nothing_and_says_so(self):
        self.client.patch("/api/auth/preferences/", {"track_practice": False}, content_type="application/json")
        self.assertEqual(self.record(1).status_code, 204)
        self.assertEqual(progress_store.get_progress(self.user.id, "demo-100").results, {})
        self.assertFalse(self.get()["enabled"])

    def test_reset_removes_only_this_exam_and_this_user(self):
        other = self.make_user("other")
        self.record(1)
        progress_store.save_progress(
            progress_store.Progress(user=other.id, exam="demo-100", results={"1": [1, 1]}, last_number=1)
        )
        self.add_exam("demo-200")
        self.assertEqual(self.client.delete("/api/exams/demo-100/progress/").status_code, 204)
        self.assertEqual(self.get()["answered"], 0)
        self.assertEqual(progress_store.get_progress(other.id, "demo-100").results, {"1": [1, 1]})

    def test_users_do_not_see_each_others_progress(self):
        self.record(1)
        self.login(self.make_user("other"))
        self.assertEqual(self.get()["answered"], 0)

    def test_bad_input_is_rejected(self):
        self.assertEqual(self.record(99).status_code, 400)
        self.assertEqual(self.record(1, correct=2, total=1).status_code, 400)
        self.assertEqual(
            self.client.put(
                "/api/exams/demo-100/progress/",
                {"number": "1", "correct": 1, "total": 1},
                content_type="application/json",
            ).status_code,
            400,
        )
        self.assertEqual(self.client.get("/api/exams/demo-100/progress/?size=x").status_code, 400)
        self.assertEqual(self.client.get("/api/exams/nope/progress/").status_code, 404)

    def test_deleting_an_exam_removes_everyones_progress_in_it(self):
        self.record(1)
        lifecycle.delete_exam("demo-100")
        self.assertEqual(progress_store.get_progress(self.user.id, "demo-100").results, {})

    def test_anonymous_users_are_refused(self):
        self.logout()
        self.assertEqual(self.client.get("/api/exams/demo-100/progress/").status_code, 403)

    def put(self, number, response):
        return self.client.put(
            "/api/exams/demo-100/progress/",
            {"number": number, "correct": 1, "total": 1, "response": response},
            content_type="application/json",
        )

    def answers(self):
        return self.client.get("/api/exams/demo-100/progress/answers/").json()

    def test_the_selected_answer_comes_back_and_the_latest_one_wins(self):
        self.put(1, ["A"])
        self.put(2, {"blank1": "x"})
        self.put(1, ["B"])
        self.assertEqual(self.answers(), {"1": ["B"], "2": {"blank1": "x"}})

    def test_a_save_without_an_answer_keeps_the_earlier_one(self):
        self.put(1, ["A"])
        self.record(1)
        self.assertEqual(self.answers(), {"1": ["A"]})

    def test_an_oversized_or_odd_answer_is_a_400(self):
        self.assertEqual(self.put(1, "x" * 3000).status_code, 400)
        self.assertEqual(self.put(1, {"a": "x" * 3000}).status_code, 400)
        self.assertEqual(self.answers(), {})

    def test_an_explicit_null_forgets_the_answer_and_the_total_is_capped(self):
        self.put(1, ["A"])
        self.put(1, None)
        self.assertEqual(self.answers(), {})
        with mock.patch.object(progress_store, "MAX_RESPONSES_CHARS", 30):
            self.put(2, ["A", "B"])
            self.put(3, ["A", "B", "C", "D", "E", "F", "G", "H"])
        body = self.get()
        self.assertEqual(body["answered"], 3)
        self.assertEqual(list(self.answers()), ["2"])

    def test_answers_are_private_and_reset_with_the_progress(self):
        self.put(1, ["A"])
        self.client.delete("/api/exams/demo-100/progress/")
        self.assertEqual(self.answers(), {})


class RandomOrderTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        for number in range(4, 21):
            self.add_question("demo-100", number)
        self.login(self.make_user("tester"))

    def numbers(self, query, page=1):
        return [
            item["number"]
            for item in self.client.get(f"/api/exams/demo-100/questions/?page_size=5&page={page}&{query}").json()[
                "results"
            ]
        ]

    def test_a_seed_gives_one_stable_order_over_all_pages_and_a_new_seed_another(self):
        every = [number for page in range(1, 5) for number in self.numbers("seed=7", page)]
        self.assertEqual(sorted(every), list(range(1, 21)))
        self.assertNotEqual(every, sorted(every))
        self.assertEqual(self.numbers("seed=7", 2), every[5:10])
        self.assertNotEqual(self.numbers("seed=8"), every[:5])

    def test_without_a_seed_the_order_is_by_number_and_a_bad_seed_is_a_400(self):
        self.assertEqual(self.numbers(""), [1, 2, 3, 4, 5])
        self.assertEqual(self.client.get("/api/exams/demo-100/questions/?seed=abc").status_code, 400)
