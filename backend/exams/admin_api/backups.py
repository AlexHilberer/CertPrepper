import logging
from datetime import datetime, timezone

from azure.core.exceptions import ClientAuthenticationError, HttpResponseError, ResourceNotFoundError
from django.conf import settings
from django.http import Http404, StreamingHttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import IsAppAdmin
from exams.backup import archives, layout
from exams.backup.target import backup_container
from exams.store import backups

logger = logging.getLogger(__name__)
LISTED = 50
DELETE_DENIED_TEXT = "This identity may not delete backups in that storage account."


def number(blob, key):
    try:
        return int((blob.metadata or {}).get(key, 0))
    except (TypeError, ValueError):
        return 0


def summary(blob):
    stamp = layout.stamp_of(blob.name)
    return {
        "stamp": stamp,
        "created_at": datetime.strptime(stamp, layout.STAMP).replace(tzinfo=timezone.utc).isoformat(),
        "size": blob.size,
        "rows": number(blob, "rows"),
        "tables": number(blob, "tables"),
        "images": number(blob, "images"),
        "bytes": number(blob, "bytes"),
        "includes_exports": (blob.metadata or {}).get("includes_exports") == "1",
        "tier": str(blob.blob_tier or "Hot"),
    }


class BackupsView(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request):
        latest = backups.latest_request()
        body = {
            "backups": [],
            "request": latest.to_dict() if latest else None,
            "schedule": settings.BACKUP_SCHEDULE_TEXT,
            "target": settings.BACKUP_STORAGE_ACCOUNT_NAME or "this storage account",
        }
        try:
            try:
                found = archives.list_archives(backup_container(create=False))
            except ResourceNotFoundError:
                found = []
            body["backups"] = [summary(blob) for blob in found[:LISTED]]
            if latest:
                stamps = {layout.stamp_of(blob.name) for blob in found}
                body["request"]["archive_missing"] = bool(latest.stamp) and latest.stamp not in stamps
        except Exception:
            logger.exception("Could not read the backup container")
            body["error"] = "The backups could not be read."
        return Response(body, headers={"Cache-Control": "no-store"})

    def post(self, request):
        try:
            record = backups.create_request(request.user.username, bool(request.data.get("include_exports", False)))
        except backups.BackupBusy:
            return Response({"detail": "A backup is already queued or running."}, status=409)
        return Response({"request": record.to_dict()}, status=202)


class BackupView(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def delete(self, request, stamp):
        if not layout.is_stamp(stamp):
            raise Http404
        try:
            backup_container(create=False).delete_blob(layout.archive_name(stamp))
        except ResourceNotFoundError:
            raise Http404 from None
        except ClientAuthenticationError:
            return Response({"detail": DELETE_DENIED_TEXT}, status=403)
        except HttpResponseError as error:
            if error.status_code != 403:
                raise
            return Response({"detail": DELETE_DENIED_TEXT}, status=403)
        return Response(status=204)


class BackupDownloadView(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request, stamp):
        if not layout.is_stamp(stamp):
            raise Http404
        container = backup_container(create=False)
        properties = archives.archive_properties(container, stamp)
        if properties is None:
            raise Http404
        if archives.is_archived(properties):
            return Response({"detail": archives.ARCHIVE_TIER_TEXT}, status=409)
        name = layout.archive_name(stamp)
        response = StreamingHttpResponse(
            container.download_blob(name).chunks(), content_type="application/zip"
        )
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["Content-Length"] = properties.size
        return response
