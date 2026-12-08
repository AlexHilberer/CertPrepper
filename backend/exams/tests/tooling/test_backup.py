import io
import json
import os
import zipfile
from datetime import datetime, timezone
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import mock

from azure.data.tables import EdmType, EntityProperty
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from exams.backup import archives, export, layout, restore, tables
from exams.backup.target import backup_container
from exams.store import clients, files, panels, questions
from exams.store import embeddings as embedding_store
from exams.store.backend import RowNotFound
from exams.store.records import Panel
from exams.tests.support import StorageTestCase


def entity_line(entity):
    return json.dumps({key: layout.encode_value(value) for key, value in entity.items()}, sort_keys=True)


class LayoutTests(SimpleTestCase):
    def test_every_kind_of_value_survives_a_line_of_text(self):
        entity = {
            "PartitionKey": "p",
            "RowKey": "1",
            "text": "Grüße ✓",
            "n": 3,
            "x": 0.5,
            "flag": True,
            "vec": b"\x00\x01\xfe",
            "big": EntityProperty(2**40, EdmType.INT64),
            "when": datetime(2026, 11, 3, tzinfo=timezone.utc),
        }
        back = {key: layout.decode_value(json.loads(json.dumps(layout.encode_value(v)))) for key, v in entity.items()}
        self.assertEqual({k: v for k, v in back.items() if k != "big"}, {k: v for k, v in entity.items() if k != "big"})
        self.assertEqual((back["big"].value, back["big"].edm_type), (2**40, EdmType.INT64))

    def test_exports_are_only_backed_up_together(self):
        self.assertNotIn("exports", layout.tables_of(False))
        self.assertNotIn("imports", layout.tables_of(True))
        self.assertIn("exports", layout.tables_of(True))
        self.assertEqual(layout.containers_of(False), ["media", "uploads"])
        self.assertIn("exports", layout.containers_of(True))

    def test_only_timestamps_are_backup_names(self):
        self.assertTrue(layout.is_stamp(layout.new_stamp()))
        for text in ("latest.json", "blobs", "2026-11-03", ""):
            self.assertFalse(layout.is_stamp(text))

    def test_only_archive_names_match(self):
        self.assertEqual(layout.stamp_of("certprepper-20261103T020000Z.zip"), "20261103T020000Z")
        for name in (
            "20261103T020000Z.zip",
            "certprepper-20261103T020000Z.zip.tmp",
            "certprepper-x.zip",
            "latest.json",
        ):
            self.assertIsNone(layout.stamp_of(name))


class BackupTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        panels.save_panel(
            Panel(exam="demo-100", id="p1", kind="scenario", ref="r", title="Series", markdown="Text of the series")
        )
        embedding_store.save_row("demo-100", 1, [0.25, 0.5], [0.75, 1.0], "hash", "model")
        files.put("media", "microsoft/demo-100/images/a.png", b"\x89PNG-a", "image/png")
        files.put("uploads", "questions/b.png", b"\x89PNG-bb", "image/png")
        self.target = backup_container()
        self.lines = []

    def say(self, text):
        self.lines.append(text)

    def everything(self):
        found = {}
        for name in layout.tables_of(False):
            found[name] = sorted(
                (entity["PartitionKey"], entity["RowKey"], entity_line(entity))
                for entity in clients.table(name).query()
            )
        return found

    def wipe(self):
        for name in layout.tables_of(True):
            table = clients.table(name)
            for entity in list(table.query(select=["PartitionKey", "RowKey"])):
                table.delete(entity["PartitionKey"], entity["RowKey"])
        for container_name in layout.containers_of(True):
            for blob in list(clients.container(container_name).list_blobs()):
                clients.container(container_name).delete_blob(blob.name)

    def archive_blob(self, stamp):
        return self.target.get_blob_client(layout.archive_name(stamp))

    def archive_zip(self, stamp):
        data = self.archive_blob(stamp).download_blob().readall()
        return zipfile.ZipFile(io.BytesIO(data))

    def rewrite(self, stamp, change):
        """Replaces the archive with a copy in which `change(name, data)` returns the new bytes of each
        member (None drops it).
        """
        source = self.archive_zip(stamp)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in source.namelist():
                data = change(name, source.read(name))
                if data is not None:
                    archive.writestr(name, data)
        self.archive_blob(stamp).upload_blob(out.getvalue(), overwrite=True)

    def test_a_backup_is_one_archive_with_tables_images_manifest_and_metadata(self):
        stamp = export.backup(self.target, say=self.say)
        self.assertEqual([blob.name for blob in self.target.list_blobs()], [layout.archive_name(stamp)])
        archive = self.archive_zip(stamp)
        names = set(archive.namelist())
        self.assertLessEqual(
            {"manifest.json", "tables/questions.parquet", "images/media/microsoft/demo-100/images/a.png"}, names
        )
        self.assertNotIn("tables/exports.parquet", names)
        self.assertEqual(archive.read("images/uploads/questions/b.png"), b"\x89PNG-bb")
        self.assertEqual(archive.getinfo("manifest.json").compress_type, zipfile.ZIP_DEFLATED)
        manifest = restore.manifest_of(archive)
        self.assertEqual(
            (manifest["format"], manifest["stamp"], manifest["includes_exports"]),
            ("certprepper-backup/v2", stamp, False),
        )
        self.assertEqual(
            manifest["tables"]["questions"]["rows"],
            len(list(clients.table("questions").query())),
        )
        self.assertEqual({image["name"] for image in manifest["images"]["media"]}, {"microsoft/demo-100/images/a.png"})
        meta = archives.list_archives(self.target)[0].metadata
        self.assertEqual(
            (meta["format"], meta["includes_exports"], int(meta["tables"]), int(meta["images"])),
            ("certprepper-backup/v2", "0", len(manifest["tables"]), 2),
        )
        self.assertEqual(int(meta["rows"]), sum(table["rows"] for table in manifest["tables"].values()))
        total = sum(t["bytes"] for t in manifest["tables"].values()) + len(b"\x89PNG-a") + len(b"\x89PNG-bb")
        self.assertEqual(int(meta["bytes"]), total)

    def test_a_restore_brings_back_exactly_what_was_there(self):
        before = self.everything()
        stamp = export.backup(self.target, say=self.say)
        self.wipe()
        self.assertTrue(restore.is_empty())
        restore.restore(self.target, "latest", say=self.say)
        self.assertEqual(self.everything(), before)
        self.assertEqual(files.get("media", "microsoft/demo-100/images/a.png"), b"\x89PNG-a")
        self.assertEqual(files.get("uploads", "questions/b.png"), b"\x89PNG-bb")
        vectors = embedding_store.load_exam_vectors("demo-100")[1]
        self.assertEqual([round(value, 2) for value in vectors[0]], [0.25, 0.5])
        self.assertTrue(questions.get_question("demo-100", 1).stem)
        self.assertEqual(stamp, restore.chosen_backup(self.target, "latest"))

    def test_a_system_that_holds_data_is_not_overwritten_unless_asked(self):
        export.backup(self.target, say=self.say)
        with self.assertRaisesRegex(restore.RestoreRefused, "already holds data"):
            restore.restore(self.target, "latest", say=self.say)
        restore.restore(self.target, "latest", overwrite=True, say=self.say)

    def test_the_oldest_archives_are_pruned_by_listing_and_other_blobs_are_ignored(self):
        self.target.upload_blob("notes.txt", b"x", overwrite=True)
        self.target.upload_blob("certprepper-20261101T020000Z.zip.tmp", b"x", overwrite=True)
        stamps = iter(["20261101T020000Z", "20261102T020000Z", "20261103T020000Z"])
        with mock.patch.object(layout, "new_stamp", lambda: next(stamps)):
            for _ in range(3):
                export.backup(self.target, keep=2, say=self.say)
        self.assertEqual(
            [layout.stamp_of(blob.name) for blob in archives.list_archives(self.target)],
            ["20261103T020000Z", "20261102T020000Z"],
        )
        self.assertEqual(
            {blob.name for blob in self.target.list_blobs()}
            - {"certprepper-20261102T020000Z.zip", "certprepper-20261103T020000Z.zip"},
            {"notes.txt", "certprepper-20261101T020000Z.zip.tmp"},
        )

    def test_a_named_backup_can_be_restored_and_wrong_names_are_refused(self):
        with mock.patch.object(layout, "new_stamp", lambda: "20261101T020000Z"):
            export.backup(self.target, say=self.say)
        self.wipe()
        restore.restore(self.target, "20261101T020000Z", say=self.say)
        self.assertFalse(restore.is_empty())
        with self.assertRaises(restore.RestoreRefused):
            restore.chosen_backup(self.target, "../etc")
        with self.assertRaisesRegex(restore.RestoreRefused, "Backup 20261102T020000Z does not exist"):
            restore.chosen_backup(self.target, "20261102T020000Z")

    def test_restore_follows_the_newest_archive_and_notices_a_deleted_one(self):
        stamps = iter(["20261101T020000Z", "20261102T020000Z"])
        with mock.patch.object(layout, "new_stamp", lambda: next(stamps)):
            export.backup(self.target, say=self.say)
            export.backup(self.target, say=self.say)
        self.archive_blob("20261102T020000Z").delete_blob()
        self.assertEqual(restore.chosen_backup(self.target, "latest"), "20261101T020000Z")
        with self.assertRaisesRegex(restore.RestoreRefused, "Backup 20261102T020000Z does not exist"):
            restore.chosen_backup(self.target, "20261102T020000Z")

    def test_no_backup_at_all_is_a_clear_refusal(self):
        for call in (restore.restore, restore.verify):
            with self.assertRaisesRegex(restore.RestoreRefused, "There is no backup"):
                call(self.target, "latest", say=self.say)

    def test_an_archived_blob_is_refused_with_a_clear_text(self):
        stamp = export.backup(self.target, say=self.say)
        archived = mock.Mock(blob_tier="Archive")
        with mock.patch.object(archives, "archive_properties", return_value=archived):
            with self.assertRaisesRegex(restore.RestoreRefused, "Archive tier and has to be rehydrated"):
                restore.restore(self.target, stamp, say=self.say)

    def test_latest_in_the_archive_tier_is_refused_like_a_named_stamp(self):
        export.backup(backup_container(), say=lambda text: None)
        listed = archives.list_archives(backup_container())
        listed[0].blob_tier = "Archive"
        with mock.patch.object(archives, "list_archives", return_value=listed):
            with self.assertRaisesMessage(restore.RestoreRefused, archives.ARCHIVE_TIER_TEXT):
                restore.chosen_backup(backup_container(), "latest")

    def test_a_damaged_backup_is_noticed(self):
        stamp = export.backup(self.target, say=self.say)

        def raise_count(name, data):
            if name != "manifest.json":
                return data
            manifest = json.loads(data)
            manifest["tables"]["exams"]["rows"] += 1
            return json.dumps(manifest)

        self.rewrite(stamp, raise_count)
        self.wipe()
        with self.assertRaisesRegex(restore.RestoreRefused, "damaged"):
            restore.restore(self.target, "latest", say=self.say)

    def test_verify_reads_a_good_backup_and_writes_nothing(self):
        export.backup(self.target, say=self.say)
        before = self.everything()
        self.assertEqual(restore.verify(self.target, "latest", say=self.say), [])
        self.assertIn("images checked", self.lines[-1])
        self.assertEqual(self.everything(), before)

    def test_verify_names_every_kind_of_damage(self):
        stamp = export.backup(self.target, say=self.say)

        def damage(name, data):
            if name == "manifest.json":
                manifest = json.loads(data)
                manifest["tables"]["exams"]["rows"] += 1
                return json.dumps(manifest)
            if name == "tables/questions.parquet":
                return b"not json\n"
            if name == "images/media/microsoft/demo-100/images/a.png":
                return None
            if name == "images/uploads/questions/b.png":
                return b"short"
            return data

        self.rewrite(stamp, damage)
        problems = restore.verify(self.target, stamp, say=self.say)
        self.assertEqual(len(problems), 4)
        text = "\n".join(problems)
        for part in (
            "exams: ",
            "questions: cannot be read",
            "media/microsoft/demo-100/images/a.png: image missing",
            "uploads/questions/b.png: 5 bytes",
        ):
            self.assertIn(part, text)

    def test_verify_catches_a_member_that_fails_its_checksum(self):
        stamp = export.backup(self.target, say=self.say)
        data = bytearray(self.archive_blob(stamp).download_blob().readall())
        info = self.archive_zip(stamp).getinfo("images/uploads/questions/b.png")
        extra = int.from_bytes(data[info.header_offset + 28 : info.header_offset + 30], "little")
        data[info.header_offset + 30 + len(info.filename.encode()) + extra + 1] ^= 0xFF
        self.archive_blob(stamp).upload_blob(bytes(data), overwrite=True)
        problems = restore.verify(self.target, stamp, say=self.say)
        self.assertEqual(len(problems), 1)
        self.assertIn("uploads/questions/b.png: cannot be read", problems[0])

    def test_verify_of_a_missing_manifest_or_a_broken_archive_is_a_problem(self):
        stamp = export.backup(self.target, say=self.say)
        self.rewrite(stamp, lambda name, data: None if name == "manifest.json" else data)
        self.assertIn("manifest.json cannot be read", restore.verify(self.target, "latest", say=self.say)[0])
        self.archive_blob(stamp).upload_blob(b"not a zip", overwrite=True)
        self.assertIn("archive cannot be read", restore.verify(self.target, "latest", say=self.say)[0])

    def test_the_verify_flag_exits_with_an_error_on_a_damaged_backup_and_changes_nothing(self):
        stamp = export.backup(self.target, say=self.say)
        before, out = self.everything(), StringIO()
        call_command("restore_data", "--verify", stdout=out)
        self.assertIn("images checked", out.getvalue())
        self.archive_blob(stamp).upload_blob(b"x", overwrite=True)
        with self.assertRaises(CommandError):
            call_command("restore_data", "--verify", stdout=out)
        self.assertEqual(self.everything(), before)

    def test_a_downloaded_archive_is_put_in_the_container_and_restored(self):
        before = self.everything()
        out = StringIO()
        call_command("backup_data", stdout=out)
        name = next(iter(self.target.list_blobs())).name
        with TemporaryDirectory() as folder:
            path = os.path.join(folder, name)
            with open(path, "wb") as local:
                self.target.download_blob(name).readinto(local)
            self.target.delete_blob(name)
            self.wipe()
            call_command("restore_data", "--file", path, stdout=out)
            self.assertEqual(self.everything(), before)
            with self.assertRaisesRegex(CommandError, "not a backup archive"):
                call_command("restore_data", "--file", os.path.join(folder, "other.zip"), stdout=out)

    def test_skipped_tables_stay_empty(self):
        out = StringIO()
        call_command("backup_data", stdout=out)
        self.wipe()
        call_command("restore_data", "--skip-tables", "embeddings", stdout=out)
        self.assertIn("embeddings: skipped", out.getvalue())
        self.assertEqual(list(clients.table("embeddings").query()), [])
        self.assertTrue(list(clients.table("questions").query()))

    def test_the_start_up_command_restores_the_newest_archive_only_into_an_empty_system(self):
        before = self.everything()
        out = StringIO()
        call_command("backup_data", stdout=out)
        name = next(iter(self.target.list_blobs())).name
        with TemporaryDirectory() as folder:
            call_command("restore_start_backup", folder, stdout=out)
            self.assertIn("No backup archive", out.getvalue())
            with open(os.path.join(folder, name), "wb") as local:
                self.target.download_blob(name).readinto(local)
            call_command("restore_start_backup", folder, stdout=out)
            self.assertIn("already holds data", out.getvalue())
            self.target.delete_blob(name)
            self.wipe()
            call_command("restore_start_backup", folder, stdout=out)
            self.assertEqual(self.everything(), {**before, "embeddings": []})

    def test_the_commands_do_the_same(self):
        before = self.everything()
        out = StringIO()
        call_command("backup_data", stdout=out)
        self.assertRegex(out.getvalue(), r"Backup \d{8}T\d{6}Z is complete")
        self.wipe()
        call_command("restore_data", stdout=out)
        self.assertEqual(self.everything(), before)
        with self.assertRaises(CommandError):
            call_command("restore_data", stdout=out)
        with self.assertRaisesRegex(CommandError, "does not exist"):
            call_command("restore_data", "--backup", "20000101T000000Z", "--overwrite", stdout=out)


