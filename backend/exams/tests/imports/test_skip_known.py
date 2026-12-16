import base64
import hashlib
import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import override_settings

from exams.imports import known
from exams.imports.jobs import processing
from exams.store import catalog, files, imports, questions
from exams.tests.imports.test_upload_packages import write_package
from exams.tests.support import AREAS, StorageTestCase

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)
OTHER_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def edit_package(root, provider, slug, change):
    path = Path(root) / provider / slug / "exam.json"
    document = json.loads(path.read_text())
    change(document)
    path.write_text(json.dumps(document))


@override_settings(FOUNDRY_ENDPOINT="fake")
class SkipKnownTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.boss = self.make_user("boss", "admin")
        self.root = tempfile.mkdtemp()
        write_package(self.root, "acme", "ac-1", count=3)
        (Path(self.root) / "providers.json").write_text(json.dumps({"acme": {"name": "Acme", "levels": []}}))
        self.load()

    def load(self, *args):
        call_command("upload_packages", self.root, "--inline", "--auto-approve", "--admin", "boss", *args)

    def skip_known(self, *args):
        out = StringIO()
        call_command(
            "upload_packages",
            self.root,
            "--inline",
            "--auto-approve",
            "--skip-known",
            "--admin",
            "boss",
            *args,
            stdout=out,
        )
        return out.getvalue()

    def test_a_package_that_is_fully_known_starts_no_job_and_never_reaches_the_pipeline(self):
        jobs = len(imports.list_jobs(None))
        with mock.patch.object(processing, "process_document") as process:
            out = self.skip_known()
        self.assertIn("0 new of 3", out)
        process.assert_not_called()
        self.assertEqual(len(imports.list_jobs(None)), jobs)

    def test_only_the_new_question_of_a_package_is_loaded(self):
        def add_one(document):
            document["questions"].append({**document["questions"][0], "text": "A brand new question?"})

        edit_package(self.root, "acme", "ac-1", add_one)
        self.assertIn("1 new of 4", self.skip_known())
        self.assertEqual(len(questions.scan("ac-1", retired="show")), 4)

    def test_a_changed_code_still_finds_the_existing_exam(self):
        old = Path(self.root) / "acme" / "ac-1"
        new = Path(self.root) / "acme" / "acme-certified-ac-1"
        old.rename(new)
        edit_package(self.root, "acme", "acme-certified-ac-1", lambda d: d["exam"].update(code="ACME-CERTIFIED-AC-1"))
        self.assertIn("0 new of 3", self.skip_known())
        self.assertEqual([exam.slug for exam in catalog.list_exams()], ["ac-1"])

    def test_an_unknown_exam_is_loaded_whole(self):
        write_package(self.root, "acme", "ac-2", count=2)
        self.skip_known()
        self.assertEqual(len(questions.scan("ac-2", retired="show")), 2)

    def test_no_match_skips_the_duplicate_check_only_for_a_new_exam(self):
        write_package(self.root, "acme", "ac-2", count=2)
        edit_package(self.root, "acme", "ac-1", lambda d: d["questions"].append({**d["questions"][0], "text": "New?"}))
        with mock.patch.object(imports, "create_job", wraps=imports.create_job) as created:
            self.skip_known("--no-match")
        flags = {call.args[0].filename: call.args[0].no_match for call in created.call_args_list}
        self.assertEqual((flags["ac-1.zip"], flags["ac-2.zip"]), (False, True))

    def test_two_exams_that_fit_a_folder_fail_the_run(self):
        self.add_exam("baz", provider="acme", areas=AREAS)
        self.add_exam("bar-baz", provider="acme", areas=AREAS)
        folder = Path(self.root) / "acme" / "foo-bar-baz"
        folder.mkdir()
        (folder / "exam.json").write_text(json.dumps({"exam": {"code": "UNKNOWN-CODE"}, "questions": [{}]}))
        with self.assertRaisesMessage(CommandError, "fits the exams"):
            self.skip_known()

    def test_a_deleted_exam_fails_the_run(self):
        exam = catalog.get_exam("ac-1")
        exam.deleted_at = "2020-01-01T00:00:00Z"
        catalog.save_exam(exam)
        with self.assertRaisesMessage(CommandError, "deleted"):
            self.skip_known()

    def test_an_exam_with_an_unfinished_or_waiting_job_is_skipped_without_failing_the_run(self):
        imports.create_job(imports.ImportJob(id="busy", user="boss", filename="ac-1.zip", status="processing"))
        edit_package(self.root, "acme", "ac-1", lambda d: d["questions"].append({**d["questions"][0], "text": "New?"}))
        self.assertIn("ac-1: already queued, skipped", self.skip_known())
        imports.update_job("busy", lambda job: setattr(job, "status", "review"))
        self.assertIn("ac-1: already queued, skipped", self.skip_known())
        imports.update_job("busy", lambda job: setattr(job, "status", "done"))
        self.assertNotIn("already queued", self.skip_known())

    def test_the_jobs_of_the_run_that_finished_are_deleted_and_the_questions_stay(self):
        edit_package(self.root, "acme", "ac-1", lambda d: d["questions"].append({**d["questions"][0], "text": "New?"}))
        before, jobs = len(list(questions.scan("ac-1"))), {job.id for job in imports.list_jobs(None)}
        self.assertIn("ac-1: done", self.skip_known())
        self.assertEqual(len(list(questions.scan("ac-1"))), before + 1)
        self.assertEqual({job.id for job in imports.list_jobs(None)}, jobs)

    def test_a_finished_job_is_deleted_before_the_next_one_starts(self):
        write_package(self.root, "acme", "ac-2", count=3)
        for slug in ("ac-1", "ac-2"):
            edit_package(self.root, "acme", slug, lambda d: d["questions"].append({**d["questions"][0], "text": "N?"}))
        before, real, held = len(imports.list_jobs(None)), processing.process_document, []

        def watch(job_id):
            held.append(len(imports.list_jobs(None)))
            real(job_id)

        with mock.patch.object(processing, "process_document", watch):
            self.skip_known("--max-parallel", "1")
        self.assertEqual(held, [before + 1, before + 1])
        self.assertEqual(len(imports.list_jobs(None)), before)

    def test_a_manual_load_without_skip_known_keeps_its_jobs(self):
        write_package(self.root, "acme", "ac-2", count=3)
        before = len(imports.list_jobs(None))
        self.load("--max-parallel", "1", "--replace")
        self.assertEqual(len(imports.list_jobs(None)), before + 2)

    def test_auto_reject_needs_auto_approve(self):
        with self.assertRaisesMessage(CommandError, "--auto-reject needs --auto-approve"):
            call_command("upload_packages", self.root, "--skip-known", "--auto-reject", "--admin", "boss")

    def test_a_file_that_is_no_package_fails_the_run_instead_of_being_ignored(self):
        (Path(self.root) / "notes.zip").write_bytes(b"PK")
        with self.assertRaisesMessage(CommandError, "notes.zip: not a package"):
            self.skip_known()

    def test_a_failed_job_fails_the_run(self):
        edit_package(self.root, "acme", "ac-1", lambda d: d["questions"].append({**d["questions"][0], "text": "New?"}))
        with mock.patch.object(processing, "process_document", lambda job_id: processing.fail(job_id, "broken")):
            with self.assertRaisesMessage(CommandError, "broken"):
                self.skip_known()


