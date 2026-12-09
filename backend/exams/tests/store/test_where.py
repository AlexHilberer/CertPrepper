from unittest import skipUnless

from django.conf import settings

from exams.store import azure_tables
from exams.store.azure_tables import AzureTable, condition_of
from exams.store.backend import Where
from exams.store.clients import table
from exams.tests.support import StorageTestCase


def condition(where, **chunk):
    parameters = {}
    return condition_of(where, parameters, **chunk), parameters


class ConditionTests(StorageTestCase):
    def test_an_empty_where_matches_every_row(self):
        self.assertEqual(condition(Where()), ("PartitionKey ne ''", {}))

    def test_exact_keys(self):
        self.assertEqual(
            condition(Where(partition="p", row="r")),
            ("PartitionKey eq @p0 and RowKey eq @p1", {"p0": "p", "p1": "r"}),
        )

    def test_a_row_range_includes_the_start_and_excludes_the_end(self):
        self.assertEqual(
            condition(Where(row_from="a", row_to="b")), ("RowKey ge @p0 and RowKey lt @p1", {"p0": "a", "p1": "b"})
        )

    def test_row_keys_are_alternatives(self):
        self.assertEqual(
            condition(Where(partition="p"), rows=["1", "2"]),
            ("PartitionKey eq @p0 and ( RowKey eq @p1 or RowKey eq @p2 )", {"p0": "p", "p1": "1", "p2": "2"}),
        )

    def test_key_pairs_are_alternatives(self):
        text, parameters = condition(Where(), pairs=[("a", "1"), ("b", "2")])
        self.assertEqual(
            text, "( ( PartitionKey eq @p0 and RowKey eq @p1 ) or ( PartitionKey eq @p2 and RowKey eq @p3 ) )"
        )
        self.assertEqual(parameters, {"p0": "a", "p1": "1", "p2": "b", "p3": "2"})

    def test_columns_are_compared_for_equality_and_difference(self):
        self.assertEqual(
            condition(Where(equals={"x": 1}, differs={"y": "z"})),
            ("x eq @p0 and y ne @p1", {"p0": 1, "p1": "z"}),
        )

    def test_either_keeps_rows_matching_one_group(self):
        self.assertEqual(
            condition(Where(either=[{"a": 1, "b": 2}, {"c": 3}])),
            ("( a eq @p0 and b eq @p1 or c eq @p2 )", {"p0": 1, "p1": 2, "p2": 3}),
        )


@skipUnless(settings.STORE_BACKEND == "azure_tables", "the chunking is the Azure backend's")
class ChunkedQueryTests(StorageTestCase):
    def test_ninety_five_row_keys_are_all_found_across_chunks(self):
        keys = [f"{number:06d}" for number in range(95)]
        table("importitems").upsert_many("j", ({"PartitionKey": "j", "RowKey": key} for key in keys))
        self.assertGreater(len(keys), azure_tables.FETCH_SIZE)
        found = AzureTable.query(table("importitems"), Where(partition="j", rows=keys))
        self.assertEqual(sorted(row["RowKey"] for row in found), keys)
