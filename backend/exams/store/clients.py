import os

from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from azure.storage.blob import BlobServiceClient
from azure.storage.queue import QueueServiceClient
from django.conf import settings
from django.utils.module_loading import import_string

TABLES = [
    "providers",
    "exams",
    "panels",
    "questions",
    "users",
    "exports",
    "progress",
    "study",
    "notes",
    "attempts",
    "flags",
    "embeddings",
    "qchecks",
    "imports",
    "importitems",
    "mcpclients",
    "mcpstates",
    "mcpcodes",
    "mcptokens",
    "backuprequests",
]
CONTAINERS = ["media", "uploads", "exports", "imports", "backups"]
QUEUES = ["export-requests", "import-jobs", "import-commit", "import-embed", "verify-requests", "backup-requests"]


def account_url(service):
    return f"https://{settings.STORAGE_ACCOUNT_NAME}.{service}.core.windows.net"


_clients = {}


def credential():
    """The app's managed identity when Azure names it (no probing of other sources, which costs a cold start); else the default chain."""
    client_id = os.environ.get("AZURE_CLIENT_ID")
    return ManagedIdentityCredential(client_id=client_id) if client_id else DefaultAzureCredential()


def cached_client(kind, service_class):
    """One client per service and account for the whole process, so connections and credentials are reused."""
    key = (kind, settings.STORAGE_CONNECTION_STRING, settings.STORAGE_ACCOUNT_NAME)
    if key not in _clients:
        _clients[key] = (
            service_class.from_connection_string(settings.STORAGE_CONNECTION_STRING)
            if settings.STORAGE_CONNECTION_STRING
            else service_class(account_url(kind), credential=credential())
        )
    return _clients[key]


TABLE_BACKENDS = {"azure_tables": "exams.store.azure_tables.AzureTables"}


def table_backend():
    """The table store chosen by `STORE_BACKEND` (one per process)."""
    if "tables" not in _clients:
        _clients["tables"] = import_string(TABLE_BACKENDS[settings.STORE_BACKEND])()
    return _clients["tables"]


def blob_service():
    return cached_client("blob", BlobServiceClient)


def queue_service():
    return cached_client("queue", QueueServiceClient)


def table_name(name):
    return f"{settings.STORAGE_PREFIX}{name}"


def container_name(name):
    return f"{settings.STORAGE_PREFIX}{name}".lower().replace("_", "-")


def table(name):
    return table_backend().table(name)


def queue(name):
    return queue_service().get_queue_client(container_name(name))


def container(name):
    return blob_service().get_container_client(container_name(name))


def create_storage():
    table_backend().create_tables(TABLES)
    for service, create, names in (
        (blob_service(), "create_container", CONTAINERS),
        (queue_service(), "create_queue", QUEUES),
    ):
        for name in names:
            try:
                getattr(service, create)(container_name(name))
            except ResourceExistsError:
                pass
