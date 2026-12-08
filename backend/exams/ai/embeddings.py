import json
import logging
import math

from django.conf import settings

from config.system_config import setting
from exams.ai.budget import BudgetExhausted
from exams.ai.foundry import EmbeddingUnavailable, embed_texts, is_enabled, model_name
from exams.ai.similarity_text import has_answers, similarity_text, stem_text, text_hash
from exams.store import embeddings as store
from exams.store import imports, questions, tables
from exams.store.clients import queue
from exams.store.tables import number_key

logger = logging.getLogger(__name__)

MIN_QUERY_CHARS = setting("similarity", "min_query_chars")
MAX_RESULTS = setting("similarity", "max_results")
BATCH = setting("similarity", "embedding_batch")


def unit_vectors(texts):
    """Embeddings scaled to length 1, so cosine similarity is a dot product."""
    vectors = []
    for vector in embed_texts(texts):
        norm = math.sqrt(sum(value * value for value in vector))
        if not norm:
            raise EmbeddingUnavailable("Foundry returned a zero embedding")
        vectors.append([value / norm for value in vector])
    return vectors


def text_of_question(question):
    return similarity_text(question.type, question.stem, question.answer_text, question.payload)


def digest_of(question):
    """Changes with the stem or the answers (or the model), which decides whether a stored vector is still current."""
    return text_hash(f"{text_of_question(question)}\x00{stem_text(question.stem)}", model_name())


def refresh_batch(items):
    """Embed (question, text, stem, hash) items, each as full text and as stem alone, in one call;
    raises EmbeddingUnavailable.
    """
    vectors = unit_vectors(
        [text for _, text, _, _ in items] + [stem or text for _, text, stem, _ in items]
    )  # an empty input is rejected with HTTP 400, so a question without stem text uses its full text for both
    full, stems = vectors[: len(items)], vectors[len(items) :]
    for (question, _, _, digest), vector, stem_vector in zip(items, full, stems):
        store.save_row(question.exam, question.number, vector, stem_vector, digest, model_name())


def refresh_question(question):
    """Best-effort after a save: a failure is logged and never reaches the caller."""
    if not is_enabled():
        return
    try:
        text = text_of_question(question)
        digest = digest_of(question)
        stored = store.get_row(question.exam, question.number)
        if text and (stored is None or stored["text_hash"] != digest):
            try:
                refresh_batch([(question, text, stem_text(question.stem), digest)])
            except Exception:
                tables.delete_row(store.EMBEDDINGS, question.exam, number_key(question.number))
                raise
    except Exception as error:
        logger.warning("Embedding of %s.%s failed: %r", question.exam, question.number, error)


def refresh_later(question):
    """After a save: the worker embeds the question, so the person does not wait for the model; with no
    queue it is done here.
    """
    if not is_enabled():
        return
    try:
        queue(imports.queue_of("embed")).send(
            json.dumps({"action": "embed", "exam": question.exam, "number": question.number})
        )
    except Exception as error:
        logger.warning(
            "Could not queue the embedding of %s.%s, embedding it now: %r", question.exam, question.number, error
        )
        refresh_question(question)


def refresh_queued(exam_slug, number):
    """The worker's side of `refresh_later`: embeds the question as it is now (nothing when it is gone
    or its vector is current).
    """
    question = questions.get_question(exam_slug, number)
    if question is not None and not question.deleted_at:
        refresh_question(question)


def coverage(exam_slug):
    """({questions, current, missing, stale}, items to embed) for the exam's non-deleted questions; read-only."""
    rows = questions.scan(exam_slug, retired="show")
    stored = store.load_exam_vectors(exam_slug)
    counts = {"questions": len(rows), "current": 0, "missing": 0, "stale": 0}
    pending = []
    for start in range(0, len(rows), BATCH):
        full = questions.fetch((exam_slug, row["number"]) for row in rows[start : start + BATCH])
        for question in full.values():
            text = text_of_question(question)
            digest = digest_of(question)
            if question.number in stored and stored[question.number][2] == digest:
                counts["current"] += 1
                continue
            counts["stale" if question.number in stored else "missing"] += 1
            if text:
                pending.append((question, text, stem_text(question.stem), digest))
    return counts, pending


def refresh_exam(exam_slug, batch_size=BATCH):
    """Embed what is missing or stale, one call per batch; best-effort, returns {embedded, failed} and logs failures."""
    result = {"embedded": 0, "failed": 0}
    if not is_enabled():
        return result
    try:
        _, pending = coverage(exam_slug)
    except Exception as error:
        logger.warning("Embedding of exam %s failed: %r", exam_slug, error)
        return result
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        try:
            refresh_batch(batch)
            result["embedded"] += len(batch)
        except BudgetExhausted:
            logger.warning("Embedding of exam %s stopped: the model budget is used up", exam_slug)
            result["failed"] += len(pending) - start
            return result
        except Exception as error:
            logger.warning(
                "Embedding of %d questions of exam %s failed: %r; trying them one by one", len(batch), exam_slug, error
            )
            for single in batch:
                try:
                    refresh_batch([single])
                    result["embedded"] += 1
                except Exception as single_error:
                    logger.warning("Embedding of %s.%s failed: %r", exam_slug, single[0].number, single_error)
                    result["failed"] += 1
    return result


def remove_question(exam_slug, number):
    tables.delete_row(store.EMBEDDINGS, exam_slug, number_key(number))


def dot(first, second):
    return sum(a * b for a, b in zip(first, second)) if len(first) == len(second) else 0.0


def search(exam_slug, question_type, stem, answer_text="", payload=None, exclude_number=None, panel_id=""):
    """[(score, number)] of the questions most like this draft, best first, within the same panel or
    among standalone ones.
    """
    payload = payload or {}
    stem_clean = stem_text(stem)
    if len(stem_clean) < MIN_QUERY_CHARS:
        return []
    with_answers = has_answers(question_type, stem, answer_text, payload)
    texts = [similarity_text(question_type, stem, answer_text, payload), stem_clean] if with_answers else [stem_clean]
    query = unit_vectors(texts)
    query_full, query_stem = (query[0], query[1]) if with_answers else (None, query[0])
    shown = {
        row["number"]
        for row in questions.scan(exam_slug, retired="show")
        if row["number"] != exclude_number and (row["panel_id"] or "") == panel_id
    }
    scored = []
    for number, (vector, stem_vector, _) in store.load_exam_vectors(exam_slug).items():
        if number in shown:
            score = max(dot(query_stem, stem_vector), dot(query_full, vector) if query_full else 0.0)
            if score >= settings.SIMILARITY_THRESHOLD:
                scored.append((score, number))
    return sorted(scored, reverse=True)[:MAX_RESULTS]
