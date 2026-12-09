"""What every table backend must do; the suite runs against the backend named by `STORE_BACKEND`."""

from exams.store.backend import RowChanged, RowExists, RowNotFound, Where
from exams.store.clients import table
from exams.tests.support import StorageTestCase

TABLE = "importitems"


def row(partition, key, **columns):
    return {"PartitionKey": partition, "RowKey": key, **columns}


class TableContractTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.table = table(TABLE)

    def keys(self, where=Where(), select=None):
        return [(entity["PartitionKey"], entity["RowKey"]) for entity in self.table.query(where, select)]

    def test_a_row_is_written_read_and_replaced_by_etag(self):
        first = self.table.create(row("p", "1", name="a", count=3))
        found = self.table.get("p", "1")
        self.assertEqual((found["name"], found["count"], found.etag), ("a", 3, first))
        second = self.table.replace(row("p", "1", name="b"), first)
        self.assertNotEqual(first, second)
        self.assertEqual(dict(self.table.get("p", "1")), row("p", "1", name="b"))
        with self.assertRaises(RowChanged):
            self.table.replace(row("p", "1", name="c"), first)
        with self.assertRaises(RowExists):
            self.table.create(row("p", "1"))
        with self.assertRaises(RowNotFound):
            self.table.replace(row("p", "missing"), second)
        with self.assertRaises(RowNotFound):
            self.table.get("p", "missing")

    def test_an_upsert_replaces_the_whole_row_and_returns_a_new_etag(self):
        first = self.table.upsert(row("p", "1", a="x", b="y"))
        second = self.table.upsert(row("p", "1", a="z"))
        self.assertNotEqual(first, second)
        self.assertEqual(dict(self.table.get("p", "1")), row("p", "1", a="z"))

    def test_a_deleted_and_created_row_never_repeats_an_etag(self):
        first = self.table.create(row("p", "1"))
        self.table.delete("p", "1")
        self.assertNotEqual(self.table.create(row("p", "1")), first)

    def test_deleting_is_quiet_when_the_row_is_missing(self):
        self.table.upsert_many("p", [row("p", str(number)) for number in range(5)])
        self.table.delete("p", "9")
        self.table.delete_many("p", ["0", "1", "77"])
        self.assertEqual(self.keys(), [("p", "2"), ("p", "3"), ("p", "4")])

    def test_every_value_type_comes_back_the_same(self):
        values = {
            "s": "text ä",
            "i": 7,
            "big": 2**40,
            "neg": -(2**33),
            "f": 1.5,
            "t": True,
            "n": False,
            "b": b"\x00\xffabc",
        }
        self.table.upsert(row("p", "1", **values))
        found = self.table.get("p", "1")
        for key, value in values.items():
            self.assertEqual(found[key], value, key)
            self.assertIs(type(found[key]), type(value), key)

    def test_rows_come_back_in_key_order_and_filter_by_key(self):
        self.table.upsert_many("b", [row("b", "2"), row("b", "10"), row("b", "1")])
        self.table.upsert_many("a", [row("a", "2")])
        self.assertEqual(self.keys(), [("a", "2"), ("b", "1"), ("b", "10"), ("b", "2")])
        self.assertEqual(self.keys(Where(partition="b")), [("b", "1"), ("b", "10"), ("b", "2")])
        self.assertEqual(self.keys(Where(row="2")), [("a", "2"), ("b", "2")])
        self.assertEqual(self.keys(Where(partition="b", row="10")), [("b", "10")])

    def test_a_row_key_range_includes_the_start_and_excludes_the_end(self):
        names = ["u1|a", "u1|b", "u1}", "u2|a", "u1"]
        self.table.upsert_many("p", [row("p", name) for name in names])
        found = [key for _, key in self.keys(Where(partition="p", row_from="u1|", row_to="u1}"))]
        self.assertEqual(found, ["u1|a", "u1|b"])

    def test_long_lists_of_rows_and_of_pairs_are_answered_completely(self):
        keys = [f"{number:06d}" for number in range(95)]
        self.table.upsert_many("j", [row("j", key) for key in keys])
        self.table.upsert_many("other", [row("other", keys[0])])
        found = self.keys(Where(partition="j", rows=keys[::2] + ["999999"]))
        self.assertEqual(found, [("j", key) for key in keys[::2]])
        pairs = [("j", key) for key in keys[:50]] + [("other", keys[0]), ("none", "x")]
        self.assertEqual(len(self.keys(Where(pairs=pairs))), 51)
        self.assertEqual(self.keys(Where(partition="j", rows=[])), [])

    def test_columns_are_compared_for_equality_inequality_and_alternatives(self):
        self.table.upsert_many(
            "p",
            [
                row("p", "1", status="open", area=0, by="ann"),
                row("p", "2", status="done", area=2, by=""),
                row("p", "3", status="open", area=2, by=""),
                row("p", "4", area=2),
            ],
        )
        self.assertEqual(self.keys(Where(equals={"status": "open"})), [("p", "1"), ("p", "3")])
        self.assertEqual(self.keys(Where(equals={"status": "open", "area": 2})), [("p", "3")])
        self.assertEqual(self.keys(Where(differs={"by": ""})), [("p", "1")])
        self.assertEqual(self.keys(Where(either=({"area": 0}, {"status": "done"}))), [("p", "1"), ("p", "2")])
        self.assertEqual(self.keys(Where(partition="p", equals={"area": 2}, differs={"status": "open"})), [("p", "2")])

    def test_selected_columns_are_the_only_ones_read(self):
        self.table.upsert(row("p", "1", a="x", b="y"))
        found = next(self.table.query(Where(), select=["a", "missing"]))
        self.assertEqual(dict(found), {"a": "x"})
        self.assertEqual(dict(next(self.table.query(Where(), select=["RowKey", "b"]))), {"RowKey": "1", "b": "y"})

    def test_a_table_that_does_not_exist_reads_as_not_found(self):
        from exams.store.backend import TableBackend  # noqa: F401
        from exams.store.clients import table_backend

        table_backend().drop_tables([TABLE])
        with self.assertRaises(RowNotFound):
            list(table(TABLE).query(Where()))
        with self.assertRaises(RowNotFound):
            table(TABLE).get("p", "1")
        table_backend().create_tables([TABLE])