@override_settings(FOUNDRY_ENDPOINT="fake")
class KnownPicturesTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.boss = self.make_user("boss", "admin")
        self.root = tempfile.mkdtemp()
        self.folder = Path(self.root) / "acme" / "ac-1"
        self.folder.mkdir(parents=True)
        (self.folder / "images").mkdir()
        (self.folder / "images" / "a.png").write_bytes(PNG)
        (self.folder / "images" / "b.png").write_bytes(OTHER_PNG)
        (Path(self.root) / "providers.json").write_text(json.dumps({"acme": {"name": "Acme", "levels": []}}))
        self.document = self.document_of("a.png")
        (self.folder / "exam.json").write_text(json.dumps(self.document))
        call_command("upload_packages", self.root, "--inline", "--auto-approve", "--admin", "boss")

    def question(self, image):
        return {
            "type": "choice",
            "area": AREAS[0],
            "text": f"Look at ![x](images/{image}) and choose",
            "choices": [{"text": "one", "correct": True}, {"text": "two"}],
        }

    def document_of(self, *images):
        return {
            "format": "certprepper-questions/v2",
            "exam": {"code": "AC-1", "title": "Acme"},
            "areas": AREAS,
            "case_studies": [],
            "questions": [self.question(image) for image in images],
        }

    def positions(self, *images):
        return known.new_positions(self.document_of(*images), self.folder, "ac-1")

    def test_the_same_text_with_the_same_picture_is_known(self):
        self.assertEqual(self.positions("a.png"), [])

    def test_the_same_text_with_another_picture_is_new(self):
        self.assertEqual(self.positions("a.png", "b.png"), [1])

    def test_the_same_text_with_a_corrected_answer_key_is_new(self):
        document = self.document_of("a.png")
        document["questions"][0]["choices"] = [{"text": "one"}, {"text": "two", "correct": True}]
        self.assertEqual(known.new_positions(document, self.folder, "ac-1"), [0])

    def test_a_picture_outside_the_package_counts_as_missing_and_is_new(self):
        self.assertEqual(self.positions("../../../etc/passwd"), [0])

    def test_the_filtered_package_holds_only_the_kept_questions_and_their_pictures(self):
        document = self.document_of("a.png", "b.png")
        target = known.write_filtered(self.folder, document, [1], Path(tempfile.mkdtemp()) / "out")
        self.assertEqual(len(json.loads((target / "exam.json").read_text())["questions"]), 1)
        self.assertEqual(sorted(path.name for path in (target / "images").iterdir()), ["b.png"])

    def test_a_picture_an_earlier_import_turned_into_text_is_known_through_the_cached_reading(self):
        question = questions.get_question("ac-1", 1)
        question.stem = "Look at\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nand choose"
        questions.save_question(question)
        self.assertEqual(self.positions("a.png"), [0])
        result = {"convertible": True, "kind": "table", "markdown": "| a | b |\n|---|---|\n| 1 | 2 |", "confidence": 1}
        files.put(
            "imports",
            f"imagetext/results/{hashlib.sha1(PNG).hexdigest()}.json",
            json.dumps(result).encode(),
            "application/json",
        )
        self.assertEqual(self.positions("a.png"), [])
