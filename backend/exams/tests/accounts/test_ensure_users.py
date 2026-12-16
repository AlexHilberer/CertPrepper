from io import StringIO
from unittest import mock

from django.contrib.auth.hashers import check_password
from django.core.management import call_command

from exams.accounts import local_auth
from exams.store import users as user_store
from exams.tests.support import StorageTestCase

CREDENTIALS = {
    "DJANGO_SUPERUSER_USERNAME": "admin",
    "DJANGO_SUPERUSER_PASSWORD": "admin-password",
    "TEST_USER_USERNAME": "tester",
    "TEST_USER_PASSWORD": "tester-password",
    "TEST_USER_ROLE": "admin",
}


class EnsureUsersTests(StorageTestCase):
    def run_command(self, environment):
        with mock.patch.dict("os.environ", environment, clear=True):
            call_command("ensure_users", stdout=StringIO())

    def test_creates_admin_and_test_user_from_environment(self):
        self.run_command(CREDENTIALS)
        admin, tester = user_store.find_user("admin"), user_store.find_user("tester")
        self.assertEqual((admin.role, tester.role), ("admin", "admin"))
        self.assertTrue(
            check_password("admin-password", admin.password_hash)
            and check_password("tester-password", tester.password_hash)
        )

    def test_creates_the_system_user_once_without_a_usable_password(self):
        self.run_command({})
        system = user_store.find_user("system")
        self.assertEqual(system.role, "admin")
        self.assertFalse(check_password("", system.password_hash) or check_password("system", system.password_hash))
        self.run_command({})
        self.assertEqual(len(user_store.list_users()), 1)

    def test_nobody_can_sign_in_as_the_system_user(self):
        self.run_command({})
        for password in ("", "system", "admin", "!"):
            self.assertIsNone(local_auth.authenticate("system", password))

    def test_test_user_gets_the_configured_role(self):
        self.run_command({**CREDENTIALS, "TEST_USER_ROLE": "maintainer"})
        self.assertEqual(user_store.find_user("tester").role, "maintainer")

    def test_updates_passwords_when_environment_changes(self):
        self.run_command(CREDENTIALS)
        self.run_command({**CREDENTIALS, "TEST_USER_PASSWORD": "new-password"})
        self.assertEqual(len(user_store.list_users()), 3)
        self.assertTrue(check_password("new-password", user_store.find_user("tester").password_hash))

    def test_skips_users_without_credentials(self):
        self.run_command(
            {
                "DJANGO_SUPERUSER_USERNAME": "admin",
                "TEST_USER_USERNAME": "tester",
                "TEST_USER_PASSWORD": "tester-password",
            }
        )
        self.assertEqual([user.username for user in user_store.list_users()], ["system", "tester"])
