import time

from django.test import SimpleTestCase

from exams.ai import image_text
from exams.backup import packages
from exams.core import text
from exams.imports.formats import images
from exams.imports.jobs import completeness
from exams.store import question_text

PATTERNS = {
    "core.text": text.IMAGE,
    "question_text": question_text.IMAGE,
    "image_text": image_text.LINK,
    "completeness": completeness.PICTURE,
    "packages": packages.IMAGE_LINK,
    "images": images.IMAGE_LINK,
}
HOSTILE = ("![" * 200_000, "![x](" * 100_000, "![x](/api/uploads/" * 50_000, "![" + "a" * 300_000)


class ImagePatternTests(SimpleTestCase):
    def test_no_image_pattern_is_slow_on_hostile_text(self):
        for name, pattern in PATTERNS.items():
            for sample in HOSTILE:
                started = time.monotonic()
                pattern.sub("", sample)
                self.assertLess(time.monotonic() - started, 3, f"{name} on {sample[:12]!r}")

    def test_ordinary_links_are_still_found(self):
        self.assertEqual(
            image_text.LINK.findall("a ![alt](/api/uploads/questions/x.png) b")[0][1], "/api/uploads/questions/x.png"
        )
        self.assertEqual(question_text.clean("see ![alt](/api/uploads/x.png) now"), "see now")
