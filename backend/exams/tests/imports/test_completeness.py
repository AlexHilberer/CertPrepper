import re
from unittest import mock

from django.test import override_settings

from exams.ai import llm
from exams.imports.jobs import auto_approve, commit, processing
from exams.store import files, imports, questions
from exams.tests.support import AREAS, StorageTestCase, choice_question, document_zip


def fake(system, parts, schema):
    """Flags every listed question whose text contains MISSING."""
    listing = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    found = re.findall(r"\[(\d+)\]([^\[]*)", listing)
    return {
        "checks": [
            {"index": int(index), "complete": "MISSING" not in body, "reason": "The exhibit is not included."}
            for index, body in found
        ]
    }


@override_settings(FOUNDRY_ENDPOINT="fake")
class CompletenessTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=AREAS)
        self.ann, self.boss = self.make_user("ann"), self.make_user("boss", "admin")

    def process(self, texts, user="ann", **fields):
        doc = {
            "format": "certprepper-questions/v2",
            "areas": AREAS,
            "questions": [choice_question(n, text=t) for n, t in enumerate(texts, 1)],
        }
        imports.create_job(
            imports.ImportJob(
                id="j1", user=user, kind="zip", exam="dp-700", status="processing", stage=processing.WAITING, **fields
            )
        )
        files.put("imports", processing.source_name("j1"), document_zip(doc), "application/zip")
        with mock.patch.object(llm, "FAKE_HANDLER", fake):
            processing.process_document("j1")
        return [imports.fetch_items("j1", [i])[i] for i in range(len(texts))]

    def test_a_question_with_missing_information_is_discarded_with_the_reason(self):
        items = self.process(["Fine", "See MISSING exhibit", "Fine too"])
        self.assertEqual([item.decision for item in items], ["pending", "discarded", "pending"])
        self.assertEqual(items[1].check, "The exhibit is not included.")
        self.assertTrue(any("Missing information" in note for note in items[1].issues))
        self.assertEqual(items[0].check, "")
        self.assertEqual(imports.summary("j1")["incomplete"], 1)

    def test_the_duplicate_check_warning_is_only_for_jobs_that_wanted_the_check(self):
        with mock.patch.object(processing, "find_matches", return_value=None):
            self.process(["Fine"])
            self.assertIn("Duplicate check was not available.", imports.get_job("j1").warnings)
            imports.delete_job("j1")
            self.process(["Fine"], no_match=True)
        self.assertNotIn("Duplicate check was not available.", imports.get_job("j1").warnings)

    def test_a_failing_model_flags_nothing(self):
        def broken(system, parts, schema):
            raise llm.LlmError("down")

        doc = {"format": "certprepper-questions/v2", "areas": AREAS, "questions": [choice_question(1)]}
        imports.create_job(
            imports.ImportJob(
                id="j1", user="ann", kind="zip", exam="dp-700", status="processing", stage=processing.WAITING
            )
        )
        files.put("imports", processing.source_name("j1"), document_zip(doc), "application/zip")
        with mock.patch.object(llm, "FAKE_HANDLER", broken):
            processing.process_document("j1")
        self.assertEqual(imports.get_item("j1", 0).check, "")

    def test_the_uploader_can_restore_a_discarded_question(self):
        self.process(["Fine", "See MISSING exhibit"])
        imports.update_job("j1", lambda job: setattr(job, "status", "review"))
        self.login(self.ann)
        response = self.client.post(
            "/api/imports/j1/items/1/decision/", {"decision": "pending"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(imports.get_item("j1", 1).decision, "pending")

    def test_after_an_auto_approved_load_incomplete_questions_wait_for_the_admin_in_a_job_ready_to_review(self):
        self.process(["Fine", "See MISSING exhibit"], user="boss", auto_approve=True)
        self.assertEqual(imports.get_item("j1", 1).decision, "pending")
        imports.update_job("j1", lambda job: setattr(job, "status", "review"))
        auto_approve.run("j1", "boss")
        commit.run_commit("j1")
        job = imports.get_job("j1")
        self.assertEqual((job.status, job.auto_approve), ("review", False))
        self.assertEqual(len(questions.scan("dp-700", retired="show")), 1)
        self.login(self.ann)
        body = {"decision": "accepted"}
        self.assertEqual(
            self.client.post("/api/imports/j1/items/1/decision/", body, content_type="application/json").status_code,
            404,
        )
        self.login(self.boss)
        self.assertEqual(
            self.client.post("/api/imports/j1/items/1/decision/", body, content_type="application/json").status_code,
            200,
        )
        self.assertEqual(imports.get_job("j1").status, "review")


class DescribeTests(StorageTestCase):
    def test_a_linked_picture_is_marked_as_present_in_what_the_checker_reads(self):
        from exams.imports.jobs import completeness

        text = completeness.describe(
            {
                "stem": "See the exhibit.\n\n![LB1 exhibit](/api/imports/j1/images/a.png)",
                "payload": {"choices": [{"label": "A", "text": "![](/api/uploads/questions/b.png)"}], "answers": ["A"]},
            }
        )
        self.assertNotIn("/api/", text)
        self.assertIn("[PICTURE: LB1 exhibit]", text)
        self.assertIn("[PICTURE]", text)

    def test_a_long_stem_never_cuts_off_the_choices(self):
        from exams.imports.jobs import completeness

        text = completeness.describe(
            {
                "stem": "Case study. " * 600 + "Which service?",
                "payload": {
                    "choices": [{"label": "A", "text": "Blob"}, {"label": "B", "text": "Queue"}],
                    "answers": ["B"],
                },
            }
        )
        self.assertIn("Which service?", text)
        self.assertIn('"Queue"', text)

    def test_text_without_pictures_is_left_alone(self):
        from exams.imports.jobs import completeness

        self.assertIn("Which service?", completeness.describe({"stem": "Which service?", "payload": {}}))
