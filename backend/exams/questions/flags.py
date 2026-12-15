import hashlib
import json
from urllib.parse import urlparse
from uuid import uuid4

from rest_framework.exceptions import APIException, ValidationError

from config.system_config import setting
from exams.questions.retirement import set_retired
from exams.questions.saving import commit_question
from exams.store import flags as flag_store
from exams.store import questions
from exams.store.records import Flag, now_iso

KINDS = {
    "retired": "The question is retired and no longer valid",
    "wrong_answer": "The answer is wrong",
    "other": "Something else is wrong",
}
SYNC_CONFLICT = "sync_conflict"
PROPOSAL_FIELDS = ("type", "stem", "explanation", "answer_text", "payload")
MIN_TEXT, MAX_TEXT, MAX_LINK = 10, 2000, 500
ACCEPTED, DENIED = "accepted", "denied"
MAX_MESSAGES = setting("flags", "max_messages")
USER, MAINTAINER = "user", "maintainer"


class Conflict(APIException):
    status_code = 409
    default_detail = "This flag was already answered."


def clean_text(data, name, required=True, minimum=MIN_TEXT):
    value = data.get(name, "")
    if not isinstance(value, str):
        raise ValidationError({name: "Send text."})
    value = value.strip()
    if not value and not required:
        return ""
    if len(value) < minimum or len(value) > MAX_TEXT:
        raise ValidationError({name: f"Write between {minimum} and {MAX_TEXT} characters."})
    return value


def is_web_address(link):
    try:
        parsed = urlparse(link)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def clean_link(data):
    link = data.get("link", "")
    if not isinstance(link, str):
        raise ValidationError({"link": "Send a web address."})
    link = link.strip()
    if link:
        if not is_web_address(link) or len(link) > MAX_LINK:
            raise ValidationError({"link": f"Send a http(s) address of at most {MAX_LINK} characters."})
    return link


def create_flag(question, user, data):
    kind = data.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValidationError({"kind": f"Choose one of {list(KINDS)}."})
    reason, link = clean_text(data, "reason"), clean_link(data)
    if question.retired:
        raise ValidationError({"kind": "This question is already retired."})
    mine = flag_store.list_for_user(user.id)
    if any(
        flag.status == flag_store.STATUS_OPEN
        and flag.kind == kind
        and (flag.exam, flag.number) == (question.exam, question.number)
        for flag in mine
    ):
        raise ValidationError({"kind": "You already have an open flag of this kind on this question."})
    flag = Flag(
        exam=question.exam,
        number=question.number,
        id=uuid4().hex[:12],
        kind=kind,
        reason=reason,
        link=link,
        user=user.id,
        username=user.username,
    )
    flag_store.save_flag(flag)
    return flag


def create_sync_conflict(question, fields, origin):
    """Open a review entry for the version of a question that lost a sync; the same proposal opens it only once."""
    fields = {name: fields[name] for name in PROPOSAL_FIELDS if name in fields}
    digest = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:12]
    existing = flag_store.get_flag(question.exam, f"{question.number}.{digest}")
    if existing:
        return existing
    flag = Flag(
        exam=question.exam,
        number=question.number,
        id=digest,
        kind=SYNC_CONFLICT,
        reason=f"The other system changed this question differently ({origin}).",
        user="sync",
        username="sync",
        proposal={"fields": fields, "origin": origin},
    )
    flag_store.save_flag(flag)
    return flag


def apply_proposal(question, flag, user):
    for name, value in flag.proposal["fields"].items():
        setattr(question, name, value)
    question.updated_by, question.updated_at = user.username, now_iso()
    commit_question(question, embed=True)


def message_of(user, role, text):
    return {"id": uuid4().hex[:8], "role": role, "username": user.username, "text": text, "at": now_iso()}


def thread_of(flag):
    """The conversation about a flag; an answer stored only as the flag's note (an older flag) counts as a message."""
    thread = list(flag.messages)
    if flag.note and not any(item["role"] == MAINTAINER and item["text"] == flag.note for item in thread):
        thread.append(
            {"id": "note", "role": MAINTAINER, "username": flag.resolved_by, "text": flag.note, "at": flag.resolved_at}
        )
    return thread


