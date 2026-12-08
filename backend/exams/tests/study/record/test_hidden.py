from exams.store import questions
from exams.store import study as study_store
from exams.tests.support import StorageTestCase

URL = "/api/exams/demo-100/study/hidden/"


class HiddenQuestionTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def hide(self, number, hidden=True):
        return self.client.put(URL, {"number": number, "hidden": hidden}, content_type="application/json")

    def listed(self):
        return {
            item["number"] for item in self.client.get("/api/exams/demo-100/questions/?page_size=50").json()["results"]
        }

    def test_a_hidden_question_leaves_the_list_but_can_be_listed_and_restored(self):
        before = self.listed()
        self.assertEqual(self.hide(1).json()["hidden"], [1])
        self.assertEqual(self.listed(), before - {1})
        everything = self.client.get("/api/exams/demo-100/questions/?page_size=50&include_hidden=1").json()["results"]
        self.assertIn(1, {item["number"] for item in everything})
        self.hide(1, False)
        self.assertEqual(self.listed(), before)

    def test_it_is_private_to_the_person(self):
        self.hide(1)
        self.login(self.make_user("other"))
        self.assertIn(1, self.listed())

    def test_an_exam_is_built_without_hidden_questions(self):
        rows = [row["number"] for row in questions.scan("demo-100")]
        for number in rows[:-3]:
            self.hide(number)
        response = self.client.post("/api/exams/demo-100/exam/", {"count": 10}, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_bad_requests_are_refused(self):
        self.assertEqual(self.hide(9999).status_code, 404)
        self.assertEqual(
            self.client.put(URL, {"number": 1, "hidden": "yes"}, content_type="application/json").status_code, 400
        )

    def test_purging_a_question_removes_it_from_the_record(self):
        self.hide(1)
        study_store.forget_question("demo-100", 1)
        self.assertEqual(study_store.get_study(self.user.id, "demo-100").hidden, {})

    def test_a_deleted_question_is_no_longer_counted_as_hidden(self):
        self.login(self.make_user("boss", "admin"))
        self.hide(1)
        self.hide(2)
        self.client.delete("/api/questions/demo-100.1/")
        self.assertEqual(self.client.get("/api/exams/demo-100/study/").json()["hidden"], [2])
        self.assertEqual(self.hide(2, False).json()["hidden"], [])


class HiddenQuestionsAdminTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.ann, self.bob = self.make_user("ann", display_name="Ann"), self.make_user("bob")
        for user, numbers in ((self.ann, (1, 2)), (self.bob, (1,))):
            self.login(user)
            for number in numbers:
                self.client.put(URL, {"number": number, "hidden": True}, content_type="application/json")

    def test_the_admin_sees_the_most_hidden_question_first_with_who_hid_it(self):
        self.login(self.make_user("boss", "admin"))
        data = self.client.get("/api/admin/hidden-questions/").json()
        self.assertEqual([(item["number"], item["count"]) for item in data["results"]], [(1, 2), (2, 1)])
        self.assertEqual({user["name"] for user in data["results"][0]["users"]}, {"Ann", "bob"})
        self.assertEqual(data["count"], 2)
        one = self.client.get("/api/admin/hidden-questions/?exam=nothing")
        self.assertEqual(one.status_code, 400)

    def test_others_are_refused(self):
        self.login(self.ann)
        self.assertEqual(self.client.get("/api/admin/hidden-questions/").status_code, 403)
        self.logout()
        self.assertIn(self.client.get("/api/admin/hidden-questions/").status_code, (401, 403))


class MarksDeleteTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("tester"))
        base = "/api/exams/demo-100/study/"
        for number in (1, 2):
            self.client.put(
                base + "tags/", {"number": number, "tags": [], "marked": True}, content_type="application/json"
            )
        self.client.post(
            base + "results/",
            {"mode": "cards", "results": [{"number": 1, "correct": 1, "total": 1}]},
            content_type="application/json",
        )

    def marked(self):
        return self.client.get("/api/exams/demo-100/study/").json()["marked"]

    def test_the_marks_of_one_mode_go_and_the_others_stay(self):
        self.assertEqual(self.client.delete("/api/exams/demo-100/study/marks/?mode=exam").status_code, 204)
        self.assertEqual(self.marked(), [1, 2])
        self.client.delete("/api/exams/demo-100/study/marks/?mode=cards")
        self.assertEqual(self.marked(), [2])

    def test_without_a_mode_all_marks_go(self):
        self.client.delete("/api/exams/demo-100/study/marks/")
        self.assertEqual(self.marked(), [])

    def test_an_unknown_mode_is_refused(self):
        self.assertEqual(self.client.delete("/api/exams/demo-100/study/marks/?mode=x").status_code, 400)
