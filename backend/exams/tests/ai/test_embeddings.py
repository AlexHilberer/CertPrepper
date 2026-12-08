from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from exams.ai import embeddings
from exams.ai.foundry import EmbeddingBudgetExhausted, EmbeddingUnavailable
from exams.ai.similarity_text import similarity_text, stem_text, text_hash
from exams.store import embeddings as store
from exams.store import imports, lifecycle, questions
from exams.store.clients import queue
from exams.store.records import full_payload
from exams.tests.support import StorageTestCase

STEM = "Which Azure service stores unstructured data such as images and backups in the cloud"
OTHER = "How many virtual machines can be placed inside one availability set at most"
PAYLOAD = {
    "choices": [{"label": "A", "text": "Blob storage"}, {"label": "B", "text": "Queue storage"}],
    "answers": ["A"],
}
SUBMISSION = {
    "type": "multiple_choice",
    "area_id": 0,
    "stem": STEM,
    "explanation": "",
    "answer_text": "",
    "payload": PAYLOAD,
}


def convert_question(number, stem):
    question = questions.get_question("demo-100", number)
    question.type, question.stem, question.payload = "multiple_choice", stem, full_payload(PAYLOAD)
    questions.save_question(question)
    embeddings.refresh_question(question)


def digest(question):
    return embeddings.digest_of(question)


