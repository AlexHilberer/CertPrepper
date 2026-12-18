import time
from unittest import mock

from django.test import SimpleTestCase
from psycopg import OperationalError, errors

from exams.ai import image_text
from exams.store import db_retry


class Flaky:
    """Fails with `error` the first `failures` calls, then answers."""

    def __init__(self, failures, error):
        self.failures, self.error, self.calls = failures, error, 0

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return "ok"


class RetriedTests(SimpleTestCase):
    def setUp(self):
        patcher = mock.patch.object(db_retry.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_lost_connection_is_tried_again_a_minute_later(self):
        call = Flaky(3, OperationalError("server closed the connection unexpectedly"))
        self.assertEqual(db_retry.retried(call)(), "ok")
        self.assertEqual([item.args[0] for item in self.sleep.call_args_list], [60, 60, 60])

    def test_the_server_gets_ten_minutes_to_come_back(self):
        self.assertEqual(db_retry.DELAYS, (60,) * 10)

    def test_a_server_in_crash_recovery_is_waited_for(self):
        call = Flaky(1, errors.CannotConnectNow("the database system is in recovery mode"))
        self.assertEqual(db_retry.retried(call)(), "ok")

    def test_it_gives_up_after_the_last_wait_and_raises_the_error(self):
        call = Flaky(99, OperationalError("down"))
        with self.assertRaisesMessage(OperationalError, "down"):
            db_retry.retried(call)()
        self.assertEqual(call.calls, len(db_retry.DELAYS) + 1)

    def test_other_errors_are_raised_at_once(self):
        for error in (errors.DiskFull("full"), errors.UniqueViolation("twice"), ValueError("bug")):
            call = Flaky(1, error)
            with self.assertRaises(type(error)):
                db_retry.retried(call)()
            self.assertEqual(call.calls, 1)

    def test_rows_start_over_when_the_connection_is_lost_before_the_first_one(self):
        attempts = []

        def rows():
            attempts.append(1)
            if len(attempts) == 1:
                raise OperationalError("lost")
            yield from (1, 2)

        self.assertEqual(list(db_retry.retried_rows(rows)()), [1, 2])

    def test_rows_already_delivered_are_not_repeated_after_a_loss(self):
        def rows():
            yield 1
            raise OperationalError("lost")

        got = []
        with self.assertRaises(OperationalError):
            for row in db_retry.retried_rows(rows)():
                got.append(row)
        self.assertEqual(got, [1])


class PictureProgressTests(SimpleTestCase):
    def test_progress_is_written_by_one_picture_at_a_time(self):
        raw = [{"stem": "".join(f"![x](/api/imports/j/images/{n}.png) " for n in range(12))}]
        inside, overlaps = [], []

        def progress(done, total):
            inside.append(1)
            if len(inside) > 1:
                overlaps.append(1)
            time.sleep(0.01)
            inside.pop()

        with (
            mock.patch.object(image_text, "model_is_ready", return_value=True),
            mock.patch.object(image_text, "transcribe", return_value=(None, None)),
        ):
            image_text.read_pictures("j", raw, workers=6, on_progress=progress)
        self.assertEqual(overlaps, [])
