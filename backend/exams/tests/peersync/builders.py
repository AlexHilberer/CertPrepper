from exams.peersync import canon

EXAM = {
    "provider": "acme",
    "slug": "ex-1",
    "code": "EX-1",
    "title": "Exam one",
    "is_retired": False,
    "description": "",
    "official_url": "",
    "level": "",
    "areas": [{"id": 1, "name": "Storage"}],
    "last_area_id": 1,
    "deleted_at": "",
}


def question(number, stem, at="2026-01-01T00:00:00", exam="ex-1", answer="A", area="Storage", panel="", **changes):
    fields = {
        "type": "multiple_choice",
        "stem": stem,
        "explanation": "",
        "answer_text": "",
        "payload": {"choices": ["A", "B"], "answers": [answer]},
        "status": "Verified",
        "retired": False,
        "retired_reason": "",
        "deleted_at": "",
        "retired_by": "",
        "retired_at": "",
        "created_by": "",
        "created_at": at,
        "verified_by": "",
        "verified_at": "",
        "accepted": "",
        "panel_kind": "",
        "source_url": "",
        **changes,
    }
    return {
        "exam": exam,
        "number": number,
        "ident": canon.identity_of(fields),
        "hash": canon.body_hash(fields, area, panel),
        "area": area,
        "panel": panel,
        "updated_at": at,
        "fields": fields,
    }


def snapshot(questions=(), exams=(EXAM,), **kinds):
    base = {
        "providers": [{"slug": "acme", "name": "Acme"}],
        "exams": list(exams),
        "panels": [],
        "questions": list(questions),
        "images": [],
    }
    return {**base, **kinds}


def agreed(local, peer, local_hash, peer_hash=None):
    return {"peer": peer, "local_hash": local_hash, "peer_hash": peer_hash or local_hash}
