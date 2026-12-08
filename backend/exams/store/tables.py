from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.documents import decode, encode


def number_key(number):
    return f"{number:06d}"


def get_record(table_key, partition, row, record_class):
    try:
        return record_class.from_dict(decode(table(table_key).get(partition, row)))
    except RowNotFound:
        return None


def list_records(table_key, partition, record_class, where=None):
    """Records of one partition, optionally narrowed by a `Where` on the light columns (its partition is set here)."""
    where = Where(**{**(where.__dict__ if where else {}), "partition": partition})
    return [record_class.from_dict(decode(row)) for row in table(table_key).query(where)]


def save_record(table_key, partition, row, record, columns=None):
    table(table_key).upsert(encode(partition, row, record.to_dict(), columns))


def upsert_batched(table_key, entities):
    """Upsert entities of one partition in as few transactions as the store allows."""
    entities = list(entities)
    for partition in dict.fromkeys(entity["PartitionKey"] for entity in entities):
        table(table_key).upsert_many(partition, (entity for entity in entities if entity["PartitionKey"] == partition))


def query_by_rows(table_key, partition, row_keys, select=None):
    """Entities of one partition with these row keys."""
    row_keys = list(row_keys)
    if row_keys:
        yield from table(table_key).query(Where(partition=partition, rows=row_keys), select)


def delete_partition(table_key, partition):
    keys = [row["RowKey"] for row in table(table_key).query(Where(partition=partition), ["RowKey"])]
    delete_rows(table_key, partition, keys)


def delete_rows(table_key, partition, keys):
    table(table_key).delete_many(partition, keys)


def delete_row(table_key, partition, row):
    table(table_key).delete(partition, row)
