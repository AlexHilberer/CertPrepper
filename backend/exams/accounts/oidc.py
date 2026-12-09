"""Sign-in through an OpenID Connect identity provider (`AUTH_MODE=authentik`): the authorization code flow with PKCE,
then the person's profile from the userinfo endpoint (read straight from the provider over TLS, so no token is parsed).
"""

import base64
import hashlib
import hmac
import json
import secrets
from functools import lru_cache
from http.client import HTTPException
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.views.decorators.http import require_GET

from exams.accounts import local_auth
from exams.accounts.providers import OidcProvider, provider
from exams.store import users as user_store
from exams.store.records import User

FLOW_KEY = "oidc_flow"
OIDC_PREFIX = "oidc-"
TIMEOUT_SECONDS = 10
MAX_ANSWER_BYTES = 1_000_000
FAILURES = (OSError, ValueError, KeyError, TypeError, HTTPException)


def fetch_json(url, data=None, headers=None):
    """GET, or POST a form when `data` is given, and read the JSON answer; the only network access of this module."""
    if urlparse(url).scheme not in ("http", "https"):
        raise ValueError(f"Not a web address: {url}")
    body = urlencode(data).encode() if data is not None else None
    with urlopen(Request(url, data=body, headers=headers or {}), timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        return json.loads(response.read(MAX_ANSWER_BYTES))


@lru_cache(maxsize=1)
def discovery():
    """The provider's endpoints; an incomplete or foreign document raises, so it is never cached."""
    document = fetch_json(settings.OIDC_ISSUER.rstrip("/") + "/.well-known/openid-configuration")
    needed = ("authorization_endpoint", "token_endpoint", "userinfo_endpoint")
    if (
        not isinstance(document, dict)
        or document.get("issuer", "").rstrip("/") != settings.OIDC_ISSUER.rstrip("/")
        or not all(isinstance(document.get(key), str) for key in needed)
    ):
        raise ValueError("The discovery document does not match the issuer")
    return document


def refuse(status=400):
    return HttpResponse(
        f'<p>Sign-in failed.</p><p><a href="{settings.PUBLIC_URL}/">Back to CertPrepper</a></p>',
        status=status,
        content_type="text/html",
    )


def challenge_of(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def require_authentik_mode():
    if provider().name != OidcProvider.name:
        raise Http404


@require_GET
def login(request):
    require_authentik_mode()
    try:
        endpoint = discovery()["authorization_endpoint"]
    except FAILURES:
        return refuse(502)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    request.session[FLOW_KEY] = {"state": state, "verifier": verifier}
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.OIDC_CLIENT_ID,
            "redirect_uri": settings.OIDC_REDIRECT_URI,
            "scope": settings.OIDC_SCOPES,
            "state": state,
            "code_challenge": challenge_of(verifier),
            "code_challenge_method": "S256",
        }
    )
    return HttpResponseRedirect(f"{endpoint}?{query}")


def person_from(info):
    """The first sign-in registers the person as a user; listed admin addresses are promoted, never demoted. An address
    the provider reports as unverified names nobody and promotes nobody.
    """
    user_id = f"{OIDC_PREFIX}{info['sub']}"
    email = str(info.get("email") or "").strip().lower() if info.get("email_verified") is not False else ""
    name = str(info.get("name") or "").strip()[:150]
    user = user_store.get_user(user_id)
    if user is None:
        user = User(id=user_id, username=email if email and user_store.find_user(email) is None else user_id)
    is_promoted = user.role != "admin" and bool(email) and email in settings.OIDC_ADMIN_EMAILS

    def sign_in(stored):
        stored.email = email or stored.email
        stored.display_name = stored.display_name or name
        if is_promoted:
            stored.role = "admin"

    return user_store.update_user(user_id, sign_in, create=lambda: user)


@require_GET
def callback(request):
    require_authentik_mode()
    flow = request.session.pop(FLOW_KEY, None)
    state = request.GET.get("state", "")
    code = request.GET.get("code", "")
    if (
        not flow
        or not code
        or request.GET.get("error")
        or not hmac.compare_digest(state.encode(), flow["state"].encode())
    ):
        return refuse()
    try:
        meta = discovery()
        tokens = fetch_json(
            meta["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.OIDC_REDIRECT_URI,
                "client_id": settings.OIDC_CLIENT_ID,
                "client_secret": settings.OIDC_CLIENT_SECRET,
                "code_verifier": flow["verifier"],
            },
        )
        access_token = tokens["access_token"]
        if not isinstance(access_token, str):
            raise ValueError("The access token is not text")
        info = fetch_json(meta["userinfo_endpoint"], headers={"Authorization": f"Bearer {access_token}"})
    except FAILURES:
        return refuse()
    if not isinstance(info, dict) or not isinstance(info.get("sub"), str) or not info["sub"]:
        return refuse()
    local_auth.login(request, person_from(info))
    return HttpResponseRedirect(f"{settings.PUBLIC_URL}/")
