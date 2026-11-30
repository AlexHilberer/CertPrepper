import json
import urllib.error
from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai.foundry import EmbeddingUnavailable, embed_texts
from exams.tests.support import http_error, response


def answer(count, offset=0, shuffle=False):
    data = [{"index": index, "embedding": [float(offset + index), 1.0]} for index in range(count)]
    return json.dumps({"data": data[::-1] if shuffle else data}).encode()


@override_settings(
    FOUNDRY_ENDPOINT="https://foundry.example.com/",
    FOUNDRY_API_KEY="secret",
    FOUNDRY_EMBEDDINGS_DEPLOYMENT="embeddings",
)
class FoundryClientTests(SimpleTestCase):
    def call(self, texts, *outcomes):
        with (
            mock.patch("urllib.request.urlopen", side_effect=list(outcomes)) as opened,
            mock.patch("time.sleep") as slept,
            mock.patch("exams.ai.backoff.random.uniform", return_value=0),
        ):
            try:
                result = embed_texts(texts)
            except EmbeddingUnavailable as error:
                result = error
        return result, opened, slept

    def test_url_headers_and_body(self):
        result, opened, _ = self.call(["a", "b"], response(answer(2)))
        request = opened.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://foundry.example.com/openai/deployments/embeddings/embeddings?api-version=2024-10-21",
        )
        self.assertEqual(request.get_header("Api-key"), "secret")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data), {"input": ["a", "b"]})
        self.assertEqual(opened.call_args.kwargs["timeout"], 10)
        self.assertEqual(result, [[0.0, 1.0], [1.0, 1.0]])

    def test_results_are_ordered_by_index(self):
        result, _, _ = self.call(["a", "b"], response(answer(2, shuffle=True)))
        self.assertEqual(result[0], [0.0, 1.0])

    def test_inputs_go_out_in_batches_of_64(self):
        result, opened, _ = self.call(["t"] * 130, response(answer(64)), response(answer(64)), response(answer(2)))
        self.assertEqual([len(json.loads(call.args[0].data)["input"]) for call in opened.call_args_list], [64, 64, 2])
        self.assertEqual(len(result), 130)

    def test_a_429_is_retried_after_the_wait_it_asks_for(self):
        result, opened, slept = self.call(["a"], http_error(429, "3"), response(answer(1)))
        self.assertEqual((opened.call_count, result), (2, [[0.0, 1.0]]))
        slept.assert_called_once_with(3.0)

    def test_the_wait_is_capped(self):
        _, _, slept = self.call(["a"], http_error(503, "600"), response(answer(1)))
        slept.assert_called_once_with(20)

    def test_server_errors_and_connection_errors_give_up_after_three_attempts(self):
        result, opened, _ = self.call(["a"], http_error(500), urllib.error.URLError("down"), TimeoutError())
        self.assertIsInstance(result, EmbeddingUnavailable)
        self.assertEqual(opened.call_count, 3)

    def test_a_client_error_is_not_retried(self):
        result, opened, _ = self.call(["a"], http_error(401))
        self.assertIsInstance(result, EmbeddingUnavailable)
        self.assertEqual(opened.call_count, 1)

    def test_malformed_answers_raise(self):
        for payload in (b"{}", b"not json", json.dumps({"data": [{"index": 0}]}).encode(), answer(2)):
            result, _, _ = self.call(["a"], response(payload))
            self.assertIsInstance(result, EmbeddingUnavailable, payload)

    def test_the_fake_embedder_is_deterministic_and_normalised(self):
        with override_settings(FOUNDRY_ENDPOINT="fake"):
            first, second = embed_texts(["hello world"])[0], embed_texts(["hello world"])[0]
        self.assertEqual((first, len(first)), (second, 256))
        self.assertAlmostEqual(sum(value * value for value in first), 1.0)
