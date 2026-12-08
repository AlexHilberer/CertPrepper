"""What a backup contains and how one row of a table is written as a line of text."""

import base64
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone

from azure.data.tables import EdmType, EntityProperty

from exams.store.clients import TABLES

FORMAT = "certprepper-backup/v2"
# Working data of imports is not backed up; PDF state (table and files) is only backed up together.
SKIPPED_TABLES = (
    "imports",
    "importitems",
    "exports",
    "mcpclients",
    "mcpstates",
    "mcpcodes",
    "mcptokens",
    "backuprequests",
)
IMAGE_CONTAINERS = ("media", "uploads")
EXPORT_CONTAINER = "exports"
STAMP = "%Y%m%dT%H%M%SZ"


def tables_of(include_exports):
    return [name for name in TABLES if name not in SKIPPED_TABLES or (include_exports and name == "exports")]


def containers_of(include_exports):
    return [*IMAGE_CONTAINERS, *([EXPORT_CONTAINER] if include_exports else [])]


def new_stamp():
    return datetime.now(timezone.utc).strftime(STAMP)


def is_stamp(text):
    try:
        datetime.strptime(text, STAMP)
        return True
    except ValueError:
        return False


def archive_name(stamp):
    return f"certprepper-{stamp}.zip"


def stamp_of(name):
    """The stamp of a backup archive's blob name, or None when the name is not one."""
    stamp = name.removeprefix("certprepper-").removesuffix(".zip")
    return stamp if name == archive_name(stamp) and is_stamp(stamp) else None


@contextmanager
def scratch_file(suffix):
    """The path of an empty temporary file, removed afterwards."""
    handle, path = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    try:
        yield path
    finally:
        os.unlink(path)


def encode_value(value):
    if isinstance(value, bytes):
        return {"$b": base64.b64encode(value).decode()}
    if isinstance(value, datetime):
        return {"$d": value.isoformat()}
    if isinstance(value, EntityProperty):
        return {"$i64": value.value}
    return value


def decode_value(value):
    if isinstance(value, dict):
        if "$b" in value:
            return base64.b64decode(value["$b"])
        if "$d" in value:
            return datetime.fromisoformat(value["$d"])
        if "$i64" in value:
            return EntityProperty(value["$i64"], EdmType.INT64)
    return value
