import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .compile import compile_pdf
from .fetch import download_images, fetch_exam, fetch_questions, image_urls
from .model import build_models, payload_of
from .render import render_document

DEFAULT_OPTIONS = {
    "solutions": False,
    "explanations": True,
    "unverified": False,
    "owner": "",
    "area": [],
    "context": [],
    "type": [],
    "order": "area",
    "case_studies": "appendix",
    "scenarios": "inline",
}
SETTING_NAMES = ("solutions", "explanations", "unverified", "owner", "area", "context", "type", "order")


class NoQuestions(Exception):
    pass


def backend_filters(options):
    filters = [] if options["unverified"] else [("verified_only", "1")]
    filters += [("owner", options["owner"])] if options["owner"] else []
    return filters + [(name, value) for name in ("area", "context", "type") for value in options[name]]


def texts_with_images(questions, solutions):
    for question in questions:
        yield question["stem"]
        if solutions:
            yield question["answer_text"]
            yield question["explanation"]
        yield from (choice["text"] for choice in payload_of(question)["choices"])
        yield from (statement["text"] for statement in payload_of(question)["statements"])
        if question["panel"]:
            yield question["panel"]["html"] or question["panel"]["markdown"]


def seed_of(options):
    """Random order is shuffled once per option set, so the same request always gives the same file."""
    return int(hashlib.sha1(json.dumps(options, sort_keys=True).encode()).hexdigest()[:8], 16) % 10**6 + 1


def build_pdf(client, provider_slug, exam_slug, options):
    """Fetch an exam through the site's API and typeset it; returns the PDF bytes."""
    options = {
        **DEFAULT_OPTIONS,
        **options,
        "explanations": options.get("solutions", False) and options.get("explanations", True),
    }
    settings = {
        **{name: options[name] for name in SETTING_NAMES},
        "placements": {"case_study": options["case_studies"], "scenario": options["scenarios"]},
        "seed": seed_of(options),
    }
    with TemporaryDirectory() as directory:
        workdir = Path(directory)
        exam_data = fetch_exam(client, provider_slug, exam_slug)
        questions = fetch_questions(client, exam_slug, backend_filters(options))
        if not questions:
            raise NoQuestions("No questions match these filters.")
        logo_url = exam_data["provider"].get("logo_url")
        images = download_images(
            client,
            image_urls(texts_with_images(questions, options["solutions"])) + ([logo_url] if logo_url else []),
            workdir,
        )
        models, panels = build_models(questions, images, options["solutions"])
        latex = render_document(exam_data, questions, models, panels, settings, images.get(logo_url))
        return compile_pdf(latex, workdir)
