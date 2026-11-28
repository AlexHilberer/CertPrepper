from exams.accounts.preferences import preferences_of
from exams.tests.support import StorageTestCase

STUDY = "/api/exams/demo-100/study/"
ATTEMPT = {"points": 1, "max_points": 2, "questions": 2, "time_limit": 0, "time_used": 5, "finished_by": "submitted"}


class TrackingPerModeTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def send(self, method, url, data=None):
        return getattr(self.client, method)(url, data or {}, content_type="application/json")

    def switch(self, **changes):
        self.assertEqual(self.send("patch", "/api/auth/preferences/", changes).status_code, 200)

    def cards(self):
        return self.send(
            "post", STUDY + "results/", {"mode": "cards", "results": [{"number": 1, "correct": 1, "total": 1}]}
        )

    def practice(self):
        return self.send("put", "/api/exams/demo-100/progress/", {"number": 2, "correct": 1, "total": 1})

    def study(self):
        return self.client.get(STUDY).json()

    def test_every_mode_is_remembered_by_default(self):
        self.assertEqual(self.study()["tracking"], {"practice": True, "exam": True, "cards": True})

    def test_the_modes_are_switched_independently(self):
        self.switch(track_practice=False)
        self.cards()
        self.practice()
        self.assertEqual(self.study()["tracking"], {"practice": False, "exam": True, "cards": True})
        self.assertEqual(self.study()["totals"], {"practice": [0, 0, 0], "exam": [0, 0, 0], "cards": [1, 0, 0]})
        self.assertEqual(self.client.get("/api/exams/demo-100/progress/").json()["answered"], 0)
        self.assertEqual(self.send("post", "/api/exams/demo-100/attempts/", ATTEMPT).status_code, 201)

    def test_an_exam_that_is_not_remembered_saves_no_attempt_and_no_results(self):
        self.switch(track_exam=False)
        attempt = {**ATTEMPT, "results": [{"number": 1, "correct": 0, "total": 1}]}
        self.assertEqual(self.send("post", "/api/exams/demo-100/attempts/", attempt).status_code, 204)
        self.assertEqual(self.client.get("/api/exams/demo-100/attempts/").json(), [])
        self.assertEqual(self.study()["boxes"], {})
        self.practice()
        self.assertEqual(self.study()["totals"]["practice"], [1, 0, 0])

    def test_an_older_single_switch_decides_until_a_mode_is_set(self):
        self.user.preferences = {"track_progress": False}
        self.assertEqual(
            {key: preferences_of(self.user)[key] for key in ("track_practice", "track_exam", "track_cards")},
            {"track_practice": False, "track_exam": False, "track_cards": False},
        )
        self.user.preferences = {"track_progress": False, "track_cards": True}
        self.assertEqual(
            (preferences_of(self.user)["track_practice"], preferences_of(self.user)["track_cards"]), (False, True)
        )

    def test_the_old_switch_is_no_longer_accepted(self):
        response = self.send("patch", "/api/auth/preferences/", {"track_progress": False})
        self.assertEqual(response.status_code, 400)


class StudyOptionPreferenceTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.make_user("tester"))

    def preferences(self):
        return self.client.get("/api/auth/me/").json()["preferences"]

    def patch(self, changes):
        return self.client.patch("/api/auth/preferences/", changes, content_type="application/json")

    def test_the_seeds_and_the_card_order_are_remembered_per_mode(self):
        defaults = self.preferences()
        self.assertTrue(all(defaults[key] for key in ("random_practice", "mix_practice", "mix_cards", "mix_exam")))
        self.assertTrue(defaults["random_cards"])
        changes = {"random_practice": "123456789", "mix_cards": "42", "mix_exam": "7", "random_cards": False}
        self.assertEqual(self.patch(changes).status_code, 200)
        saved = self.preferences()
        self.assertEqual({key: saved[key] for key in changes}, changes)
        self.assertEqual(saved["mix_practice"], defaults["mix_practice"])

    def test_a_seed_can_be_changed_and_switched_off(self):
        self.patch({"mix_practice": "11"})
        self.patch({"mix_practice": "22"})
        self.assertEqual(self.preferences()["mix_practice"], "22")
        self.patch({"mix_practice": ""})
        self.assertEqual(self.preferences()["mix_practice"], "")

    def test_bad_seeds_and_the_missing_exam_order_are_refused(self):
        for value in ("abc", "1234567890", "-1", 5, True, None, "1 2"):
            with self.subTest(value=value):
                self.assertEqual(self.patch({"mix_cards": value}).status_code, 400)
        self.assertEqual(self.patch({"random_exam": "5"}).status_code, 400)
