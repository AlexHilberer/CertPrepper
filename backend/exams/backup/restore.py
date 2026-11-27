"""Reads a backup archive into this system: every table, then the images; refuses a system that already
holds data unless told to overwrite.
"""

import json
import shutil
import zipfile
from contextlib import contextmanager

from exams.backup import archives, layout, tables
from exams.store import clients, memo

BATCH_ROWS = 100
BATCH_BYTES = 3_000_000
CHUNK = 1 << 20


class RestoreRefused(Exception):
    pass


def chosen_backup(source, backup):
    """The stamp of `backup` (a stamp, or `latest`), which must exist."""
    if backup == "latest":
        found = archives.list_archives(source)
        if not found:
            raise RestoreRefused("There is no backup")
        if archives.is_archived(found[0]):
            raise RestoreRefused(archives.ARCHIVE_TIER_TEXT)
        return layout.stamp_of(found[0].name)
    if not layout.is_stamp(backup):
        raise RestoreRefused(f"{backup!r} is not the name of a backup (they look like 20261103T020000Z)")
    properties = archives.archive_properties(source, backup)
    if properties is None:
        raise RestoreRefused(f"Backup {backup} does not exist")
    if archives.is_archived(properties):
        raise RestoreRefused(archives.ARCHIVE_TIER_TEXT)
    return backup


@contextmanager
def opened_archive(source, stamp):
    """The downloaded archive of `stamp` as an open ZipFile."""
    with layout.scratch_file(".zip") as path:
        with open(path, "wb") as out:
            source.download_blob(layout.archive_name(stamp)).readinto(out)
        with zipfile.ZipFile(path) as archive:
            yield archive


def is_empty():
    return next(iter(clients.table("exams").query_entities("PartitionKey ne ''", select=["RowKey"])), None) is None


@contextmanager
def table_file(archive, name):
    """The rows announced by the file's metadata and a generator of its entities; the member is copied to a
    temporary file because Parquet needs to seek.
    """
    with layout.scratch_file(".parquet") as path:
        with archive.open(f"tables/{name}.parquet") as member, open(path, "wb") as out:
            shutil.copyfileobj(member, out, CHUNK)
        yield tables.read_file(path)


def entity_size(entity):
    return sum(len(key) + (len(value) if isinstance(value, (str, bytes)) else 8) for key, value in entity.items())


def restore_table(archive, name):
    """Upserts every row of one table in transactions per partition; returns the row count."""
    table, rows, batch, size, partition = clients.table(name), 0, [], 0, None

    def flush():
        nonlocal batch, size
        if batch:
            table.submit_transaction(batch)
        batch, size = [], 0

    with table_file(archive, name) as (_, entities):
        for entity in entities:
            weight = entity_size(entity)
            if entity["PartitionKey"] != partition or len(batch) == BATCH_ROWS or size + weight > BATCH_BYTES:
                flush()
                partition = entity["PartitionKey"]
            batch.append(("upsert", entity, {"mode": "replace"}))
            size += weight
            rows += 1
        flush()
    return rows


def restore_images(archive, container_name, listed, say):
    target = clients.container(container_name)
    for image in listed:
        with archive.open(f"images/{container_name}/{image['name']}") as data:
            target.upload_blob(image["name"], data, overwrite=True)
    say(f"  {container_name}: {len(listed)} images")


def manifest_of(archive):
    return json.loads(archive.read("manifest.json"))


def restore(source, backup="latest", overwrite=False, say=print, skip_tables=()):
    """Restores `backup` (a stamp, or `latest`) from `source` (a container client) into this system, leaving
    out the tables in `skip_tables`, and returns the manifest.
    """
    stamp = chosen_backup(source, backup)
    with opened_archive(source, stamp) as archive:
        manifest = manifest_of(archive)
        if manifest.get("format") != layout.FORMAT:
            raise RestoreRefused(f"Unknown backup format {manifest.get('format')!r}.")
        clients.create_storage()
        if not overwrite and not is_empty():
            raise RestoreRefused(
                "This system already holds data. Restore into a fresh one, or pass --overwrite to write the backup over it."
            )
        say(f"Restoring {stamp}")
        for name, info in manifest["tables"].items():
            if name in skip_tables:
                say(f"  {name}: skipped")
                continue
            rows = restore_table(archive, name)
            say(f"  {name}: {rows} rows")
            if rows != info["rows"]:
                raise RestoreRefused(
                    f"{name} holds {rows} rows in the backup file but its manifest says {info['rows']}; the backup is damaged."
                )
        for container_name, listed in manifest["images"].items():
            restore_images(archive, container_name, listed, say)
    memo.clear_all()
    say(f"Restored {stamp}.")
    return manifest


def read_table_rows(archive, name):
    """Row count of a table file read completely (every row group); the metadata must agree."""
    with table_file(archive, name) as (announced, entities):
        rows = sum(1 for _ in entities)
    if rows != announced:
        raise ValueError(f"the file announces {announced} rows but holds {rows}")
    return rows


def read_image_size(archive, member):
    """Bytes of an archive member read completely (the zip checks its CRC)."""
    size = 0
    with archive.open(member) as data:
        while chunk := data.read(CHUNK):
            size += len(chunk)
    return size


def verify(source, backup="latest", say=print):
    """Reads a backup completely without writing anything to this system; returns the list of problems."""
    stamp = chosen_backup(source, backup)
    try:
        with opened_archive(source, stamp) as archive:
            try:
                manifest = manifest_of(archive)
            except Exception as error:
                return [f"manifest.json cannot be read ({error})"]
            if manifest.get("format") != layout.FORMAT:
                return [f"Unknown backup format {manifest.get('format')!r}."]
            problems, rows, images = [], 0, 0
            for name, info in manifest["tables"].items():
                try:
                    found = read_table_rows(archive, name)
                except Exception as error:
                    problems.append(f"{name}: cannot be read ({error})")
                    continue
                rows += found
                if found != info["rows"]:
                    problems.append(f"{name}: {found} rows in the file, {info['rows']} in the manifest")
            for container_name, listed in manifest["images"].items():
                for image in listed:
                    images += 1
                    label = f"{container_name}/{image['name']}"
                    try:
                        size = read_image_size(archive, f"images/{container_name}/{image['name']}")
                    except KeyError:
                        problems.append(f"{label}: image missing")
                        continue
                    except Exception as error:
                        problems.append(f"{label}: cannot be read ({error})")
                        continue
                    if size != image["size"]:
                        problems.append(f"{label}: {size} bytes, the manifest says {image['size']}")
    except zipfile.BadZipFile as error:
        return [f"The archive cannot be read ({error})"]
    say(f"Backup {stamp}: {len(manifest['tables'])} tables, {rows} rows, {images} images checked")
    for problem in problems:
        say(f"  problem: {problem}")
    return problems
