"""Users and their documents: people are matched by email, their data is joined per question."""

from exams.peersync import documents

DOC_KINDS = ("progress", "study", "notes", "attempts", "flags")
UNSYNCED_USER_FIELDS = ("password_hash",)


def person_of(user):
    return user["email"].strip().lower() if user.get("email", "").strip() else f"id:{user['id']}"


def group_people(users, excluded, shared_ids=frozenset()):
    """{person: [users, first id first]}; people on the exclusion list (ids, names or emails) are left out.

    A user id both systems hold is one person whatever the emails say (an email may have changed on one side).
    """
    people = {}
    for user in users:
        if {user["id"], user["username"].lower(), user.get("email", "").lower()} & excluded:
            continue
        person = f"id:{user['id']}" if user["id"] in shared_ids else person_of(user)
        people.setdefault(person, []).append(user)
    return {person: sorted(found, key=lambda user: user["id"]) for person, found in people.items()}


def new_user(source, target_users):
    """A person who exists only on the other system: same id, no password, no rights."""
    return {
        **source,
        "id": source["id"],
        "role": "user",
        "maintained_exams": [],
        "password_hash": "",
    }


def docs_of(snapshot, ids):
    """{kind: {exam: document}} of these user ids, folded into one document per exam."""
    found = {kind: {} for kind in DOC_KINDS}
    for row in snapshot["progress"]:
        if row["user"] in ids:
            put(found["progress"], row["exam"], row, "progress")
    for row in snapshot["study"]:
        if row["user"] in ids:
            put(found["study"], row["exam"], row, "study")
    for row in snapshot["notes"]:
        if row["user"] in ids:
            put(
                found["notes"],
                row["exam"],
                {str(row["number"]): {"text": row["text"], "updated_at": row["updated_at"]}},
                "notes",
            )
    for row in snapshot["attempts"]:
        if row["user"] in ids:
            put(found["attempts"], row["exam"], {row["id"]: row}, "attempts")
    for row in snapshot["flags"]:
        if row["user"] in ids:
            put(found["flags"], row["exam"], {row["id"]: row}, "flags")
    return found


def put(store, exam, doc, kind):
    store[exam] = documents.join(kind, store[exam], doc) if exam in store else doc
