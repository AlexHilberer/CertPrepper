import re

from markupsafe import Markup, escape

from .markup import to_html

TYPE_LABELS = {
    "multiple_choice": "Multiple choice",
    "dropdown": "Dropdown",
    "drag_drop": "Drag & drop",
    "statements": "Yes / No",
    "answer_reveal": "Custom",
}
PANEL_LABELS = {"case_study": "Case study", "scenario": "Scenario"}
PLACEHOLDER = re.compile(r"(\{\{[^{}]+\}\})")
PANEL_TITLE_PREFIX = re.compile(r"^\s*(case study|scenario)\s*:\s*", re.I)
# A filled blank shows its answer beside the badge only when it is short; longer ones are listed in the solution.
MAX_INLINE_CHARACTERS = 40


DEFAULT_PAYLOAD = {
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


def payload_of(question):
    """A question's payload with every key present, whatever wrote it."""
    return {**DEFAULT_PAYLOAD, **question["payload"]}


def markdown_fragments(question, include_solutions):
    """Every markdown text of a question, keyed by (question id, part)."""
    payload, key = payload_of(question), question["id"]
    fragments = {(key, "stem"): question["stem"]}
    if include_solutions:
        fragments[(key, "explanation")] = question["explanation"]
        fragments[(key, "answer")] = question["answer_text"]
    for index, choice in enumerate(payload["choices"]):
        fragments[(key, "choice", index)] = choice["text"]
    for index, statement in enumerate(payload["statements"]):
        fragments[(key, "statement", index)] = statement["text"]
    for index, blank in enumerate(payload["blanks"]):
        fragments[(key, "blank", index)] = blank.get("label") or ""
    for index, slot in enumerate(payload["slots"]):
        fragments[(key, "slot", index)] = slot.get("label") or ""
    return fragments


def panel_fragments(questions):
    panels = {question["panel"]["id"]: question["panel"] for question in questions if question["panel"]}
    html = {panel_id: panel["html"] for panel_id, panel in panels.items() if panel["html"]}
    markdown = {panel_id: panel["markdown"] for panel_id, panel in panels.items() if not panel["html"]}
    return panels, html, markdown


def render_template(template, mode, numbers, answers=None, drag=False):
    """Template text as safe html with numbered blanks; answers maps id -> answer text for the solution version."""
    pieces = []
    for part in PLACEHOLDER.split(template):
        match = re.fullmatch(r"\{\{([^{}]+)\}\}", part)
        if match and match.group(1) in numbers:
            identifier, number = match.group(1), numbers[match.group(1)]
            if answers is None:
                if drag:
                    pieces.append(f'<span class="drop-zone">{number}</span>')
                else:
                    pieces.append(f'<span class="badge badge-blank">{number}</span><span class="blank-gap"></span>')
            else:
                answer = answers.get(identifier) or ""
                if drag:
                    pieces.append(f'<span class="drop-filled">{number} &rarr; {escape(answer)}</span>')
                else:
                    short = len(answer) <= MAX_INLINE_CHARACTERS
                    shown = f' <b class="answer-inline">{escape(answer)}</b>' if short else ""
                    pieces.append(f'<span class="badge badge-ok">{number}</span>{shown}')
        else:
            pieces.append(str(escape(part)))
    return Markup("".join(pieces))


def build_question(question, html, sequence, panel_labels):
    payload, key = payload_of(question), question["id"]
    part = lambda *names: html.get((key, *names), "")
    targets = payload["blanks"] or payload["slots"]
    numbers = {item["id"]: index + 1 for index, item in enumerate(targets)}
    answers = {item["id"]: item["answer"] for item in targets}
    letters = {item: chr(ord("A") + index) for index, item in enumerate(payload["items"])}
    is_drag = question["type"] == "drag_drop"
    template_answers = (
        {identifier: letters.get(answer, "?") for identifier, answer in answers.items()} if is_drag else answers
    )

    def render_if_set(*args):
        if not payload["template"]:
            return ""
        return render_template(payload["template"], payload["templateMode"], *args, drag=is_drag)

    model = {
        "sequence": sequence,
        "number": question["number"],
        "type": question["type"],
        "type_label": TYPE_LABELS[question["type"]],
        "area": question["area"] or "",
        "is_unverified": question["status"] != "Verified",
        "stem": part("stem"),
        "explanation": part("explanation"),
        "answer": part("answer"),
        "panel": panel_labels.get(question["panel"]["id"]) if question["panel"] else None,
        "choices": [
            {
                "label": choice["label"],
                "text": part("choice", index),
                "is_correct": choice["label"] in payload["answers"],
            }
            for index, choice in enumerate(payload["choices"])
        ],
        "answer_count": len(payload["answers"]),
        "statements": [
            {"text": part("statement", index), "answer": statement["answer"]}
            for index, statement in enumerate(payload["statements"])
        ],
        "columns": payload["columns"],
        "drag_items": [{"letter": letters[item], "text": item} for item in payload["items"]],
        "items_in_columns": len(payload["items"]) >= 4
        and all(len(item) <= MAX_INLINE_CHARACTERS for item in payload["items"]),
        "reuse": payload["reuse"],
        "template_mode": payload["templateMode"] if payload["template"] else "",
        "template": render_if_set(numbers),
        "template_solution": render_if_set(numbers, template_answers),
        "blanks": [
            {
                "number": index + 1,
                "label": part("blank", index),
                "answer": blank["answer"] or "",
                "options": blank["options"],
            }
            for index, blank in enumerate(payload["blanks"])
        ],
        "slots": [
            {
                "number": index + 1,
                "label": part("slot", index),
                "answer": slot["answer"] or "",
                "letter": letters.get(slot["answer"], "?"),
                "in_template": f"{{{{{slot['id']}}}}}" in payload["template"],
            }
            for index, slot in enumerate(payload["slots"])
        ],
    }
    return model


def build_models(questions, images, include_solutions):
    """Convert all text to safe html and return (question models by id, panels by id)."""
    fragments = {}
    for question in questions:
        fragments.update(markdown_fragments(question, include_solutions))
    panels, panel_html, panel_markdown = panel_fragments(questions)
    html = to_html(fragments, "markdown", images)
    panel_texts = {**to_html(panel_html, "html", images), **to_html(panel_markdown, "markdown", images)}
    panel_models = {
        panel_id: {
            "id": panel_id,
            "kind": PANEL_LABELS[panel["kind"]],
            "kind_key": panel["kind"],
            "title": PANEL_TITLE_PREFIX.sub("", panel["title"]),
            "body": panel_texts.get(panel_id, ""),
        }
        for panel_id, panel in panels.items()
    }
    models = {question["id"]: build_question(question, html, 0, panel_models) for question in questions}
    return models, panel_models