def last_answer_at(flag):
    """When a maintainer last wrote to the person (a message or the decision), or an empty string."""
    times = [item["at"] for item in thread_of(flag) if item["role"] == MAINTAINER]
    return max([*times, flag.resolved_at or ""])


def edit_flag(flag, data):
    """The owner changes the reason or the link of a flag that is still open."""
    reason = clean_text(data, "reason") if "reason" in data else None
    link = clean_link(data) if "link" in data else None

    def change(stored):
        if stored.status != flag_store.STATUS_OPEN:
            raise Conflict()
        stored.reason = stored.reason if reason is None else reason
        stored.link = stored.link if link is None else link
        stored.edited_at = now_iso()

    return flag_store.update_flag(flag, change)


def add_message(flag, user, role, data):
    """Add a message of the owner or of a maintainer to a flag that is still open."""
    entry = message_of(user, role, clean_text(data, "text", minimum=1))

    def change(stored):
        if stored.status != flag_store.STATUS_OPEN:
            raise Conflict()
        if len(stored.messages) >= MAX_MESSAGES:
            raise ValidationError({"text": "This conversation is full."})
        stored.messages = [*stored.messages, entry]

    return flag_store.update_flag(flag, change)


def reopen(flag):
    def change(stored):
        stored.status, stored.resolved_by, stored.resolved_at, stored.note, stored.retired_question = (
            flag_store.STATUS_OPEN,
            "",
            "",
            "",
            False,
        )

    flag_store.update_flag(flag, change)


def resolve(flag, question, user, data):
    """Accept or deny a flag and every other open flag of the same kind on the question; accepting may
    retire the question.
    """
    if flag.status != flag_store.STATUS_OPEN:
        raise Conflict()
    decision = data.get("decision")
    if decision not in ("accept", "deny"):
        raise ValidationError({"decision": "Choose accept or deny."})
    note = clean_text(data, "note", required=decision == "deny")
    retire = data.get("retire", False)
    if type(retire) is not bool:
        raise ValidationError({"retire": "Must be true or false."})
    retire = retire and decision == "accept" and flag.kind != SYNC_CONFLICT

    def settle(item):
        def change(stored):
            if stored.status != flag_store.STATUS_OPEN:
                raise Conflict()
            stored.status = ACCEPTED if decision == "accept" else DENIED
            stored.resolved_by, stored.resolved_at, stored.note, stored.retired_question = (
                user.username,
                now_iso(),
                note,
                retire,
            )
            if note:
                stored.messages = [*stored.messages, message_of(user, MAINTAINER, note)]

        return flag_store.update_flag(item, change)

    resolved = settle(flag)
    if flag.kind == SYNC_CONFLICT:
        if decision == "accept":
            try:
                apply_proposal(question, flag, user)
            except Exception:
                reopen(resolved)
                raise
        return resolved
    if retire and not question.retired:
        try:
            set_retired(question, user, True, note or flag.reason)
        except Exception:
            reopen(resolved)
            raise
    for item in flag_store.list_open(flag.exam, flag.number):
        if item.id != flag.id and (item.kind == flag.kind or (retire and item.kind == "retired")):
            try:
                settle(item)
            except Conflict:
                pass  # someone else answered it first
    return resolved


def live(flags, exams):
    """The flags whose exam (a dict by slug) and question are not deleted."""
    wanted = {
        slug: {flag.number for flag in flags if flag.exam == slug}
        for slug in {flag.exam for flag in flags}
        if slug in exams
    }
    present = {
        slug: {row["number"] for row in questions.light_rows(slug, numbers) if not row["deleted_at"]}
        for slug, numbers in wanted.items()
    }
    return [flag for flag in flags if flag.number in present.get(flag.exam, ())]


def open_groups(exams):
    """Open flags on the questions of the given exams (a dict by slug) grouped by (exam, question
    number, kind), oldest first.
    """
    groups = {}
    opened = flag_store.list_open_in(exams)
    for slug in exams:
        for flag in sorted(live(opened.get(slug, []), exams), key=lambda item: item.created_at):
            groups.setdefault((slug, flag.number, flag.kind), []).append(flag)
    return groups
