"""Finding backup archives in the container: the listing is the only index."""

from exams.backup import layout


def list_archives(container):
    """The blobs that are backup archives (with metadata), newest first; other blobs are ignored."""
    found = [blob for blob in container.list("certprepper-") if layout.stamp_of(blob.name)]
    return sorted(found, key=lambda blob: blob.name, reverse=True)
