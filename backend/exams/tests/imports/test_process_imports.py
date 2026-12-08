import json
import time
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import override_settings

from exams.ai import embeddings
from exams.imports.jobs import processing
from exams.management.commands import process_imports
from exams.store import files, imports
from exams.store.clients import queue
from exams.tests.support import StorageTestCase, example_zip


@override_settings(FOUNDRY_ENDPOINT="fake")
class ProcessImportsTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam(
            "dp-700",
            areas=[
                "Implement and manage an analytics solution",
                "Ingest and transform data",
                "Monitor and optimize an analytics solution",
            ],
        )

    def job(self, job_id="j1", data=example_zip()):
        imports.create_job(
            imports.ImportJob(
                id=job_id, user="ann", kind="zip", exam="dp-700", status="processing", stage=processing.WAITING
            )
        )
        files.put("imports", processing.source_name(job_id), data, "application/zip")
        imports.enqueue(job_id)

    def run_once(self):
        call_command("process_imports", "--once", stdout=StringIO())

    def test_a_queued_job_is_processed_and_its_message_removed(self):
        self.job()
        self.run_once()
        self.assertEqual(imports.get_job("j1").status, "review")
        self.assertEqual(list(queue(imports.JOBS_QUEUE).receive(max_messages=5, visibility_timeout=1)), [])

    def test_a_commit_message_adds_the_accepted_questions(self):
        self.add_question("dp-700", 1)
        self.make_user("ann")
        self.job()
        self.run_once()
        imports.update_item("j1", 0, lambda item: setattr(item, "decision", "accepted"))
        imports.update_job(
            "j1",
            lambda job: (
                setattr(job, "status", "committing"),
                setattr(job, "stage", processing.WAITING),
                setattr(job, "committer", "ann"),
            ),
        )
        imports.enqueue("j1", "commit")
        self.run_once()
        job = imports.get_job("j1")
        self.assertEqual((job.status, job.counts["added"]), ("review", 1))

    def test_a_bulk_message_applies_the_decisions_and_frees_the_job(self):
        self.job()
        self.run_once()
        clean = imports.summary("j1")["clean"]
        self.assertGreater(clean, 0)
        imports.set_progress("j1", "Updating the decisions", 0, clean)
        imports.enqueue("j1", "bulk", operation="accept_clean")
        self.run_once()
        job = imports.get_job("j1")
        self.assertEqual((job.stage, job.done, job.total), ("", 0, 0))
        self.assertEqual((imports.summary("j1")["accepted"], imports.summary("j1")["clean"]), (clean, 0))

    def test_a_bulk_message_for_an_unknown_operation_changes_nothing(self):
        self.job()
        self.run_once()
        imports.enqueue("j1", "bulk", operation="delete_everything")
        self.run_once()
        self.assertEqual(imports.summary("j1")["accepted"], 0)

    def test_the_message_stays_in_the_queue_count_while_the_work_runs_and_goes_afterwards(self):
        seen = []
        original = processing.process_document

        def spy(job_id):
            seen.append(queue(imports.JOBS_QUEUE).length())
            return original(job_id)

        self.job()
        with mock.patch.object(processing, "process_document", spy):
            self.run_once()
        self.assertEqual(seen, [1])
        self.assertEqual(queue(imports.JOBS_QUEUE).length(), 0)

    def test_the_message_is_removed_even_when_the_work_blows_up(self):
        self.job()
        with mock.patch.object(processing, "process_document", side_effect=RuntimeError("boom")):
            self.run_once()
        self.assertEqual(queue(imports.JOBS_QUEUE).length(), 0)
        self.assertEqual(imports.get_job("j1").status, "failed")

    def test_the_stored_failure_does_not_show_the_error_detail(self):
        self.job()
        with mock.patch.object(processing, "process_document", side_effect=RuntimeError("secret-detail")):
            self.run_once()
        self.assertNotIn("secret-detail", imports.get_job("j1").error)

    def test_a_message_that_was_handed_out_before_is_dropped_not_worked_again(self):
        self.job()
        first = list(queue(imports.JOBS_QUEUE).receive(max_messages=1, visibility_timeout=1))
        self.assertEqual(len(first), 1)
        time.sleep(1.3)
        self.run_once()
        self.assertEqual(imports.get_job("j1").status, "processing")
        self.assertEqual(queue(imports.JOBS_QUEUE).length(), 0)

    def test_one_run_takes_one_message(self):
        self.job("a"), self.job("b")
        self.run_once()
        self.assertEqual(sorted(job.status for job in imports.list_jobs()), ["processing", "review"])

    def send_embeds(self, count):
        for number in range(1, count + 1):
            queue(imports.EMBED_QUEUE).send(json.dumps({"action": "embed", "exam": "dp-700", "number": number}))

    def test_one_run_works_through_many_embed_messages_in_a_row(self):
        self.send_embeds(8)
        with mock.patch.object(embeddings, "refresh_queued") as refresh:
            self.run_once()
        self.assertEqual(refresh.call_count, 8)
        self.assertEqual(queue(imports.EMBED_QUEUE).length(), 0)

    def test_an_import_is_taken_before_embed_messages_that_arrived_earlier(self):
        self.send_embeds(3)
        self.job("a"), self.job("b")
        with mock.patch.object(embeddings, "refresh_queued") as refresh:
            self.run_once()
        self.assertEqual(refresh.call_count, 0)
        self.assertEqual(sorted(job.status for job in imports.list_jobs()), ["processing", "review"])

    def test_a_run_stops_after_the_limit_of_embed_messages(self):
        self.send_embeds(5)
        with (
            mock.patch.object(process_imports, "EMBEDS_PER_RUN", 2),
            mock.patch.object(embeddings, "refresh_queued") as refresh,
        ):
            self.run_once()
        self.assertEqual(refresh.call_count, 2)
        self.assertEqual(queue(imports.EMBED_QUEUE).length(), 3)

    def test_a_failure_is_stored_on_the_job_and_the_queue_moves_on(self):
        self.job("bad", b"PK broken")
        self.run_once()
        self.assertEqual(imports.get_job("bad").status, "failed")
        self.assertEqual(list(queue(imports.JOBS_QUEUE).receive(max_messages=5, visibility_timeout=1)), [])

    def test_a_malformed_message_is_dropped(self):
        queue(imports.JOBS_QUEUE).send("not json")
        self.run_once()
        self.assertEqual(list(queue(imports.JOBS_QUEUE).receive(max_messages=5, visibility_timeout=1)), [])

    def test_an_empty_queue_returns(self):
        self.run_once()


class HandleContentTests(StorageTestCase):
    def test_runs_the_job_named_in_the_text(self):
        with mock.patch.object(processing, "process_document") as process:
            process_imports.handle_content(json.dumps({"job": "j9", "action": "process"}))
        process.assert_called_once_with("j9")

    def test_drops_text_that_is_not_a_request(self):
        with mock.patch.object(processing, "process_document") as process:
            process_imports.handle_content("not json")
        process.assert_not_called()
