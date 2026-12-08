from django.core.management.base import BaseCommand

from exams.backup import export
from exams.backup.target import backup_container


class Command(BaseCommand):
    help = "Write a backup of all data (tables and images) to the backups container"

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=None, help="backups to keep (default from system.toml)")
        parser.add_argument(
            "--include-exports", action="store_true", help="also back up the built PDFs (they can be rebuilt)"
        )

    def handle(self, keep=None, include_exports=False, **options):
        target = backup_container()
        export.backup(target, keep=keep, include_exports=include_exports, say=self.stdout.write)
