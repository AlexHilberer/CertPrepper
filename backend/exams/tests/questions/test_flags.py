from unittest.mock import patch

from exams.core.errors import QuestionChanged
from exams.store import flags as flag_store
from exams.store import lifecycle, questions
from exams.tests.support import StorageTestCase, json_post

GOOD = {
    "kind": "wrong_answer",
    "reason": "Option B is not correct any more.",
    "link": "https://learn.microsoft.com/example",
}


class FlagTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.keeper = self.make_user("keeper", "maintainer", maintained=["demo-100"])
        self.other = self.make_user("other", "maintainer", maintained=["other-200"])
        self.reader = self.make_user("reader")
        self.second = self.make_user("second")
        self.admin = self.make_user("boss", "admin")

    def flag(self, user=None, number=2, **changes):
        self.as_user(user or self.reader)
        return json_post(self.client, f"/api/questions/demo-100.{number}/flags/", {**GOOD, **changes})

    def resolve(self, flag_id, user=None, **body):
        self.as_user(user or self.keeper)
        return json_post(self.client, f"/api/flags/demo-100/{flag_id}/resolve/", body)

    def test_a_user_flags_a_question_and_sees_it_open_in_my_flags(self):
        response = self.flag()
        self.assertEqual(
            (response.status_code, response.json()["status"], response.json()["kind"]), (201, "open", "wrong_answer")
        )
        mine = self.client.get("/api/flags/mine/").json()
        self.assertEqual((mine["open"], mine["unseen"], [item["number"] for item in mine["results"]]), (1, 0, [2]))
        self.assertEqual(
            self.client.get("/api/flags/mine/?exam=demo-100").json()["results"][0]["exam_code"], "DEMO-100"
        )
        self.as_user(self.second)
        self.assertEqual(self.client.get("/api/flags/mine/").json()["results"], [])

    def test_a_flag_of_the_kind_other_is_answered_like_the_others(self):
        flag_id = self.flag(kind="other", reason="The second choice has a typo in the service name.").json()["id"]
        self.as_user(self.keeper)
        review = self.client.get("/api/review/flags/").json()
        self.assertEqual([group["kind"] for group in review["results"]], ["other"])
        self.assertEqual(self.resolve(flag_id, decision="deny").status_code, 400)
        response = self.resolve(flag_id, decision="accept", note="Fixed the typo.")
        self.assertEqual(
            (response.status_code, response.json()["flag"]["status"], response.json()["question"]["retired"]),
            (200, "accepted", False),
        )

    def test_the_text_is_required_and_the_link_optional_but_checked(self):
        self.assertEqual(self.flag(reason="short").json()["reason"], "Write between 10 and 2000 characters.")
        self.assertEqual(self.flag(kind="spam").status_code, 400)
        self.assertEqual(self.flag(link="javascript:alert(1)").status_code, 400)
        self.assertEqual(self.flag(link="").status_code, 201)

    def test_one_open_flag_per_user_question_and_kind_but_no_daily_cap(self):
        self.flag()
        self.assertEqual(self.flag().status_code, 400)
        self.assertEqual(self.flag(kind="retired").status_code, 201)
        for number in (1, 2, 3):
            for kind in ("retired", "wrong_answer"):
                self.flag(self.second, number, kind=kind)
        self.assertEqual(len(flag_store.list_for_user(self.second.id)), 6)

    def test_a_retired_question_cannot_be_flagged_again(self):
        self.as_user(self.keeper)
        json_post(self.client, "/api/questions/demo-100.2/retire/", {"retired": True})
        self.assertEqual(self.flag().status_code, 400)

    def test_only_maintainers_of_the_exam_see_and_answer_the_flags(self):
        flag_id = self.flag().json()["id"]
        self.assertEqual(self.resolve(flag_id, self.reader, decision="deny", note="Not true at all.").status_code, 403)
        self.assertEqual(self.resolve(flag_id, self.other, decision="deny", note="Not true at all.").status_code, 403)
        self.as_user(self.keeper)
        review = self.client.get("/api/review/flags/").json()
        self.assertEqual(
            (review["count"], review["results"][0]["flags"][0]["username"], review["results"][0]["question"]["number"]),
            (1, "reader", 2),
        )
        self.as_user(self.other)
        self.assertEqual(self.client.get("/api/review/flags/").json()["count"], 0)
        self.as_user(self.reader)
        self.assertEqual(self.client.get("/api/review/flags/").status_code, 403)
        self.as_user(self.keeper)
        self.assertEqual(self.client.get("/api/auth/badges/").json()["flag_review_count"], 1)

    def test_denying_needs_an_explanation_and_the_user_sees_it(self):
        flag_id = self.flag().json()["id"]
        self.assertEqual(self.resolve(flag_id, decision="deny").status_code, 400)
        response = self.resolve(flag_id, decision="deny", note="The answer matches the current documentation.")
        self.assertEqual((response.status_code, response.json()["flag"]["status"]), (200, "denied"))
        self.as_user(self.reader)
        self.assertEqual(self.client.get("/api/auth/badges/").json()["unseen_flags"], 1)
        mine = self.client.get("/api/flags/mine/").json()
        self.assertEqual(
            (mine["unseen"], mine["results"][0]["note"], mine["results"][0]["seen"]),
            (1, "The answer matches the current documentation.", False),
        )
        self.assertEqual(self.client.post("/api/flags/seen/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/badges/").json()["unseen_flags"], 0)
        self.assertEqual(self.resolve(flag_id, decision="deny", note="Again, once more.").status_code, 409)

    def test_accepting_needs_no_text_and_can_retire_the_question_and_settle_related_flags(self):
        first = self.flag(kind="retired").json()["id"]
        self.flag(self.second, kind="retired")
        wrong = self.flag(kind="wrong_answer").json()["id"]
        response = self.resolve(first, decision="accept", retire=True)
        body = response.json()
        self.assertEqual(
            (response.status_code, body["flag"]["retired_question"], body["question"]["retired"]), (200, True, True)
        )
        self.assertTrue(questions.get_question("demo-100", 2).retired)
        statuses = sorted((flag.kind, flag.status) for flag in flag_store.list_for_user(self.second.id)) + sorted(
            (flag.kind, flag.status) for flag in flag_store.list_for_user(self.reader.id)
        )
        self.assertEqual(statuses, [("retired", "accepted"), ("retired", "accepted"), ("wrong_answer", "open")])
        self.assertEqual(self.resolve(wrong, decision="accept").json()["flag"]["retired_question"], False)

    def test_open_flags_of_several_exams_come_from_one_query(self):
        first, second = self.flag(number=2).json()["id"], self.flag(user=self.second, number=3).json()["id"]
        self.resolve(first, decision="deny", note="The question is right.")
        with patch("exams.store.flags.query", wraps=flag_store.query) as query:
            opened = flag_store.list_open_in(["demo-100", "other-200", "dp-700"])
        self.assertEqual(query.call_count, 1)
        self.assertEqual({slug: [flag.number for flag in flags] for slug, flags in opened.items()}, {"demo-100": [3]})
        self.assertEqual(flag_store.list_open_in(["other-200"]), {})
        self.assertTrue(second)

    def test_a_failed_retirement_leaves_the_flag_open(self):
        flag_id = self.flag(kind="retired").json()["id"]
        with patch("exams.questions.flags.set_retired", side_effect=QuestionChanged("edited meanwhile")):
            response = self.resolve(flag_id, decision="accept", retire=True)
        self.assertEqual(response.status_code, 409)
        self.assertEqual([flag.status for flag in flag_store.list_open("demo-100", 2)], ["open"])
        self.assertFalse(questions.get_question("demo-100", 2).retired)
        self.assertEqual(self.resolve(flag_id, decision="accept", retire=True).status_code, 200)

    def test_accepting_without_retiring_leaves_the_question_active(self):
        flag_id = self.flag().json()["id"]
        self.resolve(flag_id, decision="accept")
        self.assertFalse(questions.get_question("demo-100", 2).retired)

    def test_a_flag_can_be_withdrawn_by_its_owner_while_open(self):
        flag_id = self.flag().json()["id"]
        self.as_user(self.second)
        self.assertEqual(self.client.delete(f"/api/flags/demo-100/{flag_id}/").status_code, 403)
        self.as_user(self.reader)
        self.assertEqual(self.client.delete(f"/api/flags/demo-100/{flag_id}/").status_code, 204)
        self.assertEqual(self.client.get("/api/flags/mine/").json()["results"], [])

    def test_an_answered_flag_can_be_removed_by_its_owner_too(self):
        flag_id = self.flag().json()["id"]
        self.resolve(flag_id, decision="deny", note="The answer is still correct.")
        self.as_user(self.second)
        self.assertEqual(self.client.delete(f"/api/flags/demo-100/{flag_id}/").status_code, 403)
        self.as_user(self.keeper)
        self.assertEqual(self.client.delete(f"/api/flags/demo-100/{flag_id}/").status_code, 403)
        self.as_user(self.reader)
        self.assertEqual(self.client.delete(f"/api/flags/demo-100/{flag_id}/").status_code, 204)
        self.assertEqual(self.client.get("/api/flags/mine/").json()["results"], [])
        self.assertFalse(questions.get_question("demo-100", 2).retired)

    def test_purging_a_question_or_an_exam_removes_its_flags(self):
        self.flag()
        self.flag(number=3)
        self.as_user(self.admin)
        self.client.delete("/api/questions/demo-100.2/")
        json_post(self.client, "/api/admin/deleted/purge/", {"kind": "question", "id": "demo-100.2"})
        self.assertEqual([flag.number for flag in flag_store.list_for_user(self.reader.id)], [3])
        lifecycle.delete_exam("demo-100")
        self.assertEqual(flag_store.list_for_user(self.reader.id), [])
