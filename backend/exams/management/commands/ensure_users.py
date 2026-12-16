import os

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from exams.accounts.local_auth import create_local_user
from exams.accounts.oidc import OIDC_PREFIX
from exams.store import users as user_store

SYSTEM_USER = "system"
USERS = [
    ("DJANGO_SUPERUSER_USERNAME", "DJANGO_SUPERUSER_PASSWORD", "admin"),
    ("TEST_USER_USERNAME", "TEST_USER_PASSWORD", None),
]


class Command(BaseCommand):
    help = "Create or update the admin and test users from credentials in the environment, and the system user"

    def handle(self, **options):
        for username_variable, password_variable, fixed_role in USERS:
            username = os.environ.get(username_variable)
            password = os.environ.get(password_variable)
            if not username or not password:
                self.stdout.write(f"{username_variable} or {password_variable} not set, skipping")
                continue
            role = fixed_role or os.environ.get("TEST_USER_ROLE", "user")
            user = user_store.find_user(username)
            if user is not None and user.id.startswith(OIDC_PREFIX):
                self.stdout.write(f"{username!r} belongs to a single sign-on user, skipping")
                continue
            if user is None:
                create_local_user(username, password, role)
            else:
                user.password_hash, user.role = make_password(password), role
                user_store.save_user(user)
            self.stdout.write(f"{'Created' if user is None else 'Updated'} {role} {username!r}")
        if user_store.find_user(SYSTEM_USER) is None:
            # Without a usable password nobody can sign in as it; the import jobs run as this user.
            create_local_user(SYSTEM_USER, None, "admin")
            self.stdout.write(f"Created admin {SYSTEM_USER!r}")
