"""Deleting a person: their account and their own data go; what they submitted (questions, flags,
panels, finished imports) stays.
"""

from exams.store import attempts, imports, notes, progress, study, users
from exams.store import mcp_vault as vault
from exams.store.tables import delete_partition


def blocking_reason(user):
    """Why this person cannot be deleted now (said to the admin), or None."""
    if any(job.status in imports.ACTIVE for job in imports.list_jobs(user.username)):
        return f"{user.username} has an import in progress; wait until it is done or delete it first."
    return None


def delete_user(user):
    """The account first, so a late write finds no user; then progress, exam history and connected assistants."""
    users.delete_user(user.id)
    delete_partition(progress.PROGRESS, user.id)
    delete_partition(study.STUDY, user.id)
    delete_partition(notes.NOTES, user.id)
    attempts.delete_for_user(user.id)
    for row in vault.rows_of(vault.TOKENS, user=user.id):
        vault.drop(vault.TOKENS, row["row"])
