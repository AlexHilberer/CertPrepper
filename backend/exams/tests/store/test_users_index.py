from io import StringIO
from unittest import mock

from django.core.management import call_command

from exams.store import users as user_store
from exams.store.clients import table
from exams.store.documents import encode
from exams.store.records import User
from exams.tests.support import StorageTestCase


def write_old_row(user):
    """A user row as the code before the column wrote it."""
    table(user_store.USERS).upsert_entity(encode(user_store.USER_PARTITION, user.id, user.to_dict()), mode="replace")


class UsernameIndexTests(StorageTestCase):
    def test_saved_and_updated_users_carry_the_column(self):
        user = User(id="u1", username="Alice")
        user_store.save_user(user)
        row = table(user_store.USERS).get_entity("u", "u1")
        self.assertEqual(row["username_lower"], "alice")
        user_store.update_user("u1", lambda stored: setattr(stored, "username", "Bob"))
        self.assertEqual(table(user_store.USERS).get_entity("u", "u1")["username_lower"], "bob")
        created = user_store.update_user("u2", lambda stored: None, create=lambda: User(id="u2", username="Carol"))
        self.assertEqual(created.username, "Carol")
        self.assertEqual(table(user_store.USERS).get_entity("u", "u2")["username_lower"], "carol")

    def test_an_indexed_user_is_found_by_one_read_in_any_case(self):
        user_store.save_user(User(id="u1", username="Alice"))
        with mock.patch("exams.store.users.list_users", side_effect=AssertionError("scanned")):
            self.assertEqual(user_store.find_user("aLiCe").id, "u1")

    def test_an_unmigrated_row_is_still_found_and_then_indexed(self):
        write_old_row(User(id="u1", username="Alice"))
        write_old_row(User(id="u2", username="Bob"))
        self.assertEqual(user_store.find_user("bob").id, "u2")
        self.assertIsNone(user_store.find_user("nobody"))
        out = StringIO()
        call_command("index_users", stdout=out)
        self.assertIn("Users indexed: 2", out.getvalue())
        with mock.patch("exams.store.users.list_users", side_effect=AssertionError("scanned")):
            self.assertEqual(user_store.find_user("ALICE").id, "u1")

    def test_running_it_again_changes_nothing(self):
        write_old_row(User(id="u1", username="Alice"))
        self.assertEqual(user_store.index_usernames(), 1)
        self.assertEqual(user_store.index_usernames(), 0)

    def test_a_stale_column_never_returns_the_wrong_person(self):
        user_store.save_user(User(id="u1", username="Alice"))
        table(user_store.USERS).update_entity(
            {"PartitionKey": "u", "RowKey": "u1", "username_lower": "bob"}, mode="merge"
        )
        self.assertIsNone(user_store.find_user("bob"))
        self.assertEqual(user_store.find_user("alice").id, "u1")
        self.assertEqual(user_store.index_usernames(), 1)
