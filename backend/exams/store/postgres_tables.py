"""`Table` on PostgreSQL: one table per store table, a row is (partition, row key, etag, JSON properties)."""

import base64
from datetime import datetime

from django.conf import settings
from psycopg import errors, sql
from psycopg.types.json import Jsonb

from exams.store import clients
from exams.store.db_retry import retried, retried_rows
from exams.store.backend import Entity, RowChanged, RowExists, RowNotFound, Table, TableBackend, Where

FETCH_ROWS = 500
KEYS = ("PartitionKey", "RowKey")


def pool():
    """One connection pool per process."""
    if "pool" not in clients._clients:
        from psycopg_pool import ConnectionPool

        clients._clients["pool"] = ConnectionPool(
            settings.POSTGRES_DSN, min_size=1, max_size=10, open=True, check=ConnectionPool.check_connection
        )
    return clients._clients["pool"]


def encode(value):
    if isinstance(value, bytes):
        return {"$b": base64.b64encode(value).decode()}
    if isinstance(value, datetime):
        return {"$d": value.isoformat()}
    return value


def decode(value):
    if isinstance(value, dict):
        if "$b" in value:
            return base64.b64decode(value["$b"])
        if "$d" in value:
            return datetime.fromisoformat(value["$d"])
    return value


def properties_of(entity):
    return {key: encode(value) for key, value in entity.items() if key not in KEYS and value is not None}


def entity_of(partition, row, etag, props, keys=KEYS):
    """The row as an `Entity`; `keys` are the key columns it carries."""
    values = {"PartitionKey": partition, "RowKey": row}
    entity = Entity({**{key: values[key] for key in keys}, **{key: decode(value) for key, value in props.items()}})
    entity.etag = str(etag)
    return entity


def condition_of(where):
    """The SQL condition of `where` and its parameters."""
    terms, parameters = [], []

    def add(text, *values):
        terms.append(text)
        parameters.extend(values)

    if where.partition is not None:
        add("partition_key = %s", where.partition)
    if where.row is not None:
        add("row_key = %s", where.row)
    if where.row_from is not None:
        add("row_key >= %s", where.row_from)
    if where.row_to is not None:
        add("row_key < %s", where.row_to)
    if where.rows is not None:
        add("row_key = ANY(%s)", list(where.rows))
    if where.pairs is not None:
        add(
            "(partition_key, row_key) IN (SELECT * FROM unnest(%s::text[], %s::text[]))",
            [pair[0] for pair in where.pairs],
            [pair[1] for pair in where.pairs],
        )
    for column, value in where.equals.items():
        add("props -> %s = %s", column, Jsonb(encode(value)))
    for column, value in where.differs.items():
        add("(props ? %s AND props -> %s <> %s)", column, column, Jsonb(encode(value)))
    if where.either:
        groups = []
        for group in where.either:
            groups.append("(" + " AND ".join("props -> %s = %s" for _ in group) + ")")
            for column, value in group.items():
                parameters.extend([column, Jsonb(encode(value))])
        terms.append("(" + " OR ".join(groups) + ")")
    return (" AND ".join(terms) or "TRUE"), parameters


