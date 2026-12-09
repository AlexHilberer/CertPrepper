"""How a request finds its user. `AUTH_PROVIDER` is `local` (password login, signed-cookie session) or the dotted
path of a class with the same attributes (an identity provider in front of the site).
"""

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.authentication import SessionAuthentication

from exams.store import users as user_store

SESSION_KEY = "user_id"


class LocalProvider:
    name = "local"
    password_login = True

    def load_user(self, request):
        """The signed-in user, or None."""
        user_id = request.session.get(SESSION_KEY)
        return user_id and user_store.get_user(user_id) or None

    def enforce_csrf(self, request):
        """Raises when a state-changing request carries no valid CSRF token."""
        SessionAuthentication().enforce_csrf(request)


def provider():
    wanted = settings.AUTH_PROVIDER
    return LocalProvider() if wanted == "local" else import_string(wanted)()
