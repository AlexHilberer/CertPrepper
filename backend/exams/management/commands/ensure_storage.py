import time

from django.core.management.base import BaseCommand, CommandError

from exams.store.clients import create_storage

WAIT_SECONDS = 60


class Command(BaseCommand):
    help = "Wait for the storage services and create the tables, containers and queues the app needs"

    def handle(self, **options):
        deadline = time.monotonic() + WAIT_SECONDS
        while True:
            try:
                create_storage()
                self.stdout.write("Storage is ready")
                return
            except Exception as error:  # noqa: BLE001 - every backend raises its own errors while it starts
                if time.monotonic() > deadline:
                    raise CommandError(f"Storage did not become available: {error}") from error
                time.sleep(2)
