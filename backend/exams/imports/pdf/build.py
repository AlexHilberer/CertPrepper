"""Turns stitched PDF questions into questions of the public format v2: plain choices directly, the
rest through the converter.
"""

import hashlib
import io
import json
import re

from exams.ai import llm
from exams.ai.prompt_text import prompt
from exams.ai.repair import previous, repair_request
from exams.core.boilerplate import strip_boilerplate
from exams.core.images import CONTENT_TYPES
from exams.imports.jobs.processing import image_prefix
from exams.imports.pdf import shots as pdf_shots
from exams.questions.model_shapes import CONVERT_SCHEMA, CONVERT_SYSTEM, shape_problems
from exams.questions.schema.strict import compact
from exams.store import files
from exams.store.import_files import page_blob, wide_blob

REPAIRS = 2
COMMUNITY_SHARE = 0.6
LOW_CONFIDENCE = 0.6
PADDING_X = 0.03
PADDING_Y = 0.025
INK_BELOW = 235  # luminance under which a pixel counts as ink
INK_SHARE = 0.003  # share of ink pixels in a strip that means the picture goes on
GROW_STEP = 6
MAX_GROWTH = 0.12  # most the crop may widen on one side, as a share of the page
WIDE_MARGIN = 0.2  # extra room around a figure kept as its uncropped picture, as a share of the page
ANSWER_WORDS = re.compile(r"correct|answer|selected|the", re.I)


def letters_of(text):
    """The option letters named in an answer such as 'AC', 'A, C' or 'Correct Answer: B'."""
    return sorted(set(re.findall(r"[A-Z]", ANSWER_WORDS.sub("", text or ""))))


def has_ink(image, region):
    """Whether the region (left, top, right, bottom in pixels) holds dark pixels: the figure continues there."""
    left, top, right, bottom = region
    if right <= left or bottom <= top:
        return False
    strip = image.crop(region).convert("L")
    dark = sum(strip.histogram()[:INK_BELOW])
    return dark > INK_SHARE * strip.size[0] * strip.size[1]


def grow_box(image, box):
    """The pixel box (left, top, right, bottom) widened on every side where the picture runs on past
    it, stopping at the first clean gap or after MAX_GROWTH of the page.
    """
    width, height = image.size
    left, top, right, bottom = box
    limit_x, limit_y = int(MAX_GROWTH * width), int(MAX_GROWTH * height)
    start = (left, top, right, bottom)
    while left > 0 and start[0] - left < limit_x and has_ink(image, (max(0, left - GROW_STEP), top, left, bottom)):
        left = max(0, left - GROW_STEP)
    while (
        right < width
        and right - start[2] < limit_x
        and has_ink(image, (right, top, min(width, right + GROW_STEP), bottom))
    ):
        right = min(width, right + GROW_STEP)
    while top > 0 and start[1] - top < limit_y and has_ink(image, (left, max(0, top - GROW_STEP), right, top)):
        top = max(0, top - GROW_STEP)
    while (
        bottom < height
        and bottom - start[3] < limit_y
        and has_ink(image, (left, bottom, right, min(height, bottom + GROW_STEP)))
    ):
        bottom = min(height, bottom + GROW_STEP)
    return left, top, right, bottom


