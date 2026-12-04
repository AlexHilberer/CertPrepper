from exams.tests.support import StorageTestCase

URL = "/api/exams/demo-100/study/"


class StudyApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def get(self):
        return self.client.get(URL).json()

    def send(self, method, url, data=None):
        return getattr(self.client, method)(url, data or {}, content_type="application/json")

    def results(self, mode, *items):
        return self.send(
            "post",
            URL + "results/",
            {"mode": mode, "results": [dict(zip(("number", "correct", "total"), item)) for item in items]},
        )

    def test_a_new_person_has_an_empty_record(self):
        self.assertEqual(
            self.get(),
            {
                "tracking": {"practice": True, "exam": True, "cards": True},
                "boxes": {},
                "marked": [],
                "hidden": [],
                "tags": {},
                "stats": {},
                "totals": {"practice": [0, 0, 0], "exam": [0, 0, 0], "cards": [0, 0, 0]},
            },
        )

    def test_card_results_set_boxes_and_counts(self):
        self.assertEqual(self.results("cards", (1, 1, 1), (2, 0, 1)).status_code, 204)
        data = self.get()
        self.assertEqual(data["boxes"], {"1": 2, "2": 1})
        self.assertEqual(data["totals"]["cards"], [1, 0, 1])

    def test_a_replaced_result_corrects_the_last_one(self):
        self.results("cards", (1, 1, 1))
        self.send(
            "post",
            URL + "results/",
            {"mode": "cards", "results": [{"number": 1, "correct": 0, "total": 1, "replace": True}]},
        )
        self.assertEqual((self.get()["boxes"], self.get()["totals"]["cards"]), ({"1": 1}, [0, 0, 1]))

    def test_bad_requests_are_refused(self):
        self.assertEqual(self.results("flashcards", (1, 1, 1)).status_code, 400)
        self.assertEqual(self.results("cards", (1, 2, 1)).status_code, 400)
        self.assertEqual(self.results("cards", (999, 1, 1)).status_code, 400)
        self.assertEqual(self.send("post", URL + "results/", {"mode": "cards", "results": []}).status_code, 400)

    def test_nothing_is_stored_while_a_mode_is_off_but_tags_are(self):
        self.send("patch", "/api/auth/preferences/", {"track_cards": False})
        self.assertEqual(self.results("cards", (1, 1, 1)).status_code, 204)
        self.assertEqual(self.get()["tracking"], {"practice": True, "exam": True, "cards": False})
        self.assertEqual(self.get()["boxes"], {})
        self.assertEqual(self.send("put", URL + "tags/", {"number": 1, "tags": ["a"]}).status_code, 200)
        self.assertEqual(self.get()["tags"], {"a": [1]})

    def test_practice_and_exam_results_count_in_their_own_mode(self):
        self.send("put", "/api/exams/demo-100/progress/", {"number": 1, "correct": 1, "total": 1})
        self.send("put", "/api/exams/demo-100/progress/", {"number": 2, "correct": 1, "total": 2})
        attempt = {
            "points": 1,
            "max_points": 2,
            "questions": 2,
            "time_limit": 0,
            "time_used": 5,
            "finished_by": "submitted",
            "results": [{"number": 1, "correct": 0, "total": 1}],
        }
        self.assertEqual(self.send("post", "/api/exams/demo-100/attempts/", attempt).status_code, 201)
        totals = self.get()["totals"]
        self.assertEqual((totals["practice"], totals["exam"], totals["cards"]), ([1, 1, 0], [0, 0, 1], [0, 0, 0]))
        self.assertEqual(self.get()["boxes"], {"1": 1, "2": 1})

    def test_an_attempt_without_results_still_saves(self):
        attempt = {
            "points": 1,
            "max_points": 2,
            "questions": 2,
            "time_limit": 0,
            "time_used": 5,
            "finished_by": "submitted",
        }
        self.assertEqual(self.send("post", "/api/exams/demo-100/attempts/", attempt).status_code, 201)
        self.assertEqual(self.get()["boxes"], {})

    def test_tags_marks_rename_and_delete(self):
        data = self.send("put", URL + "tags/", {"number": 1, "tags": ["Network", "V Net"], "marked": True}).json()
        self.assertEqual((data["tags"], data["marked"]), ({"Network": [1], "V Net": [1]}, [1]))
        self.send("put", URL + "tags/", {"number": 2, "tags": ["Network"]})
        self.assertEqual(self.get()["tags"]["Network"], [1, 2])
        renamed = self.send("post", URL + "tags/rename/", {"from": "V Net", "to": "Net"}).json()
        self.assertEqual(sorted(renamed["tags"]), ["Net", "Network"])
        self.assertEqual(self.client.delete(URL + "tags/?name=Net").status_code, 204)
        self.assertEqual(sorted(self.get()["tags"]), ["Network"])
        self.assertEqual(self.client.delete(URL + "tags/?name=missing").status_code, 400)
        self.assertEqual(self.send("put", URL + "tags/", {"number": 999, "tags": ["x"]}).status_code, 404)
        self.assertEqual(self.send("put", URL + "tags/", {"number": 1, "tags": "x"}).status_code, 400)

    def test_deleting_one_question_one_mode_or_everything(self):
        self.results("cards", (1, 1, 1), (2, 1, 1))
        self.send("put", "/api/exams/demo-100/progress/", {"number": 1, "correct": 1, "total": 1})
        self.assertEqual(self.client.delete(URL + "1/?mode=cards").status_code, 204)
        self.assertEqual(sorted(self.get()["stats"]), ["1", "2"])
        self.assertNotIn("cards", self.get()["stats"]["1"])
        self.assertEqual(self.client.delete(URL + "2/").status_code, 204)
        self.assertEqual(sorted(self.get()["stats"]), ["1"])
        self.assertEqual(self.client.delete(URL + "?mode=bogus").status_code, 400)
        self.assertEqual(self.client.delete(URL).status_code, 204)
        self.assertEqual(self.get()["stats"], {})

    def test_each_person_has_their_own_record(self):
        self.send("put", URL + "tags/", {"number": 1, "tags": ["mine"]})
        other = self.make_user("other")
        self.login(other)
        self.assertEqual(self.get()["tags"], {})
