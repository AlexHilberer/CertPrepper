"""`Table` on Azure Table Storage (and Azurite): queries become OData filters with parameters."""

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
from azure.data.tables import EdmType, EntityProperty, TableServiceClient, TableTransactionError

from exams.store import clients
from exams_azure import connection
from exams.store.backend import Entity, RowChanged, RowExists, RowNotFound, Table, TableBackend, Where

BATCH_SIZE = 100
BATCH_BYTES = 3_000_000
FETCH_SIZE = 40


def to_stored(entity):
    """The row as Azure takes it: integers beyond 32 bits must say they are Int64."""
    return {
        key: EntityProperty(value, EdmType.INT64)
        if isinstance(value, int) and not isinstance(value, bool) and not -(2**31) <= value < 2**31
        else value
        for key, value in entity.items()
    }


def entity_of(stored):
    entity = Entity({key: value.value if isinstance(value, EntityProperty) else value for key, value in stored.items()})
    entity.etag = stored.metadata["etag"]
    return entity


def condition_of(where, parameters, rows=None, pairs=None):
    """The OData filter of `where` (parameters are added to `parameters`); `rows` and `pairs` are one chunk of its key lists."""
    terms = []

    def bind(value):
        name = f"p{len(parameters)}"
        parameters[name] = value
        return f"@{name}"

    for column, value in (("PartitionKey", where.partition), ("RowKey", where.row)):
        if value is not None:
            terms.append(f"{column} eq {bind(value)}")
    if where.row_from is not None:
        terms.append(f"RowKey ge {bind(where.row_from)}")
    if where.row_to is not None:
        terms.append(f"RowKey lt {bind(where.row_to)}")
    if rows is not None:
        terms.append("( " + " or ".join(f"RowKey eq {bind(row)}" for row in rows) + " )")
    if pairs is not None:
        terms.append(
            "( " + " or ".join(f"( PartitionKey eq {bind(p)} and RowKey eq {bind(r)} )" for p, r in pairs) + " )"
        )
    terms += [f"{column} eq {bind(value)}" for column, value in where.equals.items()]
    terms += [f"{column} ne {bind(value)}" for column, value in where.differs.items()]
    if where.either:
        groups = (
            " and ".join(f"{column} eq {bind(value)}" for column, value in group.items()) for group in where.either
        )
        terms.append("( " + " or ".join(groups) + " )")
    return " and ".join(terms) or "PartitionKey ne ''"


class AzureTable(Table):
    def __init__(self, client):
        self.client = client

    def get(self, partition, row):
        try:
            return entity_of(self.client.get_entity(partition, row))
        except ResourceNotFoundError:
            raise RowNotFound(f"{partition}/{row}") from None

    def query(self, where=Where(), select=None):
        keys = [("rows", where.rows), ("pairs", where.pairs)]
        (name, wanted) = next(((name, wanted) for name, wanted in keys if wanted is not None), (None, None))
        chunks = (
            [None]
            if name is None
            else [wanted[start : start + FETCH_SIZE] for start in range(0, len(wanted), FETCH_SIZE)]
        )
        for chunk in chunks:
            parameters = {}
            text = condition_of(where, parameters, **({name: chunk} if name else {}))
            try:
                for stored in self.client.query_entities(
                    text, parameters=parameters, select=list(select) if select else None
                ):
                    yield entity_of(stored)
            except ResourceNotFoundError:
                raise RowNotFound("the table does not exist") from None

    def upsert(self, entity):
        return self.client.upsert_entity(to_stored(entity), mode="replace")["etag"]

    def upsert_many(self, partition, entities):
        batch, size = [], 0
        for entity in entities:
            entity_size = sum(len(value) for value in entity.values() if isinstance(value, str))
            if batch and (len(batch) == BATCH_SIZE or size + entity_size > BATCH_BYTES):
                self.client.submit_transaction(batch)
                batch, size = [], 0
            batch.append(("upsert", to_stored(entity), {"mode": "replace"}))
            size += entity_size
        if batch:
            self.client.submit_transaction(batch)

    def create(self, entity):
        try:
            return self.client.create_entity(to_stored(entity))["etag"]
        except ResourceExistsError:
            raise RowExists(f"{entity['PartitionKey']}/{entity['RowKey']}") from None

    def replace(self, entity, etag):
        try:
            return self.client.update_entity(
                to_stored(entity), mode="replace", etag=etag, match_condition=MatchConditions.IfNotModified
            )["etag"]
        except ResourceModifiedError:
            raise RowChanged(f"{entity['PartitionKey']}/{entity['RowKey']}") from None
        except ResourceNotFoundError:
            raise RowNotFound(f"{entity['PartitionKey']}/{entity['RowKey']}") from None

    def delete(self, partition, row):
        try:
            self.client.delete_entity(partition, row)
        except ResourceNotFoundError:
            pass

    def delete_many(self, partition, rows):
        for start in range(0, len(rows), BATCH_SIZE):
            group = rows[start : start + BATCH_SIZE]
            try:
                self.client.submit_transaction(
                    [("delete", {"PartitionKey": partition, "RowKey": row}) for row in group]
                )
            except TableTransactionError:
                for row in group:
                    self.delete(partition, row)


class AzureTables(TableBackend):
    def service(self) -> TableServiceClient:
        return connection.cached_client("table", TableServiceClient)

    def table(self, name):
        return AzureTable(self.service().get_table_client(clients.table_name(name)))

    def create_tables(self, names):
        for name in names:
            self.service().create_table_if_not_exists(clients.table_name(name))

    def drop_tables(self, names):
        for name in names:
            self.service().delete_table(clients.table_name(name))
