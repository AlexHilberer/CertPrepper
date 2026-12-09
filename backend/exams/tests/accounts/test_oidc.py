import base64
import hashlib
import os
import subprocess
import sys
from http.client import HTTPException
from io import StringIO
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.management import call_command
from django.test import SimpleTestCase

from exams.accounts import oidc
from exams.accounts.local_auth import create_local_user
from exams.store import users as user_store
from exams.store.records import User
from exams.tests.support import StorageTestCase

ISSUER = "https://idp.example/application/o/certprepper/"
META = {
    "issuer": ISSUER,
    "authorization_endpoint": "https://idp.example/application/o/authorize/",
    "token_endpoint": "https://idp.example/application/o/token/",
    "userinfo_endpoint": "https://idp.example/application/o/userinfo/",
}
SETTINGS = {
    "AUTH_MODE": "authentik",
    "OIDC_ISSUER": ISSUER,
    "OIDC_CLIENT_ID": "certprepper",
    "OIDC_CLIENT_SECRET": "the-client-secret",
    "OIDC_SCOPES": "openid profile email",
    "OIDC_REDIRECT_URI": "https://api.example/oidc/callback/",
    "OIDC_ADMIN_EMAILS": ["boss@example.org"],
    "PUBLIC_URL": "https://app.example",
}


class OidcTestCase(StorageTestCase):
    extra_settings = SETTINGS

    def setUp(self):
        super().setUp()
        oidc.discovery.cache_clear()
        self.calls = []
        self.userinfo = {"sub": "abc", "email": "Ann@Example.org", "name": "Ann Example"}
        self.token_error = False
        self.token_answer = None
        patcher = mock.patch.object(oidc, "fetch_json", self.fetch_json)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fetch_json(self, url, data=None, headers=None):
        self.calls.append((url, data, headers))
        if url == ISSUER + ".well-known/openid-configuration":
            return META
        if url == META["token_endpoint"]:
            if self.token_error:
                raise self.token_error if isinstance(self.token_error, Exception) else OSError("token endpoint down")
            if self.token_answer is not None:
                return self.token_answer
            return {"access_token": "access-1", "token_type": "Bearer"}
        if url == META["userinfo_endpoint"]:
            return self.userinfo
        raise AssertionError(url)

    def start_login(self):
        response = self.client.get("/api/auth/oidc/login/")
        self.assertEqual(response.status_code, 302)
        return urlparse(response["Location"]), parse_qs(urlparse(response["Location"]).query)

    def sign_in(self, **query):
        _, params = self.start_login()
        return self.client.get("/oidc/callback/", {"state": params["state"][0], "code": "code-1", **query})

    def me(self):
        return self.client.get("/api/auth/me/")


