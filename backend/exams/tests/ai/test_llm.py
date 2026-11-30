import json
from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai import llm
from exams.tests.support import http_error, response

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ok"],
    "properties": {"ok": {"type": "boolean"}},
}


def answer(content, finish="stop", prompt=10, completion=5):
    return json.dumps(
        {
            "choices": [{"finish_reason": finish, "message": {"content": content}}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
        }
    ).encode()


@override_settings(
    FOUNDRY_ENDPOINT="https://foundry.example",
    FOUNDRY_API_KEY="k",
    FOUNDRY_PDF_DEPLOYMENT="pdf",
    FOUNDRY_CHAT_TOKENS_PER_MINUTE=10_000_000,
)
class ChatTests(SimpleTestCase):
    def chat(self, **kwargs):
        return llm.chat("system", [llm.text_part("hello"), llm.image_part(b"\xff\xd8\xff")], SCHEMA, **kwargs)

    def test_it_returns_the_parsed_answer_and_the_token_usage(self):
        with mock.patch("urllib.request.urlopen", return_value=response(answer('{"ok": true}'))) as call:
            parsed, usage = self.chat()
        self.assertEqual((parsed, usage.prompt, usage.completion), ({"ok": True}, 10, 5))
        request = call.call_args.args[0]
        self.assertIn("/deployments/pdf/chat/completions", request.full_url)
        body = json.loads(request.data)
        self.assertEqual(body["response_format"]["json_schema"]["strict"], True)
        self.assertTrue(body["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(request.get_header("Api-key"), "k")

    def test_a_throttled_or_failing_call_is_retried_with_the_servers_wait(self):
        outcomes = [http_error(429, "7"), http_error(503), response(answer('{"ok": false}'))]
        with (
            mock.patch("urllib.request.urlopen", side_effect=outcomes),
            mock.patch("time.sleep") as sleep,
            mock.patch("exams.ai.backoff.random.uniform", return_value=0),
        ):
            parsed, _ = self.chat()
        self.assertEqual(parsed, {"ok": False})
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [7, 4])

    def test_a_rejected_request_is_not_retried(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(400)) as call, self.assertRaises(llm.LlmError):
            self.chat()
        self.assertEqual(call.call_count, 1)

    def test_a_caller_can_ask_for_fewer_attempts_and_a_shorter_wait(self):
        with (
            mock.patch("urllib.request.urlopen", side_effect=[http_error(429, "40"), http_error(500)]) as call,
            mock.patch("time.sleep") as sleep,
            self.assertRaises(llm.LlmError),
        ):
            self.chat(attempts=2, timeout=10)
        self.assertEqual(call.call_count, 2)
        self.assertEqual([item.args[0] for item in sleep.call_args_list], [10])
        self.assertEqual(call.call_args.kwargs["timeout"], 10)

    def test_it_gives_up_after_the_attempts(self):
        with (
            mock.patch("urllib.request.urlopen", side_effect=http_error(500)) as call,
            mock.patch("time.sleep"),
            self.assertRaises(llm.LlmError),
        ):
            self.chat()
        self.assertEqual(call.call_count, llm.ATTEMPTS)

    def test_a_cut_off_or_unreadable_answer_is_an_error(self):
        for body in (answer('{"ok": tr', finish="length"), answer("not json"), b'{"choices": []}'):
            with mock.patch("urllib.request.urlopen", return_value=response(body)), self.assertRaises(llm.LlmError):
                self.chat()

    @override_settings(FOUNDRY_ENDPOINT="")
    def test_an_unconfigured_model_is_an_error(self):
        with self.assertRaises(llm.LlmError):
            self.chat()

    @override_settings(FOUNDRY_ENDPOINT="fake")
    def test_fake_mode_uses_the_handler(self):
        with mock.patch.object(llm, "FAKE_HANDLER", lambda system, parts, schema: {"ok": True}):
            self.assertEqual(self.chat()[0], {"ok": True})
        with self.assertRaises(llm.LlmError):
            self.chat()

    def test_worked_examples_are_sent_as_earlier_turns(self):
        shot = ([llm.text_part("example question")], {"ok": True})
        with mock.patch("urllib.request.urlopen", return_value=response(answer('{"ok": true}'))) as call:
            self.chat(shots=(shot,))
        messages = json.loads(call.call_args.args[0].data)["messages"]
        self.assertEqual([message["role"] for message in messages], ["developer", "user", "assistant", "user"])
        self.assertEqual(json.loads(messages[2]["content"]), {"ok": True})
        self.assertEqual(messages[1]["content"][0]["text"], "example question")

    def test_the_deployment_can_be_chosen_per_call(self):
        with mock.patch("urllib.request.urlopen", return_value=response(answer('{"ok": true}'))) as call:
            self.chat(deployment="cheap")
        self.assertIn("/deployments/cheap/", call.call_args.args[0].full_url)


class PacerTests(SimpleTestCase):
    def test_a_call_that_would_exceed_the_limit_waits_for_the_window(self):
        pacer = llm.Pacer(1000)
        pacer.acquire(800)
        clock = iter([100.0, 100.0, 100.0, 161.0, 161.0])
        with (
            mock.patch("time.monotonic", side_effect=lambda: next(clock)),
            mock.patch("time.sleep") as sleep,
            mock.patch("exams.ai.backoff.random.uniform", return_value=0),
        ):
            pacer.events[0] = (100.0, 800)
            pacer.acquire(500)
        self.assertTrue(sleep.called)
        self.assertEqual(len(pacer.events), 1)

    def test_a_single_call_larger_than_the_limit_still_goes_through_alone(self):
        pacer = llm.Pacer(100)
        pacer.acquire(5000)
        self.assertEqual(len(pacer.events), 1)
