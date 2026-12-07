from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai import llm
from exams.assistants.question_helper import turn as helper_turn
from exams.assistants.voice import turn as voice_turn
from exams.imports.pdf import answers, build, extract


@override_settings(FOUNDRY_PDF_DEPLOYMENT="terra", FOUNDRY_ASSISTANT_DEPLOYMENT="luna")
class DeploymentChoiceTests(SimpleTestCase):
    def test_default_chat_deployment_is_the_pdf_one(self):
        with override_settings(FOUNDRY_ENDPOINT="https://x"), mock.patch.object(llm, "post") as post:
            post.return_value = {
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            }
            with mock.patch.object(llm, "pacer"):
                llm.chat("s", [], {})
        self.assertEqual(post.call_args.args[0], "terra")

    def test_call_sites_use_their_model(self):
        sources = {
            extract: "pdf",
            build: "pdf",
            answers: "assistant",
            helper_turn: "assistant",
            voice_turn: "assistant",
        }
        for module, use in sources.items():
            text = open(module.__file__).read()
            self.assertIn(f'use="{use}"', text, module.__name__)
            self.assertNotIn("FOUNDRY_CHAT_DEPLOYMENT", text)
