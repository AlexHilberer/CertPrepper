"""Where the OAuth side of the MCP server keeps its records: registered apps, pending sign-ins,
one-time codes and hashed tokens, each with an expiry.
"""

import hashlib
import time

from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.documents import decode, encode
from exams.store.tables import delete_row

CLIENTS, STATES, CODES, TOKENS = "mcpclients", "mcpstates", "mcpcodes", "mcptokens"
PARTITION = "p"


def digest(secret):
    """What is stored instead of a token or code, so a leaked table gives nobody a way in."""
    return hashlib.sha256(secret.encode()).hexdigest()


def put(table_key, row, document, lifetime=None, **columns):
    document = {**document, "expires_at": time.time() + lifetime if lifetime else None}
    table(table_key).upsert(encode(PARTITION, row, document, columns))


def fetch(table_key, row):
    """The record, or None when it is missing or expired (an expired one is removed)."""
    try:
        document = decode(table(table_key).get(PARTITION, row))
    except RowNotFound:
        return None
    if document.get("expires_at") and document["expires_at"] < time.time():
        drop(table_key, row)
        return None
    return document


def drop(table_key, row):
    delete_row(table_key, PARTITION, row)


def take(table_key, row):
    """The record, removed at the same time: for things that may be used once."""
    document = fetch(table_key, row)
    if document is not None:
        drop(table_key, row)
    return document


def count(table_key):
    return sum(1 for _ in table(table_key).query(Where(partition=PARTITION), select=["RowKey"]))


def rows_of(table_key, user, kind=None, client=None):
    """A user's records, optionally only of one kind or one client."""
    equals = {"user": user}
    for name, value in (("kind", kind), ("client", client)):
        if value is not None:
            equals[name] = value
    return [decode(row) | {"row": row["RowKey"]} for row in table(table_key).query(Where(equals=equals))]
