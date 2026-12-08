import json

from django.test import override_settings

from exams.ai import embeddings
from exams.imports.jobs import processing
from exams.store import files, imports, questions
from exams.tests.support import AREAS, EXAMPLE, StorageTestCase, document_zip, example_zip


@override_settings(FOUNDRY_ENDPOINT="fake")
class ProcessingTests(StorageTestCase):
    def start(self, data, exam=""):
        imports.delete_job("job1")
        self.start_import(data, exam)
        processing.process_document("job1")
        return imports.get_job("job1")

    def test_a_new_exam_zip_is_staged_for_review_with_its_areas_and_images(self):
        job = self.start(example_zip())
        self.assertEqual((job.status, job.error), ("review", ""))
        self.assertEqual(job.new_exam["code"], "DP-700")
        self.assertEqual(job.new_exam["areas"], AREAS)
        self.assertEqual(job.counts["total"], 15)
        self.assertEqual(job.counts["clean"], 15)
        self.assertEqual(len(list(files.container("imports").list("job1/images/"))), 5)

    def test_image_links_point_at_the_staged_copies(self):
        self.start(example_zip())
        item = imports.get_item("job1", 2)
        self.assertIn("/api/imports/job1/images/", item.data["stem"])
        self.assertNotIn("(images/", item.data["stem"])

    def test_an_existing_exam_uses_its_own_areas_and_reports_unknown_ones(self):
        self.add_exam("dp-700", areas=AREAS[:2])
        job = self.start(example_zip(), exam="dp-700")
        self.assertEqual(job.status, "review")
        self.assertGreater(job.counts["attention"], 0)
        broken = [
            imports.get_item("job1", row["index"])
            for row in imports.scan_items("job1")
            if row["category"] == "attention"
        ]
        self.assertTrue(all("area_id" in item.errors for item in broken))

    def test_a_candidate_like_an_existing_question_is_a_duplicate_with_its_matches(self):
        self.add_exam("dp-700", areas=AREAS)
        first = json.loads(EXAMPLE.read_text())["questions"][0]
        stored = self.add_question(
            "dp-700",
            1,
            type="multiple_choice",
            stem=first["stem"],
            payload={"choices": [{"label": "A", "text": "x"}], "answers": ["A"]},
        )
        embeddings.refresh_question(questions.get_question("dp-700", stored.number))
        self.start(example_zip(), exam="dp-700")
        item = imports.get_item("job1", 0)
        self.assertEqual(item.category, "duplicate")
        self.assertEqual(item.matches[0]["number"], 1)
        self.assertEqual(imports.get_job("job1").counts["duplicate"], 1)

    def test_a_missing_or_unreadable_file_fails_the_job_with_a_reason(self):
        self.assertIn("missing", self.start(None).error)
        self.assertEqual(self.start(b"PK broken").status, "failed")

    def test_a_bad_image_marks_only_its_question(self):
        document = json.loads(EXAMPLE.read_text())
        document["questions"][0]["stem"] += " ![x](https://example.com/a.png)"
        job = self.start(document_zip(document))
        self.assertEqual(imports.get_item("job1", 0).category, "attention")
        self.assertIn("images", imports.get_item("job1", 0).errors)
        self.assertEqual(
            job.counts["attention"], 1 + 4
        )  # the four example questions that link images missing from the ZIP

    def test_a_job_that_is_not_waiting_is_left_alone(self):
        self.start(example_zip(), exam="")
        imports.update_item("job1", 0, lambda item: setattr(item, "decision", "accepted"))
        processing.process_document("job1")
        self.assertEqual(imports.get_item("job1", 0).decision, "accepted")
        self.assertEqual(imports.get_job("job1").status, "review")

    def test_a_pathological_text_is_a_problem_of_its_question_and_fast(self):
        import time

        document = json.loads(EXAMPLE.read_text())
        document["questions"][0]["stem"] = "![" * 200_000
        document["questions"][1]["stem"] = "![" * 50_000 + "x"
        started = time.monotonic()
        self.start(document_zip(document), exam="")
        self.assertLess(time.monotonic() - started, 10)
        self.assertIn("images", imports.get_item("job1", 0).errors)
        self.assertEqual(imports.get_job("job1").status, "review")

    def test_an_oversized_invalid_draft_does_not_fail_the_job(self):
        document = json.loads(EXAMPLE.read_text())
        document["questions"][0]["payload"] = {"choices": [{"text": "x" * 300_000}, {"text": "y"}], "answers": ["Z"]}
        job = self.start(document_zip(document), exam="")
        self.assertEqual(job.status, "review")
        self.assertEqual(imports.get_item("job1", 0).category, "attention")

    def test_only_https_source_links_are_kept(self):
        document = json.loads(EXAMPLE.read_text())
        document["questions"][0]["source_url"] = "javascript:alert(1)"
        document["questions"][1]["source_url"] = "https://example.com/q"
        self.start(document_zip(document), exam="")
        self.assertEqual(
            (imports.get_item("job1", 0).source_url, imports.get_item("job1", 1).source_url),
            ("", "https://example.com/q"),
        )
