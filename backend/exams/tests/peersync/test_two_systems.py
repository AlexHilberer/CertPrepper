import json
import tempfile
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from unittest import mock
from uuid import uuid4

from django.core.management import call_command
from django.test import override_settings

from exams.store import catalog, exports, files, questions, syncstate
from exams.store import flags as flag_store
from exams.store.clients import create_storage
from exams.store.records import ExportRecord, Question
from exams.tests.support import PNG, StorageTestCase, delete_storage


def run(*args):
    out = StringIO()
    call_command("peer_sync", *args, stdout=out)
    return out.getvalue()


class TwoSystemsTests(StorageTestCase):
    """Two systems are two storage prefixes in one process; the folder in between is what the job shares."""

    def setUp(self):
        super().setUp()
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.work, ignore_errors=True))
        self.peer_prefix = f"p{uuid4().hex[:10]}"
        with self.peer():
            create_storage()
            self.import_fixtures()
            self.addCleanup(self.drop_peer)

    @contextmanager
    def peer(self):
        with override_settings(STORAGE_PREFIX=self.peer_prefix):
            yield

    def drop_peer(self):
        with self.peer():
            delete_storage()

    def export(self, side):
        folder = self.work / side
        run("export", str(folder))
        return folder

    def sync(self):
        local, peer_folder = self.export("local"), None
        with self.peer():
            peer_folder = self.export("peer")
        run("plan", str(local), str(peer_folder), str(self.work))
        plan = self.work / "plan.json"
        run("pack", str(plan), "local", str(local), str(self.work / "pictures"))
        with self.peer():
            run("pack", str(plan), "peer", str(peer_folder), str(self.work / "pictures"))
        run("apply", str(plan), "local", str(local), str(self.work / "pictures"))
        with self.peer():
            run("apply", str(plan), "peer", str(peer_folder), str(self.work / "pictures"))
        run("commit", str(plan))
        return json.loads(plan.read_text())

    def add_question(self, number, stem, **changes):
        questions.save_question(
            Question(
                exam="demo-100",
                number=number,
                type="multiple_choice",
                stem=stem,
                payload={"choices": ["A", "B"], "answers": ["A"]},
                **changes,
            )
        )

    def test_both_banks_end_up_with_every_question_and_the_next_run_has_nothing_to_do(self):
        self.import_fixtures()
        self.sync()
        self.add_question(50, "Only on the local system")
        with self.peer():
            self.add_question(50, "Only on the peer system")
            self.add_question(51, "Another peer question")
        self.sync()
        texts = {}
        for side in ("local", "peer"):
            context = self.peer() if side == "peer" else override_settings()
            with context:
                rows = questions.scan("demo-100", include_deleted=True, retired="show")
                found = questions.fetch_exam("demo-100", [row["number"] for row in rows])
                texts[side] = sorted(question.stem for question in found.values())
        self.assertEqual(texts["local"], texts["peer"])
        self.assertIn("Only on the peer system", texts["local"])
        again = self.sync()
        self.assertEqual([op for ops in again["ops"].values() for op in ops], [])

    def test_a_conflicting_edit_keeps_the_newest_and_opens_a_review_entry_on_the_loser(self):
        self.import_fixtures()
        self.sync()
        mine = questions.get_question("demo-100", 1)
        mine.explanation, mine.updated_at = "Local explanation", "2026-05-01T00:00:00+00:00"
        questions.save_question(mine)
        with self.peer():
            theirs = questions.get_question("demo-100", 1)
            theirs.explanation, theirs.updated_at = "Peer explanation", "2026-06-01T00:00:00+00:00"
            questions.save_question(theirs)
        self.sync()
        self.assertEqual(questions.get_question("demo-100", 1).explanation, "Peer explanation")
        (flag,) = flag_store.list_open("demo-100", 1)
        self.assertEqual((flag.kind, flag.proposal["fields"]["explanation"]), ("sync_conflict", "Local explanation"))
        self.assertEqual(syncstate.pairs_of("demo-100")[1].peer, 1)

    def test_a_picture_travels_with_its_question_under_a_new_name(self):
        self.import_fixtures()
        self.sync()
        files.put("uploads", "questions/local-name.png", PNG, "image/png")
        self.add_question(60, "Look ![x](/api/uploads/questions/local-name.png) here")
        self.sync()
        with self.peer():
            stem = questions.get_question("demo-100", 60).stem
            name = stem.split("/api/uploads/")[1].split(")")[0]
            self.assertNotEqual(name, "questions/local-name.png")
            self.assertEqual(files.get("uploads", name), PNG)

    def test_a_copy_very_close_to_an_existing_question_is_skipped(self):
        self.import_fixtures()
        self.sync()
        self.add_question(70, "Which service stores objects in the cloud?")
        with (
            mock.patch("exams.peersync.apply.is_enabled", return_value=True),
            mock.patch("exams.peersync.apply.embeddings.search", return_value=[(0.95, 1)]),
        ):
            self.sync()
        with self.peer():
            self.assertIsNone(questions.get_question("demo-100", 70))

    def test_a_question_deleted_on_one_system_is_deleted_on_the_other(self):
        self.import_fixtures()
        self.add_question(80, "Will be deleted")
        self.sync()
        with self.peer():
            self.assertIsNotNone(questions.get_question("demo-100", 80))
        questions.delete_question("demo-100", 80)
        self.sync()
        with self.peer():
            self.assertIsNone(questions.get_question("demo-100", 80))
        self.assertIsNone(questions.get_question("demo-100", 80))

    def test_changed_settings_of_an_exam_and_a_provider_reach_the_other_system(self):
        self.import_fixtures()
        self.sync()
        catalog.update_exam("demo-100", lambda exam: setattr(exam, "description", "Edited here"))
        provider = catalog.get_provider("microsoft")
        provider.website_url = "https://example.org"
        catalog.save_provider(provider)
        self.sync()
        with self.peer():
            self.assertEqual(catalog.get_exam("demo-100").description, "Edited here")
            self.assertEqual(catalog.get_provider("microsoft").website_url, "https://example.org")
        self.assertEqual(self.sync()["report"].get("exam_settings_peer", 0), 0)

    def test_areas_and_a_provider_logo_reach_the_other_system(self):
        self.import_fixtures()
        self.sync()
        catalog.update_exam(
            "demo-100",
            lambda exam: setattr(
                exam, "areas", [{"id": a["id"], "name": a["name"] + " new", "position": 9} for a in exam.areas]
            ),
        )
        files.put("uploads", "providers/logo.png", PNG, "image/png")
        provider = catalog.get_provider("microsoft")
        provider.logo = "providers/logo.png"
        catalog.save_provider(provider)
        self.sync()
        names = [a["name"] for a in catalog.get_exam("demo-100").areas]
        with self.peer():
            self.assertEqual([a["name"] for a in catalog.get_exam("demo-100").areas], names)
            logo = catalog.get_provider("microsoft").logo
            self.assertEqual(files.get("uploads", logo), PNG)
        self.assertEqual([op for ops in self.sync()["ops"].values() for op in ops], [])

    def add_pdf(self, key, data, at):
        exam = catalog.get_exam("demo-100")
        files.put("exports", exports.pdf_name(exam.provider, "demo-100", key), data, "application/pdf")
        exports.save_export(
            ExportRecord(
                exam="demo-100",
                key=key,
                options={},
                status="ready",
                source_version="v",
                generated_at=at,
                size=len(data),
            )
        )

    def pdf_of(self, key):
        exam = catalog.get_exam("demo-100")
        return files.get("exports", exports.pdf_name(exam.provider, "demo-100", key))

    def test_pdfs_are_copied_and_the_newer_version_of_one_both_have_wins(self):
        self.import_fixtures()
        self.sync()
        self.add_pdf("a" * 16, b"%PDF local only", "2026-12-01T10:00:00+00:00")
        self.add_pdf("b" * 16, b"%PDF old local", "2026-12-01T10:00:00+00:00")
        with self.peer():
            self.add_pdf("b" * 16, b"%PDF new peer", "2026-12-20T10:00:00+00:00")
            self.add_pdf("c" * 16, b"%PDF peer only", "2026-12-02T10:00:00+00:00")
        report = self.sync()["report"]
        self.assertEqual((report["pdfs_copied_peer"], report["pdfs_copied_local"], report["pdfs_updated_local"]), (1, 1, 1))
        for context in (override_settings(), self.peer()):
            with context:
                self.assertEqual(self.pdf_of("a" * 16), b"%PDF local only")
                self.assertEqual(self.pdf_of("b" * 16), b"%PDF new peer")
                self.assertEqual(self.pdf_of("c" * 16), b"%PDF peer only")
                self.assertEqual(exports.get_export("demo-100", "b" * 16).generated_at, "2026-12-20T10:00:00+00:00")
        again = self.sync()
        self.assertEqual([op for ops in again["ops"].values() for op in ops], [])