def crop(job_id, figure):
    """(JPEG bytes, wide) of a figure cut from its page render: the model's box with a margin, widened where
    the picture continues; the whole page when the box makes no sense; None without a page. `wide` is
    (JPEG bytes of a roomier cut, the figure's [x, y, width, height] in it) so the crop can be widened
    later, None when the whole page was taken.
    """
    from PIL import Image

    page = files.get("imports", page_blob(job_id, figure["page"], "jpg"))
    if page is None:
        return None
    image = Image.open(io.BytesIO(page)).convert("RGB")
    width, height = image.size
    box = figure["box"]
    usable = (
        len(box) == 4
        and all(isinstance(value, (int, float)) for value in box)
        and box[2] - box[0] > 0.02
        and box[3] - box[1] > 0.02
    )
    x0, y0, x1, y1 = (
        min(max(value, 0.0), 1.0)
        for value in (
            (box[0] - PADDING_X, box[1] - PADDING_Y, box[2] + PADDING_X, box[3] + PADDING_Y) if usable else (0, 0, 1, 1)
        )
    )
    pixels = (int(x0 * width), int(y0 * height), int(x1 * width), int(y1 * height))
    final = grow_box(image, pixels) if usable else pixels
    buffer = io.BytesIO()
    image.crop(final).save(buffer, "JPEG", quality=90)
    wide = None
    if usable:
        left, top = max(0, final[0] - int(WIDE_MARGIN * width)), max(0, final[1] - int(WIDE_MARGIN * height))
        right, bottom = (
            min(width, final[2] + int(WIDE_MARGIN * width)),
            min(height, final[3] + int(WIDE_MARGIN * height)),
        )
        roomy = io.BytesIO()
        image.crop((left, top, right, bottom)).save(roomy, "JPEG", quality=85)
        wide = (roomy.getvalue(), [final[0] - left, final[1] - top, final[2] - final[0], final[3] - final[1]])
    return buffer.getvalue(), wide


def store_image(job_id, data):
    """Stage image bytes in the job and return the Markdown-ready link."""
    name = f"{hashlib.sha1(data).hexdigest()[:20]}.jpg"
    files.put("imports", f"{job_id}/images/{name}", data, CONTENT_TYPES["jpg"])
    return f"{image_prefix(job_id)}{name}"


def figures_of(job_id, question):
    """[(role, bytes, link)] for the question's figures that could be cut out."""
    found = []
    for figure in question["figures"]:
        cut = crop(job_id, figure)
        if cut:
            data, wide = cut
            link = store_image(job_id, data)
            if wide:
                wide_name = store_image(job_id, wide[0]).rsplit("/", 1)[1]
                record = json.dumps({"image": wide_name, "box": wide[1]}).encode()
                files.put("imports", wide_blob(job_id, link.rsplit("/", 1)[1]), record, "application/json")
            found.append((figure["role"], data, link))
    return found


def with_images(text, links, label):
    return text + "".join(f"\n\n![{label}]({link})" for link in links)


def answer_letters(question):
    """(letters to use, notes): the source's answer, or the community's when most voters disagree with it."""
    site, community, share = (
        letters_of(question["answer_site"]),
        letters_of(question["answer_community"]),
        question["community_share"] or 0,
    )
    notes = []
    if community and site and community != site:
        notes.append(
            f"Source answer {''.join(site)}; the community prefers {''.join(community)} ({round(share * 100)}%)."
        )
        if share >= COMMUNITY_SHARE:
            notes.append("The community answer is used.")
            return community, notes
    return (site or community), notes


def direct_choice(question, figures):
    """The question as a plain `choice` question, or None when it has no usable options or answer."""
    options = [option for option in question["options"] if option["text"].strip()]
    position = {option["label"].strip().upper()[:1]: index for index, option in enumerate(options)}
    letters, notes = answer_letters(question)
    correct = {position[letter] for letter in letters if letter in position}
    if len(options) < 2 or not correct:
        return None
    exhibits = [link for role, _, link in figures if role == "exhibit"]
    return {
        "type": "choice",
        "text": with_images(question["stem"], exhibits, "Exhibit"),
        "choices": [
            {"text": option["text"], **({"correct": True} if index in correct else {})}
            for index, option in enumerate(options)
        ],
        **({"explanation": question["explanation"]} if question["explanation"] else {}),
        "notes": notes,
    }


def convert_parts(question, figures):
    shown = {
        key: question[key]
        for key in ("number", "question_type", "stem", "options", "answer_site", "explanation", "issues")
    }
    parts = [llm.text_part("Extracted question:\n" + json.dumps(shown, ensure_ascii=False))]
    for number, (role, data, _) in enumerate(figures, 1):
        parts += [llm.text_part(f"Image {number} role={role}"), llm.image_part(data)]
    return parts


