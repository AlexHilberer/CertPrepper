from unittest import mock

from django.test import SimpleTestCase

from exams.store import catalog, memo
from exams.store.records import Exam, Provider
from exams.tests.support import StorageTestCase


class TtlCacheTests(SimpleTestCase):
    def setUp(self):
        self.time = 0.0
        self.cache = memo.TtlCache(list, now=lambda: self.time)
        self.loads = 0
        self.addCleanup(memo.clear_all)

    def load(self):
        self.loads += 1
        return [self.loads]

    def test_a_second_read_inside_the_lifetime_does_not_load(self):
        with memo.ttl_of(30):
            self.cache.get_or_load("k", self.load)
            self.cache.get_or_load("k", self.load)
        self.assertEqual(self.loads, 1)

    def test_it_loads_again_after_the_lifetime_or_a_clear(self):
        with memo.ttl_of(30):
            self.cache.get_or_load("k", self.load)
            self.time = 31
            self.assertEqual(self.cache.get_or_load("k", self.load), [2])
            self.cache.clear("k")
            self.assertEqual(self.cache.get_or_load("k", self.load), [3])

    def test_a_lifetime_of_zero_turns_it_off(self):
        with memo.ttl_of(0):
            self.cache.get_or_load("k", self.load)
            self.cache.get_or_load("k", self.load)
        self.assertEqual(self.loads, 2)

    def test_callers_get_copies(self):
        with memo.ttl_of(30):
            self.cache.get_or_load("k", self.load).append("changed")
            self.assertEqual(self.cache.get_or_load("k", self.load), [1])


class CatalogCacheTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        catalog.save_provider(Provider(slug="p1", name="One"))
        catalog.save_exam(Exam(provider="p1", slug="e1", code="E1", title="First"))
        self.addCleanup(memo.clear_all)

    def test_the_catalog_is_listed_once_until_something_writes(self):
        with memo.ttl_of(30):
            catalog.list_exams()
            catalog.list_providers()
            with mock.patch("exams.store.catalog.list_records", side_effect=AssertionError("read again")):
                self.assertEqual([exam.slug for exam in catalog.list_exams(provider="p1")], ["e1"])
                self.assertEqual([provider.slug for provider in catalog.list_providers()], ["p1"])

    def test_a_write_in_this_process_shows_at_once(self):
        with memo.ttl_of(30):
            catalog.list_exams()
            catalog.update_exam("e1", lambda exam: setattr(exam, "title", "Renamed"))
            self.assertEqual(catalog.list_exams()[0].title, "Renamed")
            catalog.save_exam(Exam(provider="p1", slug="e2", code="E2", title="Second"))
            self.assertEqual(len(catalog.list_exams()), 2)
            catalog.remove_exam("e2")
            self.assertEqual(len(catalog.list_exams()), 1)

    def test_a_changed_copy_does_not_change_the_catalog(self):
        with memo.ttl_of(30):
            catalog.list_exams()[0].areas.append({"id": 9})
            self.assertEqual(catalog.list_exams()[0].areas, [])


class QuestionRowsCacheTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.addCleanup(memo.clear_all)

    def test_a_cached_scan_queries_once_and_sees_the_processs_own_writes(self):
        from exams.store import questions

        with memo.ttl_of(30):
            first = questions.scan("demo-100", cached=True)
            with mock.patch("exams.store.questions.table", side_effect=AssertionError("queried again")):
                self.assertEqual(questions.scan("demo-100", cached=True), first)
                self.assertEqual(questions.scan("demo-100", cached=True, retired="show"), first)
            question = questions.get_question("demo-100", first[0]["number"])
            question.retired = True
            questions.save_question(question)
            self.assertNotIn(first[0]["number"], [row["number"] for row in questions.scan("demo-100", cached=True)])
            questions.delete_question("demo-100", first[1]["number"])
            self.assertNotIn(first[1]["number"], [row["number"] for row in questions.scan("demo-100", cached=True)])

    def test_a_plain_scan_never_uses_the_copy(self):
        from exams.store import questions

        with memo.ttl_of(30):
            questions.scan("demo-100", cached=True)
            with mock.patch("exams.store.questions.table", side_effect=AssertionError("queried")):
                with self.assertRaises(AssertionError):
                    questions.scan("demo-100")
