from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import IsAppAdmin
from exams.catalog.lookups import load_exam
from exams.core.inputs import body
from exams.exports import variants as exports
from exams.exports.fingerprint import fingerprint
from exams.store import catalog
from exams.store import exports as export_store


def status_of(exam, key, record):
    return {**exports.file_fields(exam, key, record), "error": record.error if record else ""}


class ExamExports(APIView):
    def get(self, request, slug):
        """The exam's PDFs; `?unverified=1` lists the ones that also hold everyone's unverified questions and
        `?unverified=own` the ones with the person's own (both are built on request).
        """
        exam = load_exam(slug)
        asked = request.query_params.get("unverified")
        owner = request.user.username if asked == "own" else ""
        return Response(
            {
                "variants": [
                    exports.variant_status(exam, variant) for variant in exports.variants_for(exam, asked == "1", owner)
                ]
            }
        )

    def post(self, request, slug):
        """Admins build or rebuild any of the exam's PDFs by key; everyone else may only ask for an unverified one."""
        exam = load_exam(slug)
        is_admin = request.user.is_admin
        key = body(request).get("key")
        allowed = [
            *exports.variants_for(exam, True),
            *exports.variants_for(exam, owner=request.user.username),
            *(exports.variants_for(exam) if is_admin else []),
        ]
        variant = next((variant for variant in allowed if exports.variant_key(variant) == key), None)
        if variant is None:
            if (
                not is_admin
                and isinstance(key, str)
                and any(exports.variant_key(item) == key for item in exports.variants_for(exam))
            ):
                raise PermissionDenied("Only admins can build the ready-made PDFs.")
            raise ValidationError({"key": "Not one of this exam's PDFs."})
        options = exports.normalized(variant)
        exports.drop_superseded(exam, options)
        exports.request_export(exam, options, force=is_admin, rebuild=exports.is_on_request(options))
        return Response(status_of(exam, key, export_store.get_export(slug, key)), status=202)


class ExportFingerprint(APIView):
    """What the PDF of this record holds, for the worker to store as the version it built."""

    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request, slug, key):
        exam = load_exam(slug)
        record = export_store.get_export(slug, key)
        if record is None:
            raise NotFound("No such export.")
        return Response({"fingerprint": fingerprint(exam, record.options, fresh=True)})


class ExamExportRefresh(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def post(self, request, slug):
        exam = load_exam(slug)
        exports.queue_exports(exam)
        return Response(
            {"variants": [exports.variant_status(exam, variant) for variant in exports.variants_for(exam)]}, status=202
        )


class AdminExports(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request):
        records = export_store.all_exports()
        return Response(
            [
                {
                    "slug": exam.slug,
                    "code": exam.code,
                    "title": exam.title,
                    "provider": exam.provider,
                    "version": exam.version,
                    "variants": [
                        exports.variant_status(exam, variant, records) for variant in exports.variants_for(exam)
                    ],
                }
                for exam in catalog.list_exams()
            ]
        )


class AdminExportsRefresh(APIView):
    """`{"mode": "outdated"}` queues what is missing, outdated or failed and removes the PDFs with unverified
    questions that were built more than 30 days ago; `{"mode": "all"}` rebuilds everything; `exam` limits it
    to one exam.
    """

    permission_classes = [IsAuthenticated, IsAppAdmin]

    def post(self, request):
        data = body(request)
        mode = data.get("mode", "outdated")
        if mode not in ("outdated", "all"):
            raise ValidationError({"mode": "Mode must be 'outdated' or 'all'."})
        queued = 0
        purged = exports.purge_expired(data.get("exam")) if mode == "outdated" else 0
        records = export_store.all_exports()
        for exam in catalog.list_exams():
            if data.get("exam") not in (None, exam.slug):
                continue
            queued += exports.queue_exports(exam, records, only_stale=mode == "outdated")
        return Response({"queued": queued, "purged": purged}, status=202)
