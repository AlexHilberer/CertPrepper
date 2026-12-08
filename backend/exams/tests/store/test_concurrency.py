import json
from unittest.mock import patch

from rest_framework.exceptions import APIException

from exams.accounts import activity
from exams.core.errors import UpdateConflict
from exams.questions import flags
from exams.store import flags as flag_store
from exams.store import progress as progress_store
from exams.store import questions
from exams.store import users as user_store
from exams.store.azure_tables import AzureTable
from exams.store.clients import table
from exams.store.concurrency import ATTEMPTS, modify
from exams.store.records import Flag
from exams.tests.support import StorageTestCase


def rival_writes_after_read(client, rival, number=1):
    """Patch the reads of `client`'s table so `rival()` writes right after the `number`th one, the way a second request would."""
    real, calls = AzureTable.get, []

    def racing(self, *args, **kwargs):
        entity = real(self, *args, **kwargs)
        if self.client.table_name == client.client.table_name:
            calls.append(1)
            if len(calls) == number:
                rival()
        return entity

    return patch.object(AzureTable, "get", racing)


class ModifyTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.client_table = table("progress")
        self.client_table.upsert({"PartitionKey": "u", "RowKey": "r", "mine": 0, "theirs": 0})

    def bump(self, name):
        def change(entity):
            return {**entity, name: entity[name] + 1}

        return change

    def test_a_write_between_the_read_and_the_write_is_not_lost(self):
        rival = lambda: self.client_table.upsert({"PartitionKey": "u", "RowKey": "r", "mine": 0, "theirs": 5})
        with rival_writes_after_read(self.client_table, rival):
            modify(self.client_table, "u", "r", self.bump("mine"))
        stored = self.client_table.get("u", "r")
        self.assertEqual((stored["mine"], stored["theirs"]), (1, 5))

    def test_a_missing_row_is_created_or_raises(self):
        modify(
            self.client_table,
            "u",
            "new",
            lambda entity: {**entity, "mine": 1},
            create=lambda: {"PartitionKey": "u", "RowKey": "new", "mine": 0},
        )
        self.assertEqual(self.client_table.get("u", "new")["mine"], 1)
        with self.assertRaises(Exception):
            modify(self.client_table, "u", "absent", self.bump("mine"))

    def test_it_gives_up_when_the_row_never_stops_changing(self):
        counter = []

        def rival():
            counter.append(1)
            self.client_table.upsert({"PartitionKey": "u", "RowKey": "r", "mine": len(counter), "theirs": 0})

        def always_racing(entity):
            rival()
            return entity

        with self.assertRaises(UpdateConflict):
            modify(self.client_table, "u", "r", always_racing)
        self.assertEqual(len(counter), ATTEMPTS)


class UserWriteTests(StorageTestCase):
    def test_noting_activity_does_not_undo_a_role_change_made_meanwhile(self):
        stale = self.make_user("person")
        user_store.update_user(stale.id, lambda stored: setattr(stored, "role", "admin"))
        stale.last_seen_at = "2026-01-01T00:00:00+00:00"
        activity.record_activity(stale)
        stored = user_store.get_user(stale.id)
        self.assertEqual((stored.role, stored.last_seen_at), ("admin", "2026-01-01T00:00:00+00:00"))

    def test_a_preference_change_keeps_other_users_edits_made_during_the_request(self):
        user = self.make_user("person")
        self.login(user)
        rival = lambda: user_store.update_user(user.id, lambda stored: setattr(stored, "role", "maintainer"))
        client = table("users")
        with (
            rival_writes_after_read(client, rival, number=2),
            patch("exams.store.users.table", return_value=client),
            patch("exams.store.tables.table", return_value=client),
        ):
            response = self.client.patch(
                "/api/auth/preferences/", json.dumps({"page_size": 50}), content_type="application/json"
            )
        self.assertEqual((response.status_code, response.json()["page_size"]), (200, 50))
        self.assertEqual(user_store.get_user(user.id).role, "maintainer")


class ProgressWriteTests(StorageTestCase):
    def test_two_overlapping_saves_both_stay(self):
        progress_store.record_result("u1", "demo-100", 3, 1, 1)
        rival = lambda: progress_store.record_result("u1", "demo-100", 2, 1, 1)
        client = table("progress")
        with rival_writes_after_read(client, rival), patch("exams.store.progress.table", return_value=client):
            progress_store.record_result("u1", "demo-100", 1, 1, 2)
        saved = progress_store.get_progress("u1", "demo-100")
        self.assertEqual(saved.results, {"1": [1, 2], "2": [1, 1], "3": [1, 1]})

    def test_forgetting_a_question_keeps_a_result_saved_meanwhile(self):
        progress_store.record_result("u1", "demo-100", 3, 1, 1)
        progress_store.record_result("u1", "demo-100", 1, 1, 1)
        rival = lambda: progress_store.record_result("u1", "demo-100", 2, 1, 1)
        client = table("progress")
        with rival_writes_after_read(client, rival), patch("exams.store.progress.table", return_value=client):
            progress_store.forget_question("demo-100", 3)
        saved = progress_store.get_progress("u1", "demo-100")
        self.assertEqual(saved.results, {"1": [1, 1], "2": [1, 1]})


class FlagResolveTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.keeper = self.make_user("keeper", "maintainer", maintained=["demo-100"])
        self.flag = Flag(
            exam="demo-100",
            number=2,
            id="abc",
            kind="retired",
            reason="It is outdated now.",
            user="u1",
            username="reader",
        )
        flag_store.save_flag(self.flag)

    def test_a_flag_answered_meanwhile_is_refused_and_nothing_else_happens(self):
        stale = flag_store.get_flag("demo-100", "2.abc")
        flag_store.update_flag(stale, lambda stored: setattr(stored, "status", "denied"))
        question = questions.get_question("demo-100", 2)
        with self.assertRaises(APIException) as raised:
            flags.resolve(stale, question, self.keeper, {"decision": "accept", "retire": True})
        self.assertEqual(raised.exception.status_code, 409)
        self.assertFalse(questions.get_question("demo-100", 2).retired)
        self.assertEqual(flag_store.get_flag("demo-100", "2.abc").status, "denied")

    def test_a_rival_denying_the_flag_between_read_and_settle_wins_alone(self):
        stale = flag_store.get_flag("demo-100", "2.abc")
        rival = lambda: flag_store.update_flag(stale, lambda stored: setattr(stored, "status", "denied"))
        client = table("flags")
        with rival_writes_after_read(client, rival), patch("exams.store.flags.table", return_value=client):
            with self.assertRaises(APIException) as raised:
                question = questions.get_question("demo-100", 2)
                flags.resolve(stale, question, self.keeper, {"decision": "accept", "retire": True})
        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual(flag_store.get_flag("demo-100", "2.abc").status, "denied")
        self.assertFalse(questions.get_question("demo-100", 2).retired)
