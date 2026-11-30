import io
import json
import urllib.error
import zipfile
from io import StringIO
from pathlib import Path
from unittest import mock
from uuid import uuid4

from django.conf import settings
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from exams.accounts.identity import SESSION_KEY
from exams.imports.formats import json_format
from exams.imports.jobs import processing
from exams.store import catalog, files, imports, lifecycle, memo, questions
from exams.store import users as user_store
from exams.store.clients import (
    CONTAINERS,
    QUEUES,
    TABLES,
    blob_service,
    container_name,
    create_storage,
    queue,
    queue_service,
    table_name,
    table_service,
)
from exams.store.records import Exam, Question, User

FIXTURES = Path(__file__).parent / "fixtures"


FIXTURES_LEGACY = Path(__file__).parent / "fixtures_legacy"

EXAMPLE = Path(json_format.__file__).with_name("example_v1.json")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
AREAS = [
    "Implement and manage an analytics solution",
    "Ingest and transform data",
    "Monitor and optimize an analytics solution",
]
EXAMPLE_IMAGES = [
    "images/q3-policy.png",
    "images/q4-policy.png",
    "images/q6-alert.png",
    "images/q10-exhibit.jpg",
    "images/q10-answer.jpg",
]


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as handle:
        for name, content in files.items():
            handle.writestr(name, content)
    return buffer.getvalue()


def example_zip(prefix="", document=None):
    files = {f"{prefix}example.json": document or EXAMPLE.read_text()}
    files.update(
        {f"{prefix}{name}": (PNG if name.endswith(".png") else JPEG) + name.encode() for name in EXAMPLE_IMAGES}
    )
    return make_zip(files)


def document_zip(document):
    return make_zip({"exam.json": json.dumps(document)})


def json_post(client, url, data=None):
    return client.post(url, json.dumps({} if data is None else data), content_type="application/json")


def json_patch(client, url, data):
    return client.patch(url, json.dumps(data), content_type="application/json")


def http_error(code, retry_after=None, headers=None, body=b"bad"):
    headers = {**({"Retry-After": retry_after} if retry_after else {}), **(headers or {})}
    return urllib.error.HTTPError("https://x", code, "err", headers, io.BytesIO(body))


def response(body):
    handle = mock.MagicMock()
    handle.__enter__.return_value.read.return_value = body
    return handle


def choice_question(number, area=AREAS[0], text="Which service?"):
    return {
        "type": "choice",
        "area": area,
        "text": f"{text} ({number})",
        "choices": [{"text": "one", "correct": True}, {"text": "two"}],
        "explanation": "Because.",
    }


def delete_storage():
    for name in TABLES:
        table_service().delete_table(table_name(name))
    for name in CONTAINERS:
        blob_service().delete_container(container_name(name))
    for name in QUEUES:
        queue_service().delete_queue(container_name(name))


class StorageTestCase(SimpleTestCase):
    """Every test gets its own tables and containers in the storage emulator, removed afterwards."""

    extra_settings = {}

    def setUp(self):
        overrides = override_settings(
            **{"STORAGE_PREFIX": f"t{uuid4().hex[:10]}", "AUTH_MODE": "local", **self.extra_settings}
        )
        overrides.enable()
        self.addCleanup(overrides.disable)
        # Tests change rows behind the store's back, so the in-process copies are off unless a test turns them on.
        cache = memo.ttl_of(0)
        cache.__enter__()
        self.addCleanup(cache.__exit__, None, None, None)
        self.addCleanup(memo.clear_all)
        create_storage()
        self.addCleanup(delete_storage)

    def import_fixtures(self, replace=False):
        if catalog.get_exam("demo-100") and not replace:
            return
        admin = self.make_user("fixture-admin", "admin")
        call_command(
            "upload_packages",
            str(FIXTURES),
            "--inline",
            "--auto-approve",
            "--admin",
            admin.username,
            *(["--replace"] if replace else []),
            stdout=StringIO(),
        )
        user_store.delete_user(admin.id)
        for name in imports.QUEUES:
            queue(name).clear_messages()
        # Workaround: an upload needs an area, a text answer and a user, so the legacy shape is restored after the load.
        for number in (1, 2, 3):
            self.change_question("demo-100", number, created_by="", verified_by="", created_at="", verified_at="")
        if not replace:
            self.change_question("demo-100", 2, area_id=0)
            self.change_question("demo-100", 3, answer_text="![Answer image](images/demo-100-q3-answer.png)")

    def make_user(self, username, role="user", maintained=(), **fields):
        user = User(id=f"local-{username}", username=username, role=role, maintained_exams=list(maintained), **fields)
        user_store.save_user(user)
        return user

    def login(self, user):
        session = SessionStore()
        session[SESSION_KEY] = user.id
        session.save()
        self.client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key

    def as_user(self, user):
        self.client.cookies.clear()
        self.login(user)

    def make_staff(self, exam, keeper="keeper", reader="reader", boss="boss"):
        """The maintainer of one exam, a plain reader and an admin."""
        return (
            self.make_user(keeper, "maintainer", maintained=[exam]),
            self.make_user(reader),
            self.make_user(boss, "admin"),
        )

    def start_import(self, data, exam="", job="job1", user="ann", kind="zip"):
        """Creates a waiting import job with its uploaded source; the caller processes it."""
        imports.create_job(
            imports.ImportJob(id=job, user=user, kind=kind, exam=exam, status="processing", stage=processing.WAITING)
        )
        if data is not None:
            files.put("imports", processing.source_name(job), data, "application/zip")

    def logout(self):
        self.client.cookies.clear()

    def area_id(self, name, exam="demo-100"):
        return next(area["id"] for area in catalog.get_exam(exam).areas if area["name"] == name)

    def add_exam(self, slug, code=None, provider="microsoft", areas=()):
        exam = Exam(
            provider=provider,
            slug=slug,
            code=code or slug.upper(),
            title=slug.title(),
            areas=[{"id": index + 1, "name": name, "position": index} for index, name in enumerate(areas)],
        )
        catalog.save_exam(exam)
        return exam

    def add_question(self, exam, number, **fields):
        question = Question(
            exam=exam, number=number, **{"type": "answer_reveal", "stem": "Q?", "answer_text": "a", **fields}
        )
        questions.save_question(question)
        lifecycle.recount(exam)
        return question

    def change_question(self, exam, number, **changes):
        question = questions.get_question(exam, number)
        for name, value in changes.items():
            setattr(question, name, value)
        questions.save_question(question)
        lifecycle.recount(exam)
        return question
