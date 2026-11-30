from django.test import override_settings

from exams.imports.jobs import commit, processing
from exams.imports.jobs.areas import merged_areas
from exams.store import catalog, files, imports, questions
from exams.tests.support import AREAS, StorageTestCase, choice_question, document_zip

NEW_AREA = "Secure applications"


class MergedAreasTests(StorageTestCase):
    def test_the_files_names_win_and_ids_of_known_names_are_kept(self):
        existing = [{"id": 1, "name": "One"}, {"id": 5, "name": "Two"}]
        merged = merged_areas(existing, ["two", "Three", "One"])
        self.assertEqual(
            merged,
            [
                {"id": 5, "name": "two", "position": 1},
                {"id": 6, "name": "Three", "position": 2},
                {"id": 1, "name": "One", "position": 3},
            ],
        )


@override_settings(FOUNDRY_ENDPOINT="fake")
class ReplaceWithNewAreasTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=AREAS)
        self.add_question("dp-700", 1)
        self.make_user("boss", "admin")
        doc = {
            "format": "certprepper-questions/v2",
            "areas": [AREAS[0], NEW_AREA],
            "questions": [choice_question(1, AREAS[0]), choice_question(2, NEW_AREA)],
        }
        imports.create_job(
            imports.ImportJob(
                id="j1",
                user="boss",
                kind="zip",
                exam="dp-700",
                mode="replace",
                status="processing",
                stage=processing.WAITING,
            )
        )
        files.put("imports", processing.source_name("j1"), document_zip(doc), "application/zip")
        processing.process_document("j1")

    def test_questions_of_an_area_the_exam_does_not_have_yet_are_valid_in_a_replace_load(self):
        items = [imports.fetch_items("j1", [i])[i] for i in range(2)]
        self.assertEqual([item.errors for item in items], [{}, {}])
        self.assertEqual(imports.get_job("j1").replace_areas, [AREAS[0], NEW_AREA])

    def test_the_commit_gives_the_exam_the_files_areas(self):
        for row in imports.scan_items("j1"):
            imports.update_item("j1", row["index"], lambda item: setattr(item, "decision", "accepted"))
        commit.commit("j1", self.make_user("boss2", "admin"))
        exam = catalog.get_exam("dp-700")
        self.assertEqual([area["name"] for area in exam.areas], [AREAS[0], NEW_AREA])
        self.assertEqual(len(questions.scan("dp-700")), 2)
        self.assertEqual(
            sorted(row["area_id"] for row in questions.scan("dp-700")), sorted(a["id"] for a in exam.areas)
        )


@override_settings(FOUNDRY_ENDPOINT="fake")
class ReplaceThatAddsNothingTests(StorageTestCase):
    def test_an_emptied_exam_gets_fresh_counts_and_a_new_version_when_every_candidate_is_sent_back(self):
        self.add_exam("dp-700", areas=AREAS)
        self.add_question("dp-700", 1)
        self.make_user("boss", "admin")
        imports.create_job(
            imports.ImportJob(
                id="j2",
                user="boss",
                kind="zip",
                exam="dp-700",
                mode="replace",
                status="review",
                stage=processing.WAITING,
            )
        )
        imports.save_items(
            [imports.ImportItem(job="j2", index=0, data={"type": "choice", "text": ""}, decision="accepted")]
        )
        before = catalog.get_exam("dp-700").version
        commit.commit("j2", self.make_user("boss2", "admin"))
        exam = catalog.get_exam("dp-700")
        self.assertEqual((exam.counts["questions"], len(questions.scan("dp-700"))), (0, 0))
        self.assertNotEqual(exam.version, before)
