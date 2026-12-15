from django.test import SimpleTestCase

from exams.peersync import canon
from exams.peersync.plan import EXAM_SETTINGS, PROVIDER_SETTINGS, plan_sync
from exams.tests.peersync.builders import EXAM, snapshot


def exam_with(**changes):
    return {**EXAM, **changes}


def hash_of(row, fields):
    return canon.digest({name: row.get(name) for name in fields})


def ops(plan, side, name):
    return [op for op in plan["ops"][side] if op["op"] == name]


AGREED = {"exam:ex-1": hash_of(EXAM, EXAM_SETTINGS)}


class SettingsTests(SimpleTestCase):
    def plan(self, local_exam, peer_exam, settings=AGREED):
        return plan_sync(snapshot(exams=[local_exam]), snapshot(exams=[peer_exam]), {}, (), settings)

    def test_a_change_on_one_side_travels_to_the_other(self):
        plan = self.plan(exam_with(description="New text", level="Associate"), EXAM)
        sent = ops(plan, "peer", "exam_settings")
        self.assertEqual(
            (sent[0]["slug"], sent[0]["fields"]["description"], sent[0]["fields"]["level"]),
            ("ex-1", "New text", "Associate"),
        )
        self.assertEqual(ops(plan, "local", "exam_settings"), [])

    def test_it_works_the_other_way_round(self):
        plan = self.plan(EXAM, exam_with(title="Renamed"))
        self.assertEqual(ops(plan, "local", "exam_settings")[0]["fields"]["title"], "Renamed")

    def test_a_change_on_both_sides_keeps_this_systems_version(self):
        plan = self.plan(exam_with(title="Local"), exam_with(title="Peer"))
        self.assertEqual(ops(plan, "peer", "exam_settings")[0]["fields"]["title"], "Local")
        self.assertEqual((ops(plan, "local", "exam_settings"), plan["report"]["settings_conflicts"]), ([], 1))

    def test_settings_that_differ_at_the_first_sync_are_left_alone(self):
        plan = self.plan(exam_with(title="Local"), exam_with(title="Peer"), {})
        self.assertEqual(plan["ops"], {"local": [], "peer": []})
        self.assertEqual(plan["report"]["settings_differ_no_base"], 1)
        self.assertNotIn("exam:ex-1", plan["settings"])

    def test_agreement_is_remembered_and_the_second_plan_is_empty(self):
        first = self.plan(exam_with(title="Changed"), EXAM)
        again = self.plan(exam_with(title="Changed"), exam_with(title="Changed"), first["settings"])
        self.assertEqual(again["ops"], {"local": [], "peer": []})
        self.assertEqual(again["settings"], first["settings"])

    def test_soft_deleting_an_exam_travels(self):
        plan = self.plan(EXAM, exam_with(deleted_at="2026-05-01T00:00:00+00:00"))
        self.assertEqual(ops(plan, "local", "exam_settings")[0]["fields"]["deleted_at"], "2026-05-01T00:00:00+00:00")

    def test_a_copied_exam_starts_with_an_agreed_hash(self):
        plan = plan_sync(snapshot(exams=[]), snapshot(exams=[EXAM]), {}, (), {})
        self.assertEqual(plan["settings"]["exam:ex-1"], hash_of(EXAM, EXAM_SETTINGS))

    def test_provider_settings_travel_before_exam_settings(self):
        local = snapshot(providers=[{"slug": "acme", "name": "Acme Corp", "website_url": "", "levels": ["A"]}])
        peer = snapshot()
        base = {"provider:acme": hash_of(peer["providers"][0], PROVIDER_SETTINGS)}
        plan = plan_sync(local, peer, {}, (), base)
        sent = ops(plan, "peer", "provider_settings")
        self.assertEqual((sent[0]["fields"]["name"], sent[0]["fields"]["levels"]), ("Acme Corp", ["A"]))
