"""The container backups are written to and read from."""

from exams.store import clients

DEFAULT_CONTAINER = "backups"


def backup_container():
    return clients.container(DEFAULT_CONTAINER)
