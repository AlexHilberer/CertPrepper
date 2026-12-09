"""What every blob backend must do; the suite runs against the backend named by `BLOB_BACKEND`."""

import io

from exams.store import files
from exams.store.clients import container
from exams.tests.support import StorageTestCase

C = "imports"


class BlobContractTests(StorageTestCase):
    def test_a_blob_is_written_and_read_back_in_whole_and_in_part(self):
        files.put(C, "a/b/c.bin", b"0123456789", "application/x-test")
        self.assertEqual(files.get(C, "a/b/c.bin"), b"0123456789")
        self.assertEqual(files.read_range(C, "a/b/c.bin", 2, 3), b"234")
        self.assertEqual(files.size_of(C, "a/b/c.bin"), 10)
        chunks, content_type, size = files.open_stream(C, "a/b/c.bin")
        self.assertEqual((b"".join(chunks), content_type, size), (b"0123456789", "application/x-test", 10))

    def test_a_missing_blob_reads_as_none_and_deleting_it_is_quiet(self):
        self.assertIsNone(files.get(C, "nope"))
        self.assertIsNone(files.size_of(C, "nope"))
        self.assertIsNone(files.open_stream(C, "nope"))
        files.delete(C, "nope")

    def test_writing_again_replaces_the_blob(self):
        files.put(C, "x", b"long content", "a/b")
        files.put(C, "x", b"short", "c/d")
        self.assertEqual(files.get(C, "x"), b"short")
        self.assertEqual(files.open_stream(C, "x")[1], "c/d")

    def test_a_file_object_is_written_and_metadata_is_listed_with_the_prefix(self):
        container(C).put("keep/1.zip", io.BytesIO(b"zip" * 1000), "application/zip", {"rows": "5", "format": "v2"})
        files.put(C, "keep/2.zip", b"x", "application/zip")
        files.put(C, "other/3.zip", b"y", "application/zip")
        listed = container(C).list("keep/")
        self.assertEqual([(blob.name, blob.size) for blob in listed], [("keep/1.zip", 3000), ("keep/2.zip", 1)])
        self.assertEqual(dict(listed[0].metadata), {"rows": "5", "format": "v2"})
        self.assertEqual(files.names(C, "keep/"), ["keep/1.zip", "keep/2.zip"])

    def test_blobs_are_removed_by_name_and_by_prefix(self):
        for name in ("p/1", "p/2", "q/1"):
            files.put(C, name, b"x", "a/b")
        files.delete(C, "p/1")
        files.delete_prefix(C, "p/")
        self.assertEqual(files.names(C, ""), ["q/1"])

    def test_pieces_are_joined_in_order_and_a_missing_piece_is_refused(self):
        files.stage_block(C, "big", 1, b"BB")
        files.stage_block(C, "big", 0, b"AA")
        files.commit_blocks(C, "big", 2, "application/pdf")
        self.assertEqual(files.get(C, "big"), b"AABB")
        self.assertEqual(files.open_stream(C, "big")[1], "application/pdf")
        files.stage_block(C, "partial", 0, b"A")
        with self.assertRaises(ValueError):
            files.commit_blocks(C, "partial", 2, "application/pdf")

    def test_an_interrupted_upload_is_discarded_with_its_pieces(self):
        files.stage_block(C, "gone", 0, b"A")
        files.discard_upload(C, "gone")
        with self.assertRaises(ValueError):
            files.commit_blocks(C, "gone", 1, "application/pdf")
        files.put(C, "done", b"ok", "a/b")
        files.discard_upload(C, "done")
        self.assertIsNone(files.get(C, "done"))