class OidcFlowTests(OidcTestCase):
    def test_the_config_names_the_mode_and_password_login_is_refused(self):
        self.assertEqual(self.client.get("/api/auth/config/").json(), {"auth_mode": "authentik"})
        create_local_user("tester", "secret-password")
        response = self.client.post(
            "/api/auth/login/",
            {"username": "tester", "password": "secret-password"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_login_sends_the_person_to_the_identity_provider_with_state_and_pkce(self):
        url, params = self.start_login()
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", META["authorization_endpoint"])
        self.assertEqual(params["response_type"], ["code"])
        self.assertEqual(params["client_id"], ["certprepper"])
        self.assertEqual(params["redirect_uri"], ["https://api.example/oidc/callback/"])
        self.assertEqual(params["scope"], ["openid profile email"])
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertGreaterEqual(len(params["state"][0]), 32)

    def test_a_returning_person_is_signed_in_and_registered(self):
        _, params = self.start_login()
        response = self.client.get("/oidc/callback/", {"state": params["state"][0], "code": "code-1"})
        self.assertEqual((response.status_code, response["Location"]), (302, "https://app.example/"))

        token_call = next(call for call in self.calls if call[0] == META["token_endpoint"])
        sent = token_call[1]
        self.assertEqual(
            (sent["grant_type"], sent["code"], sent["client_id"], sent["client_secret"], sent["redirect_uri"]),
            ("authorization_code", "code-1", "certprepper", "the-client-secret", "https://api.example/oidc/callback/"),
        )
        challenge = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=")
        self.assertEqual(params["code_challenge"], [challenge.decode()])
        userinfo_call = next(call for call in self.calls if call[0] == META["userinfo_endpoint"])
        self.assertEqual(userinfo_call[2], {"Authorization": "Bearer access-1"})

        me = self.me().json()
        self.assertEqual((me["username"], me["display_name"], me["role"]), ("ann@example.org", "Ann Example", "user"))
        stored = user_store.get_user("oidc-abc")
        self.assertEqual((stored.email, stored.password_hash), ("ann@example.org", ""))

    def test_the_same_subject_is_the_same_user_and_the_name_set_by_the_person_stays(self):
        self.sign_in()
        user_store.update_user("oidc-abc", lambda user: setattr(user, "display_name", "Annie"))
        self.userinfo = {"sub": "abc", "email": "ann@new.example", "name": "Ann Example"}
        self.sign_in()
        self.assertEqual(len(user_store.list_users()), 1)
        stored = user_store.get_user("oidc-abc")
        self.assertEqual(
            (stored.email, stored.display_name, stored.username), ("ann@new.example", "Annie", "ann@example.org")
        )

    def test_a_taken_username_falls_back_to_the_subject_id(self):
        create_local_user("ann@example.org", "secret-password")
        self.sign_in()
        self.assertEqual(user_store.get_user("oidc-abc").username, "oidc-abc")
        self.assertEqual(self.me().status_code, 200)

    def test_a_name_the_provider_chooses_never_becomes_the_username(self):
        self.userinfo = {"sub": "xyz", "preferred_username": "admin"}
        self.sign_in()
        self.assertEqual(user_store.get_user("oidc-xyz").username, "oidc-xyz")

    def test_a_username_that_differs_only_in_case_counts_as_taken(self):
        create_local_user("ann@example.org", "secret-password")
        self.userinfo = {"sub": "abc", "email": "Ann@Example.org"}
        self.sign_in()
        self.assertEqual(user_store.get_user("oidc-abc").username, "oidc-abc")

    def test_an_unverified_address_names_and_promotes_nobody(self):
        self.userinfo = {"sub": "boss", "email": "boss@example.org", "email_verified": False}
        self.sign_in()
        stored = user_store.get_user("oidc-boss")
        self.assertEqual((stored.role, stored.username, stored.email), ("user", "oidc-boss", ""))

    def test_the_bootstrap_accounts_do_not_take_over_a_single_sign_on_user(self):
        self.userinfo = {"sub": "abc", "email": "admin@example.org"}
        self.sign_in()
        user_store.update_user("oidc-abc", lambda user: setattr(user, "username", "admin"))
        with mock.patch.dict(os.environ, {"DJANGO_SUPERUSER_USERNAME": "admin", "DJANGO_SUPERUSER_PASSWORD": "pw"}):
            call_command("ensure_users", stdout=StringIO())
        stored = user_store.get_user("oidc-abc")
        self.assertEqual((stored.role, stored.password_hash), ("user", ""))

    def test_a_listed_address_is_promoted_to_admin_and_nobody_is_demoted(self):
        self.userinfo = {"sub": "boss", "email": "boss@example.org"}
        self.sign_in()
        self.assertEqual(self.me().json()["role"], "admin")
        self.userinfo = {"sub": "other", "email": "other@example.org"}
        user_store.save_user(User(id="oidc-other", username="other", role="admin"))
        self.sign_in()
        self.assertEqual(self.me().json()["role"], "admin")


class OidcOutsideItsModeTests(OidcTestCase):
    extra_settings = {**SETTINGS, "AUTH_MODE": "basic"}

    def test_the_sign_in_routes_do_not_exist_in_another_mode(self):
        self.assertEqual(self.client.get("/api/auth/oidc/login/").status_code, 404)
        self.assertEqual(self.client.get("/oidc/callback/", {"state": "x", "code": "y"}).status_code, 404)
        self.assertEqual(self.calls, [])


class OidcRefusalTests(OidcTestCase):
    def assert_refused(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertNotEqual(self.me().status_code, 200)
        self.assertEqual(user_store.list_users(), [])

    def test_a_wrong_state_is_refused(self):
        self.start_login()
        self.assert_refused(self.client.get("/oidc/callback/", {"state": "forged", "code": "code-1"}))

    def test_a_callback_without_a_login_is_refused(self):
        self.assert_refused(self.client.get("/oidc/callback/", {"state": "x", "code": "code-1"}))

    def test_a_callback_without_a_code_is_refused(self):
        _, params = self.start_login()
        self.assert_refused(self.client.get("/oidc/callback/", {"state": params["state"][0]}))

    def test_an_error_from_the_identity_provider_is_refused_even_with_a_code(self):
        _, params = self.start_login()
        query = {"state": params["state"][0], "code": "code-1", "error": "access_denied"}
        self.assert_refused(self.client.get("/oidc/callback/", query))

    def test_a_callback_replayed_after_a_sign_in_is_refused(self):
        _, params = self.start_login()
        query = {"state": params["state"][0], "code": "code-1"}
        self.assertEqual(self.client.get("/oidc/callback/", query).status_code, 302)
        self.client.post("/api/auth/logout/")
        self.assertEqual(self.client.get("/oidc/callback/", query).status_code, 400)

    def test_a_failing_token_endpoint_is_refused(self):
        self.token_error = True
        self.assert_refused(self.sign_in())

    def test_malformed_answers_are_refused_not_crashed_on(self):
        for broken in ([], "text", {"access_token": 5}):
            self.token_answer = broken
            self.assert_refused(self.sign_in())
        self.userinfo = ["not", "a", "dict"]
        self.token_answer = None
        self.assert_refused(self.sign_in())

    def test_a_dropped_connection_is_refused(self):
        self.token_error = HTTPException("incomplete read")
        self.assert_refused(self.sign_in())

    def test_a_response_without_a_subject_is_refused(self):
        self.userinfo = {"email": "ann@example.org"}
        self.assert_refused(self.sign_in())

    def test_a_discovery_document_of_another_issuer_or_with_missing_endpoints_is_refused(self):
        for document in ({**META, "issuer": "https://evil.example/"}, {"issuer": ISSUER}, []):
            oidc.discovery.cache_clear()
            with mock.patch.object(oidc, "fetch_json", return_value=document):
                self.assertEqual(self.client.get("/api/auth/oidc/login/").status_code, 502)

    def test_an_unreachable_identity_provider_at_login_is_a_bad_gateway(self):
        oidc.discovery.cache_clear()
        with mock.patch.object(oidc, "fetch_json", side_effect=OSError("down")):
            self.assertEqual(self.client.get("/api/auth/oidc/login/").status_code, 502)


class OidcSettingsTests(SimpleTestCase):
    def run_settings(self, **env):
        base = {"PATH": os.environ["PATH"], "POSTGRES_DSN": "postgresql://x", "DJANGO_SECRET_KEY": "k"}
        return subprocess.run(
            [sys.executable, "-c", "import config.settings as s; print(s.AUTH_MODE)"],
            env={**base, **env},
            capture_output=True,
            text=True,
        )

    def test_basic_is_the_default_and_unknown_modes_are_refused(self):
        self.assertEqual(self.run_settings().stdout.strip(), "basic")
        self.assertNotEqual(self.run_settings(AUTH_MODE="magic").returncode, 0)

    def test_authentik_needs_the_whole_configuration(self):
        self.assertNotEqual(self.run_settings(AUTH_MODE="authentik").returncode, 0)
        full = {
            "AUTH_MODE": "authentik",
            "OIDC_ISSUER": ISSUER,
            "OIDC_CLIENT_ID": "certprepper",
            "OIDC_CLIENT_SECRET": "s",
            "OIDC_REDIRECT_URI": "https://api.example/oidc/callback/",
        }
        self.assertEqual(self.run_settings(**full).stdout.strip(), "authentik")
        for missing in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET", "OIDC_REDIRECT_URI"):
            self.assertNotEqual(self.run_settings(**{**full, missing: ""}).returncode, 0, missing)
