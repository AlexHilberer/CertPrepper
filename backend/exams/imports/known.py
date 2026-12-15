"""Tells which questions of an upload package an exam already holds, without a model, so known ones are never read again."""

import base64
import binascii
import hashlib
import json
import shutil
from pathlib import Path
from posixpath import normpath

from django.utils.text import slugify

from exams.ai import image_text
from exams.ai.links import link_location
from exams.imports.formats import json_format
from exams.imports.formats.images import IMAGE_LINK
from exams.store import catalog, files, questions
from exams.store.question_text import clean, similarity_parts


class AmbiguousExam(Exception):
    pass


def resolve_exam(provider, folder_name, code):
    """The existing exam a package belongs to, or None for a new one: the exam of the package's code, else the
    only exam of the provider whose slug ends the folder name (`…-ans-c01` is `ans-c01`).
    """
    exam = catalog.get_exam(slugify(code), include_deleted=True) if slugify(code) else None
    if exam:
        return exam
    found = [
        item
        for item in catalog.list_exams(provider)
        if folder_name == item.slug or folder_name.endswith(f"-{item.slug}")
    ]
    if len(found) > 1:
        raise AmbiguousExam(f"{folder_name} fits the exams {', '.join(item.slug for item in found)}")
    return found[0] if found else None


def pieces_of(question_type, stem, answer_text, payload):
    return similarity_parts(question_type, stem or "", answer_text or "", payload or {})


def links_of(pieces):
    return [match.group(2) for piece in pieces for match in IMAGE_LINK.finditer(piece)]


def digests_of(pieces, read):
    """The content hashes of the pictures a question shows, in order; a picture that cannot be read counts as missing."""
    return [
        hashlib.sha256(data).hexdigest() if (data := read(link)) else f"missing:{link}" for link in links_of(pieces)
    ]


def marks_of(payload):
    """The answer key of a payload (every `answers`, `answer` and `correct` value), so a corrected key is not mistaken for a known question."""

    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("answers", "answer", "correct"):
                    if item not in ([], "", None):
                        yield json.dumps(item, sort_keys=True)
                else:
                    yield from collect(item)
        elif isinstance(value, list):
            for item in value:
                yield from collect(item)

    return list(collect(payload))


def folder_reader(folder):
    """Reads a picture of a package by its link: a relative path inside the folder or a base64 data URI."""
    root = Path(folder).resolve()

    def read(link):
        if link.startswith("data:"):
            try:
                return base64.b64decode(link.partition(",")[2], validate=True)
            except (binascii.Error, ValueError):
                return None
        path = normpath(link)
        target = (root / path).resolve()
        if link.startswith(("/", "//")) or ":" in link or path.startswith("..") or not target.is_relative_to(root):
            return None
        return target.read_bytes() if target.is_file() else None

    return read


def stored_reader(link):
    location = link_location(link)
    return files.get(*location) if location else None


def text_key(pieces):
    return clean(" ".join(pieces))


def read_as_text(question_type, pieces, read):
    """The pieces as an earlier import stored them when it turned text-only pictures of the stem and answer into
    Markdown (answered from the cache of those readings, never by the model); None when nothing would change.
    """

    def convert(text):
        def swap(match):
            data = read(match.group(2))
            cached = files.get("imports", f"{image_text.CACHE}/{hashlib.sha1(data).hexdigest()}.json") if data else None
            result = json.loads(cached) if cached else None
            return (
                f"\n\n{result['markdown'].strip()}\n\n" if result and image_text.acceptable(result) else match.group(0)
            )

        return IMAGE_LINK.sub(swap, text)

    last = len(pieces) - 1 if question_type == "answer_reveal" else 0
    converted = [convert(piece) if position in (0, last) else piece for position, piece in enumerate(pieces)]
    return converted if converted != pieces else None


def package_questions(document):
    """[(type, pieces, answer marks)] per question of a package document; None where the question cannot be read."""
    _, panels, area_names, raw = json_format.read_document(document)
    areas = [{"id": position, "name": name} for position, name in enumerate(area_names, 1)]
    found = []
    for candidate in json_format.translate(raw, areas, panels, json_format.is_v2(document)):
        data = candidate.data
        if not data.get("type") or candidate.errors.get("question"):
            found.append(None)
            continue
        pieces = pieces_of(data["type"], data.get("stem"), data.get("answer_text"), data.get("payload"))
        found.append((data["type"], pieces, marks_of(data.get("payload"))))
    return found


class ExamIndex:
    """The questions an exam holds (deleted ones too), by text; pictures are compared only when the text matches."""

    def __init__(self, exam_slug):
        rows = questions.scan(exam_slug, include_deleted=True, retired="show")
        self.by_text = {}
        for question in questions.fetch_exam(exam_slug, [row["number"] for row in rows]).values():
            pieces = pieces_of(question.type, question.stem, question.answer_text, question.payload)
            self.by_text.setdefault(text_key(pieces), []).append((pieces, marks_of(question.payload)))

    def holds(self, question_type, pieces, marks, read):
        """Whether a question with the same text (as it is, or with its pictures read as text) and the same pictures is stored."""
        converted = read_as_text(question_type, pieces, read)
        for shown in [pieces] + ([converted] if converted else []):
            wanted = digests_of(shown, read)
            if any(
                stored_marks == marks and digests_of(stored, stored_reader) == wanted
                for stored, stored_marks in self.by_text.get(text_key(shown), ())
            ):
                return True
        return False


def new_positions(document, folder, exam_slug):
    """Positions of the package questions the exam does not hold yet (all of them for an unreadable question)."""
    index, read = ExamIndex(exam_slug), folder_reader(folder)
    return [
        position
        for position, found in enumerate(package_questions(document))
        if found is None or not index.holds(*found, read)
    ]


def write_filtered(folder, document, positions, target):
    """A package at `target` with only the questions at `positions` and the pictures they and the case studies use."""
    kept = {**document, "questions": [document["questions"][position] for position in positions]}
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    (target / "exam.json").write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    root = Path(folder).resolve()
    text = json.dumps(kept, ensure_ascii=False)
    for match in IMAGE_LINK.finditer(text):
        link = match.group(2)
        source = (root / normpath(link)).resolve()
        if link.startswith(("/", "//")) or ":" in link or not source.is_relative_to(root) or not source.is_file():
            continue
        copy = target / source.relative_to(root)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)
    return target
