import json
from unittest.mock import patch

from rest_framework.exceptions import ValidationError

from exams.exports import fingerprint as fingerprints
from exams.exports import variants as exports
from exams.store import catalog, files, lifecycle
from exams.store import exports as export_store
from exams.store.clients import queue
from exams.store.records import ExportRecord, now_iso
from exams.tests.support import StorageTestCase

TOKEN = "worker-secret-token"


def queued_messages():
    return [
        json.loads(message.content)
        for message in queue("export-requests").receive_messages(max_messages=32, visibility_timeout=1)
    ]


class ExportOptionTests(StorageTestCase):
    def test_options_are_completed_and_normalised(self):
        options = exports.normalize(
            {"solutions": False, "explanations": True, "type": ["dropdown", "drag_drop", "dropdown"]}
        )
        self.assertEqual(
            (options["explanations"], options["type"], options["order"], options["case_studies"], options["scenarios"]),
            (False, ["drag_drop", "dropdown"], "area", "appendix", "inline"),
        )

    def test_invalid_options_are_reported_per_option(self):
        with self.assertRaises(ValidationError) as caught:
            exports.normalize(
                {"order": "chaos", "type": ["essay"], "area": ["9"], "solutions": "yes", "context": ["video"]},
                area_ids=[1, 2],
            )
        self.assertEqual(set(caught.exception.detail), {"order", "type", "area", "solutions", "context"})

    def test_equivalent_requests_share_one_key(self):
        first = exports.normalize({"area": ["2", "1"]}, area_ids=[1, 2])
        second = exports.normalize({"area": ["1", "2", "1"], "explanations": True}, area_ids=[1, 2])
        self.assertEqual(exports.key_of(first), exports.key_of(second))
        self.assertNotEqual(exports.key_of(first), exports.key_of(exports.normalize({"solutions": True})))


