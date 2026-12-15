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
    "syncstate",
]
CONTAINERS = ["media", "uploads", "exports", "imports", "backups"]
QUEUES = ["export-requests", "import-jobs", "import-commit", "import-embed", "verify-requests", "backup-requests"]


_clients = {}


BACKENDS = {
    "tables": (
        "STORE_BACKEND",
        {
            "postgres": "exams.store.postgres_tables.PostgresTables",
        },
    ),
    "blobs": (
        "BLOB_BACKEND",
        {
            "filesystem": "exams.store.filesystem_blobs.FilesystemBlobBackend",
        },
    ),
    "queues": (
        "QUEUE_BACKEND",
        {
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
