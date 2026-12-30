"""The two Terra steps that run after the window read: the converter and the picture-to-Markdown step, each on the
same frozen input for every model."""

import io
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from exams.ai import image_text, llm
from exams.imports.evaluation.runs import WORKERS, timed
from exams.imports.pdf import build


def needs_converter(question):
    """Whether an import calls the converter model for the question (a plain choice with an answer does not)."""
    return not (question["question_type"] == "multiple_choice" and build.direct_choice(question, []) is not None)


def exhibits(questions):
    """[(number, page, box)] of the pictures the window read found for the questions."""
    return [
        (q["number"], figure["page"], figure["box"])
        for q in questions
        for figure in q["figures"]
        if figure["role"] == "exhibit" and len(figure["box"]) == 4
    ]


def crop(jpeg, box):
    image = Image.open(io.BytesIO(jpeg))
    width, height = image.size
    left, top, right, bottom = box
    out = io.BytesIO()
    image.crop((int(left * width), int(top * height), int(right * width), int(bottom * height))).convert("RGB").save(out, "JPEG")
    return out.getvalue()


def transcribe(pages, found, model):
    """[{number, page, result, accepted, error, prompt, completion, seconds}] of the picture step."""

    def one(item):
        number, page, box = item
        picture = crop(pages.fetch(page, "jpg"), box)
        parts = [llm.text_part("Picture:"), llm.image_part(picture)]
        result, error, usage, seconds = timed(
            model,
            lambda: llm.chat(image_text.SYSTEM, parts, image_text.SCHEMA, use="pdf", effort="medium"),
        )
        return {
            "number": number,
            "page": page,
            "result": result,
            "accepted": bool(result and image_text.acceptable(result)),
            "error": error,
            "prompt": usage.prompt,
            "completion": usage.completion,
            "seconds": round(seconds, 1),
        }

    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, found))
