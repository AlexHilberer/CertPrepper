from types import SimpleNamespace
from unittest.mock import patch

from exams.questions import browse, verification
from exams.store import questions
from exams.store.records import STATUS_UNVERIFIED, STATUS_VERIFIED
from exams.tests.support import StorageTestCase

SOURCE = [{"url": "https://learn.microsoft.com/x", "title": "t", "quote": "q"}]


class BrowseTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=["Ingest", "Store"])
        self.add_exam("dp-800", areas=["Ingest"])
        self.add_exam("ac-1", provider="acme", areas=["Ingest"])
        self.keeper, self.reader, self.boss = self.make_staff("dp-700")

    def question(self, exam, number, **fields):
        return self.add_question(exam, number, area_id=1, type="multiple_choice", status=STATUS_VERIFIED, **fields)

    def check(self, exam, number, verdict="ok"):
        verification.save_result(
            questions.get_question(exam, number),
            {"verdict": verdict, "sources": SOURCE},
            run_id="r",
            model="m",
            seconds=1,
            may_apply=False,
        )

    def get(self, query="", user=None):
        self.as_user(user or self.boss)
        return self.client.get("/api/questions/browse/?" + query)

    def ids(self, query="", user=None):
        body = self.get(query, user).json()
        self.assertEqual([row["id"] for row in body["results"]], body["all_ids"])
        return body["all_ids"]

    def test_unverified_is_the_default_and_lists_the_oldest_first(self):
        self.add_question("dp-700", 1, area_id=1, status=STATUS_UNVERIFIED, created_at="2026-03-01T00:00:00")
        self.add_question("dp-800", 1, area_id=1, status=STATUS_UNVERIFIED, created_at="2026-01-01T00:00:00")
        self.add_question("dp-700", 2, area_id=1, status=STATUS_UNVERIFIED, retired=True)
        self.question("dp-700", 3)
        self.assertEqual(self.ids(), ["dp-800.1", "dp-700.1"])

    def test_problems_follow_the_problem_and_state_filters(self):
        self.add_question("dp-700", 1, status=STATUS_VERIFIED, area_id=0, type="multiple_choice")
        self.add_question("dp-700", 2, status=STATUS_VERIFIED, area_id=1, accepted="reveal_only")
        self.add_question("dp-700", 3, status=STATUS_VERIFIED, area_id=0, type="multiple_choice", accepted="no_area")
        self.question("dp-700", 4)
        self.assertEqual(self.ids("preset=problems"), ["dp-700.1"])
        self.assertEqual(self.ids("preset=problems&state=accepted"), ["dp-700.2", "dp-700.3"])
        self.assertEqual(self.ids("preset=problems&state=all&problem=no_area"), ["dp-700.1", "dp-700.3"])
        row = self.get("preset=problems").json()["results"][0]
        self.assertEqual(row["problems"], [{"id": "no_area", "label": "No area", "accepted": False}])
        self.assertEqual(self.get("preset=problems&problem=bad").status_code, 400)
        self.assertEqual(self.get("preset=problems&state=bad").status_code, 400)

    def test_retired_and_all_keep_retired_questions_apart(self):
        self.question("dp-700", 1)
        self.question("dp-700", 2, retired=True)
        self.add_question("dp-700", 3, status=STATUS_VERIFIED, area_id=1, deleted_at="2026-01-01T00:00:00")
        self.assertEqual(self.ids("preset=retired"), ["dp-700.2"])
        self.assertEqual(self.ids("preset=all"), ["dp-700.1"])

    def test_unchecked_means_missing_failed_or_stale_and_only_checkable_exams(self):
        for number in range(1, 5):
            self.question("dp-700", number)
        self.question("ac-1", 1)
        self.change_question("dp-700", 3, type="answer_reveal")
        self.check("dp-700", 1, "ok")
        self.check("dp-700", 2, "failed")
        self.check("dp-700", 3, "ok")
        self.change_question("dp-700", 3, stem="Something else entirely")
        self.assertEqual(self.ids("preset=unchecked"), ["dp-700.2", "dp-700.3", "dp-700.4"])
        self.assertEqual(self.ids("preset=unchecked&exam=ac-1"), [])
        row = self.get("preset=unchecked").json()["results"][1]
        self.assertTrue(row["check"]["stale"])

    def test_findings_include_stale_checks_and_skip_other_verdicts_and_providers(self):
        for number in range(1, 5):
            self.question("dp-700", number)
        self.question("ac-1", 1)
        self.change_question("dp-700", 3, type="answer_reveal")
        self.check("dp-700", 1, "ok")
        self.check("dp-700", 2, "outdated")
        self.check("dp-700", 3, "ambiguous")
        self.change_question("dp-700", 3, stem="Changed after the check")
        self.check("dp-700", 4, "inconclusive")
        self.assertEqual(self.ids("preset=findings"), ["dp-700.2", "dp-700.3"])
        body = self.get("preset=findings").json()
        self.assertEqual(body["results"][0]["check"]["verdict"], "outdated")
        self.assertEqual(body["results"][0]["provider_slug"], "microsoft")

    def test_the_verdict_area_and_type_filters_narrow_every_preset(self):
        self.question("dp-700", 1)
        self.add_question("dp-700", 2, area_id=2, type="answer_reveal", status=STATUS_VERIFIED)
        self.question("dp-700", 3)
        self.check("dp-700", 1, "ok")
        self.check("dp-700", 2, "outdated")
        self.check("dp-700", 3, "outdated")
        self.assertEqual(self.ids("preset=all&verdict=outdated"), ["dp-700.2", "dp-700.3"])
        self.assertEqual(self.ids("preset=all&verdict=outdated&verdict=ok"), ["dp-700.1", "dp-700.2", "dp-700.3"])
        self.assertEqual(self.ids("preset=all&area=2"), ["dp-700.2"])
        self.assertEqual(self.ids("preset=all&area=1&area=2"), ["dp-700.1", "dp-700.2", "dp-700.3"])
        self.assertEqual(self.ids("preset=all&type=multiple_choice&verdict=outdated"), ["dp-700.3"])
        for bad in ("verdict=nope", "type=nope", "area=x", "preset=nope"):
            self.assertEqual(self.get(bad).status_code, 400, bad)

    def test_the_response_has_no_counts(self):
        self.question("dp-700", 1)
        self.assertNotIn("counts", self.get("preset=all").json())

    def test_search_finds_words_and_numbers_and_needs_three_characters_across_exams(self):
        self.question("dp-700", 1, stem="Which storage tier is cheapest for archives?")
        self.question("dp-800", 7, stem="Something else")
        self.assertEqual(self.ids("preset=all&q=cheapest archives"), ["dp-700.1"])
        self.assertEqual(self.ids("preset=all&exam=dp-800&q=%237"), ["dp-800.7"])
        self.assertEqual(self.ids("preset=all&q=nothing like this"), [])
        self.assertEqual(self.get("preset=all&q=ab").status_code, 400)
        self.assertEqual(self.get("preset=all&exam=dp-700&q=ab").status_code, 200)
        self.assertEqual(self.get("preset=all&exam=dp-700&q=%C2%B2").status_code, 200)

    def test_the_scope_depends_on_the_role(self):
        self.question("dp-700", 1)
        self.question("dp-800", 1)
        self.question("ac-1", 1)
        self.assertEqual(self.ids("preset=all"), ["ac-1.1", "dp-700.1", "dp-800.1"])
        self.assertEqual(self.ids("preset=all", self.keeper), ["dp-700.1"])
        self.assertEqual(self.ids("preset=all&exam=dp-800"), ["dp-800.1"])
        self.assertEqual(self.get("preset=all&exam=dp-800", self.keeper).status_code, 403)
        self.assertEqual(self.get("preset=all&exam=missing", self.keeper).status_code, 403)
        self.assertEqual(self.get("", self.reader).status_code, 403)
        self.client.cookies.clear()
        self.assertIn(self.client.get("/api/questions/browse/").status_code, (401, 403))

    def test_all_ids_are_capped_while_the_count_is_not(self):
        for number in range(1, 8):
            self.question("dp-700", number)
        with patch.object(browse, "MAX_SELECTED", 5):
            body = self.get("preset=all&page_size=2").json()
        self.assertEqual((body["count"], len(body["all_ids"]), len(body["results"])), (7, 5, 2))

    def test_results_are_ordered_and_paged(self):
        for number in (3, 1, 2):
            self.question("dp-800", number)
        self.question("dp-700", 1)
        first = self.get("preset=all&page_size=2").json()
        self.assertEqual([row["id"] for row in first["results"]], ["dp-700.1", "dp-800.1"])
        self.assertIsNotNone(first["next"])
        second = self.get("preset=all&page_size=2&page=2").json()
        self.assertEqual([row["id"] for row in second["results"]], ["dp-800.2", "dp-800.3"])
        self.assertEqual(self.get("preset=all&page_size=2&page=3").status_code, 404)

    def test_a_result_has_the_question_its_check_and_the_exam(self):
        self.question("dp-700", 1)
        self.check("dp-700", 1, "outdated")
        row = self.get("preset=all", self.keeper).json()["results"][0]
        self.assertEqual((row["exam_slug"], row["exam_code"], row["provider_slug"]), ("dp-700", "DP-700", "microsoft"))
        self.assertEqual((row["question"]["id"], row["question"]["can_verify"]), ("dp-700.1", True))
        self.assertEqual((row["check"]["verdict"], row["check"]["stale"]), ("outdated", False))
        self.assertEqual(row["problems"], [])

    def test_a_result_holds_only_the_light_question_the_panel_loads_the_rest(self):
        self.question("dp-700", 1)
        summary = self.get("preset=all", self.keeper).json()["results"][0]["question"]
        self.assertEqual(
            sorted(summary),
            sorted(
                ["id", "version", "number", "type", "status", "area", "stem", "retired", "has_previous", "can_verify"]
            ),
        )
        self.assertLessEqual(len(summary["stem"]), 200)
        self.assertFalse(summary["has_previous"])


class PresetCountsTests(StorageTestCase):
    def test_every_preset_is_counted_in_one_pass(self):
        def row(exam, number, **fields):
            return {"exam": exam, "number": number, "status": STATUS_VERIFIED, "retired": False, "area_id": 1,
                    "type": "multiple_choice", "accepted": "", **fields}  # fmt: skip

        rows = [
            row("a", 1, status=STATUS_UNVERIFIED),
            row("a", 2, area_id=0),
            row("a", 3, area_id=0, accepted="no_area"),
            row("a", 4, retired=True),
            row("a", 5),
            row("b", 1),
        ]
        stored = {"a": {1: SimpleNamespace(verdict="outdated"), 5: SimpleNamespace(verdict="ok")}}
        self.assertEqual(
            browse.preset_counts(rows, stored),
            {"unverified": 1, "problems": 1, "retired": 1, "unchecked": 2, "findings": 1, "all": 5},
        )
