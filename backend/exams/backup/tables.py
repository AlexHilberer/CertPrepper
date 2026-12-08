"""One table as one Parquet file: a typed column per property, row groups streamed from the query."""

import itertools
import json
from datetime import datetime

from azure.data.tables import EdmType, EntityProperty

from exams.backup import layout
from exams.store import clients
from exams.store.backend import RowNotFound, Where

ROW_GROUP = 5000
KEYS = ("PartitionKey", "RowKey")
METADATA_KEY = b"certprepper"


def kind_of(value):
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int32" if -(2**31) <= value < 2**31 else "other"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, bytes):
        return "bytes"
    if isinstance(value, datetime):
        return "datetime" if value.tzinfo else "naive"
    if isinstance(value, EntityProperty) and value.edm_type == EdmType.INT64:
        return "int64"
    return "other"


def arrow_types():
    import pyarrow as pa

    return {
        "bool": pa.bool_(),
        "int32": pa.int32(),
        "int64": pa.int64(),
        "float": pa.float64(),
        "str": pa.string(),
        "bytes": pa.binary(),
        "datetime": pa.timestamp("us", tz="UTC"),
        "naive": pa.timestamp("us"),
    }


def entities_of(name):
    """The rows of a table; a table that Terraform has not created yet counts as empty."""
    try:
        yield from clients.table(name).query(Where())
    except RowNotFound:
        return


def column_kinds(name):
    """{property: set of kinds} over the whole table (one query that keeps only the kinds in memory)."""
    kinds = {key: {"str"} for key in KEYS}
    for entity in entities_of(name):
        for key, value in entity.items():
            if value is not None:
                kinds.setdefault(key, set()).add(kind_of(value))
    return kinds


def cell(value, tagged):
    if value is None:
        return None
    if tagged:
        return json.dumps(layout.encode_value(value), ensure_ascii=False)
    return value.value if isinstance(value, EntityProperty) else value


def write_file(path, name):
    """Writes table `name` to `path`; returns {rows, tagged}, `tagged` being the columns of mixed types
    that hold tagged JSON text.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    kinds = column_kinds(name)
    columns = [*KEYS, *sorted(set(kinds) - set(KEYS))]
    tagged = [column for column in columns if len(kinds[column]) > 1 or "other" in kinds[column]]
    types = arrow_types()
    schema = pa.schema(
        [
            pa.field(column, pa.string() if column in tagged or not kinds[column] else types[next(iter(kinds[column]))])
            for column in columns
        ],
        metadata={METADATA_KEY: json.dumps({"tagged": tagged}).encode()},
    )
    entities, rows = entities_of(name), 0
    with pq.ParquetWriter(path, schema, compression="zstd") as writer:
        while batch := list(itertools.islice(entities, ROW_GROUP)):
            arrays = [
                pa.array(
                    [cell(entity.get(column), column in tagged) for entity in batch], type=schema.field(column).type
                )
                for column in columns
            ]
            writer.write_table(pa.Table.from_arrays(arrays, schema=schema))
            rows += len(batch)
    return {"rows": rows, "tagged": tagged}


def decoded(batch, tagged):
    """The entities of one row group."""
    import pyarrow as pa

    columns = {}
    for field in batch.schema:
        values = batch.column(field.name).to_pylist()
        if field.name in tagged:
            values = [None if value is None else layout.decode_value(json.loads(value)) for value in values]
        elif field.type == pa.int64():
            values = [None if value is None else EntityProperty(value, EdmType.INT64) for value in values]
        columns[field.name] = values
    for index in range(batch.num_rows):
        yield {name: values[index] for name, values in columns.items() if values[index] is not None}


def read_file(path):
    """Returns (rows the file's metadata announces, a generator of every entity, read one row group at a time)."""
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    tagged = json.loads(parquet.schema_arrow.metadata[METADATA_KEY])["tagged"]

    def entities():
        for index in range(parquet.num_row_groups):
            yield from decoded(parquet.read_row_group(index), tagged)

    return parquet.metadata.num_rows, entities()
