"""One turn of the question assistant: reads the person's message, pasted pictures and the draft, and proposes the
question as the editor's draft. Stateless: the page sends the conversation along with every message.
"""

import json
import time

from rest_framework.exceptions import ValidationError

from config.system_config import setting
from exams.ai import llm
from exams.ai.links import link_location
from exams.ai.prompt_text import prompt
from exams.ai.repair import repair_request
from exams.ai.schema import STR, array_of, strict
from exams.assistants.history import is_chat_turn
from exams.core.images import CONTENT_TYPES, MAX_IMAGE_BYTES, image_extension
from exams.questions.model_shapes import CONVERT_SYSTEM, QUESTION_SHAPES, shape_problems
from exams.questions.schema import from_internal, to_internal
from exams.questions.schema.strict import compact
from exams.store import files

TOTAL_SECONDS = setting("helper", "total_seconds")
MIN_REPAIR_SECONDS = setting("helper", "min_repair_seconds")
MAX_TURNS = setting("helper", "max_history_turns")
MAX_MESSAGE_CHARS = setting("helper", "max_message_chars")
MAX_HISTORY_CHARS = setting("helper", "max_history_chars")
MAX_IMAGES = setting("helper", "max_images")
MAX_DRAFT_CHARS = setting("helper", "max_draft_chars")
EFFORT_WITH_PICTURES = setting("helper", "effort_with_pictures")
EFFORT_TEXT = setting("helper", "effort_text")

SCHEMA = strict(
    {
        "reply": STR,
        "updates": array_of({"anyOf": list(QUESTION_SHAPES.values())}),
        "area": STR,
        "keep_picture": {"type": "boolean"},
    }
)
SYSTEM = CONVERT_SYSTEM + "\n\n" + prompt("question_helper_rules")


def read_pictures(links):
    """[(link, bytes, mime)] of pictures uploaded through the editor; anything else is refused."""
    pictures = []
    for link in links:
        found = link_location(link) if isinstance(link, str) else None
        if found is None or found[0] != "uploads" or ".." in link or "\\" in link:
            raise ValidationError({"images": "Only pictures uploaded through the editor can be used."})
        data = files.get("uploads", found[1])
        extension = image_extension(data[:12]) if data else None
        if extension is None or len(data) > MAX_IMAGE_BYTES:
            raise ValidationError({"images": f"The picture {link} could not be read."})
        pictures.append((link, data, CONTENT_TYPES[extension]))
    return pictures


def draft_json(draft):
    """The current draft as the public-format question the model reads (empty text for a blank or broken draft)."""
    try:
        question = from_internal(
            draft["type"],
            draft.get("stem") or "",
            draft.get("explanation") or "",
            draft.get("answer_text") or "",
            draft.get("payload"),
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        return "(the draft is empty)"
    if not (question.get("text") or "").strip() and not any(
        value for key, value in question.items() if key not in ("type", "text")
    ):
        return "(the draft is empty)"
    return json.dumps(question, ensure_ascii=False)[:MAX_DRAFT_CHARS]


def transcript(history):
    turns = [turn for turn in history if is_chat_turn(turn)][-MAX_TURNS:]
    lines = [
        f"{'Person' if turn['role'] == 'user' else 'Assistant'}: {turn['content'][:MAX_HISTORY_CHARS]}"
        for turn in turns
    ]
    return "\n".join(lines) or "(no earlier messages)"


def context_text(exam, message, draft, history):
    areas = ", ".join(json.dumps(area["name"], ensure_ascii=False) for area in exam.areas) or "(none)"
    return (
        f"Exam: {exam.code} {exam.title}\nAreas of the exam: {areas}\n\n"
        f"Current draft of the question:\n{draft_json(draft)}\n\n"
        f"Conversation so far:\n{transcript(history)}\n\n"
        f"The person's new message:\n{message.strip() or '(no text, only pictures)'}"
    )


def proposal(result):
    """(question or None, {path: message} of what is wrong with it)."""
    if not result["updates"]:
        return None, {}
    question = result["updates"][0]
    return question, shape_problems({"question": question})


def problem_text(problems):
    return "; ".join(f"{path}: {message}" for path, message in list(problems.items())[:3])


def area_id_of(exam, name):
    wanted = (name or "").strip().lower()
    return next((area["id"] for area in exam.areas if area["name"].strip().lower() == wanted), None) if wanted else None


def turn(exam, message, links, draft, history):
    """{reply, question, tokens}: `question` is the proposed content in the editor's shape (or None when nothing changes)."""
    pictures = read_pictures(links)
    parts = [llm.text_part(context_text(exam, message, draft, history))]
    for number, (_, data, mime) in enumerate(pictures, 1):
        parts += [llm.text_part(f"Picture {number}"), llm.image_part(data, mime)]
    effort = EFFORT_WITH_PICTURES if pictures else EFFORT_TEXT

    deadline = time.monotonic() + TOTAL_SECONDS

    def ask(extra=()):
        return llm.chat(
            SYSTEM,
            [*parts, *extra],
            SCHEMA,
            use="assistant",
            effort=effort,
            attempts=1,
            timeout=max(deadline - time.monotonic(), 1),
        )

    result, usage = ask()
    question, problems = proposal(result)
    if problems and deadline - time.monotonic() > MIN_REPAIR_SECONDS:
        result, used = ask([llm.text_part(repair_request(question, problems))])
        usage.add(used)
        question, problems = proposal(result)
    reply = result["reply"].strip()
    tokens = usage.prompt + usage.completion
    if question is None or problems:
        if problems:
            reply = f"{reply} I could not turn that into a valid question ({problem_text(problems)}), so nothing was changed.".strip()
        return {"reply": reply, "question": None, "tokens": tokens}
    content = to_internal(compact(question))
    if result["keep_picture"]:
        content["stem"] = content["stem"] + "".join(f"\n\n![Exhibit]({link})" for link, _, _ in pictures)
    return {"reply": reply, "question": {**content, "area_id": area_id_of(exam, result["area"])}, "tokens": tokens}
