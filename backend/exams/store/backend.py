"""The table store every `store` module talks to: rows addressed by (partition, row) that hold string-keyed values.

A backend implements `Table`; `azure_tables.py` is the one for Azure Table Storage and Azurite. Queries are
described by `Where`, never by a query string, so another backend can answer them without parsing anything.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field


class RowNotFound(Exception):
    """A row that was asked for by its key does not exist."""


class RowExists(Exception):
    """`create` found the row already there."""


class RowChanged(Exception):
    """`replace` found the row changed since it was read (its etag no longer matches)."""


class Entity(dict):
    """A row as a dict (`PartitionKey`, `RowKey` and the columns); `etag` identifies the version that was read."""

    etag = ""


@dataclass(frozen=True)
class Where:
    """Which rows a query returns; every given condition must hold, and no condition means every row.

    `partition` and `row` are exact keys; `row_from` (included) and `row_to` (excluded) bound the row key;
    `rows` lists the row keys wanted in `partition`; `pairs` lists wanted (partition, row) keys.
    `equals` and `differs` compare columns; `either` keeps rows where at least one of its column groups equals.
    """

    partition: str | None = None
    row: str | None = None
    row_from: str | None = None
    row_to: str | None = None
    rows: Sequence[str] | None = None
    pairs: Sequence[tuple[str, str]] | None = None
    equals: Mapping[str, object] = field(default_factory=dict)
    differs: Mapping[str, object] = field(default_factory=dict)
    either: Sequence[Mapping[str, object]] = ()


class Table:
    """One table. Rows are replaced whole; a column that is missing from a row reads as absent."""

    name = ""  # the logical table name, set by `clients.table`

    def get(self, partition: str, row: str) -> Entity:
        """The row, or `RowNotFound`."""
        raise NotImplementedError

    def query(self, where: Where = Where(), select: Sequence[str] | None = None) -> Iterator[Entity]:
        """The rows that match; with `select` only those columns are read (name `PartitionKey` and `RowKey` when they are needed)."""
        raise NotImplementedError

    def upsert(self, entity: Mapping) -> str:
        """Write the row, replacing it if it exists; returns the new etag."""
        raise NotImplementedError

    def upsert_many(self, partition: str, entities: Iterable[Mapping]) -> None:
        """Write rows of one partition, as few round trips as the backend allows."""
        raise NotImplementedError

    def create(self, entity: Mapping) -> str:
        """Write a new row (returns its etag), or `RowExists`."""
        raise NotImplementedError

    def replace(self, entity: Mapping, etag: str) -> str:
        """Replace the row only if it still has this etag (returns the new one), else `RowChanged`; a missing row is `RowNotFound`."""
        raise NotImplementedError

    def delete(self, partition: str, row: str) -> None:
        """Remove the row; a missing row is not an error."""
        raise NotImplementedError

    def delete_many(self, partition: str, rows: Sequence[str]) -> None:
        """Remove rows of one partition; missing rows are not an error."""
        raise NotImplementedError


class TableBackend:
    """Creates the tables of one store."""

    def table(self, name: str) -> Table:
        raise NotImplementedError

    def create_tables(self, names: Iterable[str]) -> None:
        raise NotImplementedError

    def drop_tables(self, names: Iterable[str]) -> None:
        """Remove the tables and everything in them (tests)."""
        raise NotImplementedError
