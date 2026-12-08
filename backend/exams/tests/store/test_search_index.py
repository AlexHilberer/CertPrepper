from io import StringIO
from unittest.mock import patch

from django.core.management import call_command

from exams.store import questions
from exams.store.clients import table
from exams.store.question_text import SEARCH_CHARS
from exams.store.records import STATUS_VERIFIED
from exams.tests.support import StorageTestCase


class SearchIndexTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=["Ingest"])
        self.add_exam("dp-800", areas=["Ingest"])
        _, _, self.boss = self.make_staff("dp-700")
        self.add(
            "dp-700", 1, "Which <b>Café</b> is cheapest?", {"choices": [{"text": "Archive tier", "correct": True}]}
        )
        self.add("dp-800", 1, "Name the fastest disk", {})

    def add(self, exam, number, stem, payload):
        return self.add_question(
            exam, number, area_id=1, type="multiple_choice", status=STATUS_VERIFIED, stem=stem, payload=payload
        )

    def ids(self, query):
        self.as_user(self.boss)
        return self.client.get(f"/api/questions/browse/?preset=all&q={query}").json()["all_ids"]

    def drop_column(self, exam, number):
        entity = questions.entity_of(questions.get_question(exam, number))
        del entity["search"]
        table(questions.QUESTIONS).upsert(entity)

    def test_a_save_stores_the_lowercase_text_of_stem_and_choices(self):
        text = questions.search_texts("dp-700")[("dp-700", 1)]
        self.assertEqual(text, "which café is cheapest archive tier")

    def test_a_save_refreshes_the_text(self):
        self.change_question("dp-700", 1, stem="Now about tables")
        self.assertTrue(questions.search_texts("dp-700")[("dp-700", 1)].startswith("now about tables"))

    def test_matching_ignores_case_and_markup_across_every_exam(self):
        self.assertEqual(self.ids("CAFÉ%20archive"), ["dp-700.1"])
        self.assertEqual(self.ids("fastest"), ["dp-800.1"])
        self.assertEqual(self.ids("nothing%20here"), [])

    def test_the_documents_are_not_read_when_every_row_is_indexed(self):
        with patch("exams.questions.question_views.fetch_rows", side_effect=AssertionError):
            self.assertEqual(self.ids("cheapest"), ["dp-700.1"])

    def test_rows_without_the_column_fall_back_to_the_documents(self):
        self.drop_column("dp-700", 1)
        self.assertIsNone(questions.search_texts("dp-700")[("dp-700", 1)])
        self.assertEqual(self.ids("cheapest"), ["dp-700.1"])

    def test_a_text_cut_at_the_limit_is_read_from_the_document(self):
        self.add("dp-700", 2, "word " * 1500 + "needle", {})
        self.assertEqual(len(questions.search_texts("dp-700")[("dp-700", 2)]), SEARCH_CHARS)
        self.assertEqual(self.ids("needle"), ["dp-700.2"])

    def test_the_backfill_fills_only_missing_rows_and_can_be_repeated(self):
        self.drop_column("dp-700", 1)
        out = StringIO()
        call_command("index_search", stdout=out)
        self.assertIn("Total: 1 indexed", out.getvalue())
        self.assertEqual(questions.search_texts("dp-700")[("dp-700", 1)], "which café is cheapest archive tier")
        self.assertEqual(questions.get_question("dp-700", 1).stem, "Which <b>Café</b> is cheapest?")
        out = StringIO()
        call_command("index_search", stdout=out)
        self.assertIn("Total: 0 indexed", out.getvalue())
