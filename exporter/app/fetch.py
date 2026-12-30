import io
import logging
import os
import re
import time

import httpx
from PIL import Image

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
PAGE_SIZE = 50
ATTEMPTS = 3
MAX_IMAGES = 3000
MAX_IMAGE_BYTES = 10 * 1024 * 1024
log = logging.getLogger("fetch")
LOCAL_IMAGE = re.compile(r"(?:\]\(|src=\")(/(?:api/)?(?:media|uploads)/[^)\"\s]+)")


class BackendError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def make_client(token, transport=None):
    return httpx.Client(
        base_url=BACKEND_URL, headers={"Authorization": f"Bearer {token}"}, timeout=60, transport=transport
    )


def bad_request_message(response):
    try:
        body = response.json()
    except ValueError:
        return response.text[:400]
    values = body.values() if isinstance(body, dict) else body if isinstance(body, list) else [body]
    return " ".join(str(value) for value in values)[:400]


def get_with_retries(client, path, params):
    """A cold or restarting API answers 5xx or times out for a moment; those are asked again."""
    for attempt in range(ATTEMPTS):
        try:
            response = client.get(path, params=params)
            if response.status_code < 500 or attempt == ATTEMPTS - 1:
                return response
            log.warning("Backend answered %s for %s, trying again", response.status_code, path)
        except httpx.TransportError as error:
            if attempt == ATTEMPTS - 1:
                raise
            log.warning("Backend call %s failed (%s), trying again", path, type(error).__name__)
        time.sleep(2 * (attempt + 1))


def get_json(client, path, params=None):
    response = get_with_retries(client, path, params)
    if response.status_code in (401, 403):
        raise BackendError(401, "The export service is not allowed to read the questions.")
    if response.status_code == 404:
        raise BackendError(404, "Exam not found.")
    if response.status_code == 400:
        raise BackendError(400, bad_request_message(response) or "Invalid filter.")
    response.raise_for_status()
    return response.json()


def fetch_exam(client, provider_slug, exam_slug):
    exam = get_json(client, f"/api/exams/{exam_slug}/")
    if exam["provider"]["slug"] != provider_slug:
        raise BackendError(404, "Exam not found.")
    return exam


def fetch_fingerprint(client, exam_slug, key):
    """What the PDF of this export record shows, as the backend computes it; the worker stores it as the version built."""
    return get_json(client, f"/api/admin/exports/{exam_slug}/{key}/fingerprint/")["fingerprint"]


def fetch_questions(client, exam_slug, filters):
    """Fetch every page of questions; filters is a list of (name, value) query pairs."""
    questions, page = [], 1
    while True:
        data = get_json(
            client, f"/api/exams/{exam_slug}/questions/", [("page_size", PAGE_SIZE), ("page", page), *filters]
        )
        questions.extend(data["results"])
        if not data["next"]:
            return questions
        page += 1


def image_urls(texts):
    return sorted({url for text in texts if text for url in LOCAL_IMAGE.findall(text)})


def save_image(content, path_without_suffix):
    """Store an image the layout can include; PNG and JPEG stay as they are, everything else becomes PNG."""
    with Image.open(io.BytesIO(content)) as image:
        image_format = image.format
        if image_format in ("PNG", "JPEG"):
            path = path_without_suffix.with_suffix(".png" if image_format == "PNG" else ".jpg")
            path.write_bytes(content)
        else:
            path = path_without_suffix.with_suffix(".png")
            image.convert("RGBA").save(path, "PNG")
    return path


def download_images(client, urls, workdir):
    """Download images into workdir/img and return {url: path relative to workdir}; failures are skipped."""
    folder = workdir / "img"
    folder.mkdir(exist_ok=True)
    images = {}
    if len(urls) > MAX_IMAGES:
        log.warning("Only the first %d of %d images are included", MAX_IMAGES, len(urls))
    for index, url in enumerate(urls[:MAX_IMAGES]):
        try:
            response = client.get(url)
        except httpx.TransportError as error:
            log.warning("Skipping image %s: %s", url, error)
            continue
        if response.status_code != 200 or len(response.content) > MAX_IMAGE_BYTES:
            continue
        try:
            path = save_image(response.content, folder / f"{index:04d}")
        except (OSError, Image.DecompressionBombError):
            continue
        images[url] = path.relative_to(workdir).as_posix()
    return images