class ExportApiTests(StorageTestCase):
    extra_settings = {"EXPORT_SERVICE_TOKEN": TOKEN}

    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.admin = self.make_user("boss", "admin")
        self.login(self.user)

    def mark_ready(self, key, options, version=None, content=b"%PDF-1.7 fake"):
        exam = catalog.get_exam("demo-100")
        export_store.save_export(
            ExportRecord(
                exam="demo-100",
                key=key,
                options=options,
                status="ready",
                source_version=version or fingerprints.fingerprint(exam, options),
                generated_at=now_iso(),
                size=len(content),
            )
        )
        files.put("exports", export_store.pdf_name("microsoft", "demo-100", key), content, "application/pdf")

    def standard_keys(self):
        return {
            variant["id"]: exports.key_of(exports.normalize(variant["options"]))
            for variant in exports.STANDARD_VARIANTS
        }

    def test_variants_cover_each_placement_only_where_the_exam_has_that_kind(self):
        body = self.client.get("/api/exams/demo-100/exports/").json()
        self.assertEqual(len(body["variants"]), 6)
        self.assertEqual(
            {(variant["content"], variant["case_studies"], variant["scenarios"]) for variant in body["variants"]},
            {
                (content, placement, None)
                for content in ("questions", "solutions", "explained")
                for placement in ("appendix", "inline")
            },
        )
        self.assertEqual({variant["state"] for variant in body["variants"]}, {"missing"})
        self.add_exam("plain-1")
        self.add_exam("both-1")
        exam = catalog.get_exam("both-1")
        exam.counts.update(case_study=1, scenario=1)
        catalog.save_exam(exam)
        self.assertEqual(len(exports.variants_for(catalog.get_exam("plain-1"))), 3)
        self.assertEqual(
            len({exports.key_of(exports.normalize(variant["options"])) for variant in exports.variants_for(exam)}), 12
        )

    def test_a_ready_export_is_listed_with_its_download_url_and_served(self):
        key = self.standard_keys()["questions"]
        self.mark_ready(key, exports.normalize({}))
        variant = self.client.get("/api/exams/demo-100/exports/").json()["variants"][0]
        self.assertEqual((variant["state"], variant["url"]), ("ready", f"/api/exports/microsoft/demo-100/{key}.pdf"))
        response = self.client.get(variant["url"])
        self.assertEqual(
            (b"".join(response.streaming_content), response["Content-Type"]), (b"%PDF-1.7 fake", "application/pdf")
        )
        self.assertRegex(
            response["Content-Disposition"], r'^attachment; filename="DEMO-100_questions_\d{4}-\d{2}-\d{2}\.pdf"$'
        )
        self.assertEqual(self.client.get("/api/exports/microsoft/demo-100/0000000000000000.pdf").status_code, 404)
        self.logout()
        self.assertEqual(self.client.get(variant["url"]).status_code, 302)

    def test_changed_content_makes_a_ready_export_outdated_but_still_downloadable(self):
        key = self.standard_keys()["questions"]
        self.mark_ready(key, exports.normalize({}))
        self.change_question("demo-100", 1, stem="Reworded?")
        variant = self.client.get("/api/exams/demo-100/exports/").json()["variants"][0]
        self.assertEqual((variant["state"], bool(variant["url"])), ("outdated", True))

    def post(self, body):
        return self.client.post("/api/exams/demo-100/exports/", body, content_type="application/json")

    def key_of(self, variant):
        return exports.variant_key(variant)

    def test_users_cannot_build_the_ready_made_pdfs_and_admins_can(self):
        key = self.key_of(exports.variants_for(catalog.get_exam("demo-100"))[0])
        self.assertEqual(self.post({"key": key}).status_code, 403)
        self.assertEqual(self.post({"options": {"solutions": True}}).status_code, 400)
        self.assertEqual(queued_messages(), [])
        self.login(self.admin)
        response = self.post({"key": key})
        self.assertEqual((response.status_code, response.json()["state"]), (202, "building"))
        self.assertEqual([message["key"] for message in queued_messages()], [key])
        self.assertEqual(self.post({"key": "0000000000000000"}).status_code, 400)

    def test_unverified_pdfs_are_listed_separately_and_anyone_may_ask_for_one(self):
        exam = catalog.get_exam("demo-100")
        listed = self.client.get("/api/exams/demo-100/exports/?unverified=1").json()["variants"]
        self.assertEqual(
            (
                len(listed),
                {variant["options"]["unverified"] for variant in listed},
                {variant["state"] for variant in listed},
            ),
            (6, {True}, {"missing"}),
        )
        self.assertFalse(
            {variant["key"] for variant in listed} & {self.key_of(variant) for variant in exports.variants_for(exam)}
        )
        first = self.post({"key": listed[0]["key"]})
        self.assertEqual((first.status_code, first.json()["state"]), (202, "building"))
        self.post({"key": listed[0]["key"]})
        messages = queued_messages()
        self.assertEqual((len(messages), messages[0]["options"]["unverified"]), (1, True))
        again = self.client.get("/api/exams/demo-100/exports/?unverified=1").json()["variants"]
        self.assertEqual([variant["state"] for variant in again].count("building"), 1)

    def test_every_request_for_an_unverified_pdf_builds_it_again_but_never_twice_at_once(self):
        exam = catalog.get_exam("demo-100")
        variant = exports.variants_for(exam, True)[0]
        options, key = exports.normalize(variant["options"]), self.key_of(variant)
        self.mark_ready(key, options)
        self.assertEqual(self.post({"key": key}).json()["state"], "building")
        self.assertEqual(len(queued_messages()), 1)
        self.assertEqual(self.post({"key": key}).json()["state"], "building")
        self.assertEqual(queued_messages(), [])

    def test_a_ready_made_pdf_is_not_built_again_by_a_request(self):
        key = self.key_of(exports.variants_for(catalog.get_exam("demo-100"))[0])
        self.mark_ready(key, exports.normalize({}))
        self.login(self.admin)
        self.assertEqual(self.client.get("/api/exams/demo-100/exports/").status_code, 200)
        self.assertEqual(queued_messages(), [])

    def test_a_person_keeps_one_own_unverified_pdf_per_exam_and_builds_other_exams_in_parallel(self):
        self.add_exam("other-100")
        mine = exports.variants_for(catalog.get_exam("demo-100"), owner="tester")
        first, second = (self.key_of(item) for item in mine[:2])
        self.mark_ready(first, exports.normalize(mine[0]["options"], owner="tester"))
        self.assertEqual(self.post({"key": second}).status_code, 202)
        self.assertIsNone(export_store.get_export("demo-100", first))
        self.assertIsNotNone(export_store.get_export("demo-100", second))
        self.assertFalse(files.names("exports", export_store.pdf_name("microsoft", "demo-100", first)))
        other = exports.variants_for(catalog.get_exam("other-100"), owner="tester")[0]
        self.assertEqual(
            self.client.post(
                "/api/exams/other-100/exports/", {"key": self.key_of(other)}, content_type="application/json"
            ).status_code,
            202,
        )
        self.assertIsNotNone(export_store.get_export("demo-100", second))
        self.assertEqual(len(queued_messages()), 2)

    def test_the_weekly_job_removes_pdfs_built_on_request_after_thirty_days_and_keeps_the_rest(self):
        old = exports.variants_for(catalog.get_exam("demo-100"), True)[0]
        fresh = exports.variants_for(catalog.get_exam("demo-100"), True)[1]
        ready_made = exports.variants_for(catalog.get_exam("demo-100"))[0]
        for item, stamp in (
            (old, "2026-01-01T00:00:00+00:00"),
            (fresh, now_iso()),
            (ready_made, "2026-01-01T00:00:00+00:00"),
        ):
            options = exports.normalize(item["options"])
            self.mark_ready(self.key_of(item), options)
            record = export_store.get_export("demo-100", self.key_of(item))
            record.generated_at = stamp
            export_store.save_export(record)
        self.login(self.admin)
        body = self.client.post(
            "/api/admin/exports/refresh/", {"mode": "outdated"}, content_type="application/json"
        ).json()
        self.assertEqual(body["purged"], 1)
        self.assertIsNone(export_store.get_export("demo-100", self.key_of(old)))
        self.assertIsNotNone(export_store.get_export("demo-100", self.key_of(fresh)))
        self.assertIsNotNone(export_store.get_export("demo-100", self.key_of(ready_made)))
        self.assertEqual(
            self.client.post("/api/admin/exports/refresh/", {"mode": "all"}, content_type="application/json").json()[
                "purged"
            ],
            0,
        )

    def test_a_pdf_only_goes_outdated_when_something_it_shows_changes(self):
        key = self.key_of(exports.variants_for(catalog.get_exam("demo-100"))[0])
        options = exports.normalize({})
        self.add_question("demo-100", 50, status="Unverified", created_by="tester")
        self.mark_ready(key, options)

        def state():
            return self.post_state(key)

        for action in (
            lambda: self.change_question("demo-100", 50, stem="Reworded unverified"),
            lambda: self.add_question("demo-100", 51, status="Unverified"),
            lambda: self.change_question("demo-100", 50, retired=True),
            lambda: self.client.delete("/api/questions/demo-100.51/"),
        ):
            action()
            self.assertEqual(state(), "ready")
        self.change_question("demo-100", 1, stem="Reworded and verified")
        self.assertEqual(state(), "outdated")
        self.mark_ready(key, options)
        self.assertEqual(state(), "ready")
        with patch.object(fingerprints, "DESIGN_VERSION", "next-design"):
            self.assertEqual(state(), "outdated")

    def test_the_fingerprint_without_a_digest_reads_the_questions_and_agrees_on_changes(self):
        exam = catalog.get_exam("demo-100")
        self.assertTrue(exam.digest)
        options = exports.normalize({})
        digested = fingerprints.fingerprint(exam, options)
        exam.digest = {}
        scanned = fingerprints.fingerprint(exam, options)
        self.change_question("demo-100", 1, stem="Reworded and verified")
        reworded = catalog.get_exam("demo-100")
        self.assertEqual(fingerprints.fingerprint(reworded, options), fingerprints.fingerprint(reworded, options))
        self.assertNotEqual(fingerprints.fingerprint(reworded, options), digested)
        reworded.digest = {}
        self.assertNotEqual(fingerprints.fingerprint(reworded, options), scanned)

    def test_listing_the_pdfs_of_many_exams_reads_the_providers_at_most_once(self):
        for slug in ("many-1", "many-2", "many-3"):
            self.add_exam(slug)
            exam = catalog.get_exam(slug)
            for variant in exports.variants_for(exam):
                options = exports.normalize(variant["options"])
                export_store.save_export(
                    ExportRecord(
                        exam=slug,
                        key=exports.key_of(options),
                        options=options,
                        status="ready",
                        source_version="x",
                        generated_at=now_iso(),
                    )
                )
        self.login(self.admin)
        with patch.object(catalog, "get_provider", wraps=catalog.get_provider) as reads:
            self.assertEqual(self.client.get("/api/admin/exports/").status_code, 200)
        self.assertLessEqual(reads.call_count, 1)

    def post_state(self, key):
        return next(
            variant["state"]
            for variant in self.client.get("/api/exams/demo-100/exports/").json()["variants"]
            if variant["key"] == key
        )

    def test_a_case_study_or_the_exam_title_changes_what_a_pdf_shows(self):
        key = self.key_of(exports.variants_for(catalog.get_exam("demo-100"))[0])
        options = exports.normalize({})
        self.mark_ready(key, options)
        exam = catalog.get_exam("demo-100")
        exam.title = "A new title"
        catalog.save_exam(exam)
        self.assertEqual(self.post_state(key), "outdated")

    def test_the_own_unverified_pdfs_are_per_person_never_precomputed_and_private(self):
        self.add_question("demo-100", 60, status="Unverified", created_by="tester")
        listed = self.client.get("/api/exams/demo-100/exports/?unverified=own").json()["variants"]
        self.assertEqual(
            ({item["options"].get("owner") for item in listed}, {item["options"]["unverified"] for item in listed}),
            ({"tester"}, {False}),
        )
        everyone = self.client.get("/api/exams/demo-100/exports/?unverified=1").json()["variants"]
        self.assertFalse({item["key"] for item in listed} & {item["key"] for item in everyone})
        key = listed[0]["key"]
        self.assertEqual(self.post({"key": key}).status_code, 202)
        options = queued_messages()[0]["options"]
        self.assertEqual(options["owner"], "tester")
        self.assertRegex(exports.file_label(options), r"my-unverified$")
        self.mark_ready(key, options)
        self.assertEqual(self.client.get(f"/api/exports/microsoft/demo-100/{key}.pdf").status_code, 200)
        self.login(self.make_user("other"))
        self.assertEqual(self.post({"key": key}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/exports/microsoft/demo-100/{key}.pdf").status_code, 404)
        own = self.client.get("/api/exams/demo-100/exports/?unverified=own").json()["variants"]
        self.assertFalse(key in {item["key"] for item in own})
        self.login(self.admin)
        self.assertEqual(self.client.get(f"/api/exports/microsoft/demo-100/{key}.pdf").status_code, 200)

    def test_the_own_unverified_pdf_holds_the_verified_and_only_the_persons_unverified_questions(self):
        self.add_question("demo-100", 60, status="Unverified", created_by="tester")
        self.add_question("demo-100", 61, status="Unverified", created_by="someone")
        headers = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
        self.logout()
        asked = self.client.get("/api/exams/demo-100/questions/?verified_only=1&owner=tester&numbers=1", **headers)
        numbers = asked.json()["numbers"]
        self.assertTrue(60 in numbers and 61 not in numbers)
        self.login(self.user)
        ignored = self.client.get("/api/exams/demo-100/questions/?verified_only=1&owner=someone&numbers=1")
        self.assertNotIn(61, ignored.json()["numbers"])

    def test_the_worker_reads_the_fingerprint_of_its_record(self):
        key = self.key_of(exports.variants_for(catalog.get_exam("demo-100"))[0])
        options = exports.normalize({})
        self.mark_ready(key, options)
        self.logout()
        headers = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
        body = self.client.get(f"/api/admin/exports/demo-100/{key}/fingerprint/", **headers).json()
        self.assertEqual(body["fingerprint"], fingerprints.fingerprint(catalog.get_exam("demo-100"), options))
        self.assertEqual(
            self.client.get("/api/admin/exports/demo-100/0000000000000000/fingerprint/", **headers).status_code, 404
        )
        self.login(self.user)
        self.assertEqual(self.client.get(f"/api/admin/exports/demo-100/{key}/fingerprint/").status_code, 403)

    def test_the_ready_made_list_does_not_contain_unverified_pdfs_and_the_weekly_job_skips_them(self):
        self.assertEqual(
            {
                variant["options"]["unverified"]
                for variant in self.client.get("/api/exams/demo-100/exports/").json()["variants"]
            },
            {False},
        )
        self.login(self.admin)
        self.client.post("/api/admin/exports/refresh/", {"mode": "all"}, content_type="application/json")
        self.assertEqual({message["options"]["unverified"] for message in queued_messages()}, {False})

    def test_a_failed_pdf_reports_why_and_other_states_report_nothing(self):
        exam = catalog.get_exam("demo-100")
        variant = exports.variants_for(exam)[0]
        options, key = exports.normalize(variant["options"]), self.key_of(variant)
        export_store.save_export(
            ExportRecord(
                exam="demo-100", key=key, options=options, status="failed", error="! Undefined control sequence. l.12"
            )
        )
        self.login(self.admin)
        failed = next(
            item for item in self.client.get("/api/exams/demo-100/exports/").json()["variants"] if item["key"] == key
        )
        self.assertEqual((failed["state"], failed["error"]), ("failed", "! Undefined control sequence. l.12"))
        self.assertEqual(
            {
                item["error"]
                for item in self.client.get("/api/exams/demo-100/exports/").json()["variants"]
                if item["key"] != key
            },
            {""},
        )
        overview = self.client.get("/api/admin/exports/").json()[0]["variants"]
        self.assertEqual(
            [item["error"] for item in overview if item["key"] == key], ["! Undefined control sequence. l.12"]
        )

    def test_file_names_say_what_the_pdf_contains(self):
        self.assertEqual(exports.file_label(exports.normalize({})), "questions")
        self.assertEqual(
            exports.file_label(exports.normalize({"solutions": True, "case_studies": "inline"})), "explained-cs-inline"
        )
        self.assertEqual(exports.file_label(exports.normalize({"unverified": True})), "questions-unverified")

    def test_only_admins_can_refresh_and_a_refresh_queues_every_variant(self):
        self.assertEqual(self.client.post("/api/exams/demo-100/exports/refresh/").status_code, 403)
        self.login(self.admin)
        self.mark_ready(self.standard_keys()["questions"], exports.normalize({}))
        response = self.client.post("/api/exams/demo-100/exports/refresh/")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(queued_messages()), 6)

    def test_admin_overview_and_outdated_refresh(self):
        self.login(self.admin)
        key = self.standard_keys()["questions"]
        self.mark_ready(key, exports.normalize({}))
        overview = self.client.get("/api/admin/exports/").json()
        self.assertEqual(sorted(variant["state"] for variant in overview[0]["variants"]), ["missing"] * 5 + ["ready"])
        queued = self.client.post(
            "/api/admin/exports/refresh/", {"mode": "outdated"}, content_type="application/json"
        ).json()["queued"]
        self.assertEqual(queued, 5)
        again = self.client.post(
            "/api/admin/exports/refresh/", {"mode": "outdated"}, content_type="application/json"
        ).json()["queued"]
        self.assertEqual(again, 0)

    def test_the_weekly_job_can_rebuild_everything(self):
        self.logout()
        headers = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
        queued = self.client.post(
            "/api/admin/exports/refresh/", {"mode": "all"}, content_type="application/json", **headers
        ).json()["queued"]
        self.assertEqual(queued, 6)

    def test_every_content_change_marks_the_pdfs_outdated(self):
        self.login(self.admin)
        options = exports.normalize({})
        key = exports.key_of(options)

        def state():
            return next(
                variant["state"]
                for variant in self.client.get("/api/exams/demo-100/exports/").json()["variants"]
                if variant["key"] == key
            )

        self.change_question("demo-100", 3, status="Unverified")
        for action in (
            lambda: self.client.post("/api/questions/demo-100.3/verify/"),
            lambda: self.change_question("demo-100", 1, stem="Reworded"),
            lambda: self.add_question("demo-100", 99),
            lambda: self.client.delete("/api/questions/demo-100.99/"),
        ):
            self.mark_ready(key, options)
            self.assertEqual(state(), "ready")
            action()
            self.assertEqual(state(), "outdated")

    def test_service_token_reads_everything_and_may_only_request_outdated_exports(self):
        self.logout()
        headers = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
        self.assertEqual(self.client.get("/api/exams/demo-100/", **headers).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/exports/", **headers).status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/admin/exports/refresh/", {"mode": "outdated"}, content_type="application/json", **headers
            ).status_code,
            202,
        )
        for method, url in [
            ("patch", "/api/exams/demo-100/"),
            ("delete", "/api/exams/demo-100/"),
            ("post", "/api/exams/demo-100/exports/refresh/"),
        ]:
            self.assertEqual(
                getattr(self.client, method)(url, {}, content_type="application/json", **headers).status_code, 403, url
            )
        self.assertEqual(self.client.get("/api/exams/demo-100/", HTTP_AUTHORIZATION="Bearer wrong").status_code, 403)
        self.assertEqual(self.client.get("/api/exams/demo-100/").status_code, 403)

    def test_deleting_an_exam_removes_its_exports(self):
        key = self.standard_keys()["questions"]
        self.mark_ready(key, exports.normalize({}))
        lifecycle.delete_exam("demo-100")
        self.assertIsNone(files.size_of("exports", export_store.pdf_name("microsoft", "demo-100", key)))
        self.assertIsNone(export_store.get_export("demo-100", key))
