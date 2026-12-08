from exams.store import tables
from exams.store.backend import Where
from exams.store.clients import table
from exams.store.records import Provider
from exams.tests.support import StorageTestCase


class TableHelperTests(StorageTestCase):
    def test_a_record_is_saved_and_read_back(self):
        tables.save_record("providers", "p", "az", Provider(slug="az", name="Azure"))
        self.assertEqual(tables.get_record("providers", "p", "az", Provider).name, "Azure")
        tables.delete_row("providers", "p", "az")
        tables.delete_row("providers", "p", "az")
        self.assertIsNone(tables.get_record("providers", "p", "az", Provider))

    def test_rows_are_fetched_by_key_across_chunks(self):
        keys = [tables.number_key(number) for number in range(1, 96)]
        tables.upsert_batched("importitems", ({"PartitionKey": "j", "RowKey": key, "x": "y"} for key in keys))
        tables.upsert_batched("importitems", [{"PartitionKey": "other", "RowKey": keys[0]}])
        wanted = keys[::2] + ["999999"]
        found = [row["RowKey"] for row in tables.query_by_rows("importitems", "j", wanted)]
        self.assertEqual(sorted(found), sorted(keys[::2]))
        self.assertEqual(len(list(table("importitems").query(Where(partition="j")))), 95)

    def test_nothing_is_queried_without_keys(self):
        self.assertEqual(list(tables.query_by_rows("importitems", "j", [])), [])
