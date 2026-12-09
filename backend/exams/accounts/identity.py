import hmac
from functools import wraps

from django.conf import settings
from django.http import HttpResponseRedirect
from django.utils.functional import SimpleLazyObject
from rest_framework.authentication import SessionAuthentication

from exams.accounts.providers import SESSION_KEY, provider  # noqa: F401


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
    return provider().load_user(request) or Anonymous()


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
    """Session authentication whose CSRF rule belongs to the auth provider; the service token skips it."""

    def enforce_csrf(self, request):
        if not isinstance(request._request.user, ServiceUser):
            provider().enforce_csrf(request)


def login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        return view(request, *args, **kwargs) if request.user.is_authenticated else HttpResponseRedirect("/")

    return wrapped
