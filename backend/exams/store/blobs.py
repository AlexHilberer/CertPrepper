"""The blob store every `store` module talks to: named byte objects in containers (media, uploads, exports, imports, backups).

A backend implements `Blobs` for one container and `BlobBackend` creates them; `filesystem_blobs.py` is the folder one.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import BinaryIO


@dataclass(frozen=True)
class BlobInfo:
    name: str
    size: int
    metadata: Mapping[str, str] = field(default_factory=dict)


class Blobs:
    """One container. Missing blobs read as `None`; deleting a missing blob is not an error."""

    def put(
        self, name: str, data: bytes | BinaryIO, content_type: str, metadata: Mapping[str, str] | None = None
    ) -> None:
        """Write the blob (bytes or a file object read to its end), replacing any earlier one."""
        raise NotImplementedError

    def get(self, name: str) -> bytes | None:
        raise NotImplementedError

    def read_range(self, name: str, offset: int, length: int) -> bytes:
        raise NotImplementedError

    def size_of(self, name: str) -> int | None:
        raise NotImplementedError

    def open_stream(self, name: str) -> tuple[Iterator[bytes], str, int] | None:
        """(chunks, content_type, size), or None when the blob does not exist."""
        raise NotImplementedError

    def list(self, prefix: str = "") -> list[BlobInfo]:
        """Blobs whose name starts with `prefix`, with their metadata."""
        raise NotImplementedError

    def delete(self, name: str) -> None:
        raise NotImplementedError

    def delete_prefix(self, prefix: str) -> None:
        raise NotImplementedError

    def stage(self, name: str, index: int, data: bytes) -> None:
        """Upload one piece of a large blob; it becomes visible once `commit` lists it."""
        raise NotImplementedError

    def commit(self, name: str, count: int, content_type: str) -> None:
        """Join pieces 0..count-1 into the blob; `ValueError` when a piece was never uploaded."""
        raise NotImplementedError

    def discard_upload(self, name: str) -> None:
        """Remove a blob and any pieces of it that were staged but never committed."""
        raise NotImplementedError


class BlobBackend:
    def container(self, name: str) -> Blobs:
        raise NotImplementedError

    def create_containers(self, names: Iterable[str]) -> None:
        raise NotImplementedError

    def drop_containers(self, names: Iterable[str]) -> None:
        """Remove the containers and everything in them (tests)."""
        raise NotImplementedError
