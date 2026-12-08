from unittest.mock import patch

from exams.store import catalog, lifecycle, questions
from exams.store.azure_tables import AzureTable
from exams.store.clients import table_name
from exams.store.records import Provider
from exams.tests.support import StorageTestCase


def rival_after_exam_read(rival):
    """Run `rival()` right after the first read of an exam row, the way a second request would."""
    real, calls = AzureTable.get, []

    def racing(table, *args, **kwargs):
        entity = real(table, *args, **kwargs)
        if table.client.table_name == table_name("exams"):
            calls.append(1)
            if len(calls) == 1:
                rival()
        return entity

    return patch.object(AzureTable, "get", racing)


class ExamRowTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        catalog.save_provider(Provider(slug="microsoft", name="Microsoft"))
        self.add_exam("az-1", areas=["Storage"])
        self.add_question("az-1", 1)
        self.login(self.make_user("boss", "admin"))

    def add_during_next_scan(self):
        """Patch the question scan so a competing writer adds question 2 (and recounts) right after it."""
        real, calls = questions.scan, []

        def racing(*args, **kwargs):
            rows = real(*args, **kwargs)
            calls.append(1)
            if len(calls) == 1:
                self.add_question("az-1", 2)
            return rows

        return patch.object(questions, "scan", racing)

    def test_a_recount_that_loses_the_race_counts_again(self):
        with self.add_during_next_scan():
            lifecycle.recount("az-1")
        self.assertEqual(catalog.get_exam("az-1").counts["questions"], 2)

    def test_an_exam_edit_keeps_the_counts_a_competing_recount_wrote(self):
        rival = lambda: self.add_question("az-1", 2)
        with rival_after_exam_read(rival):
            response = self.client.patch("/api/exams/az-1/", {"description": "New"}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        exam = catalog.get_exam("az-1")
        self.assertEqual((exam.description, exam.counts["questions"]), ("New", 2))

    def test_an_area_change_keeps_the_counts_a_competing_recount_wrote(self):
        rival = lambda: self.add_question("az-1", 2)
        with rival_after_exam_read(rival):
            response = self.client.put(
                "/api/exams/az-1/areas/", {"areas": [{"id": 1, "name": "Disks"}]}, content_type="application/json"
            )
        self.assertEqual(response.status_code, 200)
        exam = catalog.get_exam("az-1")
        self.assertEqual((exam.areas[0]["name"], exam.counts["questions"]), ("Disks", 2))
