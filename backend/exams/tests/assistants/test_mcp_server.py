import base64
import hashlib
import json
import re
import secrets
import time
import unittest
from unittest import mock

from django.contrib.auth.hashers import make_password

from exams.store import progress as progress_store
from exams.store import users as user_store
from exams.tests.support import StorageTestCase

try:
    from starlette.testclient import TestClient

    from exams.store import mcp_vault as vault
    from mcp_server import provider as provider_module
    from mcp_server.app import build_app
except ImportError:  # the MCP packages are only installed where the server runs
    TestClient = None

URL = "https://mcp.test"
REDIRECT = "https://app.example/cb"
PAYLOAD = {
    "choices": [{"label": "A", "text": "Blob storage"}, {"label": "B", "text": "Queue storage"}],
    "answers": ["A"],
}


@unittest.skipIf(TestClient is None, "needs the mcp package (backend/requirements-mcp.txt)")
class McpServerTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("az-1", code="AZ-1", areas=["Storage"])
        self.add_question(
            "az-1",
            1,
            type="multiple_choice",
            payload=PAYLOAD,
            stem="Which service stores blobs?",
            explanation="Blob storage stores blobs.",
            area_id=1,
            status="Verified",
        )
        self.ann = self.make_user("ann", email="ann@example.com", password_hash=make_password("pw"))
        self.bob = self.make_user("bob", email="bob@example.com", password_hash=make_password("pw"))
        self.client = TestClient(build_app(URL, "local"), base_url=URL, follow_redirects=False)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    # --- the OAuth steps, one by one, so a test can break exactly one of them -------------------

    def register(self, redirect=REDIRECT, name="Test App"):
        return self.client.post(
            "/register",
            json={
                "redirect_uris": [redirect],
                "client_name": name,
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "scope": "practice",
            },
        )

    def pkce(self):
        verifier = secrets.token_urlsafe(40)
        return verifier, base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()

    def authorize(self, client_id, challenge, **changes):
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "xyz",
            "scope": "practice",
            "resource": f"{URL}/mcp",
            **changes,
        }
        return self.client.get("/authorize", params=params)

    def sign_in(self, state, username="ann", password="pw"):
        return self.client.post("/oauth/login/local", data={"state": state, "username": username, "password": password})

    def decide(self, page, decision="allow", cookie=True):
        token = re.search(r'name=consent value="([^"]+)"', page.text).group(1)
        if not cookie:
            self.client.cookies.clear()
        nonce = re.search(r"consent_nonce=([^;]+)", page.headers["set-cookie"]).group(1) if cookie else ""
        return self.client.post(
            "/oauth/consent",
            data={"consent": token, "decision": decision},
            cookies={"consent_nonce": nonce} if cookie else {},
        )

    def exchange(self, client_id, code, verifier, **changes):
        return self.client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT,
                "client_id": client_id,
                "code_verifier": verifier,
                **changes,
            },
        )

    def connect(self, username="ann"):
        """The whole flow for one person; returns (client id, token response JSON)."""
        client_id = self.register().json()["client_id"]
        verifier, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        code = re.search(r"code=([^&]+)", self.decide(self.sign_in(state, username)).headers["location"]).group(1)
        return client_id, self.exchange(client_id, code, verifier).json()

    def rpc(self, method, params=None, token=None, call_id=1):
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": "2025-06-18",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.client.post(
            "/mcp", headers=headers, json={"jsonrpc": "2.0", "id": call_id, "method": method, "params": params or {}}
        )

    def call(self, token, name, **arguments):
        return self.rpc("tools/call", {"name": name, "arguments": arguments}, token)

    def shown(self, response):
        return json.loads(response.json()["result"]["content"][0]["text"])

    # --- nobody gets in without being allowed -------------------------------------------------------

    def test_every_request_without_a_valid_token_is_refused_even_the_handshake(self):
        for token in (None, "", "garbage", "a" * 64):
            for method in ("initialize", "tools/list", "tools/call"):
                response = self.rpc(method, {"name": "list_exams", "arguments": {}}, token)
                self.assertEqual(response.status_code, 401, (method, token))
                self.assertIn("resource_metadata", response.headers["www-authenticate"])

    def test_the_flow_ends_with_working_tools_for_exactly_that_person(self):
        _, tokens = self.connect()
        self.assertEqual(
            self.rpc(
                "initialize",
                {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
                tokens["access_token"],
            ).status_code,
            200,
        )
        tools = [
            tool["name"] for tool in self.rpc("tools/list", token=tokens["access_token"]).json()["result"]["tools"]
        ]
        self.assertEqual(tools, ["list_exams", "get_exam", "next_question", "repeat_question", "check_answer"])
        question = self.shown(self.call(tokens["access_token"], "next_question", exam="AZ-1"))
        self.assertEqual(
            (question["prompt"], question["answer_kind"]), ("Which service stores blobs?", "multiple_choice_single")
        )
        self.assertNotIn("Blob storage stores blobs", json.dumps(question))
        result = self.shown(
            self.call(tokens["access_token"], "check_answer", question_token=question["question_token"], answer=["A"])
        )
        self.assertEqual(
            (result["all_correct"], result["explanation"], result["progress_saved"]),
            (True, "Blob storage stores blobs.", True),
        )
        self.assertEqual(progress_store.get_progress(self.ann.id, "az-1").results["1"], [1, 1])
        self.assertEqual(progress_store.get_progress(self.bob.id, "az-1").results, {})

    def test_a_wrong_password_gets_no_consent_page_and_no_code(self):
        client_id = self.register().json()["client_id"]
        _, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        response = self.sign_in(state, password="wrong")
        self.assertIn("do not match", response.text)
        self.assertNotIn("consent_nonce", response.headers.get("set-cookie", ""))
        self.assertEqual(self.sign_in(state, username="nobody").status_code, 200)

    def test_without_the_persons_yes_no_code_is_issued(self):
        client_id = self.register().json()["client_id"]
        _, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        denied = self.decide(self.sign_in(state), "deny")
        self.assertEqual(denied.status_code, 302)
        self.assertIn("error=access_denied", denied.headers["location"])
        self.assertNotIn("code=", denied.headers["location"])

    def test_the_consent_form_cannot_be_posted_from_another_browser_or_twice(self):
        client_id = self.register().json()["client_id"]
        _, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        page = self.sign_in(state)
        self.assertEqual(self.decide(page, cookie=False).status_code, 400)
        page = self.sign_in(self.authorize(client_id, challenge).headers["location"].split("state=")[1])
        self.assertEqual(self.decide(page).status_code, 302)
        self.assertEqual(self.decide(page).status_code, 400)

    def test_the_consent_page_names_the_app_and_where_it_goes(self):
        client_id = self.register(name="Evil <script>").json()["client_id"]
        _, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        page = self.sign_in(state).text
        self.assertIn("<code>app.example</code>", page)
        self.assertIn("Evil &lt;script&gt;", page)
        self.assertNotIn("<script>", page)

    def test_a_code_works_once_and_only_with_its_own_pkce_verifier(self):
        client_id = self.register().json()["client_id"]
        verifier, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        code = re.search(r"code=([^&]+)", self.decide(self.sign_in(state)).headers["location"]).group(1)
        self.assertEqual(self.exchange(client_id, code, "wrong-verifier-" + verifier).status_code, 400)
        self.assertEqual(self.exchange(client_id, code, verifier).status_code, 200)
        self.assertEqual(self.exchange(client_id, code, verifier).status_code, 400)

    def test_a_code_cannot_be_used_by_another_app(self):
        client_id = self.register().json()["client_id"]
        other = self.register(name="Other").json()["client_id"]
        verifier, challenge = self.pkce()
        state = self.authorize(client_id, challenge).headers["location"].split("state=")[1]
        code = re.search(r"code=([^&]+)", self.decide(self.sign_in(state)).headers["location"]).group(1)
        self.assertEqual(self.exchange(other, code, verifier).status_code, 400)

    def test_authorising_needs_pkce_the_right_scope_and_this_server_as_resource(self):
        client_id = self.register().json()["client_id"]
        _, challenge = self.pkce()
        self.assertIn("error", self.authorize(client_id, challenge, scope="admin").headers["location"])
        self.assertIn(
            "error", self.authorize(client_id, challenge, resource="https://elsewhere.example/mcp").headers["location"]
        )
        self.assertEqual(
            self.client.get(
                "/authorize", params={"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT}
            ).status_code,
            302,
        )
        self.assertNotIn(
            "/oauth/login",
            self.client.get(
                "/authorize", params={"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT}
            ).headers["location"],
        )
        self.assertEqual(
            self.client.get(
                "/authorize",
                params={
                    "response_type": "code",
                    "client_id": "unknown",
                    "redirect_uri": REDIRECT,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                "/authorize",
                params={
                    "response_type": "code",
                    "client_id": client_id,
                    "redirect_uri": "https://evil.example/cb",
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                },
            ).status_code,
            400,
        )

    def test_registration_refuses_plain_http_redirects_and_stops_at_the_limit(self):
        self.assertEqual(self.register("http://app.example/cb").status_code, 400)
        self.assertEqual(self.register("http://localhost:8765/cb").status_code, 201)
        with mock.patch.object(provider_module, "MAX_CLIENTS", 1):
            self.assertEqual(self.register().status_code, 400)

    def test_refreshing_rotates_the_tokens_and_a_used_refresh_token_is_dead(self):
        client_id, tokens = self.connect()
        refreshed = self.client.post(
            "/token",
            data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id},
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(refreshed.json()["access_token"], tokens["access_token"])
        again = self.client.post(
            "/token",
            data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id},
        )
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.call(refreshed.json()["access_token"], "list_exams").status_code, 200)

    def test_a_revoked_expired_or_misbound_token_stops_working(self):
        client_id, tokens = self.connect()
        token = tokens["access_token"]
        self.assertEqual(self.call(token, "list_exams").status_code, 200)
        now = time.time()
        with mock.patch.object(vault.time, "time", lambda: now + provider_module.ACCESS_SECONDS + 5):
            self.assertEqual(self.call(token, "list_exams").status_code, 401)
        revoked = self.client.post("/revoke", data={"token": token, "client_id": client_id, "client_secret": ""})
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertEqual(self.call(token, "list_exams").status_code, 401)
        elsewhere = secrets.token_urlsafe(32)
        vault.put(
            vault.TOKENS,
            vault.digest(elsewhere),
            {
                "kind": "access",
                "client_id": client_id,
                "user": self.ann.id,
                "scopes": ["practice"],
                "resource": "https://elsewhere.example/mcp",
            },
            600,
            user=self.ann.id,
        )
        self.assertEqual(self.call(elsewhere, "list_exams").status_code, 401)
        wrong_scope = secrets.token_urlsafe(32)
        vault.put(
            vault.TOKENS,
            vault.digest(wrong_scope),
            {
                "kind": "access",
                "client_id": client_id,
                "user": self.ann.id,
                "scopes": ["admin"],
                "resource": f"{URL}/mcp",
            },
            600,
            user=self.ann.id,
        )
        self.assertEqual(self.call(wrong_scope, "list_exams").status_code, 403)

    def test_revoking_either_token_ends_the_whole_connection(self):
        for kind in ("access_token", "refresh_token"):
            client_id, tokens = self.connect()
            self.client.post("/revoke", data={"token": tokens[kind], "client_id": client_id, "client_secret": ""})
            self.assertEqual(self.call(tokens["access_token"], "list_exams").status_code, 401)
            refreshed = self.client.post(
                "/token",
                data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id},
            )
            self.assertEqual(refreshed.status_code, 400)

    def test_an_app_that_never_signed_anyone_in_is_forgotten_but_a_connected_one_stays(self):
        idle = self.register().json()["client_id"]
        connected, _ = self.connect()
        later = time.time() + provider_module.UNUSED_CLIENT_SECONDS + 5
        with mock.patch.object(vault.time, "time", lambda: later):
            self.assertIsNone(vault.fetch(vault.CLIENTS, idle))
            self.assertIsNotNone(vault.fetch(vault.CLIENTS, connected))

    def test_a_refresh_token_is_not_an_access_token(self):
        _, tokens = self.connect()
        self.assertEqual(self.call(tokens["refresh_token"], "list_exams").status_code, 401)

    def test_a_person_who_no_longer_exists_is_locked_out_at_once(self):
        _, tokens = self.connect()
        user_store.delete_user(self.ann.id)
        result = self.call(tokens["access_token"], "list_exams").json()["result"]
        self.assertTrue(result["isError"])
        self.assertIn("no longer valid", result["content"][0]["text"])

    def test_a_question_token_cannot_be_used_by_another_person(self):
        _, ann = self.connect("ann")
        _, bob = self.connect("bob")
        question = self.shown(self.call(ann["access_token"], "next_question", exam="AZ-1"))
        result = self.call(
            bob["access_token"], "check_answer", question_token=question["question_token"], answer=["A"]
        ).json()["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(progress_store.get_progress(self.bob.id, "az-1").results, {})

    def test_a_request_for_another_host_is_refused(self):
        _, tokens = self.connect()
        response = self.client.post(
            "/mcp",
            headers={
                "Host": "evil.example",
                "Authorization": f"Bearer {tokens['access_token']}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        self.assertIn(response.status_code, (400, 403, 421))

    def test_only_people_with_a_certprepper_account_can_be_found_by_address(self):
        from mcp_server.login import find_person

        self.assertEqual(find_person("ANN@example.com").id, self.ann.id)
        self.assertEqual(find_person("ann").id, self.ann.id)
        for address in ("stranger@example.com", "", None, "  "):
            self.assertIsNone(find_person(address))

    def test_the_health_check_is_public_and_shows_nothing_else(self):
        response = self.client.get("/health")
        self.assertEqual((response.status_code, response.json()), (200, {"status": "ok"}))

    def test_oauth_records_are_kept_only_as_hashes(self):
        _, tokens = self.connect()
        from exams.store.clients import table

        stored = json.dumps([dict(row) for row in table(vault.TOKENS).query()], default=str)
        self.assertNotIn(tokens["access_token"], stored)
        self.assertNotIn(tokens["refresh_token"], stored)


@unittest.skipIf(TestClient is None, "needs the mcp package (backend/requirements-mcp.txt)")
class ConnectedAssistantsApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.bob = self.make_user("ann"), self.make_user("bob")
        self.client_info = {"client_name": "Voice App"}
        vault.put(vault.CLIENTS, "app1", {"client": self.client_info})
        for user in (self.ann, self.bob):
            for kind in ("access", "refresh"):
                vault.put(
                    vault.TOKENS,
                    vault.digest(f"{user.id}{kind}"),
                    {"kind": kind, "client_id": "app1", "user": user.id, "created_at": 100.0},
                    600,
                    user=user.id,
                    kind=kind,
                    client="app1",
                )

    def test_a_person_sees_only_their_own_connections_and_the_address(self):
        self.login(self.ann)
        with self.settings(MCP_PUBLIC_URL="https://mcp.example"):
            body = self.client.get("/api/auth/assistants/").json()
        self.assertEqual(
            body,
            {
                "url": "https://mcp.example/mcp",
                "connections": [{"id": "app1", "name": "Voice App", "connected_at": 100.0}],
            },
        )
        with self.settings(MCP_PUBLIC_URL=""):
            self.assertEqual(self.client.get("/api/auth/assistants/").json()["url"], "")

    def test_expired_tokens_are_not_connections_and_one_app_is_listed_once(self):
        vault.put(
            vault.TOKENS,
            vault.digest("old"),
            {"kind": "refresh", "client_id": "app1", "user": self.ann.id, "created_at": 50.0},
            600,
            user=self.ann.id,
            kind="refresh",
            client="app1",
        )
        vault.put(
            vault.TOKENS,
            vault.digest("gone"),
            {"kind": "refresh", "client_id": "app1", "user": self.ann.id, "created_at": 999.0},
            -5,
            user=self.ann.id,
            kind="refresh",
            client="app1",
        )
        self.login(self.ann)
        connections = self.client.get("/api/auth/assistants/").json()["connections"]
        self.assertEqual([(item["id"], item["connected_at"]) for item in connections], [("app1", 100.0)])

    def test_disconnecting_removes_only_that_persons_tokens(self):
        self.login(self.ann)
        self.assertEqual(self.client.delete("/api/auth/assistants/app1/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/assistants/").json()["connections"], [])
        self.assertIsNone(vault.fetch(vault.TOKENS, vault.digest(f"{self.ann.id}access")))
        self.assertIsNotNone(vault.fetch(vault.TOKENS, vault.digest(f"{self.bob.id}access")))
        self.assertEqual(self.client.delete("/api/auth/assistants/app1/").status_code, 404)