@override_settings(FOUNDRY_ENDPOINT="fake")
class EmbeddingStoreTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("demo", areas=["One"])
        self.add_exam("other")

    def add(self, number, stem=STEM, exam="demo", **fields):
        return self.add_question(exam, number, type="multiple_choice", stem=stem, payload=PAYLOAD, **fields)

    def refresh(self, *numbers, exam="demo"):
        for number in numbers:
            embeddings.refresh_question(questions.get_question(exam, number))

    def search(self, stem=STEM, **kwargs):
        return embeddings.search("demo", "multiple_choice", stem, "", PAYLOAD, **kwargs)

    def test_a_refresh_stores_a_row_and_a_second_one_makes_no_call(self):
        question = self.add(1)
        with mock.patch("exams.ai.embeddings.embed_texts", wraps=embeddings.embed_texts) as embed:
            embeddings.refresh_question(question)
            embeddings.refresh_question(question)
        self.assertEqual(embed.call_count, 1)
        self.assertEqual(store.get_row("demo", 1), {"text_hash": digest(question), "model": "fake"})

    def test_search_ranks_a_near_duplicate_above_an_unrelated_question(self):
        self.add(1)
        self.add(2, OTHER)
        self.add(3, STEM + " please")
        self.refresh(1, 2, 3)
        with override_settings(SIMILARITY_THRESHOLD=0.0):
            found = self.search()
        self.assertEqual([number for _, number in found], [1, 3, 2])
        self.assertGreater(found[0][0], 0.99)

    def test_the_threshold_filters_and_at_most_eight_come_back(self):
        for number in range(1, 11):
            self.add(number)
        self.add(11, OTHER)
        self.refresh(*range(1, 12))
        self.assertEqual(len(self.search()), 8)
        with override_settings(SIMILARITY_THRESHOLD=1.1):
            self.assertEqual(self.search(), [])
        self.assertNotIn(11, [number for _, number in self.search()])

    def test_self_deleted_and_other_exams_are_excluded_and_retired_is_included(self):
        for number in (1, 2, 3, 4):
            self.add(number)
        self.add(5, exam="other")
        self.refresh(1, 2, 3, 4)
        self.refresh(5, exam="other")
        self.change_question("demo", 2, deleted_at="2026-01-01")
        self.change_question("demo", 3, retired=True)
        self.assertEqual(sorted(number for _, number in self.search(exclude_number=1)), [3, 4])

    def test_a_standalone_draft_only_meets_standalone_questions_and_a_panel_draft_only_its_own_panel(self):
        self.add(1)
        self.add(2, panel_id="panel-a", panel_kind="scenario")
        self.add(3, panel_id="panel-b", panel_kind="scenario")
        self.refresh(1, 2, 3)
        self.assertEqual([number for _, number in self.search()], [1])
        self.assertEqual([number for _, number in self.search(panel_id="panel-a")], [2])
        self.assertEqual([number for _, number in self.search(panel_id="panel-c")], [])

    def test_a_draft_with_only_a_stem_finds_a_stored_question_with_answers(self):
        self.add(1)
        self.add(2, OTHER)
        self.refresh(1, 2)
        found = embeddings.search("demo", "multiple_choice", STEM, "", {})
        self.assertEqual([number for _, number in found], [1])
        self.assertGreater(found[0][0], 0.99)

    def test_a_draft_with_other_answers_but_the_same_stem_still_matches(self):
        self.add(1)
        self.refresh(1)
        other_answers = {
            "choices": [{"label": "A", "text": "Pizza"}, {"label": "B", "text": "Pasta"}],
            "answers": ["A"],
        }
        found = embeddings.search("demo", "multiple_choice", STEM, "", other_answers)
        self.assertEqual([number for _, number in found], [1])

    def test_short_text_returns_nothing_without_a_call(self):
        with mock.patch("exams.ai.embeddings.embed_texts") as embed:
            self.assertEqual(embeddings.search("demo", "multiple_choice", "Too short", "", {}), [])
        embed.assert_not_called()

    def test_a_changed_text_whose_embedding_fails_leaves_no_stale_match(self):
        question = self.add(1)
        embeddings.refresh_question(question)
        question.stem = OTHER
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingUnavailable("down")):
            embeddings.refresh_question(question)
        self.assertIsNone(store.get_row("demo", 1))
        self.assertEqual(self.search(), [])

    def test_a_used_up_budget_leaves_no_vector_but_saving_goes_on(self):
        question = self.add(1)
        question.stem = OTHER
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingBudgetExhausted()):
            embeddings.refresh_question(question)
        self.assertIsNone(store.get_row("demo", 1))

    def test_a_failing_search_embedding_propagates(self):
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingUnavailable("down")):
            with self.assertRaises(EmbeddingUnavailable):
                self.search()

    def test_purging_a_question_and_deleting_an_exam_remove_vectors(self):
        self.add(1)
        self.add(2)
        self.add(3, exam="other")
        self.refresh(1, 2)
        self.refresh(3, exam="other")
        embeddings.remove_question("demo", 1)
        self.assertEqual(sorted(store.load_exam_vectors("demo")), [2])
        lifecycle.delete_exam("demo")
        self.assertEqual((store.load_exam_vectors("demo"), sorted(store.load_exam_vectors("other"))), ({}, [3]))

    def test_purge_through_the_trash_removes_the_row(self):
        from exams.questions import trash

        self.add(1)
        self.refresh(1)
        self.change_question("demo", 1, deleted_at="2026-01-01")
        trash.purge("question", "demo.1")
        self.assertIsNone(store.get_row("demo", 1))

    def test_embed_questions_is_idempotent_and_skips_deleted(self):
        self.add(1)
        self.add(2, OTHER)
        self.add(3, "A deleted question that nobody should embed any more")
        self.change_question("demo", 3, deleted_at="2026-01-01")
        out = StringIO()
        call_command("embed_questions", "--exam", "demo", stdout=out)
        self.assertIn("demo: 2 embedded, 0 unchanged", out.getvalue())
        self.assertEqual(sorted(store.load_exam_vectors("demo")), [1, 2])
        with mock.patch("exams.ai.embeddings.embed_texts") as embed:
            out = StringIO()
            call_command("embed_questions", stdout=out)
        embed.assert_not_called()
        self.assertIn("demo: 0 embedded, 2 unchanged", out.getvalue())
        self.assertIn("Total: 0 embedded, 2 unchanged", out.getvalue())

    def test_embed_questions_continues_after_a_failed_batch_and_exits_non_zero(self):
        self.add(1)
        self.add(2, OTHER)
        real = embeddings.embed_texts
        calls = []

        def flaky(texts):
            calls.append(texts)
            if any("unstructured" in text for text in texts):
                raise EmbeddingUnavailable("down")
            return real(texts)

        with mock.patch("exams.ai.embeddings.embed_texts", flaky):
            with self.assertRaises(CommandError):
                call_command("embed_questions", "--exam", "demo", "--batch", "1", stdout=StringIO())
        self.assertEqual(len(calls), 3)  # question 1 twice (batch, then alone), question 2 once
        self.assertEqual(sorted(store.load_exam_vectors("demo")), [2])

    def test_check_reports_current_missing_and_stale_and_changes_nothing(self):
        self.add(1)
        self.add(2, OTHER)
        self.add(3, "A third question about something completely different here")
        self.refresh(1, 2)
        self.change_question("demo", 2, stem="A changed stem about another topic entirely")
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command("embed_questions", "--check", "--exam", "demo", stdout=out)
        self.assertIn("demo: 3 questions, 1 with a current vector, 1 missing, 1 stale", out.getvalue())
        self.assertIn("Total: 3 questions, 1 with a current vector, 1 missing, 1 stale", out.getvalue())
        self.assertEqual(sorted(store.load_exam_vectors("demo")), [1, 2])
        call_command("embed_questions", "--exam", "demo", stdout=StringIO())
        out = StringIO()
        call_command("embed_questions", "--check", "--exam", "demo", stdout=out)
        self.assertIn("3 with a current vector, 0 missing, 0 stale", out.getvalue())

    def test_similar_report_lists_the_nearest_pairs(self):
        self.add(1)
        self.add(2, STEM + " please")
        self.add(3, OTHER)
        call_command("embed_questions", "--exam", "demo", stdout=StringIO())
        out = StringIO()
        call_command("similar_report", "--exam", "demo", "--top", "1", stdout=out)
        self.assertRegex(out.getvalue(), r"#1  #2")

    def test_refresh_exam_swallows_failures(self):
        self.add(1)
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingUnavailable("down")):
            self.assertEqual(embeddings.refresh_exam("demo"), {"embedded": 0, "failed": 1})

    def test_a_question_without_stem_text_still_gets_vectors_and_never_sends_an_empty_input(self):
        question = self.add(1, stem="![Exhibit](/api/uploads/questions/x.png)")
        seen = []

        def embed(texts):
            seen.extend(texts)
            return [[1.0, 0.0]] * len(texts)

        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=embed):
            embeddings.refresh_question(question)
        self.assertTrue(seen)
        self.assertTrue(all(text.strip() for text in seen))
        self.assertIsNotNone(store.get_row("demo", 1))

    def test_one_bad_question_does_not_fail_the_others_of_its_batch(self):
        for number, stem in ((1, STEM), (2, "POISON " + OTHER), (3, OTHER + " again")):
            self.add(number, stem=stem)

        def embed(texts):
            if any("poison" in text for text in texts):
                raise EmbeddingUnavailable("HTTP 400")
            return [[1.0, 0.0]] * len(texts)

        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=embed):
            self.assertEqual(embeddings.refresh_exam("demo", 3), {"embedded": 2, "failed": 1})
        self.assertEqual(sorted(store.load_exam_vectors("demo")), [1, 3])


