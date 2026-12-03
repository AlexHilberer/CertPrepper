import io
import json
import zipfile
from datetime import timedelta
from io import StringIO
from unittest import mock

from azure.core.exceptions import (
    ClientAuthenticationError,
    HttpResponseError,
    ResourceModifiedError,
    ResourceNotFoundError,
)
from django.core.management import call_command

from exams.backup import archives, export, layout
from exams.backup.target import backup_container
from exams.core.clock import utc_now
from exams.store import backups
from exams.store.clients import queue
from exams.tests.support import StorageTestCase

URL = "/api/admin/backups/"


def queued():
    messages = queue(backups.QUEUE).receive_messages(max_messages=32, visibility_timeout=1)
    return [json.loads(message.content) for message in messages]


def run_command():
    call_command("run_backup_request", "--once", stdout=StringIO())


class BackupApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=["One"])
        self.admin = self.make_user("boss", "admin")

    def post(self, body=None):
        return self.client.post(URL, body or {}, content_type="application/json")

    def test_only_admins_may_list_or_start_backups(self):
        self.assertIn(self.client.get(URL).status_code, (401, 403))
        self.assertIn(self.post().status_code, (401, 403))
        for user in (self.make_user("maya", "maintainer"), self.make_user("ann")):
            self.login(user)
            self.assertEqual((self.client.get(URL).status_code, self.post().status_code), (403, 403))
        self.assertEqual(queued(), [])

    def test_post_creates_the_record_and_one_message(self):
        self.login(self.admin)
        response = self.post({"include_exports": True})
        record = response.json()["request"]
        self.assertEqual(response.status_code, 202)
        self.assertEqual((record["status"], record["requested_by"], record["include_exports"]), ("queued", "boss", True))
        self.assertEqual(queued(), [{"id": record["id"]}])
        self.assertEqual(self.client.get(URL).json()["request"]["id"], record["id"])

    def test_a_second_request_is_refused_while_one_is_queued_or_running(self):
        self.login(self.admin)
        record = self.post().json()["request"]
        for status in ("queued", "running"):
            stored = backups.get_request(record["id"])
            stored.status = status
            backups.save_request(stored)
            response = self.post()
            self.assertEqual(
                (response.status_code, response.json()), (409, {"detail": "A backup is already queued or running."})
            )
        self.assertEqual(len(queued()), 1)

    def test_two_simultaneous_requests_get_one_message_and_one_409(self):
        self.login(self.admin)
        with mock.patch.object(backups, "latest_request", return_value=None):
            first, second = self.post(), self.post()
        self.assertEqual((first.status_code, second.status_code), (202, 409))
        self.assertEqual(len(queued()), 1)

    def test_a_lost_race_for_a_stale_lock_gets_409(self):
        stale = backups.create_request("boss")
        stale.requested_at = (utc_now() - timedelta(hours=3)).isoformat()
        backups.save_request(stale)
        real = backups.table(backups.TABLE)
        with mock.patch("exams.store.backups.table") as table:
            table.return_value.create_entity = real.create_entity
            table.return_value.get_entity = real.get_entity
            table.return_value.update_entity.side_effect = ResourceModifiedError("taken")
            self.assertFalse(backups.claim_lock("someone"))
        self.assertTrue(backups.claim_lock("real"))

    def test_a_stale_or_finished_request_does_not_block(self):
        self.login(self.admin)
        stored = backups.get_request(self.post().json()["request"]["id"])
        stored.status, stored.requested_at = "running", (utc_now() - timedelta(hours=3)).isoformat()
        backups.save_request(stored)
        self.assertEqual(self.post().status_code, 202)
        for record in (stored, backups.latest_request()):
            record.status = "done"
            backups.save_request(record)
        self.assertEqual(self.post().status_code, 202)

    def make_backups(self):
        first = export.backup(backup_container(), say=lambda text: None)
        with mock.patch("exams.backup.layout.new_stamp", return_value="29990101T000000Z"):
            second = export.backup(backup_container(), say=lambda text: None)
        return first, second

    def test_listing_shows_archives_newest_first_with_their_metadata(self):
        self.add_question("dp-700", 1)
        first, second = self.make_backups()
        backup_container().upload_blob("notes.txt", b"x", overwrite=True)
        backup_container().upload_blob("certprepper-29990101T000000Z.zip.tmp", b"x", overwrite=True)
        self.login(self.admin)
        response = self.client.get(URL)
        self.assertEqual(response["Cache-Control"], "no-store")
        body = response.json()
        self.assertEqual([item["stamp"] for item in body["backups"]], [second, first])
        newest = body["backups"][0]
        self.assertEqual(newest["created_at"], "2999-01-01T00:00:00+00:00")
        self.assertEqual(
            set(newest), {"stamp", "created_at", "size", "rows", "tables", "images", "bytes", "includes_exports", "tier"}
        )
        self.assertEqual(newest["size"], backup_container().get_blob_client(layout.archive_name(second)).get_blob_properties().size)
        self.assertGreater(newest["rows"], 0)
        self.assertGreater(newest["tables"], 0)
        self.assertGreater(newest["bytes"], 0)
        self.assertEqual((newest["includes_exports"], newest["tier"]), (False, "Hot"))
        self.assertEqual(
            (body["request"], body["schedule"], body["target"], "error" in body),
            (None, "Saturdays at 03:00 UTC", "this storage account", False),
        )

    def test_the_listing_is_capped(self):
        for day in range(1, 4):
            backup_container().upload_blob(f"certprepper-2026110{day}T000000Z.zip", b"x", overwrite=True)
        self.login(self.admin)
        with mock.patch("exams.admin_api.backups.LISTED", 2):
            body = self.client.get(URL).json()
        self.assertEqual(len(body["backups"]), 2)
        self.assertEqual(body["backups"][0]["rows"], 0)

    def test_an_archive_deleted_behind_the_apps_back_breaks_nothing(self):
        record = backups.create_request("boss")
        run_command()
        stamp = backups.get_request(record.id).stamp
        self.login(self.admin)
        self.assertEqual(self.client.get(URL).json()["request"]["archive_missing"], False)
        backup_container().delete_blob(layout.archive_name(stamp))
        body = self.client.get(URL).json()
        self.assertEqual((body["backups"], body["request"]["archive_missing"]), ([], True))
        self.assertNotIn("error", body)
        self.assertEqual(self.client.delete(f"{URL}{stamp}/").status_code, 404)
        self.assertEqual(self.client.get(f"{URL}{stamp}/download/").status_code, 404)

    def test_an_admin_deletes_an_archive(self):
        first, second = self.make_backups()
        self.login(self.admin)
        self.assertEqual(self.client.delete(f"{URL}{first}/").status_code, 204)
        self.assertEqual([item["stamp"] for item in self.client.get(URL).json()["backups"]], [second])
        self.assertEqual(self.client.delete(f"{URL}{first}/").status_code, 404)
        for bad in ("nope", "99999999T999999Z", "..%2Fx"):
            self.assertEqual(self.client.delete(f"{URL}{bad}/").status_code, 404)
        self.assertEqual(len(archives.list_archives(backup_container())), 1)

    def test_deleting_without_write_access_is_a_clear_403(self):
        stamp = export.backup(backup_container(), say=lambda text: None)
        self.login(self.admin)
        denied = HttpResponseError("no")
        denied.status_code = 403
        for error in (denied, ClientAuthenticationError("no")):
            with mock.patch("exams.admin_api.backups.backup_container") as container:
                container.return_value.delete_blob.side_effect = error
                response = self.client.delete(f"{URL}{stamp}/")
            self.assertEqual(
                (response.status_code, response.json()),
                (403, {"detail": "This identity may not delete backups in that storage account."}),
            )

    def test_a_missing_container_lists_as_empty_and_is_not_created(self):
        self.login(self.admin)
        with mock.patch.object(archives, "list_archives", side_effect=ResourceNotFoundError("none")):
            body = self.client.get(URL).json()
        self.assertEqual((body["backups"], "error" in body), ([], False))

    def test_only_admins_delete_or_download(self):
        stamp = export.backup(backup_container(), say=lambda text: None)
        for path in (f"{URL}{stamp}/", f"{URL}{stamp}/download/"):
            self.assertIn(self.client.get(path).status_code, (401, 403))
        for user in (self.make_user("maya", "maintainer"), self.make_user("ann")):
            self.login(user)
            self.assertEqual(self.client.delete(f"{URL}{stamp}/").status_code, 403)
            self.assertEqual(self.client.get(f"{URL}{stamp}/download/").status_code, 403)
        self.assertEqual(len(archives.list_archives(backup_container())), 1)

    def test_download_streams_the_identical_archive(self):
        stamp = export.backup(backup_container(), say=lambda text: None)
        self.login(self.admin)
        response = self.client.get(f"{URL}{stamp}/download/")
        data = b"".join(response.streaming_content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="certprepper-{stamp}.zip"')
        self.assertEqual(data, backup_container().download_blob(layout.archive_name(stamp)).readall())
        self.assertIn("manifest.json", zipfile.ZipFile(io.BytesIO(data)).namelist())
        self.assertEqual(int(response["Content-Length"]), len(data))

    def test_an_archive_in_the_archive_tier_is_listed_as_such_and_cannot_be_downloaded(self):
        stamp = export.backup(backup_container(), say=lambda text: None)
        self.login(self.admin)
        real = archives.archive_properties
        with mock.patch.object(archives, "archive_properties", lambda c, s: real(c, s) and mock.Mock(blob_tier="Archive", size=1)):
            response = self.client.get(f"{URL}{stamp}/download/")
        self.assertEqual(
            (response.status_code, response.json()),
            (409, {"detail": "This backup is in the Archive tier and has to be rehydrated first."}),
        )
        listed = list(archives.list_archives(backup_container()))
        listed[0].blob_tier = "Archive"
        with mock.patch.object(archives, "list_archives", return_value=listed):
            self.assertEqual(self.client.get(URL).json()["backups"][0]["tier"], "Archive")

    def test_an_unreadable_container_gives_an_error_not_a_failure(self):
        self.login(self.admin)
        with mock.patch("exams.admin_api.backups.backup_container", side_effect=RuntimeError("no role")):
            response = self.client.get(URL)
        body = response.json()
        self.assertEqual((response.status_code, body["backups"], body["error"]), (200, [], "The backups could not be read."))

    def test_the_other_account_is_named_as_target(self):
        self.login(self.admin)
        with self.settings(BACKUP_STORAGE_ACCOUNT_NAME="otheracct"), mock.patch(
            "exams.admin_api.backups.backup_container", side_effect=RuntimeError("x")
        ):
            self.assertEqual(self.client.get(URL).json()["target"], "otheracct")


class RunBackupRequestTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=["One"])

    def test_a_queued_request_is_backed_up_and_marked_done(self):
        record = backups.create_request("boss")
        run_command()
        done = backups.get_request(record.id)
        self.assertEqual((done.status, done.error), ("done", ""))
        self.assertTrue(done.started_at and done.finished_at)
        self.assertEqual([layout.stamp_of(blob.name) for blob in archives.list_archives(backup_container())], [done.stamp])
        self.assertEqual(queued(), [])

    def test_a_failing_backup_is_marked_failed_with_a_generic_text(self):
        record = backups.create_request("boss")
        with mock.patch("exams.backup.export.backup", side_effect=RuntimeError("secret detail")):
            run_command()
        failed = backups.get_request(record.id)
        self.assertEqual((failed.status, failed.error), ("failed", "The backup failed; see the job log."))
        self.assertEqual(queued(), [])

    def test_a_prune_failure_keeps_the_request_done(self):
        record = backups.create_request("boss")
        with mock.patch(
            "exams.backup.export.prune", side_effect=lambda target, keep, say: keep and 1 / 0
        ):
            run_command()
        self.assertEqual(backups.get_request(record.id).status, "done")

    def test_a_crash_outside_the_backup_marks_the_request_failed(self):
        record = backups.create_request("boss")
        with mock.patch("exams.management.commands.run_backup_request.run_request", side_effect=RuntimeError("x")):
            run_command()
        self.assertEqual(backups.get_request(record.id).status, "failed")

    def test_a_stale_pop_receipt_on_delete_does_not_crash_the_job(self):
        record = backups.create_request("boss")
        with mock.patch("azure.storage.queue.QueueClient.delete_message", side_effect=HttpResponseError("stale")):
            run_command()
        self.assertEqual(backups.get_request(record.id).status, "done")

    def test_a_request_that_is_already_finished_is_not_run_again(self):
        record = backups.create_request("boss")
        record.status, record.stamp = "done", "20261101T000000Z"
        backups.save_request(record)
        with mock.patch("exams.backup.export.backup") as run:
            run_command()
        run.assert_not_called()
        self.assertEqual(backups.get_request(record.id).stamp, "20261101T000000Z")

    def test_a_message_without_a_record_is_dropped(self):
        queue(backups.QUEUE).send_message(json.dumps({"id": "nope"}))
        queue(backups.QUEUE).send_message("not json")
        with mock.patch("exams.backup.export.backup") as run:
            run_command()
        run.assert_not_called()
        self.assertEqual(queued(), [])

    def test_a_message_handed_out_too_often_fails_the_request(self):
        record = backups.create_request("boss")
        with mock.patch("exams.backup.export.backup") as run, mock.patch(
            "exams.management.commands.run_backup_request.MAX_ATTEMPTS", 0
        ):
            run_command()
        run.assert_not_called()
        self.assertEqual(backups.get_request(record.id).status, "failed")
