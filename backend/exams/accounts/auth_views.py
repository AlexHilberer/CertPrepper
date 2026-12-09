from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts import local_auth
from exams.accounts.permissions import Permissions
from exams.accounts.preferences import preferences_of, validate_preferences
from exams.accounts.providers import provider
from exams.core.inputs import body
from exams.store import users as user_store
from exams.store.records import STATUS_UNVERIFIED


def session_data(user):
    permissions = Permissions(user)
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.shown_name,
        "role": user.role,
        "is_admin": permissions.is_admin,
        "maintained_exams": sorted(permissions.maintained_slugs),
        "review_count": sum(exam.counts[STATUS_UNVERIFIED] for exam in permissions.maintained_exams()),
        "preferences": preferences_of(user),
    }


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=204)


# DRF exempts views from CSRF; login must not be, or other sites could log users in.
@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if not provider().password_login:
            return Response({"detail": "Password sign-in is disabled."}, status=403)
        data = body(request)
        user = local_auth.authenticate(data.get("username", ""), data.get("password", ""))
        if user is None:
            return Response({"detail": "Invalid username or password."}, status=400)
        local_auth.login(request, user)
        return Response(session_data(user))


class ConfigView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"auth_mode": provider().name})


class LogoutView(APIView):
    def post(self, request):
        local_auth.logout(request)
        return Response(status=204)


class MeView(APIView):
    def get(self, request):
        return Response(session_data(request.user))


class ProfileView(APIView):
    """Lets people set their own display name (an identity provider in front of the site may not pass the name)."""

    def patch(self, request):
        name = body(request).get("display_name")
        if not isinstance(name, str) or not name.strip() or len(name) > 150:
            raise ValidationError({"display_name": "Use 1 to 150 characters."})
        user = user_store.update_user(request.user.id, lambda stored: setattr(stored, "display_name", name.strip()))
        return Response(session_data(user))


class PreferencesView(APIView):
    def patch(self, request):
        changes = validate_preferences(request)
        user = user_store.update_user(
            request.user.id, lambda stored: setattr(stored, "preferences", {**stored.preferences, **changes})
        )
        return Response(preferences_of(user))
