from exams.store.backend import RowChanged, Where
from exams.store.clients import table
from exams.store.concurrency import modify_record
from exams.store.documents import decode
from exams.store.records import User
from exams.store.tables import delete_row, get_record, list_records, save_record

USERS, USER_PARTITION = "users", "u"
USERNAME_COLUMN = "username_lower"


def list_users():
    return sorted(list_records(USERS, USER_PARTITION, User), key=lambda user: user.username.lower())


def get_user(user_id):
    return get_record(USERS, USER_PARTITION, user_id, User)


def shown_names(users):
    return {user.username: user.shown_name for user in users}


def columns_of(user):
    return {USERNAME_COLUMN: user.username.lower()}


def find_user(username):
    """The user with this name (any case): one filtered read when the rows carry `username_lower`, else, or when
    that finds nobody (rows not indexed yet), the full scan, so an unmigrated store answers the same.
    """
    wanted = username.lower()
    for user in list_records(USERS, USER_PARTITION, User, Where(equals={USERNAME_COLUMN: wanted})):
        if user.username.lower() == wanted:
            return user
    return next((user for user in list_users() if user.username.lower() == wanted), None)


def index_usernames():
    """Write the `username_lower` column into every user row where it is missing or wrong (the migration of
    rows saved before the column existed; safe to repeat). Returns how many rows it changed.
    """
    client, changed = table(USERS), 0
    for entity in list(client.query(Where(partition=USER_PARTITION))):
        wanted = User.from_dict(decode(entity)).username.lower()
        for _ in range(3):
            if entity.get(USERNAME_COLUMN) == wanted:
                break
            try:
                client.replace({**entity, USERNAME_COLUMN: wanted}, entity.etag)
                changed += 1
                break
            except RowChanged:
                entity = client.get(USER_PARTITION, entity["RowKey"])
                wanted = User.from_dict(decode(entity)).username.lower()
    return changed


def update_user(user_id, change, create=None):
    """Change a stored user in place (`change(user)`), safe against concurrent saves; `create()` makes
    the user if missing.
    """
    return modify_record(table(USERS), USER_PARTITION, user_id, User, change, create, columns=columns_of)


def save_user(user):
    save_record(USERS, USER_PARTITION, user.id, user, columns_of(user))


def delete_user(user_id):
    delete_row(USERS, USER_PARTITION, user_id)
