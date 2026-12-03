import hashlib
import json
from datetime import datetime, timedelta

from rest_framework.exceptions import ValidationError

from exams.core.clock import utc_now
from exams.exports.fingerprint import fingerprint
from exams.store import catalog, files
from exams.store import exports as export_store
from exams.store.records import PANEL_KINDS, QUESTION_TYPES, ExportRecord, now_iso

DEFAULT_OPTIONS = {
    "solutions": False,
    "explanations": True,
    "unverified": False,
    "area": [],
    "context": [],
    "type": [],
    "order": "area",
    "case_studies": "appendix",
    "scenarios": "inline",
}
STANDARD_VARIANTS = [
    {"id": "questions", "label": "Questions only", "options": {}},
    {"id": "solutions", "label": "With solutions", "options": {"solutions": True, "explanations": False}},
    {
        "id": "explained",
        "label": "With solutions and explanations",
        "options": {"solutions": True, "explanations": True},
    },
]
STALE_REQUEST = timedelta(hours=2)
# PDFs built on request (with unverified questions) are removed this long after they were built.
ON_REQUEST_KEEP = timedelta(days=30)
CONTEXTS = [*PANEL_KINDS, "none"]


def choice(options, name, allowed, errors):
    value = options.get(name, DEFAULT_OPTIONS[name])
    if value not in allowed:
        errors[name] = f"Choose one of {allowed}."
    return value


def chosen_list(options, name, allowed, errors):
    values = options.get(name, [])
    if not isinstance(values, list) or any(value not in allowed for value in values):
        errors[name] = f"Use a list of {allowed}."
        return []
    return sorted(set(values))


def normalize(raw, area_ids=(), owner=""):
    """Complete, validated export options; two requests that mean the same thing get the same options
    (and so the same key).
    """
    raw = raw if isinstance(raw, dict) else {}
    errors = {}
    options = {name: raw.get(name, default) for name, default in DEFAULT_OPTIONS.items()}
    for name in ("solutions", "explanations", "unverified"):
        if not isinstance(options[name], bool):
            errors[name] = "Must be true or false."
    if owner and not options["unverified"]:
        options["owner"] = owner
    options["order"] = choice(raw, "order", ["area", "random"], errors)
    options["case_studies"] = choice(raw, "case_studies", ["appendix", "inline"], errors)
    options["scenarios"] = choice(raw, "scenarios", ["appendix", "inline"], errors)
    options["area"] = chosen_list(raw, "area", [*(str(area_id) for area_id in area_ids), "none"], errors)
    options["context"] = chosen_list(raw, "context", CONTEXTS, errors)
    options["type"] = chosen_list(raw, "type", QUESTION_TYPES, errors)
    if errors:
        raise ValidationError(errors)
    options["explanations"] = options["explanations"] and options["solutions"]
    return options


def key_of(options):
    return hashlib.sha1(json.dumps(options, sort_keys=True).encode()).hexdigest()[:16]


def state_of(exam, record):
    """missing | building | failed | ready | outdated (a file exists but the exam changed since)."""
    if record is None:
        return "missing"
    if record.status in ("queued", "building"):
        return "missing" if datetime.fromisoformat(record.requested_at) < utc_now() - STALE_REQUEST else "building"
    if record.status == "failed":
        return "failed"
    return "ready" if record.source_version == fingerprint(exam, record.options) else "outdated"


def is_on_request(options):
    """Whether a PDF holds unverified questions: it is built when someone asks, every time, and not ahead of time."""
    return bool(options.get("unverified") or options.get("owner"))


def request_export(exam, options, force=False, rebuild=False):
    """Queue a build unless a current one exists or is already under way; `rebuild` builds again even when
    the current one is ready (never twice at once), `force` also while one is under way.
    """
    key = key_of(options)
    record = export_store.get_export(exam.slug, key)
    state = state_of(exam, record)
    if state == "building" and not force:
        return key, state
    if state == "ready" and not (force or rebuild):
        return key, state
    queued = ExportRecord(
        exam=exam.slug,
        key=key,
        options=options,
        source_version=record.source_version if record else "",
        generated_at=record.generated_at if record else "",
        size=record.size if record else 0,
    )
    export_store.save_export(queued)
    try:
        export_store.enqueue(
            {"exam": exam.slug, "provider": exam.provider, "key": key, "options": options, "requested_at": now_iso()}
        )
    except Exception as error:
        queued.status, queued.error = "failed", f"Could not queue the build: {error}"[:2000]
        export_store.save_export(queued)
        raise
    return key, "building"


