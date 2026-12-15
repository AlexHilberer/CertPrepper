from unittest import mock

from django.test import SimpleTestCase

from exams.store import syncstate
from exams.store.backend import RowNotFound


class SyncStateTests(SimpleTestCase):
    def test_a_system_without_the_table_has_no_pairs(self):
        broken = mock.Mock()
        broken.query.side_effect = RowNotFound("the table does not exist")
        with mock.patch.object(syncstate, "table", return_value=broken):
            self.assertEqual(syncstate.all_pairs(), {})
