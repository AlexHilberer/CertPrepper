import hmac
from functools import wraps

from django.conf import settings
from django.http import HttpResponseRedirect
from django.utils.functional import SimpleLazyObject
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS

from exams.accounts.swa import swa_user
from exams.store import users as user_store

SESSION_KEY = "user_id"
GUARD_HEADER, GUARD_VALUE = "X-Requested-With", "CertPrepper"


class Anonymous:
    id = ""
    username = ""
    role = "user"
    is_admin = False
    is_authenticated = False
    is_active = False
    maintained_exams = ()


class ServiceUser:
    """The PDF workers: they read everything and may only ask for exports to be queued."""

    id = "service"
    username = "export-service"
    shown_name = "Export service"
    display_name = ""
    email = ""
    role = "admin"
    preferences = {}
    maintained_exams = ()
    is_admin = True
    is_authenticated = True
    is_active = True


def service_user(request):
    token = settings.EXPORT_SERVICE_TOKEN
    expected = f"Bearer {token}".encode()
    if not token or not hmac.compare_digest(request.headers.get("Authorization", "").encode(), expected):
        return None
    is_allowed = (
        request.method in ("GET", "HEAD")
        or request.path == "/api/admin/exports/refresh/"
        or request.path.startswith("/api/export-service/")
    )
    return ServiceUser() if is_allowed else None


def load_user(request):
    if settings.AUTH_MODE == "azure":
        return swa_user(request) or Anonymous()
    user_id = request.session.get(SESSION_KEY)
    return (user_id and user_store.get_user(user_id)) or Anonymous()


class UserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        service = service_user(request)
        if service:
            request._dont_enforce_csrf_checks = True
        request.user = service or SimpleLazyObject(lambda: load_user(request))
        return self.get_response(request)


class UserAuthentication(SessionAuthentication):
    """Session login with CSRF tokens locally; behind Static Web Apps, which drops cookies, a custom
    header that cross-site forms cannot send.
    """

    def enforce_csrf(self, request):
        if settings.AUTH_MODE != "azure":
            return super().enforce_csrf(request)
        is_service = isinstance(request._request.user, ServiceUser)
        if request.method not in SAFE_METHODS and not is_service and request.headers.get(GUARD_HEADER) != GUARD_VALUE:
            raise PermissionDenied(f"Missing {GUARD_HEADER} header.")


def login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        return view(request, *args, **kwargs) if request.user.is_authenticated else HttpResponseRedirect("/")

    return wrapped
