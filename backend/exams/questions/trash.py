from rest_framework.exceptions import NotFound, ValidationError

from exams.ai import embeddings
from exams.questions.lookups import exam_ref, parse_id
from exams.questions.retirement import set_deleted
from exams.store import catalog, files, flags, lifecycle, notes, progress, questions, study

KINDS = ("question", "exam", "provider")
LISTED_QUESTIONS = 200


def deleted_questions():
    """The newest deleted questions and how many there are (those of a deleted exam go with the exam)."""
    exams = {exam.slug: exam for exam in catalog.list_exams(include_deleted=True)}
    rows = sorted(
        (
            row
            for row in questions.scan(deleted_only=True)
            if row["exam"] in exams and not exams[row["exam"]].deleted_at
        ),
        key=lambda row: row["deleted_at"],
        reverse=True,
    )
    total, rows = len(rows), rows[:LISTED_QUESTIONS]
    full = questions.fetch((row["exam"], row["number"]) for row in rows)
    listed = [
        {
            "id": f"{row['exam']}.{row['number']}",
            "number": row["number"],
            "type": row["type"],
            "stem": full[(row["exam"], row["number"])].stem if (row["exam"], row["number"]) in full else "",
            **exam_ref(exams[row["exam"]]),
            "deleted_at": row["deleted_at"],
            "deleted_by": row.get("deleted_by") or "",
        }
        for row in rows
    ]
    return listed, total


def newest_first(items):
    return sorted(items, key=lambda item: item.deleted_at, reverse=True)


def deleted_exams():
    """Exams deleted on their own; the ones that went with a deleted provider come back with it."""
    providers = {provider.slug: provider for provider in catalog.list_providers(include_deleted=True)}
    return [
        {
            "slug": exam.slug,
            "code": exam.code,
            "title": exam.title,
            "provider": exam.provider,
            "question_count": exam.counts["questions"],
            "deleted_at": exam.deleted_at,
        }
        for exam in newest_first(catalog.list_exams(include_deleted=True))
        if exam.deleted_at
        and exam.deleted_at != (providers[exam.provider].deleted_at if exam.provider in providers else None)
    ]


def deleted_providers():
    exams = catalog.list_exams(include_deleted=True)
    return [
        {
            "slug": provider.slug,
            "name": provider.name,
            "exam_count": sum(exam.provider == provider.slug for exam in exams),
            "deleted_at": provider.deleted_at,
        }
        for provider in newest_first(catalog.list_providers(include_deleted=True))
        if provider.deleted_at
    ]


def deleted(found, kind):
    if found is None or not found.deleted_at:
        raise NotFound(f"No such deleted {kind}.")
    return found


def deleted_question(question_id):
    exam_slug, number = parse_id(question_id, "No such deleted question.")
    return deleted(questions.get_question(exam_slug, number), "question")


def deleted_exam(slug):
    return deleted(catalog.get_exam(slug, include_deleted=True), "exam")


def deleted_provider(slug):
    return deleted(catalog.get_provider(slug, include_deleted=True), "provider")


def restore(kind, item_id):
    if kind == "question":
        question = deleted_question(item_id)
        set_deleted(question, None, False)
    elif kind == "exam":
        exam = deleted_exam(item_id)
        provider = catalog.get_provider(exam.provider)
        if provider is None:
            raise ValidationError({"id": "Restore the provider first."})
        lifecycle.restore_exam(exam.slug)
        lifecycle.recount(exam.slug)
    else:
        lifecycle.restore_provider(deleted_provider(item_id).slug)
        for exam in catalog.list_exams(provider=item_id):
            lifecycle.recount(exam.slug)


def purge(kind, item_id):
    if kind == "question":
        question = deleted_question(item_id)
        for name in questions.uploaded_images(question) - questions.uploaded_images_of_exam(
            question.exam, except_number=question.number
        ):
            files.delete("uploads", name)
        questions.delete_question(question.exam, question.number)
        embeddings.remove_question(question.exam, question.number)
        progress.forget_question(question.exam, question.number)
        study.forget_question(question.exam, question.number)
        notes.forget_question(question.exam, question.number)
        flags.delete_for_question(question.exam, question.number)
        lifecycle.recount(question.exam)
    elif kind == "exam":
        lifecycle.delete_exam(deleted_exam(item_id).slug)
    else:
        lifecycle.delete_provider(deleted_provider(item_id).slug)
