from unittest.mock import patch

from exams.store import catalog, lifecycle, questions
from exams.store import exports as export_store
from exams.store import panels as panel_store
from exams.store.backend import Where
from exams.store.clients import table
from exams.store.documents import encode
from exams.tests.questions.test_flags import GOOD
from exams.tests.questions.test_submissions import PAYLOADS
from exams.tests.support import StorageTestCase


class AreaIdTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("quiz-1", areas=("Compute", "Network", "Security"))
        self.login(self.make_user("boss", "admin"))

    def put(self, areas):
        return self.client.put("/api/exams/quiz-1/areas/", {"areas": areas}, content_type="application/json")

    def test_the_id_of_a_removed_area_is_never_given_out_again(self):
        self.put([{"id": 1, "name": "Compute"}, {"id": 2, "name": "Network"}])
        body = self.put([{"id": 1, "name": "Compute"}, {"id": 2, "name": "Network"}, {"name": "Storage"}]).json()
        self.assertEqual([area["id"] for area in body["areas"]], [1, 2, 4])

    def test_removing_an_area_also_clears_it_on_retired_and_deleted_questions(self):
        self.add_question("quiz-1", 1, area_id=3, retired=True)
        self.add_question("quiz-1", 2, area_id=3, deleted_at="2026-01-01T00:00:00+00:00")
        self.put([{"id": 1, "name": "Compute"}, {"id": 2, "name": "Network"}])
        self.assertEqual([questions.get_question("quiz-1", number).area_id for number in (1, 2)], [0, 0])


class SubmissionPanelTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("tester"))
        self.panels = {panel.id for panel in panel_store.list_panels("demo-100")}

    def body(self):
        return {
            "type": "multiple_choice",
            "area_id": self.area_id("Compute"),
            "stem": "What?",
            "payload": PAYLOADS["multiple_choice"],
            "new_panel": {"kind": "scenario", "title": "Fresh", "markdown": "Text"},
        }

    def test_a_panel_is_not_left_behind_when_no_question_number_can_be_reserved(self):
        with patch(
            "exams.questions.submissions.questions.create_question", side_effect=questions.QuestionNumberTaken("taken")
        ):
            self.assertEqual(
                self.client.post(
                    "/api/exams/demo-100/questions/", self.body(), content_type="application/json"
                ).status_code,
                503,
            )
        self.assertEqual({panel.id for panel in panel_store.list_panels("demo-100")}, self.panels)

    def test_a_panel_is_not_left_behind_when_saving_an_edit_fails(self):
        created = self.client.post(
            "/api/exams/demo-100/questions/", {**self.body(), "new_panel": None}, content_type="application/json"
        ).json()
        with patch("exams.questions.submissions.questions.save_question", side_effect=RuntimeError("down")):
            with self.assertRaises(RuntimeError):
                self.client.patch(f"/api/questions/{created['id']}/", self.body(), content_type="application/json")
        self.assertEqual({panel.id for panel in panel_store.list_panels("demo-100")}, self.panels)

    def test_a_successful_submission_keeps_its_one_new_panel(self):
        self.assertEqual(
            self.client.post(
                "/api/exams/demo-100/questions/", self.body(), content_type="application/json"
            ).status_code,
            201,
        )
        self.assertEqual(len(panel_store.list_panels("demo-100")), len(self.panels) + 1)


class DeletedQuestionFlagTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.keeper = self.make_user("keeper", "maintainer", maintained=["demo-100"])
        self.reader = self.make_user("reader")
        self.login(self.reader)
        self.client.post("/api/questions/demo-100.2/flags/", GOOD, content_type="application/json")
        self.client.post("/api/questions/demo-100.3/flags/", GOOD, content_type="application/json")
        self.logout()
        self.login(self.keeper)

    def review_counts(self):
        return self.client.get("/api/review/flags/").json()["count"], self.client.get("/api/auth/badges/").json()[
            "flag_review_count"
        ]

    def test_flags_of_a_deleted_question_are_not_counted_as_open(self):
        self.assertEqual(self.review_counts(), (2, 2))
        self.client.delete("/api/questions/demo-100.2/")
        self.assertEqual(self.review_counts(), (1, 1))

    def test_the_users_own_summary_counts_what_the_list_shows(self):
        self.client.delete("/api/questions/demo-100.2/")
        self.logout()
        self.login(self.reader)
        listed = self.client.get("/api/flags/mine/").json()
        self.assertEqual((listed["open"], len(listed["results"])), (1, 1))
        self.assertEqual(self.client.get("/api/flags/mine/?summary=1").json(), {"unseen": 0, "open": 1})

    def test_flags_of_a_deleted_exam_are_not_counted(self):
        lifecycle.soft_delete_exam("demo-100")
        self.logout()
        self.login(self.reader)
        self.assertEqual(self.client.get("/api/flags/mine/?summary=1").json()["open"], 0)


class MissingParentTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("boss", "admin"))

    def test_an_exam_whose_provider_is_deleted_is_a_404(self):
        provider = catalog.get_provider("microsoft")
        provider.deleted_at = "2026-01-01T00:00:00+00:00"
        catalog.save_provider(provider)
        self.assertEqual(self.client.get("/api/exams/demo-100/").status_code, 404)

    def test_a_deleted_question_whose_exam_row_is_gone_is_a_404(self):
        self.client.delete("/api/questions/demo-100.2/")
        catalog.remove_exam("demo-100")
        self.assertEqual(self.client.get("/api/admin/deleted/questions/demo-100.2/").status_code, 404)


class QueueFailureTests(StorageTestCase):
    def test_a_failed_enqueue_marks_the_record_failed(self):
        from exams.exports import variants as exports

        exam = self.add_exam("quiz-1")
        options = exports.normalize({})
        with patch("exams.exports.variants.export_store.enqueue", side_effect=RuntimeError("queue down")):
            with self.assertRaises(RuntimeError):
                exports.request_export(exam, options)
        record = export_store.get_export("quiz-1", exports.key_of(options))
        self.assertEqual((record.status, "queue down" in record.error), ("failed", True))


class BadgeTests(StorageTestCase):
    def test_me_no_longer_scans_flags_and_badges_carry_the_counts(self):
        self.import_fixtures()
        keeper = self.make_user("keeper", "maintainer", maintained=["demo-100"])
        reader = self.make_user("reader")
        self.login(reader)
        self.client.post("/api/questions/demo-100.2/flags/", GOOD, content_type="application/json")
        self.assertEqual(self.client.get("/api/auth/badges/").json(), {"flag_review_count": 0, "unseen_flags": 0})
        self.logout()
        self.login(keeper)
        self.assertEqual(self.client.get("/api/auth/badges/").json(), {"flag_review_count": 1, "unseen_flags": 0})
        me = self.client.get("/api/auth/me/").json()
        self.assertTrue({"flag_review_count", "unseen_flags"}.isdisjoint(me))
        self.assertEqual(me["review_count"], 0)

    def test_me_lists_the_exams_once(self):
        self.import_fixtures()
        admin = self.make_user("boss", "admin")
        self.login(admin)
        with patch("exams.store.catalog.list_exams", wraps=catalog.list_exams) as listed:
            self.client.get("/api/auth/me/")
        self.assertEqual(listed.call_count, 1)

    def test_badges_need_a_login(self):
        self.assertEqual(self.client.get("/api/auth/badges/").status_code, 403)


class PanelSummaryTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()

    def test_summaries_come_from_light_columns_without_the_texts(self):
        rows = list(table("panels").query(Where(partition="demo-100"), select=["RowKey", "kind", "title", "ref"]))
        self.assertEqual([(row["kind"], bool(row["title"])) for row in rows], [("case_study", True)])
        summary = panel_store.list_panel_summaries("demo-100")[0]
        self.assertEqual((summary.kind, summary.html), ("case_study", ""))
        self.assertEqual(summary.title, panel_store.list_panels("demo-100")[0].title)

    def test_a_panel_stored_without_the_columns_is_still_listed(self):
        panel = panel_store.list_panels("demo-100")[0]
        table("panels").upsert(encode("demo-100", panel.id, panel.to_dict()))
        summary = panel_store.list_panel_summaries("demo-100")[0]
        self.assertEqual((summary.id, summary.title, summary.kind), (panel.id, panel.title, panel.kind))

    def test_only_the_panels_of_the_listed_questions_are_read(self):
        self.login(self.make_user("reader"))
        title = panel_store.list_panels("demo-100")[0].title
        with patch("exams.store.panels.list_panels") as everything:
            plain = self.client.get("/api/exams/demo-100/questions/?context=none").json()
            panelled = self.client.get("/api/exams/demo-100/questions/?context=case_study").json()
        everything.assert_not_called()
        self.assertEqual([item["panel"] for item in plain["results"]], [None])
        self.assertEqual({item["panel"]["title"] for item in panelled["results"]}, {title})
        self.assertTrue(all(item["panel"]["html"] for item in panelled["results"]))
