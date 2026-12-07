from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai import auth, connection, endpoint, foundry, llm

GLOBAL = {
    "MODEL_PROVIDER": "openai",
    "FOUNDRY_ENDPOINT": "https://global.example/v1",
    "FOUNDRY_API_KEY": "key-global",
    "FOUNDRY_AUTH": "key",
    "FOUNDRY_PDF_DEPLOYMENT": "pdf-model",
    "FOUNDRY_ASSISTANT_DEPLOYMENT": "assistant-model",
    "FOUNDRY_EMBEDDINGS_DEPLOYMENT": "embedding-model",
}
OK = {
    "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
}


@override_settings(**GLOBAL, MODEL_OVERRIDES={})
class FallbackTests(SimpleTestCase):
    def test_a_use_without_settings_of_its_own_gets_the_global_server(self):
        for use in ("pdf", "assistant", "embeddings"):
            conn = connection.for_use(use)
            self.assertEqual(
                (conn.endpoint, conn.api_key, conn.provider), ("https://global.example/v1", "key-global", "openai")
            )

    def test_deployments_follow_the_use(self):
        self.assertEqual(
            [connection.deployment_for(use) for use in ("pdf", "assistant", "embeddings")],
            ["pdf-model", "assistant-model", "embedding-model"],
        )


@override_settings(
    **GLOBAL,
    MODEL_OVERRIDES={
        "assistant": {"endpoint": "https://other.example/", "api_key": "key-assistant"},
        "embeddings": {"endpoint": "https://emb.example", "api_key": "key-emb", "provider": "foundry"},
    },
)
class OverrideTests(SimpleTestCase):
    def test_only_what_is_set_is_replaced(self):
        pdf = connection.for_use("pdf")
        assistant = connection.for_use("assistant")
        self.assertEqual(pdf.endpoint, "https://global.example/v1")
        self.assertEqual(
            (assistant.endpoint, assistant.api_key, assistant.provider),
            ("https://other.example/", "key-assistant", "openai"),
        )

    def test_a_key_of_its_own_turns_off_the_running_identity(self):
        with override_settings(FOUNDRY_AUTH="entra"):
            self.assertEqual(connection.for_use("embeddings").auth, "key")
            self.assertEqual(connection.for_use("pdf").auth, "entra")

    def test_urls_and_headers_come_from_the_connection_of_the_use(self):
        assistant = connection.for_use("assistant")
        embeddings = connection.for_use("embeddings")
        self.assertEqual(endpoint.chat_url("m", assistant), "https://other.example/chat/completions")
        self.assertEqual(auth.headers(assistant)["Authorization"], "Bearer key-assistant")
        self.assertIn(
            "https://emb.example/openai/deployments/embedding-model/embeddings",
            endpoint.embeddings_url("embedding-model", embeddings),
        )
        self.assertEqual(auth.headers(embeddings)["api-key"], "key-emb")
        self.assertEqual(auth.headers()["Authorization"], "Bearer key-global")

    def test_chat_sends_each_use_to_its_own_server_and_model(self):
        with mock.patch.object(llm, "post", return_value=OK) as post, mock.patch.object(llm, "pacer"):
            llm.chat("s", [], {}, use="assistant")
            llm.chat("s", [], {})
        assistant_call, pdf_call = post.call_args_list
        self.assertEqual(
            (assistant_call.args[0], assistant_call.args[4].endpoint), ("assistant-model", "https://other.example/")
        )
        self.assertEqual((pdf_call.args[0], pdf_call.args[4].endpoint), ("pdf-model", "https://global.example/v1"))

    def test_embeddings_post_to_their_own_server(self):
        seen = []

        def fake_post_json(url, body, headers, *args, **kwargs):
            seen.append((url, headers))
            raise OSError("stop")

        with mock.patch("exams.ai.retry.post_json", side_effect=fake_post_json):
            with self.assertRaises(OSError):
                foundry.post_batch(["a"])
        self.assertTrue(seen[0][0].startswith("https://emb.example/openai/deployments/embedding-model/embeddings"))
        self.assertEqual(seen[0][1]["api-key"], "key-emb")

    def test_embeddings_are_enabled_by_their_own_endpoint(self):
        with override_settings(
            FOUNDRY_ENDPOINT="", MODEL_OVERRIDES={"embeddings": {"endpoint": "https://emb.example"}}
        ):
            self.assertTrue(foundry.is_enabled())
        with override_settings(FOUNDRY_ENDPOINT="", MODEL_OVERRIDES={}):
            self.assertFalse(foundry.is_enabled())
