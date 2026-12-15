"""Finds image links in a document, checks the files and rewrites the links to where the staged copies are served."""

import base64
import binascii
import hashlib
import re
from posixpath import normpath

from rest_framework.exceptions import ValidationError

from exams.imports.formats.archive import checked_image
from exams.imports.walk import walk_strings

MAX_STRING = 120_000
IMAGE_LINK = re.compile(r"(!\[[^\]]{0,300}\]\()([^)\s\[]{1,2000})((?:\s+\"[^\"]{0,300}\")?\))")


class ImageProblem(Exception):
    pass


def resolve(link, files):
    """(bytes, extension) for a relative path found in the ZIP or a data: URI; raises ImageProblem otherwise."""
    if link.startswith("data:"):
        head, _, body = link.partition(",")
        if ";base64" not in head:
            raise ImageProblem("Only base64 data URIs are accepted for images.")
        try:
            data = base64.b64decode(body, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ImageProblem("The data URI is not valid base64.") from error
    elif re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^//", link):
        raise ImageProblem(f"Remote image {link!r} is not fetched; put the image in the ZIP and link it by path.")
    else:
        path = normpath(link) if not link.startswith("/") else None
        if path is None or path.startswith("..") or path not in files:
            raise ImageProblem(f"Image {link!r} is not in the ZIP.")
        try:
            data = files[path]
        except ValidationError as error:
            raise ImageProblem(f"Image {link!r} cannot be read from the ZIP.") from error
    extension = checked_image(data)
    if extension is None:
        raise ImageProblem(f"{link[:40]!r} is not a PNG, JPEG, GIF or WebP image of at most 5 MB.")
    return data, extension


def rewrite(value, files, base_url, found):
    """Copy of `value` with image links replaced and the staged images put into `found`."""

    def replace_in(text):
        if len(text) > MAX_STRING:
            raise ImageProblem(f"A text is longer than {MAX_STRING} characters.")

        def replace(match):
            data, extension = resolve(match.group(2), files)
            name = f"{hashlib.sha1(data).hexdigest()[:20]}.{extension}"
            found[name] = data
            return f"{match.group(1)}{base_url}{name}{match.group(3)}"

        return IMAGE_LINK.sub(replace, text)

    return walk_strings(value, replace_in)


class Sink:
    """Stands in for the dict of staged images: each image is handed to `put` the first time it is seen
    and then forgotten, so memory holds one image at a time.
    """

    def __init__(self, put):
        self.put, self.names = put, set()

    def __setitem__(self, name, data):
        if name not in self.names:
            self.names.add(name)
            self.put(name, data)


def rewrite_all(raw_questions, panels, files, base_url, put=None):
    """(questions, panels, staged images or their names, {question index: message}); a question with a
    bad image stays unchanged.
    """
    found, problems = (Sink(put) if put else {}), {}
    fixed_panels, bad_panels = {}, {}
    for key, panel in panels.items():
        try:
            fixed_panels[key] = rewrite(panel, files, base_url, found)
        except ImageProblem as problem:
            fixed_panels[key], bad_panels[key] = panel, str(problem)
    questions = []
    for index, raw in enumerate(raw_questions):
        try:
            questions.append(rewrite(raw, files, base_url, found))
        except ImageProblem as problem:
            questions.append(raw)
            problems[index] = str(problem)
        else:
            if isinstance(raw, dict) and raw.get("panel") in bad_panels:
                problems[index] = f"Case study or scenario image: {bad_panels[raw['panel']]}"
    return questions, fixed_panels, (found.names if put else found), problems
