import json
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from exams.imports.jobs import access, processing, views
from exams.imports.jobs import bulk as bulk_work
from exams.imports.jobs import commit as committing
from exams.store import catalog, files, imports, questions
from exams.store.clients import queue
from exams.store.records import Provider
from exams.tests.support import AREAS, EXAMPLE, StorageTestCase, document_zip, example_zip, json_patch, json_post

NEW_EXAM = {"provider": "microsoft", "code": "DP-701", "title": "A new exam"}
MESSAGE = "Upload a PDF or a ZIP with the questions as JSON."


def work_off_bulk(job_id, operation):
    """What the worker does with the queued bulk message of a job."""
    bulk_work.run_bulk(job_id, operation)


def work_off_commit(job_id):
    """What the worker does with the queued commit message of a job."""
    committing.run_commit(job_id)


@override_settings(FOUNDRY_ENDPOINT="fake")
class ImportApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        catalog.save_provider(Provider(slug="microsoft", name="Microsoft"))
        self.add_exam("dp-700", areas=AREAS)
        self.add_question("dp-700", 1)
        self.ann, self.bob, self.boss = self.make_user("ann"), self.make_user("bob"), self.make_user("boss", "admin")
        self.login(self.ann)

    def upload(self, data=None, name="dump.zip"):
        response = self.client.post("/api/imports/", {"file": SimpleUploadedFile(name, data or example_zip())})
        return response, response.json().get("id")

    def bulk(self, job_id, operation):
        """A bulk decision as the browser asks for it, with the queued work done at once."""
        response = json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": operation})
        if response.status_code == 202:
            work_off_bulk(job_id, operation)
        return response

    def ready(self, exam=None, new_exam=None):
        _, job_id = self.upload()
        json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": exam} if exam else {"new_exam": new_exam})
        processing.process_document(job_id)
        return job_id

    def test_uploading_stores_the_file_and_detects_its_kind(self):
        response, job_id = self.upload()
        self.assertEqual(
            (response.status_code, response.json()["kind"], response.json()["status"]), (201, "zip", "uploaded")
        )
        self.assertIsNotNone(files.get("imports", f"{job_id}/source"))

    def test_other_files_and_missing_files_are_refused(self):
        self.assertIn("PDF", self.upload(b"%PDF-1.7 ...", "x.pdf")[0].json()["file"])
        self.assertEqual(self.upload(b"hello", "x.txt")[0].status_code, 400)
        refused = self.upload(EXAMPLE.read_bytes(), "x.json")[0]
        self.assertEqual((refused.status_code, refused.json()["file"]), (400, MESSAGE))
        self.assertEqual(self.client.post("/api/imports/", {}).status_code, 400)
        with mock.patch.object(views, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(self.upload()[0].status_code, 400)

    def test_a_failed_import_can_be_tried_again_and_nothing_else_can(self):
        _, job_id = self.upload()
        json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"})
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/retry/", {}).status_code, 400)
        imports.update_job(
            job_id, lambda stored: (setattr(stored, "status", "failed"), setattr(stored, "error", "boom"))
        )
        response = json_post(self.client, f"/api/imports/{job_id}/retry/", {})
        self.assertEqual(
            (response.status_code, response.json()["status"], response.json()["error"]), (202, "processing", "")
        )
        processing.process_document(job_id)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["status"], "review")
        self.login(self.bob)
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/retry/", {}).status_code, 404)

    def test_deleting_an_import_is_instant_and_a_worker_removes_what_is_left(self):
        job_id = self.ready("dp-700")
        self.assertTrue(list(files.container("imports").list_blobs(name_starts_with=f"{job_id}/")))
        self.assertEqual(self.client.delete(f"/api/imports/{job_id}/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").status_code, 404)
        self.assertEqual([job["id"] for job in self.client.get("/api/imports/").json()], [])
        self.assertIsNotNone(imports.get_job(job_id))
        processing.purge(job_id)
        self.assertIsNone(imports.get_job(job_id))
        self.assertEqual(imports.scan_items(job_id), [])
        self.assertIsNone(files.get("imports", processing.source_name(job_id)))

    def test_an_upload_nobody_continued_is_removed_without_being_asked(self):
        self.assertEqual(json_post(self.client, "/api/imports/", {}).status_code, 400)
        response = self.client.post(
            "/api/imports/", json.dumps({"filename": "dump.pdf", "size": 10}), content_type="application/json"
        )
        job_id = response.json()["id"]
        self.client.put(f"/api/imports/{job_id}/pieces/0/", b"%PDF-1.7", content_type="application/octet-stream")
        self.assertEqual([job["id"] for job in self.client.get("/api/imports/").json()], [job_id])
        with mock.patch.object(access, "ABANDONED_AFTER", timedelta(0)):
            self.assertEqual(self.client.get("/api/imports/").json(), [])
        self.assertEqual(imports.get_job(job_id).status, "deleting")
        processing.purge(job_id)
        self.assertIsNone(imports.get_job(job_id))

    def test_changing_the_exam_is_refused_when_the_job_moved_on_meanwhile(self):
        job_id = self.ready(new_exam=NEW_EXAM)
        self.logout(), self.login(self.boss)
        imports.update_job(job_id, lambda stored: setattr(stored, "status", "committing"))
        self.assertEqual(json_patch(self.client, f"/api/imports/{job_id}/exam/", {"exam": "dp-700"}).status_code, 400)
        self.assertEqual((imports.get_job(job_id).status, imports.get_job(job_id).exam), ("committing", ""))

    def test_someone_elses_paused_upload_is_not_removed_by_a_listing_for_a_day(self):
        job = imports.create_job(imports.ImportJob(id="slow", user="bob", kind="pdf", status="uploading"))
        self.logout(), self.login(self.boss)
        with mock.patch.object(access, "ABANDONED_AFTER", timedelta(0)):
            self.assertEqual([entry["id"] for entry in self.client.get("/api/imports/").json()], ["slow"])
        with (
            mock.patch.object(access, "ABANDONED_AFTER", timedelta(0)),
            mock.patch.object(access, "FOREIGN_ABANDONED_AFTER", timedelta(0)),
        ):
            self.assertEqual(self.client.get("/api/imports/").json(), [])
        self.assertEqual(imports.get_job(job.id).status, "deleting")

    def test_a_busy_import_cannot_be_deleted_and_a_stalled_commit_is_queued_again(self):
        _, job_id = self.upload()
        json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"})
        self.assertEqual(self.client.delete(f"/api/imports/{job_id}/").status_code, 400)
        imports.update_job(
            job_id,
            lambda stored: setattr(stored, "status", "committing"),
        )
        with mock.patch.object(access, "STALE_HOURS", 0):
            self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["status"], "failed")
        with mock.patch.object(access, "STALE_HOURS", 0), mock.patch.object(views.imports, "enqueue") as enqueue:
            response = json_post(self.client, f"/api/imports/{job_id}/retry/", {})
        self.assertEqual((response.status_code, imports.get_job(job_id).status), (202, "committing"))
        enqueue.assert_called_once_with(job_id, "commit")
        with mock.patch.object(views.imports, "enqueue") as enqueue:
            self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/retry/", {}).status_code, 400)
        enqueue.assert_not_called()

    def test_decisions_and_edits_are_refused_unless_the_import_is_in_review(self):
        job_id = self.ready("dp-700")
        imports.update_job(job_id, lambda stored: setattr(stored, "status", "committing"))
        self.assertEqual(
            json_post(self.client, f"/api/imports/{job_id}/items/0/decision/", {"decision": "accepted"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(f"/api/imports/{job_id}/items/0/", "{}", content_type="application/json").status_code, 400
        )
        self.assertEqual(imports.get_item(job_id, 0).decision, "pending")

    def test_a_person_has_a_few_imports_in_flight_at_most(self):
        for _ in range(3):
            self.assertEqual(self.upload()[0].status_code, 201)
        self.assertEqual(self.upload()[0].status_code, 400)
        self.login(self.boss)
        self.assertEqual(self.upload()[0].status_code, 201)

    def test_starting_needs_an_exam_or_a_new_one_and_queues_the_job(self):
        _, job_id = self.upload()
        for bad in (
            {},
            {"exam": "nope"},
            {"new_exam": {"provider": "microsoft"}},
            {"new_exam": {**NEW_EXAM, "provider": "nope"}},
            {"new_exam": {**NEW_EXAM, "code": "DP-700"}},
        ):
            self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", bad).status_code, 400, bad)
        response = json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"})
        self.assertEqual((response.status_code, response.json()["status"]), (202, "processing"))
        messages = [
            json.loads(message.content)
            for message in queue(imports.JOBS_QUEUE).receive_messages(max_messages=5, visibility_timeout=1)
        ]
        self.assertEqual(messages, [{"job": job_id, "action": "process"}])
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"}).status_code, 400)

    def test_jobs_are_private_to_their_owner_and_visible_to_admins(self):
        job_id = self.ready("dp-700")
        self.assertEqual([job["id"] for job in self.client.get("/api/imports/").json()], [job_id])
        self.logout(), self.login(self.bob)
        self.assertEqual(self.client.get("/api/imports/").json(), [])
        for url in (f"/api/imports/{job_id}/", f"/api/imports/{job_id}/items/"):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(f"/api/imports/{job_id}/items/0/", "{}", content_type="application/json").status_code, 404
        )
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/imports/{job_id}/").status_code, 404)
        self.logout(), self.login(self.boss)
        self.assertEqual(len(self.client.get("/api/imports/").json()), 1)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").status_code, 200)

    def test_the_items_are_filtered_paged_and_carry_a_preview(self):
        job_id = self.ready("dp-700")
        listing = self.client.get(f"/api/imports/{job_id}/items/?page_size=5").json()
        self.assertEqual((listing["count"], len(listing["results"])), (15, 5))
        self.assertEqual(listing["thresholds"], {"threshold": 0.85, "strong_threshold": 0.93})
        first = listing["results"][0]
        self.assertEqual(
            (first["index"], first["preview"]["type"], first["category"], first["decision"]),
            (0, "multiple_choice", "clean", "pending"),
        )
        self.assertEqual(first["preview"]["payload"]["choices"][0]["label"], "A")
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/items/?filter=attention").json()["count"], 0)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/items/?filter=other").status_code, 400)

    def test_a_candidate_shows_the_closest_existing_questions(self):
        from exams.ai import embeddings

        stem = json.loads(EXAMPLE.read_text())["questions"][0]["stem"]
        self.add_question(
            "dp-700",
            2,
            type="multiple_choice",
            stem=stem,
            payload={"choices": [{"label": "A", "text": "x"}], "answers": ["A"]},
        )
        embeddings.refresh_question(questions.get_question("dp-700", 2))
        job_id = self.ready("dp-700")
        first = self.client.get(f"/api/imports/{job_id}/items/?page_size=1").json()["results"][0]
        self.assertEqual(first["category"], "duplicate")
        self.assertEqual(first["matches"][0]["question"]["number"], 2)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/items/?filter=duplicate").json()["count"], 1)

    def test_a_decision_answers_with_just_the_decision(self):
        job_id = self.ready("dp-700")
        accepted = json_post(self.client, f"/api/imports/{job_id}/items/0/decision/", {"decision": "accepted"})
        self.assertEqual((accepted.status_code, accepted.json()), (200, {"index": 0, "decision": "accepted"}))
        self.assertEqual(
            json_post(self.client, f"/api/imports/{job_id}/items/1/decision/", {"decision": "discarded"}).status_code,
            200,
        )
        self.assertEqual(
            json_post(self.client, f"/api/imports/{job_id}/items/1/decision/", {"decision": "maybe"}).status_code, 400
        )
        counts = self.client.get(f"/api/imports/{job_id}/").json()["counts"]
        self.assertEqual((counts["accepted"], counts["discarded"], counts["pending"]), (1, 1, 13))

    def test_a_bulk_action_is_queued_and_the_worker_applies_it_with_progress(self):
        job_id = self.ready("dp-700")
        json_post(self.client, f"/api/imports/{job_id}/items/0/decision/", {"decision": "accepted"})
        json_post(self.client, f"/api/imports/{job_id}/items/1/decision/", {"decision": "discarded"})
        response = json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": "accept_clean"})
        self.assertEqual(
            (response.status_code, response.json()["queued"], response.json()["stage"]), (202, 13, bulk_work.STAGE)
        )
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["progress"], {"done": 0, "total": 13})
        self.assertEqual(
            json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": "accept_clean"}).status_code, 400
        )
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 400)
        by_hand = json_post(self.client, f"/api/imports/{job_id}/items/2/decision/", {"decision": "discarded"})
        self.assertEqual(by_hand.status_code, 200)
        work_off_bulk(job_id, "accept_clean")
        job = self.client.get(f"/api/imports/{job_id}/").json()
        self.assertEqual((job["stage"], job["progress"], job["status"]), ("", {"done": 0, "total": 0}, "review"))
        self.assertEqual((job["counts"]["accepted"], job["counts"]["discarded"]), (13, 2))
        self.assertEqual(imports.get_item(job_id, 2).decision, "discarded")

    def test_a_bulk_action_with_nothing_to_do_queues_nothing_and_a_bad_action_is_refused(self):
        job_id = self.ready("dp-700")
        self.bulk(job_id, "accept_clean")
        again = json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": "accept_clean"})
        self.assertEqual((again.status_code, again.json()["queued"], again.json()["stage"]), (202, 0, ""))
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": "nope"}).status_code, 400)

    def test_a_failed_enqueue_leaves_the_job_free(self):
        job_id = self.ready("dp-700")
        with (
            mock.patch("exams.imports.jobs.item_views.imports.enqueue", side_effect=RuntimeError("queue down")),
            self.assertRaises(RuntimeError),
        ):
            json_post(self.client, f"/api/imports/{job_id}/bulk/", {"action": "accept_clean"})
        self.assertEqual(imports.get_job(job_id).stage, "")

    def test_a_candidate_with_problems_cannot_be_accepted_until_it_is_fixed(self):
        imports.update_item(
            job_id := self.ready("dp-700"), 0, lambda item: item.errors.update({"stem": "This field is required."})
        )
        self.assertEqual(
            json_post(self.client, f"/api/imports/{job_id}/items/0/decision/", {"decision": "accepted"}).status_code,
            400,
        )

    def test_editing_a_candidate_revalidates_it_and_clears_its_problems(self):
        job_id = self.ready("dp-700")
        item = imports.get_item(job_id, 0)
        imports.update_item(
            job_id, 0, lambda stored: (stored.errors.update({"stem": "x"}), setattr(stored, "category", "attention"))
        )
        bad = self.client.patch(
            f"/api/imports/{job_id}/items/0/", json.dumps({**item.data, "stem": ""}), content_type="application/json"
        )
        self.assertEqual(bad.status_code, 400)
        good = self.client.patch(
            f"/api/imports/{job_id}/items/0/",
            json.dumps({**item.data, "stem": "A new stem that is long enough"}),
            content_type="application/json",
        ).json()
        self.assertEqual(
            (good["errors"], good["category"], good["edited"], good["draft"]["stem"]),
            ({}, "clean", True, "A new stem that is long enough"),
        )

    def test_committing_adds_the_accepted_questions_as_the_owner(self):
        job_id = self.ready("dp-700")
        self.bulk(job_id, "accept_clean")
        response = json_post(self.client, f"/api/imports/{job_id}/commit/")
        self.assertEqual((response.status_code, imports.get_job(job_id).status), (202, "committing"))
        work_off_commit(job_id)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["status"], "done")
        self.assertEqual(sorted(questions.get_question("dp-700", n).number for n in range(2, 17)), list(range(2, 17)))
        self.assertEqual(questions.get_question("dp-700", 2).created_by, "ann")

    def test_a_new_exam_needs_an_admin_who_then_creates_it_with_the_files_areas(self):
        job_id = self.ready(new_exam=NEW_EXAM)
        self.assertEqual(imports.get_job(job_id).new_exam["areas"], AREAS)
        self.bulk(job_id, "accept_clean")
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 403)
        self.assertIsNone(catalog.get_exam("dp-701"))
        self.logout(), self.login(self.boss)
        response = json_post(self.client, f"/api/imports/{job_id}/commit/")
        self.assertEqual(response.status_code, 202)
        work_off_commit(job_id)
        self.assertEqual([area["name"] for area in catalog.get_exam("dp-701").areas], AREAS)
        self.assertEqual(len(questions.scan("dp-701", retired="show")), 15)

    def test_a_commit_that_fails_puts_the_job_back_into_review_with_the_reason(self):
        job_id = self.ready("dp-700")
        self.bulk(job_id, "accept_clean")
        json_post(self.client, f"/api/imports/{job_id}/commit/")
        with mock.patch.object(committing, "commit", side_effect=RuntimeError("storage is down")):
            work_off_commit(job_id)
        job = imports.get_job(job_id)
        self.assertEqual(job.status, "review")
        self.assertEqual(job.error, "Adding the questions failed; try again.")
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["progress"], {"done": 0, "total": 0})

    def test_a_code_held_by_a_deleted_exam_says_so_and_names_the_way_out(self):
        self.add_exam("old-1", areas=AREAS)
        catalog.save_exam(
            catalog.get_exam("old-1").__class__(
                **{**catalog.get_exam("old-1").to_dict(), "deleted_at": "2026-01-01T00:00:00+00:00"}
            )
        )
        _, job_id = self.upload()
        bad = json_post(self.client, f"/api/imports/{job_id}/start/", {"new_exam": {**NEW_EXAM, "code": "old-1"}})
        self.assertEqual(bad.status_code, 400)
        self.assertIn(
            "Admin → Deleted",
            bad.json()["new_exam.code"][0]
            if isinstance(bad.json()["new_exam.code"], list)
            else bad.json()["new_exam.code"],
        )

    def test_a_proposed_provider_is_created_by_the_admin_who_commits(self):
        job_id = self.ready(new_exam={"provider_name": "Acme Cloud", "code": "AC-1", "title": "Acme basics"})
        self.assertEqual(imports.get_job(job_id).new_exam["provider_name"], "Acme Cloud")
        self.assertIsNone(catalog.get_provider("acme-cloud"))
        self.bulk(job_id, "accept_clean")
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 403)
        self.assertIsNone(catalog.get_provider("acme-cloud"))
        self.logout(), self.login(self.boss)
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 202)
        work_off_commit(job_id)
        self.assertEqual(
            (catalog.get_provider("acme-cloud").name, catalog.get_exam("ac-1").provider), ("Acme Cloud", "acme-cloud")
        )

    def test_naming_an_existing_provider_uses_it_and_a_blank_name_is_refused(self):
        _, job_id = self.upload()
        bad = json_post(
            self.client,
            f"/api/imports/{job_id}/start/",
            {"new_exam": {"provider_name": "  ", "code": "X-1", "title": "T"}},
        )
        self.assertEqual(bad.status_code, 400)
        json_post(
            self.client,
            f"/api/imports/{job_id}/start/",
            {"new_exam": {"provider_name": "Microsoft", "code": "X-1", "title": "T"}},
        )
        self.assertEqual(imports.get_job(job_id).new_exam["provider"], "microsoft")

    def test_only_an_admin_can_change_the_exam_of_a_reviewed_import(self):
        job_id = self.ready(new_exam=NEW_EXAM)
        change = {"new_exam": {"provider_name": "Acme Cloud", "code": "AC-9", "title": "Renamed"}}
        self.assertEqual(json_patch(self.client, f"/api/imports/{job_id}/exam/", change).status_code, 403)
        self.logout(), self.login(self.boss)
        response = json_patch(self.client, f"/api/imports/{job_id}/exam/", change)
        self.assertEqual((response.status_code, response.json()["status"]), (200, "review"))
        stored = imports.get_job(job_id).new_exam
        self.assertEqual((stored["code"], stored["provider_name"], stored["areas"]), ("AC-9", "Acme Cloud", AREAS))
        taken = json_patch(self.client, f"/api/imports/{job_id}/exam/", {"new_exam": {**NEW_EXAM, "code": "DP-700"}})
        self.assertEqual(taken.status_code, 400)

    def test_moving_a_reviewed_import_to_an_existing_exam_checks_it_again(self):
        job_id = self.ready(new_exam=NEW_EXAM)
        self.logout(), self.login(self.boss)
        response = json_patch(self.client, f"/api/imports/{job_id}/exam/", {"exam": "dp-700"})
        self.assertEqual(
            (response.status_code, response.json()["status"], response.json()["exam"]), (200, "processing", "dp-700")
        )
        processing.process_document(job_id)
        job = imports.get_job(job_id)
        self.assertEqual((job.status, job.exam, job.new_exam), ("review", "dp-700", {}))
        self.assertEqual(json_patch(self.client, f"/api/imports/{job_id}/exam/", {"exam": "nope"}).status_code, 400)

    def test_the_list_can_be_narrowed_by_question_type_and_text(self):
        job_id = self.ready("dp-700")
        everything = self.client.get(f"/api/imports/{job_id}/items/?filter=all&page_size=50").json()
        types = {entry["draft"]["type"] for entry in everything["results"]}
        self.assertGreater(len(types), 2)
        one = next(iter(types))
        only = self.client.get(f"/api/imports/{job_id}/items/?filter=all&page_size=50&type={one}").json()
        self.assertTrue(0 < only["count"] < everything["count"])
        self.assertEqual({entry["draft"]["type"] for entry in only["results"]}, {one})
        word = everything["results"][0]["draft"]["stem"].split()[0].lower()
        found = self.client.get(f"/api/imports/{job_id}/items/?filter=all&q={word}").json()
        self.assertGreaterEqual(found["count"], 1)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/items/?filter=all&q=zzzqqq").json()["count"], 0)

    def test_a_new_exam_for_a_pdf_needs_its_areas_listed(self):
        imports.create_job(imports.ImportJob(id="pdfjob", user="ann", kind="pdf", status="uploaded"))
        bad = json_post(self.client, "/api/imports/pdfjob/start/", {"new_exam": NEW_EXAM})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("new_exam.areas", bad.json())
        self.assertEqual(
            json_post(
                self.client, "/api/imports/pdfjob/start/", {"new_exam": {**NEW_EXAM, "areas": ["Cloud", "Security"]}}
            ).status_code,
            202,
        )

    def test_a_question_repeated_inside_the_file_is_a_possible_duplicate_of_its_first_copy(self):
        document = json.loads(EXAMPLE.read_text())
        document["questions"] = [document["questions"][0], document["questions"][1], {**document["questions"][0]}]
        _, job_id = self.upload(document_zip(document), "twice.zip")
        json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"})
        processing.process_document(job_id)
        last = imports.get_item(job_id, 2)
        self.assertEqual(last.category, "duplicate")
        self.assertTrue(any("Repeats question #1 of this file" in issue for issue in last.issues))
        self.assertGreaterEqual(last.top_score, 0.93)
        self.assertNotIn("Repeats", " ".join(imports.get_item(job_id, 0).issues))
        self.bulk(job_id, "discard_duplicates")
        self.assertEqual(imports.get_item(job_id, 2).decision, "discarded")

    def test_reveal_only_questions_have_their_own_filter_and_count(self):
        job_id = self.ready("dp-700")
        everything = (
            self.client.get(f"/api/imports/{job_id}/items/?filter=attention&page_size=50").json()["results"]
            + self.client.get(f"/api/imports/{job_id}/items/?filter=clean&page_size=50").json()["results"]
        )
        expected = sum(entry["draft"]["type"] == "answer_reveal" for entry in everything)
        self.assertGreater(expected, 0)
        shown = self.client.get(f"/api/imports/{job_id}/items/?filter=reveal&page_size=50").json()
        self.assertEqual(
            (shown["count"], {entry["draft"]["type"] for entry in shown["results"]}), (expected, {"answer_reveal"})
        )
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/").json()["counts"]["reveal"], expected)

    def test_items_saved_before_the_type_column_get_it_when_listed(self):
        job_id = self.ready("dp-700")
        from exams.store.clients import table

        entity = table("importitems").get(job_id, "000000")
        entity.pop("type", None)
        table("importitems").upsert(entity)
        self.assertTrue(all(row["type"] is not None for row in imports.scan_items(job_id)))
        self.assertTrue(imports.scan_items(job_id)[0]["type"])

    def test_areas_listed_by_the_uploader_are_kept_and_validated(self):
        _, job_id = self.upload()
        too_many = {"new_exam": {**NEW_EXAM, "areas": [f"Area {n}" for n in range(61)]}}
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", too_many).status_code, 400)
        repeated = {"new_exam": {**NEW_EXAM, "areas": ["Cloud", "cloud"]}}
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", repeated).status_code, 400)
        json_post(
            self.client,
            f"/api/imports/{job_id}/start/",
            {"new_exam": {**NEW_EXAM, "areas": ["Cloud", "", " Security "]}},
        )
        self.assertEqual(imports.get_job(job_id).new_exam["areas_given"], ["Cloud", "Security"])

    def test_staged_images_are_served_to_the_owner_only(self):
        job_id = self.ready("dp-700")
        stem = imports.get_item(job_id, 2).data["stem"]
        url = stem[stem.index("/api/imports/") :].split(")")[0]
        self.assertEqual(self.client.get(url).status_code, 200)
        self.logout(), self.login(self.bob)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_a_page_render_is_served_to_the_owner_and_admins_only(self):
        job_id = self.ready("dp-700")
        files.put("imports", f"{job_id}/pages/p0003.jpg", b"\xff\xd8page", "image/jpeg")
        self.assertEqual(
            b"".join(self.client.get(f"/api/imports/{job_id}/pages/3/").streaming_content), b"\xff\xd8page"
        )
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/pages/4/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/pages/abc/").status_code, 404)
        self.logout(), self.login(self.bob)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/pages/3/").status_code, 404)
        self.logout(), self.login(self.boss)
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/pages/3/").status_code, 200)

    def test_a_json_import_has_no_source_pages(self):
        job_id = self.ready("dp-700")
        self.assertEqual(self.client.get(f"/api/imports/{job_id}/items/?page_size=1").json()["results"][0]["pages"], [])

    def test_deleting_an_import_removes_its_files_and_candidates(self):
        job_id = self.ready("dp-700")
        self.assertEqual(self.client.delete(f"/api/imports/{job_id}/").status_code, 204)
        processing.purge(job_id)
        self.assertIsNone(imports.get_job(job_id))
        self.assertEqual(list(files.container("imports").list_blobs(name_starts_with=f"{job_id}/")), [])
        self.assertEqual(imports.scan_items(job_id), [])

    def test_a_job_cannot_be_started_or_committed_twice(self):
        _, job_id = self.upload()
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"}).status_code, 202)
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/start/", {"exam": "dp-700"}).status_code, 400)
        processing.process_document(job_id)
        self.bulk(job_id, "accept_clean")
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 202)
        self.assertEqual(json_post(self.client, f"/api/imports/{job_id}/commit/").status_code, 400)
        work_off_commit(job_id)
        self.assertEqual(len(questions.scan("dp-700", retired="show")), 1 + 15)

    def test_a_job_nobody_touched_for_hours_shows_as_failed(self):
        job_id = self.ready("dp-700")
        imports.update_job(
            job_id,
            lambda job: (setattr(job, "status", "processing"), setattr(job, "updated_at", "2020-01-01T00:00:00+00:00")),
        )
        raw = imports.get_job(job_id)
        raw.updated_at = "2020-01-01T00:00:00+00:00"
        from exams.imports.jobs.access import job_data

        self.assertEqual(job_data(raw)["status"], "failed")
