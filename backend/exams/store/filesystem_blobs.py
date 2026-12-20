"""`Blobs` on a local folder: one directory per container under `BLOB_ROOT`; content type and metadata sit in a sidecar file."""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from django.conf import settings

from exams.store import clients
from exams.store.blobs import BlobBackend, BlobInfo, Blobs

SIDECAR = ".meta"
STAGED = ".staged"
CHUNK = 64 * 1024


class FilesystemBlobs(Blobs):
    def __init__(self, root):
        self.root = Path(root)

    def path(self, name):
        path = (self.root / name).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError(f"Not a blob name: {name}")
        return path

    def sidecar(self, name):
        path = self.path(name)
        return path.with_name(path.name + SIDECAR)

    def put(self, name, data, content_type, metadata=None):
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".part-")
        with os.fdopen(handle, "wb") as out:
            if isinstance(data, bytes):
                out.write(data)
            else:
                shutil.copyfileobj(data, out, CHUNK)
        os.replace(temporary, path)
        self._publish_mode(path)
        self.sidecar(name).write_text(json.dumps({"content_type": content_type, "metadata": dict(metadata or {})}))

    @staticmethod
    def _publish_mode(path):
        # Other local services mount the blob folder and read the files as their own user.
        os.chmod(path, 0o644)

    def get(self, name):
        try:
            return self.path(name).read_bytes()
        except (FileNotFoundError, IsADirectoryError):
            return None

    def read_range(self, name, offset, length):
        with self.path(name).open("rb") as handle:
            handle.seek(offset)
            return handle.read(length)

    def size_of(self, name):
        path = self.path(name)
        return path.stat().st_size if path.is_file() else None

    def info(self, name):
        try:
            return json.loads(self.sidecar(name).read_text())
        except FileNotFoundError:
            return {"content_type": "application/octet-stream", "metadata": {}}

    def open_stream(self, name):
        path = self.path(name)
        if not path.is_file():
            return None

        def chunks():
            with path.open("rb") as handle:
                while block := handle.read(CHUNK):
                    yield block

        return chunks(), self.info(name)["content_type"], path.stat().st_size

    def list(self, prefix=""):
        found = []
        for path in sorted(self.root.rglob("*")):
            if not path.is_file() or path.name.endswith(SIDECAR) or path.name.startswith(".part-"):
                continue
            name = path.relative_to(self.root).as_posix()
            if name.startswith(STAGED + "/") or not name.startswith(prefix):
                continue
            found.append(BlobInfo(name, path.stat().st_size, self.info(name)["metadata"]))
        return found

    def delete(self, name):
        self.path(name).unlink(missing_ok=True)
        self.sidecar(name).unlink(missing_ok=True)

    def delete_prefix(self, prefix):
        for blob in self.list(prefix):
            self.delete(blob.name)

    def staged(self, name):
        return self.root / STAGED / hashlib.sha256(name.encode()).hexdigest()

    def stage(self, name, index, data):
        folder = self.staged(name)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{index:06d}").write_bytes(data)

    def commit(self, name, count, content_type):
        folder = self.staged(name)
        pieces = [folder / f"{index:06d}" for index in range(count)]
        if not all(piece.is_file() for piece in pieces):
            raise ValueError("A piece of the file is missing.")
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".part-")
        with os.fdopen(handle, "wb") as out:
            for piece in pieces:
                with piece.open("rb") as source:
                    shutil.copyfileobj(source, out, CHUNK)
        os.replace(temporary, path)
        self._publish_mode(path)
        self.sidecar(name).write_text(json.dumps({"content_type": content_type, "metadata": {}}))
        shutil.rmtree(folder, ignore_errors=True)

    def discard_upload(self, name):
        shutil.rmtree(self.staged(name), ignore_errors=True)
        self.delete(name)


class FilesystemBlobBackend(BlobBackend):
    def folder(self, name):
        return Path(settings.BLOB_ROOT) / clients.container_name(name)

    def container(self, name):
        return FilesystemBlobs(self.folder(name))

    def create_containers(self, names):
        for name in names:
            self.folder(name).mkdir(parents=True, exist_ok=True)

    def drop_containers(self, names):
        for name in names:
            shutil.rmtree(self.folder(name), ignore_errors=True)
