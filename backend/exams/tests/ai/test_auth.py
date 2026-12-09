from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai import auth, foundry, llm


def token():
    return "tok"


class FoundryAuthTests(SimpleTestCase):
    @override_settings(FOUNDRY_AUTH="key", FOUNDRY_API_KEY="secret")
    def test_the_key_goes_in_the_api_key_header(self):
        self.assertEqual(auth.headers(), {"api-key": "secret", "Content-Type": "application/json"})

    @override_settings(FOUNDRY_AUTH="token", FOUNDRY_API_KEY="", MODEL_TOKEN_PROVIDER="exams.tests.ai.test_auth.token")
    def test_with_a_token_provider_its_bearer_token_is_sent(self):
        self.assertEqual(auth.headers(), {"Authorization": "Bearer tok", "Content-Type": "application/json"})
        self.assertTrue(auth.is_configured())

    @override_settings(FOUNDRY_AUTH="token", FOUNDRY_ENDPOINT="https://x.example", FOUNDRY_API_KEY="")
    def test_the_model_and_embedding_clients_use_the_shared_headers(self):
        seen = []

        def fake_open(request, timeout):
            seen.append(request.headers)
            raise OSError("stop")

        with (
            mock.patch.object(
                auth, "headers", return_value={"Authorization": "Bearer t", "Content-Type": "application/json"}
            ),
            mock.patch("urllib.request.urlopen", side_effect=fake_open),
        ):
            with self.assertRaises(llm.LlmError):
                llm.post("d", {}, attempts=1)
            with self.assertRaises(foundry.EmbeddingUnavailable):
                foundry.post_batch(["a"])
        self.assertTrue(all(h.get("Authorization") == "Bearer t" for h in seen))

    @override_settings(FOUNDRY_AUTH="token", FOUNDRY_ENDPOINT="https://x.example", FOUNDRY_API_KEY="")
    def test_the_models_count_as_ready_with_a_token_provider_and_no_key(self):
        from exams.ai import image_text

        self.assertTrue(image_text.model_is_ready())
