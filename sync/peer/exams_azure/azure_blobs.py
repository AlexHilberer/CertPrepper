"""`Blobs` on Azure Blob Storage (and Azurite)."""

import base64

from azure.core.exceptions import HttpResponseError, ResourceExistsError, ResourceNotFoundError
from azure.storage.blob import BlobBlock, BlobServiceClient, ContentSettings

from exams.store import clients
from exams_azure import connection
from exams.store.blobs import BlobBackend, BlobInfo, Blobs
from exams.store.tables import number_key


# A finished PDF is up to about 50 MB and goes up in one request, which takes minutes on a home connection. The defaults
# (20 s to connect, 60 s to read) cut it off, so the limits are generous.
CLIENT_OPTIONS = {"connection_timeout": 120, "read_timeout": 1800}


def block_id(index):
    return base64.b64encode(number_key(index).encode()).decode()


class AzureBlobs(Blobs):
    def __init__(self, client):
        self.client = client

    def put(self, name, data, content_type, metadata=None):
        self.client.upload_blob(
            name,
            data,
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
            metadata=dict(metadata) if metadata else None,
            max_concurrency=4,
        )

    def get(self, name):
        try:
            return self.client.download_blob(name).readall()
        except ResourceNotFoundError:
            return None

    def read_range(self, name, offset, length):
        return self.client.download_blob(name, offset=offset, length=length).readall()

    def size_of(self, name):
        try:
            return self.client.get_blob_client(name).get_blob_properties().size
        except ResourceNotFoundError:
            return None

    def open_stream(self, name):
        try:
            stream = self.client.download_blob(name)
        except ResourceNotFoundError:
            return None
        return stream.chunks(), stream.properties.content_settings.content_type, stream.size

    def list(self, prefix=""):
        return [
            BlobInfo(blob.name, blob.size, dict(blob.metadata or {}))
            for blob in self.client.list_blobs(name_starts_with=prefix or None, include=["metadata"])
        ]

    def delete(self, name):
        try:
            self.client.delete_blob(name)
        except ResourceNotFoundError:
            pass

    def delete_prefix(self, prefix):
        for blob in list(self.client.list_blobs(name_starts_with=prefix)):
            self.delete(blob.name)

    def stage(self, name, index, data):
        self.client.get_blob_client(name).stage_block(block_id(index), data)

    def commit(self, name, count, content_type):
        try:
            self.client.get_blob_client(name).commit_block_list(
                [BlobBlock(block_id=block_id(index)) for index in range(count)],
                content_settings=ContentSettings(content_type=content_type),
            )
        except HttpResponseError as error:
            raise ValueError("A piece of the file is missing.") from error

    def discard_upload(self, name):
        client = self.client.get_blob_client(name)
        try:
            _, uncommitted = client.get_block_list("uncommitted")
        except ResourceNotFoundError:
            return
        if uncommitted:
            client.commit_block_list([BlobBlock(block_id=block.id) for block in uncommitted])
        self.delete(name)


class AzureBlobBackend(BlobBackend):
    def service(self):
        return connection.cached_client("blob", BlobServiceClient, **CLIENT_OPTIONS)

    def container(self, name):
        return AzureBlobs(self.service().get_container_client(clients.container_name(name)))

    def create_containers(self, names):
        for name in names:
            try:
                self.service().create_container(clients.container_name(name))
            except ResourceExistsError:
                pass

    def drop_containers(self, names):
        for name in names:
            self.service().delete_container(clients.container_name(name))