RESCUE_NOTE = "\n" + prompt("convert_rescue_note")


def ask(system, parts, shots=(), repairs=0):
    """(result, Usage) of one converter call; with `repairs`, a result that fails the validators is
    sent back with its problems that many times.
    """
    usage = llm.Usage()
    result, used = llm.chat(system, parts, CONVERT_SCHEMA, use="pdf", effort="medium", shots=shots)
    usage.add(used)
    for _ in range(repairs):
        problems = shape_problems(result)
        if not problems:
            break
        again = parts + [llm.text_part(feedback(result, problems))]
        result, used = llm.chat(system, again, CONVERT_SCHEMA, use="pdf", effort="medium", shots=shots)
        usage.add(used)
    return result, usage


def feedback(result, problems):
    if problems:
        return repair_request(result["question"], problems)
    return previous(result["question"]) + "It is reveal-only; try to express it as one of the other types."


def is_reveal(result):
    return result["question"]["type"] == "reveal"


def needs_rescue(result):
    return is_reveal(result) or bool(shape_problems(result))


def better(first, second):
    """The valid attempt; when both are valid, the second only if it is no longer reveal-only (or
    supplies the text answer the first lacked); when neither is, the first.
    """
    first_valid, second_valid = not shape_problems(first), not shape_problems(second)
    if first_valid != second_valid:
        return first if first_valid else second
    if first_valid and is_reveal(first) and (not is_reveal(second) or not first["question"]["answer"].strip()):
        return second
    return first


def convert(question, figures):
    """(result of the converter, Usage), with a second pass for a reveal-only or invalid result."""
    parts = convert_parts(question, figures)
    kind = question["question_type"] if question["question_type"] in ("dropdown", "drag_drop", "statements") else None
    first, usage = ask(CONVERT_SYSTEM, parts, pdf_shots.worked_examples(kind))
    if not needs_rescue(first):
        return first, usage
    second, used = ask(
        CONVERT_SYSTEM + RESCUE_NOTE,
        parts + [llm.text_part(feedback(first, shape_problems(first)))],
        pdf_shots.worked_examples(),
        REPAIRS,
    )
    usage.add(used)
    return better(first, second), usage


def converted(question, figures, result):
    """The model's answer as a public-format question, with the pictures it asked to keep."""
    public = compact(result["question"])
    chosen = [
        figures[number - 1] for number in dict.fromkeys(result.get("keep_images", [])) if 1 <= number <= len(figures)
    ]
    kept = [link for role, _, link in chosen if role == "exhibit"]
    answers = [link for role, _, link in figures if role == "answer"]
    notes = list(result["notes"])
    if public["type"] == "reveal":
        shown = [link for role, _, link in chosen if role == "answer"]
        if not public.get("answer", "").strip() and answers:
            public["answer"] = with_images("", answers, "Answer").strip()
            notes.append("The answer is only an image; transcribe it into text if you can.")
        elif shown:
            public["answer"] = with_images(public["answer"], shown, "Answer")
    public["text"] = with_images(public["text"], kept, "Exhibit")
    if not public.get("explanation") and question["explanation"]:
        public["explanation"] = question["explanation"]
    return {**public, "notes": notes}


def build_question(job_id, question):
    """(question of the public format, Usage) for one stitched question."""
    figures = figures_of(job_id, question)
    built, usage = (
        (direct_choice(question, figures) if question["question_type"] == "multiple_choice" else None),
        llm.Usage(),
    )
    if built is None:
        result, usage = convert(question, figures)
        built = converted(question, figures, result)
    notes = [issue for issue in question["issues"] if not issue.lower().startswith("panel:")]
    if question["confidence"] < LOW_CONFIDENCE:
        notes.append("Low confidence reading; check the whole question.")
    built["notes"] = list(dict.fromkeys(built["notes"] + notes))
    if question["panel"]:
        built["case_study"] = question["panel"]
    built["area"] = question["topic"].strip()
    if question["number"]:
        built["source_number"] = question["number"]
    built["text"] = strip_boilerplate(built["text"])
    return built, usage
