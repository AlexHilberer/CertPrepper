from django.core.management.base import BaseCommand, CommandError

from exams.ai import connection, image_text, llm
from exams.management.slugs import exam_slugs
from exams.store import lifecycle, questions


class Command(BaseCommand):
    help = (
        "Replace pictures that are only a table, code or text in questions by Markdown (keeps the "
        "Verified status); --revert puts the originals back, --dry-run only reports"
    )

    def add_arguments(self, parser):
        parser.add_argument("--exam", help="Only this exam slug")
        parser.add_argument("--limit", type=int, help="At most this many questions per exam")
        parser.add_argument("--dry-run", action="store_true", help="Ask the model and report, change nothing")
        parser.add_argument(
            "--revert", action="store_true", help="Restore the original text of every question converted before"
        )

    def handle(self, exam=None, limit=None, dry_run=False, revert=False, **options):
        slugs = exam_slugs(exam)
        if revert:
            return self.revert(slugs)
        if not self.has_model():
            raise CommandError("The model is not configured: set MODEL_ENDPOINT and MODEL_API_KEY.")
        totals = {}
        for slug in slugs:
            counts = image_text.run(slug, limit=limit, dry_run=dry_run, report=self.stdout.write)
            if counts["images"]:
                self.stdout.write(f"{slug}: {counts}")
            for name, value in counts.items():
                totals[name] = totals.get(name, 0) + value
        self.stdout.write(f"Total: {totals}")

    def has_model(self):
        conn = connection.for_use("pdf")
        return conn.endpoint == llm.FAKE or bool(conn.endpoint and conn.api_key)

    def revert(self, slugs):
        restored = 0
        for slug in slugs:
            rows = questions.scan(slug, retired="show")
            changed = False
            for question in questions.fetch((slug, row["number"]) for row in rows).values():
                if image_text.revert_question(question):
                    questions.save_question(question)
                    restored += 1
                    changed = True
            if changed:
                lifecycle.recount(slug)
        self.stdout.write(f"Restored {restored} questions.")
