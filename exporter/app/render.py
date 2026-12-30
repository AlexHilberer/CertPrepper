import random
import re
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .markup import PYGMENTS_CSS
from .model import TYPE_LABELS

TEMPLATES = Path(__file__).with_name("templates")
NO_AREA = "Questions without an area"
ENVIRONMENT = Environment(
    loader=FileSystemLoader(TEMPLATES),
    trim_blocks=True,
    lstrip_blocks=True,
    autoescape=True,
    undefined=StrictUndefined,
)


def css_string(text):
    """Text as the body of a CSS string literal; control characters would end the string, so they become spaces."""
    flat = re.sub(r"[\x00-\x1f\x7f]", " ", str(text))
    return flat.replace("\\", "\\\\").replace('"', '\\"').replace("<", "\\3C ")


ENVIRONMENT.filters["css_string"] = css_string


def group_questions(questions, areas, order, seed):
    """Return [(section title or None, [question, ...])] in reading order."""
    if order == "random":
        shuffled = sorted(questions, key=lambda question: question["number"])
        random.Random(seed).shuffle(shuffled)
        return [(None, shuffled)]
    by_area = {}
    for question in sorted(questions, key=lambda question: question["number"]):
        by_area.setdefault(question["area_id"], []).append(question)
    sections = [(area["name"], by_area[area["id"]]) for area in areas if area["id"] in by_area]
    return sections + ([(NO_AREA, by_area[None])] if None in by_area else [])


def build_sections(groups, models, panels, placements):
    """Number questions in reading order; each panel kind is printed before every question that belongs
    to it (inline) or once in a numbered appendix.
    """
    sections, placed, appendix, sequence = [], set(), [], 0
    for title, questions in groups:
        entries = []
        for question in questions:
            panel_id = question["panel"]["id"] if question["panel"] else None
            if panel_id and placements[panels[panel_id]["kind_key"]] == "inline":
                entries.append({"kind": "panel", "panel": panels[panel_id]})
            elif panel_id and panel_id not in placed:
                placed.add(panel_id)
                panels[panel_id]["reference"] = f"A.{len(appendix) + 1}"
                appendix.append(panels[panel_id])
            sequence += 1
            model = models[question["id"]]
            model["sequence"] = sequence
            entries.append({"kind": "question", "question": model})
        sections.append({"title": title, "count": len(questions), "entries": entries, "units": units(entries)})
    return sections, appendix


def units(entries):
    """Entries as [{panel, question}]: an inline panel stays on one page with the question that follows it."""
    found, panel = [], None
    for entry in entries:
        if entry["kind"] == "panel":
            panel = entry["panel"]
        else:
            found.append({"panel": panel, "question": entry["question"]})
            panel = None
    return found


def appendix_title(appendix):
    kinds = {panel["kind_key"] for panel in appendix}
    return {frozenset({"case_study"}): "case studies", frozenset({"scenario"}): "scenarios"}.get(
        frozenset(kinds), "case studies & scenarios"
    )


def filter_summary(exam, options, panel_kinds):
    areas = {str(area["id"]): area["name"] or "No area" for area in exam["areas"]}
    lines = [
        (
            "Solutions",
            ("included" + (" with explanations" if options["explanations"] else ""))
            if options["solutions"]
            else "not included",
        ),
        (
            "Questions",
            "verified and unverified"
            if options["unverified"]
            else "verified and my unverified" if options["owner"] else "verified only",
        ),
        ("Order", "random" if options["order"] == "random" else "by area"),
    ]
    for kind, label in [("case_study", "Case studies"), ("scenario", "Scenarios")]:
        if kind in panel_kinds:
            lines.append(
                (label, "in the appendix" if options["placements"][kind] == "appendix" else "before each question")
            )
    if options["area"]:
        lines.append(("Areas", ", ".join(areas.get(area, area) for area in options["area"])))
    if options["context"]:
        names = {"case_study": "case studies", "scenario": "scenarios", "none": "standalone"}
        lines.append(("Kinds", ", ".join(names.get(context, context) for context in options["context"])))
    if options["type"]:
        lines.append(("Types", ", ".join(TYPE_LABELS.get(kind, kind) for kind in options["type"])))
    if options["order"] == "random":
        lines.append(("Seed", str(options["seed"])))
    return lines


def render_document(exam, questions, models, panels, options, logo_path=None):
    groups = group_questions(questions, exam["areas"], options["order"], options["seed"])
    sections, appendix = build_sections(groups, models, panels, options["placements"])
    return ENVIRONMENT.get_template("document.html.j2").render(
        exam={"code": exam["code"], "title": exam["title"], "provider": exam["provider"]["name"]},
        style=(TEMPLATES / "style.css").read_text(encoding="utf-8") + PYGMENTS_CSS,
        logo_path=logo_path,
        question_count=len(questions),
        generated=date.today().strftime("%d %B %Y"),
        summary=filter_summary(exam, options, {panel["kind_key"] for panel in panels.values()}),
        sections=sections,
        appendix=appendix,
        appendix_title=appendix_title(appendix) if appendix else "",
        has_toc=options["order"] == "area" and len(sections) > 1,
        solutions=options["solutions"],
        explanations=options["explanations"],
    )
