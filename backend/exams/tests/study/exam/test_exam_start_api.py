from exams.tests.support import StorageTestCase

URL = "/api/exams/demo-100/exam/"


class ExamStartApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("tester"))

    def start(self, **data):
        return self.client.post(URL, data, content_type="application/json")

    def test_a_boost_for_weak_and_difficult_questions_is_accepted(self):
        self.client.put(
            "/api/exams/demo-100/study/tags/",
            {"number": 1, "tags": [], "marked": True},
            content_type="application/json",
        )
        response = self.start(count=3, boost={"weak": 3, "marked": 5})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["questions"]), 3)

    def test_a_bad_boost_is_refused(self):
        for boost in ({"weak": 0}, {"weak": 1000}, {"weak": 1.5}, {"other": 2}, "much"):
            self.assertEqual(self.start(count=3, boost=boost).status_code, 400, boost)

    def test_unverified_questions_do_not_count_unless_they_are_my_own_and_asked_for(self):
        self.add_question("demo-100", 900, status="Unverified", created_by="someone-else")
        self.add_question("demo-100", 901, status="Unverified", created_by="tester")
        verified = len(self.start(count=3).json()["questions"])
        self.assertEqual(verified, 3)
        self.assertEqual(self.start(count=1000).status_code, 400)
        self.assertEqual(self.start(count=1000, own_unverified=True).status_code, 400)
        everything = self.client.get("/api/exams/demo-100/questions/?verified_only=1&own_unverified=1&numbers=1").json()
        self.assertIn(901, everything["numbers"])
        self.assertNotIn(900, everything["numbers"])
        count = len(everything["numbers"])
        started = self.start(count=count, own_unverified=True)
        self.assertEqual(sorted(item["number"] for item in started.json()["questions"]), sorted(everything["numbers"]))
