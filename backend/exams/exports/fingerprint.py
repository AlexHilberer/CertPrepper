import hashlib
import json

from django.http import QueryDict

from exams.questions.question_views import narrow_rows
from exams.store import catalog, questions
from exams.store import panels as panel_store

# Bump when a template or the typesetting changes, so PDFs built with the old look show as outdated.
DESIGN_VERSION = "2"


def provider_name(slug):
    """The provider's name from the catalog list the store keeps for a moment, not a table read per call."""
    return next(
        (provider.name for provider in catalog.list_providers(include_deleted=True) if provider.slug == slug), slug
    )


def query_of(options):
    """The question list parameters that select what an export holds (the worker sends the same ones)."""
    params = QueryDict(mutable=True)
    if options.get("owner") or not options.get("unverified"):
        params["verified_only"] = "1"
    for name in ("area", "context", "type"):
        params.setlist(name, options.get(name, []))
    return params


def hashed_rows(slug, rows):
    """(number, content_hash) of each row; a row saved before the hash existed gets it written now."""
    missing = [row["number"] for row in rows if not row["content_hash"]]
    if missing:
        questions.index_content_hashes(slug, missing)
        stored = {row["number"]: row["content_hash"] for row in questions.scan(slug, retired="show")}
    else:
        stored = {}
    return [(row["number"], row["content_hash"] or stored.get(row["number"], "")) for row in rows]


def fingerprint(exam, options, fresh=False):
    """What a PDF with these options would show: the design, the exam's names, the questions it holds (by
    content), the case studies they use and the areas. Equal fingerprints mean an equal PDF, whatever else
    happened to the exam since. Without filters it reads the digest the exam keeps, which needs no scan of the
    questions; with filters or an owner it reads the questions. `fresh` reads the rows from the table, not from the copy another request left a moment ago.
    """
    scope = "all" if options.get("unverified") else "verified"
    if exam.digest and not any(options.get(name) for name in ("area", "context", "type", "owner")):
        shown = [DESIGN_VERSION, exam.code, exam.title, provider_name(exam.provider), exam.areas]
        shown += [exam.digest[scope], exam.digest["panels"]]
        return hashlib.sha1(json.dumps(shown, sort_keys=True, default=str).encode()).hexdigest()
    rows = narrow_rows(query_of(options), questions.scan(exam.slug, cached=not fresh), options.get("owner", ""))
    used = {row["panel_id"] for row in rows if row["panel_id"]}
    found = panel_store.get_panels(exam.slug, used) if used else {}
    panels = [[panel.id, panel.kind, panel.title, panel.html, panel.markdown] for _, panel in sorted(found.items())]
    used_areas = {row["area_id"] for row in rows}
    areas = [[area["id"], area["name"]] for area in exam.areas if area["id"] in used_areas]
    shown = [
        DESIGN_VERSION,
        exam.code,
        exam.title,
        provider_name(exam.provider),
        hashed_rows(exam.slug, rows),
        panels,
        areas,
    ]
    return hashlib.sha1(json.dumps(shown, sort_keys=True, default=str).encode()).hexdigest()