@override_settings(FOUNDRY_ENDPOINT="")
class EveryPathEmbedsTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def assert_current(self, exam, number, model="fake"):
        question = questions.get_question(exam, number)
        self.assertEqual(store.get_row(exam, number), {"text_hash": embeddings.digest_of(question), "model": model})

    def post(self, body):
        return self.client.post(
            "/api/exams/demo-100/questions/",
            {**body, "area_id": self.area_id("Compute")},
            content_type="application/json",
        )

    def work_off_queue(self):
        """What the worker does with the queued embedding messages."""
        call_command("process_imports", "--once", stdout=StringIO())

    def test_saving_does_not_wait_for_the_model_and_the_worker_embeds_the_question_afterwards(self):
        with (
            override_settings(FOUNDRY_ENDPOINT="fake"),
            mock.patch("exams.ai.embeddings.embed_texts", wraps=embeddings.embed_texts) as embed,
        ):
            created = self.post(SUBMISSION).json()["number"]
            self.assertEqual(embed.call_count, 0)
            self.assertIsNone(store.get_row("demo-100", created))
            self.work_off_queue()
            self.assertEqual(embed.call_count, 1)
            self.assert_current("demo-100", created)

    def test_without_a_queue_the_question_is_embedded_during_the_save(self):
        with (
            override_settings(FOUNDRY_ENDPOINT="fake"),
            mock.patch("exams.ai.embeddings.queue", side_effect=RuntimeError("queue down")),
        ):
            created = self.post(SUBMISSION).json()["number"]
            self.assert_current("demo-100", created)

    def test_a_queued_embedding_for_a_question_that_is_gone_or_a_broken_message_does_nothing(self):
        with override_settings(FOUNDRY_ENDPOINT="fake"), mock.patch("exams.ai.embeddings.embed_texts") as embed:
            embeddings.refresh_queued("demo-100", 9999)
            queue(imports.EMBED_QUEUE).send('{"action": "embed"}')
            self.work_off_queue()
        embed.assert_not_called()

    def test_every_creation_and_change_path_ends_with_a_current_vector(self):
        with override_settings(FOUNDRY_ENDPOINT="fake"):
            created = self.post(SUBMISSION).json()["number"]
            self.work_off_queue()
            self.assert_current("demo-100", created)
            self.assertEqual(
                self.client.patch(
                    f"/api/questions/demo-100.{created}/",
                    {**SUBMISSION, "area_id": self.area_id("Compute"), "stem": OTHER},
                    content_type="application/json",
                ).status_code,
                200,
            )
            self.work_off_queue()
            self.assert_current("demo-100", created)
            self.assertEqual(
                store.get_row("demo-100", created)["text_hash"],
                text_hash(similarity_text("multiple_choice", OTHER, "", PAYLOAD) + "\x00" + stem_text(OTHER), "fake"),
            )
            convert_question(3, "A converted reveal question about storage accounts")
            self.assert_current("demo-100", 3)

    def test_the_importer_embeds_new_exams_and_changed_sources(self):
        with override_settings(FOUNDRY_ENDPOINT="fake"):
            self.import_fixtures(replace=True)
            numbers = [row["number"] for row in questions.scan("demo-100")]
            for number in numbers:
                self.assert_current("demo-100", number)

    def test_restoring_or_retiring_keeps_the_vector(self):
        with override_settings(FOUNDRY_ENDPOINT="fake"):
            self.import_fixtures()
            before = store.get_row("demo-100", 1)
            self.change_question("demo-100", 1, deleted_at="2026-01-01")
            self.change_question("demo-100", 1, deleted_at="", retired=True)
            self.assertEqual(store.get_row("demo-100", 1), before)

    def test_with_embeddings_off_no_path_writes_a_row_or_calls_embed_texts(self):
        with (
            mock.patch("exams.ai.foundry.embed_texts") as embed,
            mock.patch("exams.ai.embeddings.embed_texts") as embed_here,
        ):
            self.import_fixtures()
            created = self.post(SUBMISSION).json()["number"]
            self.client.patch(
                f"/api/questions/demo-100.{created}/",
                {**SUBMISSION, "area_id": self.area_id("Compute"), "stem": OTHER},
                content_type="application/json",
            )
            convert_question(3, "Converted")
        embed.assert_not_called()
        embed_here.assert_not_called()
        self.assertEqual(store.load_exam_vectors("demo-100"), {})

    def test_a_foundry_failure_never_fails_a_save_or_an_import(self):
        with (
            override_settings(FOUNDRY_ENDPOINT="https://down.example"),
            mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingUnavailable("down")),
        ):
            self.import_fixtures()
            response = self.post(SUBMISSION)
            self.assertEqual(response.status_code, 201)
            created = response.json()["number"]
            self.assertEqual(
                self.client.patch(
                    f"/api/questions/demo-100.{created}/",
                    {**SUBMISSION, "area_id": self.area_id("Compute"), "stem": OTHER},
                    content_type="application/json",
                ).status_code,
                200,
            )
            convert_question(3, "Converted again")
        self.assertEqual(store.load_exam_vectors("demo-100"), {})