class MissingTable:
    def query(self, *args, **kwargs):
        raise RowNotFound("TableNotFound")


class TableFileTests(StorageTestCase):
    def roundtrip(self, entities, name="questions"):
        table = clients.table(name)
        for entity in list(table.query(select=["PartitionKey", "RowKey"])):
            table.delete(entity["PartitionKey"], entity["RowKey"])
        for entity in entities:
            table.upsert(entity)
        with layout.scratch_file(".parquet") as path:
            info = tables.write_file(path, name)
            announced, rows = tables.read_file(path)
            rows = list(rows)
            import pyarrow.parquet as pq

            groups = pq.ParquetFile(path).num_row_groups
        self.assertEqual((announced, info["rows"]), (len(entities), len(entities)))
        return rows, info, groups

    def test_a_table_that_does_not_exist_yet_is_written_empty(self):
        with layout.scratch_file(".parquet") as path:
            with mock.patch.object(tables.clients, "table", side_effect=lambda name: MissingTable()):
                info = tables.write_file(path, "mcpcodes")
            announced, rows = tables.read_file(path)
            self.assertEqual((info["rows"], announced, list(rows)), (0, 0, []))

    def test_every_value_type_survives_exactly(self):
        aware = datetime(2026, 11, 3, 1, 2, 3, 456789, tzinfo=timezone.utc)
        entity = {
            "PartitionKey": "p",
            "RowKey": "1",
            "text": "Grüße ✓",
            "n": 3,
            "x": 0.5,
            "flag": True,
            "vec": b"\x00\x01\xfe" * 100,
            "big": EntityProperty(2**40, EdmType.INT64),
            "when": aware,
        }
        rows, info, _ = self.roundtrip([entity, {"PartitionKey": "p", "RowKey": "2", "text": "other"}])
        self.assertEqual(info["tagged"], [])
        back = rows[0]
        self.assertEqual({k: v for k, v in back.items() if k != "big"}, {k: v for k, v in entity.items() if k != "big"})
        self.assertEqual((back["big"].value, back["big"].edm_type), (2**40, EdmType.INT64))
        self.assertIs(type(back["n"]), int)
        self.assertEqual(back["when"].utcoffset().total_seconds(), 0)
        self.assertEqual(rows[1], {"PartitionKey": "p", "RowKey": "2", "text": "other"})

    def test_a_column_of_mixed_types_is_stored_as_tagged_text_and_comes_back_exact(self):
        mixed = [
            {"PartitionKey": "p", "RowKey": "1", "v": 1},
            {"PartitionKey": "p", "RowKey": "2", "v": "text"},
            {"PartitionKey": "p", "RowKey": "3", "v": EntityProperty(2**40, EdmType.INT64)},
            {"PartitionKey": "p", "RowKey": "4", "v": b"\x01"},
            {"PartitionKey": "p", "RowKey": "5", "v": datetime(2026, 1, 1, tzinfo=timezone.utc)},
            {"PartitionKey": "p", "RowKey": "6", "v": datetime(2026, 1, 1)},
            {"PartitionKey": "p", "RowKey": "7"},
        ]
        rows, info, _ = self.roundtrip(mixed)
        self.assertEqual(info["tagged"], ["v"])
        self.assertEqual([row.get("v") for row in rows[:2]], [1, "text"])
        self.assertEqual(rows[2]["v"].value, 2**40)
        self.assertEqual(rows[3]["v"], b"\x01")
        self.assertEqual(rows[4]["v"], datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertNotIn("v", rows[6])

    def test_naive_and_aware_datetimes_keep_their_kind(self):
        naive, aware = datetime(2026, 1, 2, 3, 4, 5, 6), datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
        rows = [
            {"PartitionKey": "p", "RowKey": "1", "a": naive, "b": aware, "c": naive},
            {"PartitionKey": "p", "RowKey": "2", "c": aware},
        ]
        fake = mock.Mock(query=lambda *args, **kwargs: iter(rows))
        with mock.patch.object(clients, "table", return_value=fake), layout.scratch_file(".parquet") as path:
            info = tables.write_file(path, "questions")
            back = list(tables.read_file(path)[1])
        self.assertEqual(info["tagged"], ["c"])
        self.assertEqual([back[0]["a"], back[0]["b"], back[0]["c"], back[1]["c"]], [naive, aware, naive, aware])
        self.assertEqual([back[0]["a"].tzinfo, back[0]["c"].tzinfo is None], [None, True])
        self.assertIsNotNone(back[0]["b"].tzinfo)

    def test_an_empty_table_is_a_file_with_the_schema_and_no_rows(self):
        rows, info, groups = self.roundtrip([])
        self.assertEqual((rows, info["rows"], groups), ([], 0, 0))

    def test_a_large_table_is_written_in_several_row_groups(self):
        entities = [{"PartitionKey": f"p{i % 3}", "RowKey": f"{i:05d}", "n": i} for i in range(25)]
        with mock.patch.object(tables, "ROW_GROUP", 10):
            rows, _, groups = self.roundtrip(entities)
        self.assertEqual(groups, 3)
        self.assertEqual(
            sorted((r["PartitionKey"], r["RowKey"], r["n"]) for r in rows),
            sorted((e["PartitionKey"], e["RowKey"], e["n"]) for e in entities),
        )

    def test_the_file_opens_in_pandas_style_readers(self):
        import pyarrow.parquet as pq

        with layout.scratch_file(".parquet") as path:
            self.roundtrip([{"PartitionKey": "p", "RowKey": "1", "vec": b"\x00\x01", "n": 2}])
            tables.write_file(path, "questions")
            table = pq.read_table(path)
        self.assertEqual(table.column("vec").to_pylist(), [b"\x00\x01"])
        self.assertEqual(str(table.schema.field("n").type), "int32")
