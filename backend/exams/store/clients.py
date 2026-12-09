import os

from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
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


BACKENDS = {
    "tables": (
        "STORE_BACKEND",
        {
            "azure_tables": "exams.store.azure_tables.AzureTables",
            "postgres": "exams.store.postgres_tables.PostgresTables",
        },
    ),
    "blobs": (
        "BLOB_BACKEND",
        {
            "azure_blobs": "exams.store.azure_blobs.AzureBlobBackend",
            "filesystem": "exams.store.filesystem_blobs.FilesystemBlobBackend",
        },
    ),
    "queues": (
        "QUEUE_BACKEND",
        {
            "azure_queues": "exams.store.azure_queues.AzureQueueBackend",
            "postgres": "exams.store.postgres_queues.PostgresQueueBackend",
        },
    ),
}


def backend_of(kind):
    """The store of one kind (tables, blobs, queues) named by its setting: a short name or a dotted path (one per process)."""
    if kind not in _clients:
        setting, known = BACKENDS[kind]
        name = getattr(settings, setting)
        _clients[kind] = import_string(known.get(name, name))()
    return _clients[kind]


def table_backend():
    return backend_of("tables")


def table_name(name):
    return f"{settings.STORAGE_PREFIX}{name}"


def container_name(name):
    return f"{settings.STORAGE_PREFIX}{name}".lower().replace("_", "-")


def table(name):
    found = table_backend().table(name)
    found.name = name
    return found


def queue(name):
    return backend_of("queues").queue(name)


def container(name):
    return backend_of("blobs").container(name)


def create_storage():
    table_backend().create_tables(TABLES)
    backend_of("blobs").create_containers(CONTAINERS)
    backend_of("queues").create_queues(QUEUES)
