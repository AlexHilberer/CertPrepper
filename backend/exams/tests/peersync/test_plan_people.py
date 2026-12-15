from django.test import SimpleTestCase

from exams.peersync.plan import plan_sync
from exams.tests.peersync.builders import agreed, progress, question, snapshot, user

Q1, Q2 = question(1, "Q one"), question(2, "Q two")
STATE = {"ex-1": {1: agreed(1, 1, Q1["hash"]), 2: agreed(2, 3, Q2["hash"])}}
PEER_Q2 = question(3, "Q two")


def sides(local_users, peer_users, **parts):
    local = snapshot([Q1, Q2], local_users, **parts.get("local", {}))
    peer = snapshot([Q1, PEER_Q2], peer_users, **parts.get("peer", {}))
    return local, peer


def docs(plan, side, kind="progress"):
    return [op for op in plan["ops"][side] if op["op"] == "doc" and op["kind"] == kind]


class PeopleTests(SimpleTestCase):
    def test_a_person_on_one_side_is_copied_without_password_or_rights(self):
        local, peer = sides([user("local-1", "ann@x.org", role="admin")], [])
        plan = plan_sync(local, peer, STATE)
        copied = plan["ops"]["peer"][0]
        self.assertEqual((copied["op"], copied["data"]["id"], copied["data"]["role"]), ("user", "local-1", "user"))
        self.assertEqual((copied["data"]["password_hash"], copied["data"]["maintained_exams"]), ("", []))

    def test_people_are_matched_by_email_in_any_case_and_keep_their_own_ids_and_roles(self):
        local, peer = sides([user("local-1", "Ann@X.org")], [user("swa-9", "ann@x.org", role="admin")])
        local["progress"] = [progress("local-1", {2: [1, 1]})]
        plan = plan_sync(local, peer, STATE)
        self.assertEqual([op["op"] for op in plan["ops"]["peer"] + plan["ops"]["local"] if op["op"] == "user"], [])
        (moved,) = docs(plan, "peer")
        self.assertEqual(
            (moved["user"], moved["data"]["user"], list(moved["data"]["results"])), ("swa-9", "swa-9", ["3"])
        )

    def test_progress_follows_the_question_to_its_number_on_the_other_side(self):
        local, peer = sides([user("l", "a@x.org")], [user("p", "a@x.org")])
        local["progress"] = [progress("l", {2: [1, 1]})]
        peer["progress"] = [progress("p", {1: [0, 1]}, at="2026-01-01T00:00:00")]
        plan = plan_sync(local, peer, STATE)
        (to_local,) = docs(plan, "local")
        (to_peer,) = docs(plan, "peer")
        self.assertEqual(sorted(to_local["data"]["results"]), ["1", "2"])
        self.assertEqual(sorted(to_peer["data"]["results"]), ["1", "3"])

    def test_the_later_answer_wins_per_question(self):
        local, peer = sides([user("l", "a@x.org")], [user("p", "a@x.org")])
        local["progress"] = [progress("l", {1: [1, 1]}, at="2026-02-01T00:00:00")]
        peer["progress"] = [progress("p", {1: [0, 1]}, at="2026-03-01T00:00:00")]
        plan = plan_sync(local, peer, STATE)
        self.assertEqual(docs(plan, "local")[0]["data"]["results"]["1"], [0, 1])
        self.assertEqual(docs(plan, "peer"), [])

    def test_two_users_with_one_email_fold_into_the_first_id(self):
        local, peer = sides([user("l-a", "a@x.org"), user("l-b", "a@x.org")], [user("p", "a@x.org")])
        local["progress"] = [progress("l-b", {1: [1, 1]})]
        plan = plan_sync(local, peer, STATE)
        (to_peer,) = docs(plan, "peer")
        self.assertEqual(to_peer["user"], "p")

    def test_excluded_people_stay_out(self):
        local, peer = sides([user("local-1", "t@x.org", username="zz-test")], [])
        local["progress"] = [progress("local-1", {1: [1, 1]})]
        self.assertEqual(plan_sync(local, peer, STATE, exclude=["zz-test"])["ops"]["peer"], [])

    def test_study_documents_join_tags_and_marks(self):
        local, peer = sides([user("l", "a@x.org")], [user("p", "a@x.org")])
        local["study"] = [
            {
                "user": "l",
                "exam": "ex-1",
                "questions": {"1": {"box": 2, "last_at": "2026-02-01"}},
                "tags": {"hard": [1]},
                "marked": [1],
                "hidden": {},
                "updated_at": "2026-02-01",
            }
        ]
        peer["study"] = [
            {
                "user": "p",
                "exam": "ex-1",
                "questions": {"1": {"box": 4, "last_at": "2026-03-01"}},
                "tags": {"hard": [1], "net": [1]},
                "marked": [],
                "hidden": {},
                "updated_at": "2026-03-01",
            }
        ]
        plan = plan_sync(local, peer, STATE)
        merged = docs(plan, "local", "study")[0]["data"]
        self.assertEqual(
            (merged["questions"]["1"]["box"], merged["tags"], merged["marked"]), (4, {"hard": [1], "net": [1]}, [1])
        )

    def test_a_flag_answered_on_one_side_is_answered_on_the_other(self):
        flag = {
            "exam": "ex-1",
            "number": 1,
            "id": "f1",
            "kind": "other",
            "reason": "r" * 12,
            "user": "l",
            "username": "ann",
            "status": "open",
            "created_at": "2026-01-01",
            "resolved_at": "",
            "edited_at": "",
            "messages": [],
            "resolved_by": "",
            "note": "",
        }
        answered = {
            **flag,
            "user": "p",
            "status": "denied",
            "resolved_at": "2026-02-01",
            "messages": [{"id": "m", "at": "2026-02-01"}],
        }
        local, peer = sides([user("l", "a@x.org")], [user("p", "a@x.org")])
        local["flags"], peer["flags"] = [flag], [answered]
        plan = plan_sync(local, peer, STATE)
        (merged,) = docs(plan, "local", "flags")
        self.assertEqual((merged["data"]["f1"]["status"], len(merged["data"]["f1"]["messages"])), ("denied", 1))
        self.assertEqual(docs(plan, "peer", "flags"), [])

    def test_a_second_plan_after_both_applied_is_empty(self):
        local, peer = sides([user("l", "a@x.org")], [user("p", "a@x.org")])
        local["progress"] = [progress("l", {1: [1, 1], 2: [1, 1]})]
        peer["progress"] = [progress("p", {1: [1, 1]}, at="2026-03-01T00:00:00")]
        first = plan_sync(local, peer, STATE)
        self.assertEqual(docs(first, "local"), [])
        peer["progress"] = [docs(first, "peer")[0]["data"]]
        again = plan_sync(local, peer, STATE)
        self.assertEqual([op for side in again["ops"].values() for op in side], [])


class IdentityTests(SimpleTestCase):
    def test_a_user_id_both_systems_hold_is_one_person_even_after_an_email_change(self):
        local, peer = sides([user("u1", "old@x.org")], [user("u1", "new@x.org")])
        local["progress"] = [progress("u1", {1: [1, 1]})]
        plan = plan_sync(local, peer, STATE)
        self.assertEqual([op["op"] for op in plan["ops"]["peer"] + plan["ops"]["local"] if op["op"] == "user"], [])

    def test_a_pair_that_differs_carries_no_user_data(self):
        a, b = question(1, "Q one", answer="A"), question(1, "Q one", answer="B")
        local, peer = snapshot([a], [user("l", "a@x.org")]), snapshot([b], [user("p", "a@x.org")])
        local["progress"] = [progress("l", {1: [1, 1]})]
        plan = plan_sync(local, peer, {})
        self.assertEqual([op for op in plan["ops"]["peer"] if op["op"] == "doc"], [])