class PostgresTable(Table):
    def __init__(self, name):
        self.table = sql.Identifier(clients.table_name(name))
        self.etags = sql.Identifier(f"{clients.table_name(name)}_etag")

    @retried
    def get(self, partition, row):
        try:
            with pool().connection() as connection:
                found = connection.execute(
                    sql.SQL("SELECT etag, props FROM {} WHERE partition_key = %s AND row_key = %s").format(self.table),
                    (partition, row),
                ).fetchone()
        except errors.UndefinedTable:
            raise RowNotFound("the table does not exist") from None
        if found is None:
            raise RowNotFound(f"{partition}/{row}")
        return entity_of(partition, row, found[0], found[1])

    @retried_rows
    def query(self, where=Where(), select=None):
        condition, parameters = condition_of(where)
        columns, keys = sql.SQL("props"), KEYS
        if select:
            keys = tuple(key for key in KEYS if key in select)
            wanted = [column for column in select if column not in KEYS]
            columns = sql.SQL("jsonb_strip_nulls(jsonb_build_object({}))").format(
                sql.SQL(", ").join(
                    sql.SQL("{}, props -> {}").format(sql.Literal(column), sql.Literal(column)) for column in wanted
                )
            )
            if not wanted:
                columns = sql.SQL("'{}'::jsonb")
        statement = sql.SQL(
            "SELECT partition_key, row_key, etag, {} FROM {} WHERE {} ORDER BY partition_key, row_key"
        ).format(columns, self.table, sql.SQL(condition))
        try:
            with pool().connection() as connection:
                with connection.cursor(name="rows") as cursor:
                    cursor.itersize = FETCH_ROWS
                    cursor.execute(statement, parameters)
                    for partition, row, etag, props in cursor:
                        yield entity_of(partition, row, etag, props, keys)
        except errors.UndefinedTable:
            raise RowNotFound("the table does not exist") from None

    @retried
    def upsert(self, entity):
        with pool().connection() as connection:
            return self.write(connection, entity)

    def write(self, connection, entity):
        found = connection.execute(
            sql.SQL(
                "INSERT INTO {t} (partition_key, row_key, etag, props) VALUES (%s, %s, nextval({s}), %s) "
                "ON CONFLICT (partition_key, row_key) DO UPDATE SET etag = nextval({s}), props = EXCLUDED.props RETURNING etag"
            ).format(t=self.table, s=sql.Literal(self.etags.as_string())),
            (entity["PartitionKey"], entity["RowKey"], Jsonb(properties_of(entity))),
        ).fetchone()
        return str(found[0])

    @retried
    def upsert_many(self, partition, entities):
        with pool().connection() as connection:
            for entity in entities:
                self.write(connection, entity)

    @retried
    def create(self, entity):
        try:
            with pool().connection() as connection:
                found = connection.execute(
                    sql.SQL(
                        "INSERT INTO {t} (partition_key, row_key, etag, props) VALUES (%s, %s, nextval({s}), %s) RETURNING etag"
                    ).format(t=self.table, s=sql.Literal(self.etags.as_string())),
                    (entity["PartitionKey"], entity["RowKey"], Jsonb(properties_of(entity))),
                ).fetchone()
        except errors.UniqueViolation:
            raise RowExists(f"{entity['PartitionKey']}/{entity['RowKey']}") from None
        return str(found[0])

    @retried
    def replace(self, entity, etag):
        partition, row = entity["PartitionKey"], entity["RowKey"]
        with pool().connection() as connection:
            found = connection.execute(
                sql.SQL(
                    "UPDATE {t} SET etag = nextval({s}), props = %s WHERE partition_key = %s AND row_key = %s AND etag = %s RETURNING etag"
                ).format(t=self.table, s=sql.Literal(self.etags.as_string())),
                (Jsonb(properties_of(entity)), partition, row, int(etag)),
            ).fetchone()
            if found is None:
                exists = connection.execute(
                    sql.SQL("SELECT 1 FROM {} WHERE partition_key = %s AND row_key = %s").format(self.table),
                    (partition, row),
                ).fetchone()
                raise RowChanged(f"{partition}/{row}") if exists else RowNotFound(f"{partition}/{row}")
        return str(found[0])

    def delete(self, partition, row):
        self.delete_many(partition, [row])

    @retried
    def delete_many(self, partition, rows):
        with pool().connection() as connection:
            connection.execute(
                sql.SQL("DELETE FROM {} WHERE partition_key = %s AND row_key = ANY(%s)").format(self.table),
                (partition, list(rows)),
            )


class PostgresTables(TableBackend):
    def table(self, name):
        return PostgresTable(name)

    def create_tables(self, names):
        with pool().connection() as connection:
            for name in names:
                table = PostgresTable(name)
                connection.execute(sql.SQL("CREATE SEQUENCE IF NOT EXISTS {}").format(table.etags))
                connection.execute(
                    sql.SQL(
                        'CREATE TABLE IF NOT EXISTS {} (partition_key text COLLATE "C" NOT NULL, row_key text COLLATE "C" NOT NULL, '
                        "etag bigint NOT NULL, props jsonb NOT NULL, PRIMARY KEY (partition_key, row_key))"
                    ).format(table.table)
                )
                connection.execute(
                    sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} (row_key)").format(
                        sql.Identifier(f"{clients.table_name(name)}_row"), table.table
                    )
                )

    def drop_tables(self, names):
        with pool().connection() as connection:
            for name in names:
                table = PostgresTable(name)
                connection.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table.table))
                connection.execute(sql.SQL("DROP SEQUENCE IF EXISTS {}").format(table.etags))
