from django.core.management.base import BaseCommand

from exams.store import users


class Command(BaseCommand):
    help = "Write the `username_lower` column of every user that lacks it, so a sign-in finds the user with one read (safe to repeat)"

    def handle(self, **options):
        self.stdout.write(f"Users indexed: {users.index_usernames()}")