def variants_for(exam, unverified=False, owner=""):
    """Every PDF an exam offers, crossed with the placements of the panel kinds it has; the ones with all
    unverified questions (`unverified`) or with the unverified ones `owner` created are built on request,
    not ahead of time.
    """
    kinds = {kind: exam.counts.get(kind, 0) > 0 for kind in PANEL_KINDS}
    case_studies = ["appendix", "inline"] if kinds["case_study"] else [None]
    scenarios = ["inline", "appendix"] if kinds["scenario"] else [None]
    variants = []
    for base in STANDARD_VARIANTS:
        for case_study in case_studies:
            for scenario in scenarios:
                options = {
                    **base["options"],
                    **({"case_studies": case_study} if case_study else {}),
                    **({"scenarios": scenario} if scenario else {}),
                    **({"unverified": True} if unverified and not owner else {}),
                    **({"owner": owner} if owner else {}),
                }
                variants.append(
                    {
                        "content": base["id"],
                        "label": base["label"],
                        "case_studies": case_study,
                        "scenarios": scenario,
                        "options": options,
                    }
                )
    return variants


def file_label(options):
    content = "explained" if options["explanations"] else "solutions" if options["solutions"] else "questions"
    placements = [
        f"{short}-{options[name]}"
        for name, short in (("case_studies", "cs"), ("scenarios", "sc"))
        if options[name] != DEFAULT_OPTIONS[name]
    ]
    return "-".join(
        [
            content,
            *placements,
            *(["unverified"] if options["unverified"] else []),
            *(["my-unverified"] if options.get("owner") else []),
        ]
    )


def normalized(variant):
    return normalize(variant["options"], owner=variant["options"].get("owner", ""))


def variant_key(variant):
    return key_of(normalized(variant))


def file_fields(exam, key, record):
    """key, state and the finished file's `generated_at` and `url` (None while there is no file)."""
    has_file = bool(record and record.generated_at)
    return {
        "key": key,
        "state": state_of(exam, record),
        "generated_at": record.generated_at if has_file else None,
        "url": f"/api/exports/{exam.provider}/{exam.slug}/{key}.pdf" if has_file else None,
    }


def queue_exports(exam, records=None, only_stale=False):
    """Queue a forced build of every variant of the exam (only missing, outdated or failed ones with
    `only_stale`, judged from `records` of `export_store.all_exports`); the number queued.
    """
    queued = 0
    for variant in variants_for(exam):
        options = normalized(variant)
        if only_stale:
            record = records.get((exam.slug, key_of(options)))
            if state_of(exam, record) not in ("missing", "outdated", "failed"):
                continue
        request_export(exam, options, force=True)
        queued += 1
    return queued


def variant_status(exam, variant, records=None):
    """`records` (from `export_store.all_exports`) saves one lookup per variant when many exams are listed."""
    options = normalized(variant)
    key = key_of(options)
    record = export_store.get_export(exam.slug, key) if records is None else records.get((exam.slug, key))
    fields = file_fields(exam, key, record)
    has_file = fields["url"] is not None
    return {
        "id": key,
        "content": variant["content"],
        "label": variant["label"],
        "case_studies": variant["case_studies"],
        "scenarios": variant["scenarios"],
        **fields,
        "options": options,
        "error": record.error if fields["state"] == "failed" else "",
        "size": record.size if has_file else 0,
    }


def drop_superseded(exam, options):
    """A person keeps one PDF of their own unverified questions per exam: the others they built before, with
    other options, go (one still being built stays until it finishes).
    """
    owner = options.get("owner")
    if not owner:
        return 0
    current, dropped = key_of(options), 0
    for (slug, key), record in export_store.all_exports().items():
        if (
            slug == exam.slug
            and key != current
            and record.options.get("owner") == owner
            and record.status in ("ready", "failed")
        ):
            remove_export(exam, record)
            dropped += 1
    return dropped


def remove_export(exam, record):
    files.delete("exports", export_store.pdf_name(exam.provider, exam.slug, record.key))
    export_store.delete_export(exam.slug, record.key)


def purge_expired(only_exam=None, now=None):
    """Remove the PDFs built on request that are older than `ON_REQUEST_KEEP` (of one exam when given); the number removed."""
    cutoff = (now or utc_now()) - ON_REQUEST_KEEP
    removed = 0
    for (slug, _), record in export_store.all_exports().items():
        if only_exam not in (None, slug):
            continue
        exam = catalog.get_exam(slug, include_deleted=True)
        stamp = record.generated_at or record.requested_at
        if (
            exam
            and is_on_request(record.options)
            and record.status in ("ready", "failed")
            and stamp
            and datetime.fromisoformat(stamp) < cutoff
        ):
            remove_export(exam, record)
            removed += 1
    return removed
