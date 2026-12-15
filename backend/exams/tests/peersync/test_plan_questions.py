from django.test import SimpleTestCase

from exams.peersync.plan import plan_sync
from exams.tests.peersync.builders import EXAM, agreed, question, snapshot


def kinds(plan, side):
    return [(op["op"], op.get("mode"), op.get("number")) for op in plan["ops"][side]]


class PairQuestionTests(SimpleTestCase):
    def test_the_same_number_and_text_is_one_question(self):
        plan = plan_sync(snapshot([question(1, "Q one")]), snapshot([question(1, "Q one")]), {})
        self.assertEqual((plan["ops"], plan["report"]), ({"local": [], "peer": []}, {"same": 1}))
        self.assertEqual(plan["state"]["ex-1"][0]["peer"], 1)

    def test_the_same_text_under_another_number_is_paired_not_copied(self):
        plan = plan_sync(snapshot([question(5, "Q one")]), snapshot([question(2, "Q one")]), {})
        self.assertEqual(plan["ops"], {"local": [], "peer": []})
        self.assertEqual((plan["state"]["ex-1"][0]["local"], plan["state"]["ex-1"][0]["peer"]), (5, 2))

    def test_a_question_only_one_side_has_is_copied_and_takes_a_free_number(self):
        local = snapshot([question(1, "Q one"), question(2, "Q two")])
        peer = snapshot([question(1, "Q one"), question(2, "Another question")])
        plan = plan_sync(local, peer, {"ex-1": {1: agreed(1, 1, question(1, "Q one")["hash"])}})
        self.assertEqual(kinds(plan, "peer"), [("question", "create", 3)])
        self.assertEqual(kinds(plan, "local"), [("question", "create", 3)])
        pairs = {(p["local"], p["peer"]) for p in plan["state"]["ex-1"]}
        self.assertEqual(pairs, {(1, 1), (2, 3), (3, 2)})

    def test_a_first_sync_keeps_both_versions_of_the_same_number(self):
        local, peer = snapshot([question(1, "Q one", answer="A")]), snapshot([question(1, "Q one", answer="B")])
        plan = plan_sync(local, peer, {})
        self.assertEqual((plan["ops"], plan["report"]), ({"local": [], "peer": []}, {"differs_no_base": 1}))
        pair = plan["state"]["ex-1"][0]
        self.assertNotEqual(pair["local_hash"], pair["peer_hash"])

    def test_the_same_number_with_other_content_after_a_sync_is_two_questions(self):
        old = question(1, "Q one")
        state = {"ex-1": {1: agreed(1, 1, old["hash"])}}
        local = snapshot([old, question(2, "Local news")])
        peer = snapshot([old, question(2, "Peer news")])
        plan = plan_sync(local, peer, state)
        self.assertEqual(kinds(plan, "peer"), [("question", "create", 3)])
        self.assertEqual(kinds(plan, "local"), [("question", "create", 3)])

    def test_an_edit_on_one_side_travels_to_the_other(self):
        old = question(1, "Q one")
        edited = question(1, "Q one", at="2026-03-01T00:00:00", explanation="More text")
        state = {"ex-1": {1: agreed(1, 1, old["hash"])}}
        plan = plan_sync(snapshot([edited]), snapshot([old]), state)
        self.assertEqual(kinds(plan, "peer"), [("question", "update", 1)])
        self.assertEqual(plan["ops"]["peer"][0]["row"]["fields"]["explanation"], "More text")
        back = plan_sync(snapshot([old]), snapshot([edited]), state)
        self.assertEqual(kinds(back, "local"), [("question", "update", 1)])

    def test_a_retirement_and_a_soft_delete_travel_like_edits(self):
        old = question(1, "Q one")
        gone = question(1, "Q one", at="2026-03-01T00:00:00", deleted_at="2026-03-01T00:00:00", retired=True)
        plan = plan_sync(snapshot([gone]), snapshot([old]), {"ex-1": {1: agreed(1, 1, old["hash"])}})
        fields = plan["ops"]["peer"][0]["row"]["fields"]
        self.assertEqual((fields["deleted_at"], fields["retired"]), ("2026-03-01T00:00:00", True))

    def test_an_edit_on_both_sides_keeps_the_newest_and_files_the_older_as_a_conflict(self):
        old = question(1, "Q one")
        mine = question(1, "Q one", at="2026-03-01T00:00:00", explanation="Mine")
        theirs = question(1, "Q one", at="2026-04-01T00:00:00", explanation="Theirs")
        plan = plan_sync(snapshot([mine]), snapshot([theirs]), {"ex-1": {1: agreed(1, 1, old["hash"])}})
        self.assertEqual([op["op"] for op in plan["ops"]["local"]], ["conflict", "question"])
        self.assertEqual(plan["ops"]["local"][0]["fields"]["explanation"], "Mine")
        self.assertEqual(plan["ops"]["local"][1]["row"]["fields"]["explanation"], "Theirs")
        self.assertEqual(plan["ops"]["peer"], [])
        self.assertEqual(plan["report"]["conflicts_local"], 1)

    def test_a_similar_but_different_question_is_never_paired(self):
        a = question(1, "Your network contains an AD DS domain. You need to add a server.")
        b = question(2, "Your network contains an AD DS domain. You need to remove a server.")
        plan = plan_sync(snapshot([a]), snapshot([b]), {"ex-1": {7: agreed(7, 7, "x")}})
        self.assertEqual(len(plan["ops"]["local"]) + len(plan["ops"]["peer"]), 2)

    def test_a_second_run_on_the_agreed_state_does_nothing(self):
        local = snapshot([question(1, "Q one"), question(2, "Q two")])
        peer = snapshot([question(1, "Q one"), question(3, "Q three")])
        first = plan_sync(local, peer, {})
        state = {
            "ex-1": {
                p["local"]: {"peer": p["peer"], "local_hash": p["local_hash"], "peer_hash": p["peer_hash"]}
                for p in first["state"]["ex-1"]
            }
        }
        local2 = snapshot([question(1, "Q one"), question(2, "Q two"), question(3, "Q three")])
        peer2 = snapshot([question(1, "Q one"), question(2, "Q two"), question(3, "Q three")])
        second = plan_sync(local2, peer2, state)
        self.assertEqual(second["ops"], {"local": [], "peer": []})

    def test_a_new_exam_comes_with_its_provider_and_areas(self):
        other_exam = {**EXAM, "slug": "ex-2", "code": "EX-2"}
        peer = snapshot([question(1, "Q", exam="ex-2")], exams=[other_exam], providers=[{"slug": "zed", "name": "Zed"}])
        plan = plan_sync(snapshot(), peer, {})
        self.assertEqual([op["op"] for op in plan["ops"]["local"]], ["provider", "exam"])

    def test_a_missing_area_is_added_to_the_other_exam(self):
        wide = {**EXAM, "areas": [{"id": 1, "name": "Storage"}, {"id": 2, "name": "Network"}]}
        plan = plan_sync(snapshot(), snapshot(exams=[wide]), {})
        self.assertEqual(plan["ops"]["local"], [{"op": "areas", "exam": "ex-1", "names": ["Network"]}])
