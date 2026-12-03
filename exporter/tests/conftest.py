import io
import json

import httpx
import pytest
from PIL import Image

EMPTY = {
    "choices": [],
    "answers": [],
    "blanks": [],
    "statements": [],
    "columns": [],
    "slots": [],
    "items": [],
    "template": "",
    "templateMode": "",
    "reuse": False,
}
CASE_STUDY = {
    "id": 7,
    "kind": "case_study",
    "title": "Case study: Contoso",
    "markdown": "",
    "html": (
        "<h2>Overview</h2><p>Contoso has <b>two</b> offices &amp; a 100% uptime goal.</p>"
        "<table><tr><th>Site</th><th>Users</th></tr><tr><td>Berlin</td><td>40</td></tr></table>"
    ),
}
SCENARIO = {
    "id": 8,
    "kind": "scenario",
    "title": "Scenario: Fabrikam",
    "html": "<p>Fabrikam sells bikes.</p>",
    "markdown": "",
}


def mock_client(handler):
    return httpx.Client(base_url="http://backend", transport=httpx.MockTransport(handler))


def question(number, question_type, payload=None, **fields):
    return {
        "id": number,
        "number": number,
        "type": question_type,
        "status": "Verified",
        "area": "Plan",
        "area_id": 1,
        "stem": f"Stem of question {number}.",
        "explanation": f"Explanation for {number}.",
        "answer_text": "",
        "panel": None,
        "payload": {**EMPTY, **(payload or {})},
        **fields,
    }


def sample_questions():
    return [
        question(
            1,
            "multiple_choice",
            {
                "choices": [
                    {"label": "A", "text": "Use `az vm` & friends"},
                    {"label": "B", "text": "50% of $cost_{max}"},
                ],
                "answers": ["B"],
            },
            stem="Pick one: résumé → naïve ✓ {braces} #hash.\n\n![exhibit](/media/demo/exhibit.png)\n\n```\naz vm create --name {{x}}\n```",
            panel=CASE_STUDY,
        ),
        question(
            2,
            "dropdown",
            {
                "template": "az vm {{verb}} \\\n  --size {{size}}",
                "templateMode": "code",
                "blanks": [
                    {"id": "verb", "label": "", "options": ["create", "delete"], "answer": "create"},
                    {"id": "size", "label": "", "options": ["Standard_B2s", "Standard_D4s"], "answer": "Standard_D4s"},
                ],
            },
            area="Build",
            area_id=2,
        ),
        question(
            3,
            "drag_drop",
            {
                "items": ["A very long drag item that certainly needs to wrap onto the next line", "Short"],
                "reuse": True,
                "template": "Use {{first}} before {{second}}.",
                "templateMode": "prose",
                "slots": [
                    {"id": "first", "label": "", "answer": "Short", "group": "", "index": 0},
                    {"id": "second", "label": "", "answer": "Short", "group": "", "index": 1},
                ],
            },
            panel=CASE_STUDY,
        ),
        question(
            4,
            "statements",
            {
                "statements": [{"text": "Sky is **blue**", "answer": "Yes"}, {"text": "Fire is cold", "answer": "No"}],
                "columns": ["Yes", "No"],
            },
            status="Unverified",
        ),
        question(5, "answer_reveal", answer_text="Select **Policy A**.\n\n![answer](/media/demo/missing.png)"),
    ]


EXAM = {
    "slug": "demo-100",
    "code": "DEMO-100",
    "title": "Demo & Friends",
    "version": "v1",
    "provider": {"slug": "microsoft", "name": "Microsoft", "logo_url": None},
    "areas": [{"id": 1, "name": "Plan", "count": 3}, {"id": 2, "name": "Build", "count": 1}],
}


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (240, 120), (242, 184, 75)).save(buffer, "PNG")
    return buffer.getvalue()


class FakeBackend:
    """Answers the exporter's requests like the Django API would."""

    def __init__(self, questions=None, is_logged_in=True):
        self.questions = sample_questions() if questions is None else questions
        self.is_logged_in = is_logged_in
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        if not self.is_logged_in:
            return httpx.Response(403, json={"detail": "Not logged in."})
        path = request.url.path
        if path == "/api/exams/demo-100/":
            return httpx.Response(200, json=EXAM)
        if path.startswith("/api/admin/exports/demo-100/") and path.endswith("/fingerprint/"):
            return httpx.Response(200, json={"fingerprint": "fp-v1"})
        if path == "/api/exams/demo-100/questions/":
            page, size = int(request.url.params["page"]), int(request.url.params["page_size"])
            chunk = self.questions[(page - 1) * size : page * size]
            has_next = page * size < len(self.questions)
            return httpx.Response(
                200,
                content=json.dumps(
                    {"count": len(self.questions), "next": "more" if has_next else None, "results": chunk}
                ),
            )
        if path == "/media/demo/exhibit.png":
            return httpx.Response(200, content=png_bytes())
        return httpx.Response(404, json={"detail": "Not found."})


@pytest.fixture
def backend():
    return FakeBackend()
