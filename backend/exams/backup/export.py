"""Writes a backup: one zip archive holding every table as JSON lines, the images and a manifest."""

import json
import os
import zipfile

from config.system_config import setting
from exams.backup import archives, layout, tables
from exams.store import clients


def write_table(archive, name):
    """Writes one table as `tables/<name>.parquet`; returns its row count, size and mixed-type columns."""
    with layout.scratch_file(".parquet") as path:
        info = tables.write_file(path, name)
        archive.write(path, f"tables/{name}.parquet", compress_type=zipfile.ZIP_STORED)
        return {"rows": info["rows"], "bytes": os.path.getsize(path), "tagged_columns": info["tagged"]}


def write_images(archive, container_name, say):
    """Streams every image of one container into `images/<container>/`; returns [{name, size}]."""
    source = clients.container(container_name)
    listed = []
    for blob in source.list():
        size = 0
        with archive.open(f"images/{container_name}/{blob.name}", "w", force_zip64=True) as out:
            for chunk in source.open_stream(blob.name)[0]:
                out.write(chunk)
                size += len(chunk)
        listed.append({"name": blob.name, "size": size})
    say(f"  {container_name}: {len(listed)} files")
    return listed


def prune(target, keep, say):
    """Removes the oldest archives beyond `keep`."""
    for blob in archives.list_archives(target)[keep:] if keep else []:
        target.delete(blob.name)
        say(f"  removed the old backup {layout.stamp_of(blob.name)}")


def backup(target, keep=None, include_exports=False, say=print):
    """Writes a new backup archive into `target` (a container client) and returns its stamp."""
    keep = setting("backup", "keep") if keep is None else keep
    stamp = layout.new_stamp()
    say(f"Backup {stamp}")
    written = {}
    with layout.scratch_file(".zip") as path:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            for name in layout.tables_of(include_exports):
                written[name] = write_table(archive, name)
                say(f"  {name}: {written[name]['rows']} rows")
            images = {name: write_images(archive, name, say) for name in layout.containers_of(include_exports)}
            manifest = {
                "format": layout.FORMAT,
                "stamp": stamp,
                "includes_exports": include_exports,
                "tables": written,
                "images": images,
            }
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        metadata = {
            "rows": sum(table["rows"] for table in written.values()),
            "tables": len(written),
            "images": sum(len(listed) for listed in images.values()),
            "bytes": sum(table["bytes"] for table in written.values())
            + sum(image["size"] for listed in images.values() for image in listed),
            "includes_exports": "1" if include_exports else "0",
            "format": layout.FORMAT,
        }
        with open(path, "rb") as source:
            target.put(
                layout.archive_name(stamp), source, "application/zip", metadata={k: str(v) for k, v in metadata.items()}
            )
    prune(target, keep, say)
    say(f"Backup {stamp} is complete.")
    return stamp
