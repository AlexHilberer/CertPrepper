import asyncio
import importlib.util
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

AGENTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = [
    "agent_framework",
    "agent_framework.openai",
    "azure",
    "azure.identity",
    "common",
    "common.host",
    "django",
    "django.conf",
    "exams",
    "exams.ai",
    "exams.ai.budget",
    "exams.ai.connection",
    "exams.questions",
    "exams.questions.verification",
    "exams.store",
    "exams.store.catalog",
    "exams.store.questions",
    "opentelemetry",
    "opentelemetry.trace",
    "pydantic",
]


class VerifyBudgetTests(unittest.TestCase):
    def setUp(self):
        modules = {name: mock.MagicMock() for name in NAMES}
        modules["pydantic"].BaseModel = object
        modules["exams.ai"].budget = modules["exams.ai.budget"]
        modules["exams.ai"].connection = modules["exams.ai.connection"]
        modules["exams.ai.budget"].MARKER = "Budget exceeded for cost control"
        modules["exams.ai.budget"].CAUSE = "budget_exceeded"
        modules["exams.questions"].verification = modules["exams.questions.verification"]
        modules["exams.store"].questions = modules["exams.store.questions"]
        modules["exams.store"].catalog = modules["exams.store.catalog"]
        modules["exams.store.questions"].get_question.return_value = SimpleNamespace()
        modules["exams.questions.verification"].pictures.return_value = []
        modules["exams.questions.verification"].save_result.side_effect = lambda q, raw, *a: SimpleNamespace(
            verdict=raw["verdict"]
        )
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.verification = modules["exams.questions.verification"]
        spec = importlib.util.spec_from_file_location("verify_main", os.path.join(AGENTS, "verify_agent", "main.py"))
        self.main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.main)

    def agent(self, error):
        return SimpleNamespace(run=mock.AsyncMock(side_effect=error))

    def test_budget_block_is_stored_with_the_reset_hint(self):
        exam = SimpleNamespace(slug="az-900")
        agent = self.agent(RuntimeError("Error code: 429 - Budget exceeded for cost control"))
        self.assertEqual(asyncio.run(self.main.check_one(agent, exam, 1, "run", "m")), "budget")
        raw = self.verification.save_result.call_args.args[1]
        self.assertEqual(raw, {"verdict": "failed", "explanation": self.main.BUDGET_EXPLANATION})

    def test_other_errors_stay_failed(self):
        exam = SimpleNamespace(slug="az-900")
        agent = self.agent(RuntimeError("boom"))
        self.assertEqual(asyncio.run(self.main.check_one(agent, exam, 1, "run", "m")), "failed")

    def test_model_client_follows_the_provider(self):
        conn = self.main.connection
        conn.for_use.return_value = SimpleNamespace(provider="openai", endpoint="https://api.example/v1", api_key="k")
        self.main.model_client("gpt-x")
        self.main.OpenAIChatCompletionClient.assert_called_once_with(
            model="gpt-x", base_url="https://api.example/v1", api_key="k"
        )
        conn.for_use.return_value = SimpleNamespace(provider="foundry", endpoint="https://account.example", api_key="")
        self.main.model_client("pdf")
        self.assertEqual(self.main.OpenAIChatClient.call_args.kwargs["azure_endpoint"], "https://account.example")

    def test_batch_stops_after_the_budget_block(self):
        self.main.catalog.get_exam.return_value = SimpleNamespace(slug="az-900")
        self.main.PARALLEL = 1
        self.main.check_one = mock.AsyncMock(side_effect=["budget", "ok", "ok"])
        self.main.MCPStreamableHTTPTool = lambda **kw: mock.MagicMock(
            __aenter__=mock.AsyncMock(), __aexit__=mock.AsyncMock(return_value=False)
        )
        counts = asyncio.run(self.main.check_exam(SimpleNamespace(exam="az-900", numbers=[1, 2, 3])))
        self.assertEqual(counts, {"budget": 1, "pending": 2})


if __name__ == "__main__":
    unittest.main()
