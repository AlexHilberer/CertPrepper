from django.test import SimpleTestCase

from exams.peersync.plan import plan_sync
from exams.tests.peersync.builders import snapshot


def pdf(key, at, exam="ex-1"):
    record = {"options": {"solutions": True}, "source_version": "v", "requested_at": at, "generated_at": at, "size": 5}
    return {"exam": exam, "key": key, "provider": "acme", "generated_at": at, "record": record}


def plan_of(local, peer):
    return plan_sync(snapshot(exports=local), snapshot(exports=peer), {})


class PdfPlanTests(SimpleTestCase):
    def test_a_pdf_only_one_side_has_is_copied_to_the_other(self):
        plan = plan_of([pdf("a" * 16, "2026-12-01T10:00:00Z")], [])
        self.assertEqual([(op["op"], op["key"]) for op in plan["ops"]["peer"]], [("pdf", "a" * 16)])
        self.assertEqual((plan["ops"]["local"], plan["pdfs"]), ([], {"local": [["ex-1", "a" * 16]], "peer": []}))
        self.assertEqual(plan["report"]["pdfs_copied_peer"], 1)

    def test_the_newer_of_two_pdfs_replaces_the_older(self):
        plan = plan_of([pdf("b" * 16, "2026-12-01T10:00:00Z")], [pdf("b" * 16, "2026-12-20T10:00:00+00:00")])
        self.assertEqual([op["op"] for op in plan["ops"]["local"]], ["pdf"])
        self.assertEqual(plan["ops"]["peer"], [])
        self.assertEqual(plan["pdfs"]["peer"], [["ex-1", "b" * 16]])
        self.assertEqual(plan["report"]["pdfs_updated_local"], 1)

    def test_two_pdfs_built_at_the_same_moment_are_left_alone(self):
        plan = plan_of([pdf("c" * 16, "2026-12-01T10:00:00Z")], [pdf("c" * 16, "2026-12-01T10:00:00+00:00")])
        self.assertEqual((plan["ops"], plan["report"]), ({"local": [], "peer": []}, {"pdfs_same": 1}))

    def test_a_pdf_of_an_exam_the_other_side_lacks_is_not_planned(self):
        plan = plan_sync(snapshot(exports=[pdf("d" * 16, "2026-12-01T10:00:00Z", exam="other")]), snapshot(), {})
        self.assertEqual(plan["ops"], {"local": [], "peer": []})
