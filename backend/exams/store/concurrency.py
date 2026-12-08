from exams.core.errors import UpdateConflict
from exams.store.backend import RowChanged, RowExists, RowNotFound
from exams.store.documents import decode, encode

ATTEMPTS = 5


def modify(table_client, partition, row, change, create=None):
    """Read an entity, let `change(entity)` return the entity to write, and store it only if nobody
    wrote in between (else read again; `create()` starts a missing row).
    """
    for _ in range(ATTEMPTS):
        try:
            stored = table_client.get(partition, row)
        except RowNotFound:
            if create is None:
                raise
            stored = None
        updated = change(create() if stored is None else stored)
        try:
            if stored is None:
                table_client.create(updated)
            else:
                table_client.replace(updated, stored.etag)
        except (RowChanged, RowExists):
            continue
        return updated
    raise UpdateConflict(f"{partition}/{row} kept changing; gave up after {ATTEMPTS} attempts")


def modify_record(table_client, partition, row, record_class, change, create=None, columns=None):
    """`modify` for an entity holding one record document: `change(record)` edits it in place,
    `create()` starts a missing row, `columns(record)` gives its light columns.
    """

    def entity_of(record):
        return encode(partition, row, record.to_dict(), columns(record) if columns else None)

    def apply(entity):
        record = record_class.from_dict(decode(entity))
        change(record)
        saved.append(record)
        return entity_of(record)

    saved = []
    modify(table_client, partition, row, apply, create and (lambda: entity_of(create())))
    return saved[-1]
