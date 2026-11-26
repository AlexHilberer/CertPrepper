from unittest import mock

from django.test import Client

from exams.accounts.local_auth import create_local_user
from exams.store import users as user_store
from exams.tests.support import StorageTestCase


class AuthTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        create_local_user("tester", "secret-password")

    def csrf_client(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/api/auth/csrf/")
        return client, client.cookies["csrftoken"].value

    def sign_in(self, client, token, password="secret-password"):
        return client.post(
            "/api/auth/login/",
            {"username": "tester", "password": password},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

    def test_api_and_media_require_login(self):
        for url in [
            "/api/providers/",
            "/api/exams/",
            "/api/exams/demo-100/",
            "/api/exams/demo-100/questions/",
            "/api/auth/me/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.get("/api/media/microsoft/demo-100/demo-100.json").status_code, 302)

    def test_health_is_public(self):
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_health_answers_when_storage_is_unreachable(self):
        with mock.patch("exams.catalog.views.catalog.list_providers", side_effect=RuntimeError("down")):
            self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_login_with_valid_credentials_starts_a_session(self):
        client, token = self.csrf_client()
        response = self.sign_in(client, token)
        self.assertEqual(response.json()["username"], "tester")
        me = client.get("/api/auth/me/").json()
        self.assertEqual(
            (me["username"], me["role"], me["is_admin"], me["maintained_exams"]), ("tester", "user", False, [])
        )
        self.assertEqual(client.get("/api/providers/").status_code, 200)

    def test_username_is_not_case_sensitive(self):
        client, token = self.csrf_client()
        response = client.post(
            "/api/auth/login/",
            {"username": "TESTER", "password": "secret-password"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)

    def test_login_with_wrong_password_is_rejected(self):
        client, token = self.csrf_client()
        self.assertEqual(self.sign_in(client, token, "wrong").status_code, 400)
        self.assertEqual(client.get("/api/auth/me/").status_code, 403)

    def test_login_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            "/api/auth/login/", {"username": "tester", "password": "secret-password"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    def test_logout_ends_the_session(self):
        client, token = self.csrf_client()
        self.sign_in(client, token)
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 204)
        self.assertEqual(client.get("/api/auth/me/").status_code, 403)

    def test_a_deleted_user_loses_access_immediately(self):
        client, token = self.csrf_client()
        self.sign_in(client, token)
        user_store.delete_user(user_store.find_user("tester").id)
        self.assertEqual(client.get("/api/auth/me/").status_code, 403)
