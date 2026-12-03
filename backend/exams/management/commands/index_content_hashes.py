from django.core.management.base import BaseCommand

from exams.management.slugs import exam_slugs
from exams.store import lifecycle, questions


class Command(BaseCommand):
    help = "Write the `content_hash` column of every question that has none and the exams' content digests (safe to repeat; an interrupted run resumes)"

    def add_arguments(self, parser):
        parser.add_argument("--exam", help="Only this exam slug")

    def handle(self, exam=None, **options):
        total = 0
        for slug in exam_slugs(exam):
            total += questions.index_content_hashes(slug, questions.content_hashes_missing(slug))
            lifecycle.recount(slug, content_changed=False)
        self.stdout.write(f"Total: {total} indexed")
