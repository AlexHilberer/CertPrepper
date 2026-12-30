"""Builds the two synthetic comment-heavy test PDFs and their gold labels from invented questions.

Run it in the exporter image (WeasyPrint, Pillow and poppler): the pages are rasterised, so the PDFs carry no text layer.
    docker run --rm -v "$PWD":/work -w /work certprepper-exporter python make.py OUTPUT_DIR
"""

import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
from weasyprint import HTML

LETTERS = "ABCDEF"
COMMENTERS = ["quill_ranger", "mara.k", "dockside42", "nyx_ops", "tobias-l", "harbor_hen", "rkvasir", "ledger_lou"]
FACTS = [
    "the quota on lane {n} is {v} MB, not the default",
    "step {n} of the runbook sets the retry window to {v} seconds",
    "queue {n} drains in {v} minutes after the cutover",
    "the audit export for tenant {n} holds {v} rows",
    "gate {n} rejects any manifest older than {v} hours",
]
VERBS = ["configure", "rotate", "drain", "promote", "archive", "throttle", "mirror", "seal"]
NOUNS = ["the berth scheduler", "the cargo ledger", "the tide cache", "the customs relay", "the crane planner"]


def sentence(rng):
    fact = rng.choice(FACTS).format(n=rng.randint(2, 98), v=rng.randint(11, 970))
    return f"In my setup {fact}, so {rng.choice(VERBS)} {rng.choice(NOUNS)} first."


def paragraph(rng, count):
    return " ".join(sentence(rng) for _ in range(count))


def make_question(rng, number, options_count=4, multi=False):
    verb, noun = rng.choice(VERBS), rng.choice(NOUNS)
    stem = f"A team must {verb} {noun} before the {rng.randint(3, 40)}:00 handover without dropping a manifest. What should they do?"
    options = [f"{rng.choice(VERBS).capitalize()} {rng.choice(NOUNS)} on lane {rng.randint(1, 60)}." for _ in range(options_count)]
    answer = sorted(rng.sample(LETTERS[:options_count], 2 if multi else 1))
    return {"number": number, "stem": stem, "options": [{"label": LETTERS[i], "text": t} for i, t in enumerate(options)], "answer_site": "".join(answer)}


def thread(rng, question, comment_count, long_every, others, contradict):
    """(html, gold community fields) of a discussion; the most voted answer is the community answer."""
    site = question["answer_site"]
    letters = [o["label"] for o in question["options"]]
    top = site if not contradict else rng.choice([x for x in letters if x != site[:1]])
    share = round(rng.choice([0.55, 0.58, 0.61, 0.64, 0.72, 0.83]), 2)
    rest = round(1 - share, 2)
    second = rng.choice([x for x in letters if x != top])
    comments = []
    for index in range(comment_count):
        name, votes = rng.choice(COMMENTERS), rng.randint(0, 40)
        size = rng.randint(14, 24) if index % long_every == 0 else rng.randint(1, 3)
        text = paragraph(rng, size)
        if index % 4 == 1:
            text += f" Same trap as question {rng.choice(others)}, but there the answer was {rng.choice(letters)}."
        if index % 5 == 2:
            text += f" Selected Answer: {rng.choice(letters)}"
        comments.append(f'<div class="c"><b>{name}</b> <i>{rng.randint(1, 28)} months ago</i><p>{text}</p><small>Upvoted {votes} times</small></div>')
    vote = f"Community vote distribution: {top} ({round(share * 100)}%) {second} ({round(rest * 100)}%)"
    return "".join(comments), vote, {"answer_community": top, "community_share": share}


STYLE = """@page { size: A4; margin: 1.6cm } body { font: 10pt/1.4 'DejaVu Sans'; } h3 { margin: 18pt 0 4pt; background: #eef; padding: 4pt }
.o { margin: 2pt 0 2pt 12pt } .a { color: #080; font-weight: bold; margin: 6pt 0 } .v { color: #555; margin: 2pt 0 }
.x { background: #fffbe6; padding: 6pt; margin: 6pt 0 } .c { border-top: 1px solid #ccc; padding: 4pt 0 } small { color: #777 }"""


def build(rng, name, count, comments, long_every, explanation_sentences, contradict_every, out, multi_at=()):
    items, html = [], []
    for number in range(1, count + 1):
        question = make_question(rng, number, multi=number in multi_at)
        others = [n for n in range(1, count + 1) if n != number] or [1]
        explanation = paragraph(rng, explanation_sentences) if explanation_sentences and number % 2 else ""
        body, vote, community = thread(rng, question, comments, long_every, others, number % contradict_every == 0)
        options = "".join(f'<div class="o"><b>{o["label"]}.</b> {o["text"]}</div>' for o in question["options"])
        block = (
            f'<h3>Question #{number} Topic 1</h3><p>{question["stem"]}</p>{options}'
            f'<div class="a">Correct Answer: {question["answer_site"]}</div><div class="v">{vote}</div>'
            + (f'<div class="x"><b>Explanation</b><p>{explanation}</p></div>' if explanation else "")
            + f"<h4>Discussion</h4>{body}"
        )
        html.append(block)
        items.append({**question, **community, "explanation": explanation, "question_type": "multiple_choice"})
    document = f"<html><head><style>{STYLE}</style></head><body>{''.join(html)}</body></html>"
    with tempfile.TemporaryDirectory() as directory:
        pdf = Path(directory) / "text.pdf"
        HTML(string=document).write_pdf(pdf)
        subprocess.run(["pdftoppm", "-r", "110", "-png", str(pdf), f"{directory}/p"], check=True)
        pages = [Image.open(path).convert("RGB") for path in sorted(Path(directory).glob("p-*.png"))]
        pages[0].save(out / f"{name}.pdf", save_all=True, append_images=pages[1:], resolution=110)
    (out / f"{name}.gold.json").write_text(json.dumps({"questions": items}, indent=1))
    return len(pages)


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    print("discussion", build(random.Random(11), "synthetic-discussion", 14, 9, 4, 0, 3, out, multi_at=(5,)))
    print("explanations", build(random.Random(23), "synthetic-explanations", 8, 6, 3, 38, 4, out, multi_at=(2,)))


if __name__ == "__main__":
    main(sys.argv[1])
