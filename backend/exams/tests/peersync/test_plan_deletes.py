from django.test import SimpleTestCase

from exams.peersync.plan import plan_sync
from exams.tests.peersync.builders import EXAM, agreed, question, snapshot

Q1, Q2 = question(1, "Q one"), question(2, "Q two")
STATE = {"ex-1": {1: agreed(1, 1, Q1["hash"]), 2: agreed(2, 2, Q2["hash"])}}


def ops(plan, side, name):
    return [op for op in plan["ops"][side] if op["op"] == name]


class DeleteTests(SimpleTestCase):
    def test_a_question_removed_on_one_side_is_removed_on_the_other(self):
        plan = plan_sync(snapshot([Q1]), snapshot([Q1, Q2]), STATE)
        self.assertEqual(ops(plan, "peer", "delete"), [{"op": "delete", "exam": "ex-1", "number": 2}])
        self.assertEqual(ops(plan, "local", "question"), [])
        self.assertEqual([pair["local"] for pair in plan["state"]["ex-1"]], [1])

    def test_it_works_the_other_way_round(self):
        plan = plan_sync(snapshot([Q1, Q2]), snapshot([Q2]), STATE)
        self.assertEqual(ops(plan, "local", "delete"), [{"op": "delete", "exam": "ex-1", "number": 1}])

    def test_the_peer_number_is_used_when_the_numbers_differ(self):
        state = {"ex-1": {2: agreed(2, 9, Q2["hash"])}}
        plan = plan_sync(snapshot([]), snapshot([question(9, "Q two")]), state)
        self.assertEqual(ops(plan, "peer", "delete")[0]["number"], 9)

    def test_an_edit_beats_a_deletion_and_comes_back(self):
        edited = question(2, "Q two", at="2026-03-01T00:00:00", explanation="Changed")
        plan = plan_sync(snapshot([Q1]), snapshot([Q1, edited]), STATE)
        self.assertEqual(ops(plan, "peer", "delete"), [])
        self.assertEqual([op["mode"] for op in ops(plan, "local", "question")], ["create"])

    def test_a_second_plan_after_a_deletion_is_empty(self):
        first = plan_sync(snapshot([Q1]), snapshot([Q1, Q2]), STATE)
        state = {
            "ex-1": {
                p["local"]: {"peer": p["peer"], "local_hash": p["local_hash"], "peer_hash": p["peer_hash"]}
                for p in first["state"]["ex-1"]
            }
        }
        again = plan_sync(snapshot([Q1]), snapshot([Q1]), state)
        self.assertEqual(again["ops"], {"local": [], "peer": []})

    def test_an_exam_removed_on_one_side_is_removed_on_the_other(self):
        plan = plan_sync(snapshot([], exams=[]), snapshot([Q1, Q2]), STATE)
        self.assertEqual(ops(plan, "peer", "delete_exam"), [{"op": "delete_exam", "slug": "ex-1"}])
        self.assertEqual((plan["report"]["deleted_peer"], plan["state"]["ex-1"]), (2, []))

    def test_an_exam_that_changed_since_the_sync_is_copied_back_instead(self):
        extra = question(3, "Q three")
        plan = plan_sync(snapshot([], exams=[]), snapshot([Q1, Q2, extra]), STATE)
        self.assertEqual(ops(plan, "peer", "delete_exam"), [])
        self.assertEqual([op["op"] for op in plan["ops"]["local"]][:1], ["exam"])

    def test_an_exam_the_last_sync_never_knew_is_copied(self):
        plan = plan_sync(snapshot([], exams=[]), snapshot([Q1]), {})
        self.assertEqual(ops(plan, "peer", "delete_exam"), [])
        self.assertEqual(len(ops(plan, "local", "exam")), 1)
        self.assertEqual(EXAM["slug"], "ex-1")
