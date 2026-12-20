import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from exams.store.filesystem_blobs import FilesystemBlobs


class BlobFileModeTests(SimpleTestCase):
    def test_written_blobs_are_readable_by_other_users(self):
        with tempfile.TemporaryDirectory() as root:
            blobs = FilesystemBlobs(root)
            blobs.put("a/b.pdf", b"%PDF-1.4", "application/pdf")
            blobs.stage("c/d.pdf", 0, b"%PDF")
            blobs.stage("c/d.pdf", 1, b"-1.4")
            blobs.commit("c/d.pdf", 2, "application/pdf")
            for name in ("a/b.pdf", "c/d.pdf"):
                self.assertEqual(Path(root, name).stat().st_mode & 0o777, 0o644)
