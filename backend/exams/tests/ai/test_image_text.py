from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from exams.ai import image_text, llm
from exams.store import files, questions
from exams.tests.support import AREAS, StorageTestCase, example_zip

TABLE = "| Name | Type |\n|---|---|\n| VM1 | Virtual machine |"


def answer(markdown=TABLE, kind="table", convertible=True, confidence=0.99):
    return {"convertible": convertible, "kind": kind, "markdown": markdown, "confidence": confidence}


class AcceptanceTests(SimpleTestCase):
    def test_only_confident_text_like_conversions_are_accepted(self):
        self.assertTrue(image_text.acceptable(answer()))
        self.assertTrue(image_text.acceptable(answer("```json\n{}\n```", kind="code")))
        self.assertFalse(image_text.acceptable(answer(convertible=False, kind="other", markdown="")))
        self.assertFalse(image_text.acceptable(answer(confidence=0.8)))
        self.assertFalse(image_text.acceptable(answer(markdown="")))
        self.assertFalse(image_text.acceptable(answer(markdown="x" * 9000, kind="text")))

    def test_a_table_with_ragged_rows_is_refused(self):
        self.assertFalse(image_text.acceptable(answer("| a | b |\n|---|---|\n| 1 | 2 | 3 |")))
        self.assertFalse(image_text.acceptable(answer("| a | b |")))

    def test_links_are_replaced_by_the_text_and_others_are_left(self):
        text = "See ![Exhibit](/api/media/p/e/images/a.png) and ![x](/api/media/p/e/images/b.png)."
        result = image_text.replace_links(text, {"/api/media/p/e/images/a.png": TABLE})
        self.assertIn(TABLE, result)
        self.assertIn("![x](/api/media/p/e/images/b.png)", result)
        self.assertNotIn("a.png", result)

    def test_remote_links_are_never_touched(self):
        self.assertEqual(
            image_text.links_of(
                type("Q", (), {"stem": "![x](https://example.com/a.png)", "explanation": "", "answer_text": ""})()
            ),
            [],
        )


@override_settings(FOUNDRY_ENDPOINT="fake")
class ConvertTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("quiz-1", areas=("Compute",))
        files.put("media", "p/quiz-1/images/t.png", b"table-image", "image/png")
        files.put("media", "p/quiz-1/images/s.png", b"screenshot-image", "image/png")
        self.add_question(
            "quiz-1",
            1,
            area_id=1,
            stem="Use ![t](/api/media/p/quiz-1/images/t.png) here",
            status="Verified",
            verified_by="ann",
        )
        self.add_question(
            "quiz-1", 2, area_id=1, stem="Click ![s](/api/media/p/quiz-1/images/s.png)", status="Verified"
        )
        self.calls = 0

    def handler(self, system, parts, schema):
        self.calls += 1
        image = next(part for part in parts if part.get("type") == "image_url" or "image" in str(part)[:40])
        return (
            answer()
            if b"table" in str(image).encode() or "dGFibGU" in str(image)
            else answer(convertible=False, kind="other", markdown="")
        )

    def run_command(self, *args):
        output = StringIO()
        with mock.patch.object(llm, "FAKE_HANDLER", self.handler):
            call_command("convert_images", *args, stdout=output)
        return output.getvalue()

    def test_a_table_picture_becomes_text_and_the_status_stays_verified(self):
        self.run_command("--exam", "quiz-1")
        converted = questions.get_question("quiz-1", 1)
        self.assertIn(TABLE, converted.stem)
        self.assertNotIn("t.png", converted.stem)
        self.assertEqual((converted.status, converted.verified_by), ("Verified", "ann"))
        self.assertIn("s.png", questions.get_question("quiz-1", 2).stem)

    def test_a_dry_run_changes_nothing(self):
        output = self.run_command("--exam", "quiz-1", "--dry-run")
        self.assertIn("1 of 1 pictures became text", output)
        self.assertIn("t.png", questions.get_question("quiz-1", 1).stem)

    def test_a_repeated_run_does_not_ask_the_model_again(self):
        self.run_command("--exam", "quiz-1")
        first = self.calls
        self.run_command("--exam", "quiz-1")
        self.assertEqual(self.calls, first)

    def test_revert_puts_the_original_text_back(self):
        self.run_command("--exam", "quiz-1")
        self.run_command("--exam", "quiz-1", "--revert")
        self.assertEqual(questions.get_question("quiz-1", 1).stem, "Use ![t](/api/media/p/quiz-1/images/t.png) here")

    def test_a_question_changed_meanwhile_is_skipped_not_overwritten(self):
        real = image_text.convert_question

        def convert_then_change(question, results):
            done = real(question, results)
            self.change_question("quiz-1", question.number, explanation="edited by a person")
            return done

        with mock.patch.object(image_text, "convert_question", convert_then_change):
            self.run_command("--exam", "quiz-1")
        stored = questions.get_question("quiz-1", 1)
        self.assertEqual(stored.explanation, "edited by a person")
        self.assertIn("t.png", stored.stem)

    def test_converting_does_not_flood_the_import_queue_with_embed_messages(self):
        from exams.store import imports
        from exams.store.clients import queue

        self.run_command("--exam", "quiz-1")
        self.assertEqual(queue(imports.EMBED_QUEUE).length(), 0)

    def test_the_exam_version_changes_when_questions_were_converted(self):
        from exams.store import catalog

        before = catalog.get_exam("quiz-1").version
        self.run_command("--exam", "quiz-1")
        self.assertNotEqual(catalog.get_exam("quiz-1").version, before)


@override_settings(FOUNDRY_ENDPOINT="fake")
class ImportPictureTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        from exams.imports.jobs import processing
        from exams.store import imports

        self.add_exam("dp-700", areas=AREAS)
        self.start_import(example_zip(), "dp-700")
        self.processing, self.imports = processing, imports

    def run_import(self, handler):
        with mock.patch.object(llm, "FAKE_HANDLER", handler):
            self.processing.process_document("job1")
        job = self.imports.get_job("job1")
        items = [self.imports.get_item("job1", row["index"]) for row in self.imports.scan_items("job1")]
        return job, items

    def with_pictures(self, items):
        return [item for item in items if "/api/imports/job1/images/" in str(item.data)]

    def test_text_only_pictures_become_text_and_the_reviewer_is_told(self):
        job, items = self.run_import(lambda system, parts, schema: answer())
        self.assertEqual((job.status, job.warnings), ("review", []))
        converted = [item for item in items if TABLE in item.data["stem"]]
        self.assertTrue(converted)
        self.assertTrue(all(any("read as text" in note for note in item.issues) for item in converted))
        self.assertTrue(all("/api/imports/job1/images/" not in item.data["stem"] for item in converted))

    def test_pictures_that_are_not_text_stay_pictures_without_a_note(self):
        job, items = self.run_import(lambda system, parts, schema: answer(convertible=False, kind="other", markdown=""))
        self.assertTrue(self.with_pictures(items))
        self.assertFalse(any("read as text" in note for item in items for note in item.issues))

    def test_a_model_that_fails_leaves_the_pictures_and_adds_a_warning(self):
        def broken(system, parts, schema):
            raise llm.LlmError("the model is down")

        job, items = self.run_import(broken)
        self.assertEqual(job.status, "review")
        self.assertTrue(self.with_pictures(items))
        self.assertTrue(any("could not be checked for text" in warning for warning in job.warnings))

    def test_without_a_model_the_import_is_unchanged(self):
        job, items = self.run_import(None)
        self.assertEqual((job.status, job.warnings), ("review", []))
        self.assertTrue(self.with_pictures(items))
