import importlib
import os
from unittest import mock

from django.test import SimpleTestCase

import config.settings as project_settings


class TestRunIgnoresModelEnvTests(SimpleTestCase):
    def test_the_suite_ignores_a_model_server_from_the_environment(self):
        env = {
            "MODEL_ENDPOINT": "https://models.example",
            "MODEL_API_KEY": "secret",
            "MODEL_PDF_ENDPOINT": "https://pdf.example",
        }
        try:
            with mock.patch.dict(os.environ, env):
                reloaded = importlib.reload(project_settings)
            self.assertEqual(
                (reloaded.FOUNDRY_ENDPOINT, reloaded.FOUNDRY_API_KEY, reloaded.MODEL_OVERRIDES), ("", "", {})
            )
        finally:
            importlib.reload(project_settings)
