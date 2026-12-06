import hashlib
import json

from exams.store import attempts, checks, embeddings, exports, files, flags, notes, panels, progress, questions, study
from exams.store.catalog import (
    get_exam,
    get_provider,
    list_exams,
    remove_exam,
    remove_provider,
    save_provider,
    update_exam,
)
from exams.store.records import STATUS_VERIFIED, now_iso
from exams.store.tables import delete_partition
from exams.store.users import list_users, update_user


def soft_delete_exam(slug, stamp=None):
    """Hide an exam (and so its questions) everywhere; an admin can restore it or remove it for good."""
    stamp = stamp or now_iso()
    return update_exam(slug, lambda exam: setattr(exam, "deleted_at", stamp)) if get_exam(slug) else None


def restore_exam(slug):
    return update_exam(slug, lambda exam: setattr(exam, "deleted_at", ""))


def soft_delete_provider(slug):
    """Hide a provider together with its exams, all stamped alike so a restore brings back exactly those."""
    provider = get_provider(slug)
    if provider:
        stamp = now_iso()
        for exam in list_exams(provider=slug):
            soft_delete_exam(exam.slug, stamp)
        provider.deleted_at = stamp
        save_provider(provider)
    return provider


def restore_provider(slug):
    provider = get_provider(slug, include_deleted=True)
    if provider:
        for exam in list_exams(provider=slug, include_deleted=True):
            if exam.deleted_at == provider.deleted_at:
                restore_exam(exam.slug)
        provider.deleted_at = ""
        save_provider(provider)
    return provider


def delete_provider(slug):
    """Remove a provider for good, with every exam it ever had (deleted ones too) and its logo."""
    provider = get_provider(slug, include_deleted=True)
    for exam in list_exams(provider=slug, include_deleted=True):
        delete_exam(exam.slug)
    if provider and provider.logo:
        files.delete("uploads", provider.logo)
    remove_provider(slug)


def delete_exam(slug):
    """Remove an exam for good, with everything that points at it: questions, panels, exports,
    progress, history, images and maintainer assignments.
    """
    exam = get_exam(slug, include_deleted=True)
    if exam:
        files.delete_prefix("exports", f"{exam.provider}/{slug}/")
        files.delete_prefix("media", f"{exam.provider}/{slug}/")
        for name in questions.uploaded_images_of_exam(slug):
            files.delete("uploads", name)
    questions.delete_questions(slug)
    panels.delete_panels(slug)
    exports.delete_for_exam(slug)
    progress.delete_for_exam(slug)
    study.delete_for_exam(slug)
    notes.delete_for_exam(slug)
    attempts.delete_for_exam(slug)
    flags.delete_for_exam(slug)
    delete_partition(embeddings.EMBEDDINGS, slug)
    checks.delete_for_exam(slug)
    for user in list_users():
        if slug in user.maintained_exams:
            update_user(
                user.id,
                lambda stored: setattr(
                    stored, "maintained_exams", [item for item in stored.maintained_exams if item != slug]
                ),
            )
    remove_exam(slug)


def content_digest(rows, panel_list):
    """Hashes of what the PDFs show: the verified questions, all questions and the case studies. Empty when a
    question has no content hash yet (the fingerprints then read the questions themselves).
    """
    live = [row for row in rows if not row["retired"]]
    if any(not row["content_hash"] for row in live):
        return {}

    def hashed(value):
        return hashlib.sha1(json.dumps(value).encode()).hexdigest()[:16]

    pairs = [(row["number"], row["status"], row["content_hash"]) for row in live]
    return {
        "verified": hashed([pair for pair in pairs if pair[1] == STATUS_VERIFIED]),
        "all": hashed(pairs),
        "panels": hashed([[p.id, p.kind, p.title, p.html, p.markdown] for p in sorted(panel_list, key=lambda p: p.id)]),
    }


def recount(exam_slug, content_changed=True):
    """Refresh the question counts and the content digest kept on the exam, and mark its content as changed;
    they are computed again whenever a competing write forces a retry. A PDF is outdated when its fingerprint
    (which reads the digest) differs, not when the version does.
    """

    def change(exam):
        rows = questions.scan(exam_slug, retired="show")
        exam.counts = {
            **questions.counts_of([row for row in rows if not row["retired"]]),
            "retired": sum(bool(row["retired"]) for row in rows),
        }
        exam.digest = content_digest(rows, panels.list_panels(exam_slug))
        if content_changed:
            exam.version = now_iso()

    return update_exam(exam_slug, change)
