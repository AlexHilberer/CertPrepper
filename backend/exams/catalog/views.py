from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import AdminOnlyForWrites, IsAppAdmin, Permissions, require_maintainer
from exams.catalog.admin_serializers import (
    ExamCreateSerializer,
    ExamUpdateSerializer,
    ProviderCreateSerializer,
    ProviderLevelsSerializer,
)
from exams.catalog.lookups import load_exam, load_provider
from exams.catalog.serializers import exam_detail, exam_summary, exam_with_provider, provider_data
from exams.core.inputs import body
from exams.store import catalog, lifecycle, questions
from exams.store import panels as panel_store
from exams.store.records import now_iso

try:
    from exams.build_info import BUILD_ID
except ImportError:
    BUILD_ID = "dev"


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    try:
        # Workaround: a small read warms the storage client and token for the first real request
        catalog.list_providers()
    except Exception:  # the check answers even when storage is unreachable
        pass
    return Response({"status": "ok", "build": BUILD_ID})


class ProviderList(AdminOnlyForWrites, APIView):
    def get(self, request):
        exams = catalog.list_exams()
        return Response(
            [
                provider_data(provider, [exam for exam in exams if exam.provider == provider.slug])
                for provider in catalog.list_providers()
            ]
        )

    def post(self, request):
        serializer = ProviderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider = serializer.save()
        return Response(provider_data(provider, []), status=201)


class ProviderDetail(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def patch(self, request, slug):
        provider = load_provider(slug)
        serializer = ProviderLevelsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entries = serializer.validated_data["levels"]
        renamed = {entry["was"]: entry["name"] for entry in entries}
        for exam in catalog.list_exams(provider=slug, include_deleted=True):
            if exam.level and renamed.get(exam.level, "") != exam.level:
                exam.level = renamed.get(exam.level, "")
                catalog.save_exam(exam)
        provider.levels = [entry["name"] for entry in entries]
        catalog.save_provider(provider)
        return Response(provider_data(provider, catalog.list_exams(provider=slug)))

    def delete(self, request, slug):
        load_provider(slug)
        lifecycle.soft_delete_provider(slug)
        return Response(status=204)


class ProviderExamList(APIView):
    def get(self, request, slug):
        load_provider(slug)
        return Response([exam_summary(exam) for exam in catalog.list_exams(provider=slug)])


class ExamList(AdminOnlyForWrites, APIView):
    def get(self, request):
        names = {provider.slug: provider.name for provider in catalog.list_providers()}
        return Response([exam_with_provider(exam, names.get(exam.provider, "")) for exam in catalog.list_exams()])

    def post(self, request):
        serializer = ExamCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exam = serializer.save()
        return Response({**exam_summary(exam), "provider": exam.provider}, status=201)


def exam_payload(user, slug, verified_only, rows=None, own_unverified=False):
    """One exam with its provider, counts and areas; `rows` are its scanned questions when the caller has them already."""
    exam = load_exam(slug)
    provider = load_provider(exam.provider)
    return exam_detail(
        exam,
        provider,
        catalog.list_exams(provider=provider.slug),
        questions.scan(slug, cached=True) if rows is None else rows,
        panel_store.list_panel_summaries(slug),
        Permissions(user),
        verified_only,
        user.username if own_unverified else "",
    )


class ExamDetail(APIView):
    def get(self, request, slug):
        return Response(
            exam_payload(
                request.user,
                slug,
                request.query_params.get("verified_only") == "1",
                own_unverified=request.query_params.get("own_unverified") == "1",
            )
        )

    def patch(self, request, slug):
        exam = load_exam(slug)
        permissions = Permissions(request.user)
        require_maintainer(permissions, slug, "Only maintainers of this exam can edit it.")
        if "is_retired" in body(request) and not permissions.is_admin:
            raise PermissionDenied("Only admins can retire exams.")
        if ("code" in body(request) or "title" in body(request)) and not permissions.is_admin:
            raise PermissionDenied("Only admins can rename exams.")
        serializer = ExamUpdateSerializer(data=request.data, partial=True, context={"exam": exam})
        serializer.is_valid(raise_exception=True)
        changes = serializer.validated_data

        def apply(stored):
            renamed = any(getattr(stored, name) != changes[name] for name in ("code", "title") if name in changes)
            for name, value in changes.items():
                setattr(stored, name, value)
            if renamed:
                stored.version = now_iso()

        catalog.update_exam(slug, apply)
        return self.get(request, slug)

    def delete(self, request, slug):
        load_exam(slug)
        if not request.user.is_admin:
            raise PermissionDenied("Only admins can delete exams.")
        lifecycle.soft_delete_exam(slug)
        return Response(status=204)