@override_settings(FOUNDRY_ENDPOINT="fake", SIMILARITY_THRESHOLD=0.5)
class SimilarApiTests(StorageTestCase):
    URL = "/api/exams/demo-100/questions/similar/"

    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("tester"))
        self.first = questions.get_question("demo-100", 1)
        self.change_question(
            "demo-100", 1, stem=STEM, type="multiple_choice", payload=PAYLOAD, panel_id="", panel_kind=""
        )
        embeddings.refresh_question(questions.get_question("demo-100", 1))

    def post(self, **body):
        return self.client.post(
            self.URL,
            {"type": "multiple_choice", "stem": STEM, "payload": PAYLOAD, **body},
            content_type="application/json",
        )

    def test_a_duplicate_is_returned_as_a_question_card(self):
        body = self.post().json()
        self.assertEqual((body["enabled"], body["threshold"], body["strong_threshold"]), (True, 0.5, 0.93))
        card = body["results"][0]
        self.assertGreater(card["score"], 0.99)
        self.assertEqual((card["question"]["number"], card["question"]["stem"]), (1, STEM))
        self.assertEqual(
            set(card["question"]["payload"]),
            {
                "choices",
                "answers",
                "blanks",
                "statements",
                "columns",
                "slots",
                "items",
                "template",
                "templateMode",
                "reuse",
            },
        )
        self.assertIn("retired", card["question"])

    def test_the_panel_id_must_be_text_and_scopes_the_search(self):
        self.assertEqual(self.post(panel_id=["x"]).status_code, 400)
        self.assertEqual(self.post(panel_id="some-panel").json()["results"], [])
        self.assertEqual(len(self.post(panel_id="").json()["results"]), 1)

    def test_the_question_being_edited_can_be_excluded_and_retired_ones_show(self):
        self.assertEqual(self.post(exclude_number=1).json()["results"], [])
        self.change_question("demo-100", 1, retired=True)
        self.assertTrue(self.post().json()["results"][0]["question"]["retired"])

    @override_settings(FOUNDRY_ENDPOINT="")
    def test_without_settings_it_is_off_and_calls_nothing(self):
        with mock.patch("exams.ai.foundry.embed_texts") as embed:
            body = self.post().json()
        embed.assert_not_called()
        self.assertEqual((body["enabled"], body["results"]), (False, []))

    def test_a_foundry_failure_is_a_503(self):
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingUnavailable("down")):
            self.assertEqual(self.post().status_code, 503)

    def test_bad_bodies_are_400_and_unknown_exams_404(self):
        for body in (
            {"type": "nope"},
            {"stem": 5},
            {"stem": "x" * 20001},
            {"payload": []},
            {"exclude_number": "1"},
            {"exclude_number": True},
            {"answer_text": 3},
        ):
            self.assertEqual(self.post(**body).status_code, 400, body)
        self.assertEqual(self.client.post(self.URL, [], content_type="application/json").status_code, 400)
        self.assertEqual(
            self.client.post("/api/exams/nope/questions/similar/", {}, content_type="application/json").status_code, 404
        )

    def test_a_used_up_budget_is_a_503_that_says_so(self):
        with mock.patch("exams.ai.embeddings.embed_texts", side_effect=EmbeddingBudgetExhausted()):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        self.assertIn("continues automatically on", response.json()["detail"])

    def test_login_is_required(self):
        self.logout()
        self.assertIn(self.post().status_code, (401, 403))
