from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import Permissions, require_maintainer
from exams.catalog.serializers import count_by, exam_filter_list
from exams.core.inputs import body
from exams.questions import flags
from exams.questions.lookups import cards_of, exam_ref, load_question, maintained_by_slug, question_view
from exams.store import catalog, questions
from exams.store import flags as flag_store
from exams.store.records import now_iso


def flag_data(flag, show_user=False):
    thread = flags.thread_of(flag)
    data = {
        "id": flag_store.public_id(flag),
        "exam": flag.exam,
        "number": flag.number,
        "kind": flag.kind,
        "reason": flag.reason,
        "link": flag.link,
        "status": flag.status,
        "note": flag.note,
        "retired_question": flag.retired_question,
        "created_at": flag.created_at,
        "resolved_at": flag.resolved_at or None,
        "resolved_by": flag.resolved_by or None,
        "edited_at": flag.edited_at or None,
        "messages": thread,
        "proposal": flag.proposal or None,
    }
    return {**data, "username": flag.username} if show_user else data


def is_unseen(flag):
    """A maintainer wrote to the person (a message or the decision) after they last looked."""
    answered = flags.last_answer_at(flag)
    return bool(answered) and (not flag.seen_at or flag.seen_at < answered)


def load_flag(exam_slug, public):
    flag = flag_store.get_flag(exam_slug, public)
    if flag is None:
        raise NotFound("Flag not found.")
    return flag


class QuestionFlags(APIView):
    def post(self, request, pk):
        question, _ = load_question(pk)
        data = body(request)
        return Response(flag_data(flags.create_flag(question, request.user, data)), status=201)


class MyFlags(APIView):
    """The user's own flags with the maintainers' answers; `?summary=1` returns only the counts for the menu."""

    def get(self, request):
        exams = {exam.slug: exam for exam in catalog.list_exams()}
        mine = flags.live(flag_store.list_for_user(request.user.id, request.query_params.get("exam") or None), exams)
        if request.query_params.get("summary") == "1":
            return Response(summary_of(mine))
        full = questions.fetch((flag.exam, flag.number) for flag in mine)
        results = []
        for flag in mine:
            question = full.get((flag.exam, flag.number))
            if question is None:
                continue
            exam = exams[flag.exam]
            results.append(
                {
                    **flag_data(flag),
                    "seen": not is_unseen(flag),
                    **exam_ref(exam),
                    "stem": question.stem[:400],
                    "question_retired": question.retired,
                }
            )
        return Response({**summary_of(mine), "results": results})


def summary_of(mine):
    return {
        "unseen": sum(is_unseen(flag) for flag in mine),
        "open": sum(flag.status == flag_store.STATUS_OPEN for flag in mine),
    }


class FlagsSeen(APIView):
    def post(self, request):
        for flag in flag_store.list_for_user(request.user.id):
            if is_unseen(flag):
                flag_store.update_flag(flag, lambda stored: setattr(stored, "seen_at", stored.seen_at or now_iso()))
        return Response(status=204)


class FlagDetail(APIView):
    """One flag with its conversation and question, for the person who raised it and for the exam's maintainers."""

    def get(self, request, exam_slug, flag_id):
        flag = load_flag(exam_slug, flag_id)
        permissions = Permissions(request.user)
        is_owner, is_maintainer = flag.user == request.user.id, permissions.can_maintain(exam_slug)
        if not (is_owner or is_maintainer):
            raise PermissionDenied("You can only open your own flags, or flags of exams you maintain.")
        question, exam = load_question(f"{exam_slug}.{flag.number}")
        if is_owner and is_unseen(flag):
            flag = flag_store.update_flag(flag, lambda stored: setattr(stored, "seen_at", now_iso()))
        is_open = flag.status == flag_store.STATUS_OPEN
        return Response(
            {
                "flag": flag_data(flag, show_user=is_maintainer),
                "question": question_view(question, exam, permissions),
                **exam_ref(exam),
                "is_owner": is_owner,
                "can_edit": is_owner and is_open,
                "can_reply": is_open and (is_owner or is_maintainer),
            }
        )

    def patch(self, request, exam_slug, flag_id):
        flag = load_flag(exam_slug, flag_id)
        if flag.user != request.user.id or flag.status != flag_store.STATUS_OPEN:
            raise PermissionDenied("You can only change your own open flags.")
        return Response(flag_data(flags.edit_flag(flag, body(request))))

    def delete(self, request, exam_slug, flag_id):
        flag = load_flag(exam_slug, flag_id)
        if flag.user != request.user.id:
            raise PermissionDenied("You can only remove your own flags.")
        flag_store.delete_flag(flag)
        return Response(status=204)


class FlagMessages(APIView):
    def post(self, request, exam_slug, flag_id):
        flag = load_flag(exam_slug, flag_id)
        is_owner, is_maintainer = flag.user == request.user.id, Permissions(request.user).can_maintain(exam_slug)
        if not (is_owner or is_maintainer):
            raise PermissionDenied("Only the person who raised a flag and the maintainers of the exam can write here.")
        role = flags.USER if is_owner else flags.MAINTAINER
        return Response(
            flag_data(flags.add_message(flag, request.user, role, body(request)), show_user=is_maintainer), status=201
        )


class FlagResolve(APIView):
    def post(self, request, exam_slug, flag_id):
        flag = load_flag(exam_slug, flag_id)
        require_maintainer(Permissions(request.user), exam_slug, "Only maintainers of this exam can answer flags.")
        question, exam = load_question(f"{exam_slug}.{flag.number}")
        data = body(request)
        resolved = flags.resolve(flag, question, request.user, data)
        return Response(
            {
                "flag": flag_data(resolved, show_user=True),
                "question": question_view(question, exam, Permissions(request.user)),
            }
        )


class ReviewFlags(APIView):
    """Open flags of the exams the user maintains, one card per question and kind."""

    def get(self, request):
        permissions = Permissions(request.user)
        exams = maintained_by_slug(permissions, "Only maintainers can review flags.")
        wanted = request.query_params.get("exam")
        groups = flags.open_groups(
            {
                slug: exams[slug]
                for slug in sorted(exams, key=lambda slug: exams[slug].code)
                if not wanted or slug == wanted
            }
        )
        rows = [
            {"exam": slug, "number": number, "kind": kind, "items": items}
            for (slug, number, kind), items in groups.items()
        ]

        def build(row, question, data):
            if question.deleted_at:
                return None
            return {
                "question": data,
                **exam_ref(exams[row["exam"]]),
                "kind": row["kind"],
                "flag_id": flag_store.public_id(row["items"][0]),
                "flags": [flag_data(item, show_user=True) for item in row["items"]],
            }

        results = cards_of(rows, exams, permissions, build)
        counts = count_by(({"exam": result["exam_slug"]} for result in results), "exam")
        return Response(
            {"count": len(results), "results": results, "exams": exam_filter_list(exams, counts, with_areas=False)}
        )


class BadgesView(APIView):
    """The counts behind the menu badges, fetched apart from /me/ because they scan flags."""

    def get(self, request):
        permissions = Permissions(request.user)
        maintained = maintained_by_slug(permissions)
        unseen = [flag for flag in flag_store.list_for_user(request.user.id) if is_unseen(flag)]
        exams = {exam.slug: exam for exam in catalog.list_exams()} if unseen else {}
        return Response(
            {"flag_review_count": len(flags.open_groups(maintained)), "unseen_flags": len(flags.live(unseen, exams))}
        )
