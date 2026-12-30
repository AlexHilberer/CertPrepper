import os
import re
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from config import system_config
from exams.ai.prompt_text import FOLDER, prompt
from exams.core import boilerplate
from exams.imports.pdf import areas as pdf_areas
from exams.imports.pdf import build as pdf_build
from exams.imports.pdf import extract as pdf_extract
from exams.imports.pdf import prepare as pdf_prepare
from exams.imports.pdf import schemas as pdf_prompts
from exams.questions import model_shapes

BACKEND = Path(system_config.__file__).resolve().parent.parent
USED = re.compile(r'setting\(\s*"(\w+)",\s*"(\w+)"\s*\)')


def keys_used_in_code():
    found = set()
    for path in (
        list((BACKEND / "exams").rglob("*.py"))
        + list((BACKEND / "mcp_server").rglob("*.py"))
        + [BACKEND / "config" / "settings.py"]
    ):
        if "tests" in path.parts:
            continue
        found |= set(USED.findall(path.read_text(encoding="utf-8")))
    return found


class SystemConfigTests(SimpleTestCase):
    def test_every_key_in_the_file_is_used_and_every_key_the_code_asks_for_exists(self):
        in_file = {(section, key) for section, values in system_config.load().items() for key in values}
        used = keys_used_in_code()
        self.assertEqual(sorted(used - in_file), [], "keys the code asks for but system.toml lacks")
        self.assertEqual(sorted(in_file - used), [], "keys in system.toml that nothing reads")

    def test_a_value_can_be_overridden_by_the_environment_with_the_type_of_the_file(self):
        self.assertEqual(system_config.setting("pdf", "window_pages"), pdf_prepare.WINDOW_PAGES)
        with mock.patch.dict(
            os.environ, {"CERTPREPPER_PDF_WINDOW_PAGES": "9", "CERTPREPPER_SIMILARITY_THRESHOLD": "0.9"}
        ):
            self.assertEqual(system_config.setting("pdf", "window_pages"), 9)
            self.assertEqual(system_config.setting("similarity", "threshold"), 0.9)

    def test_a_bad_override_and_an_unknown_key_say_what_is_wrong(self):
        with (
            mock.patch.dict(os.environ, {"CERTPREPPER_PDF_WINDOW_PAGES": "many"}),
            self.assertRaisesRegex(ValueError, "CERTPREPPER_PDF_WINDOW_PAGES"),
        ):
            system_config.setting("pdf", "window_pages")
        with self.assertRaisesRegex(KeyError, "no \\[pdf\\] nope"):
            system_config.setting("pdf", "nope")

    def test_the_documented_defaults_are_the_ones_in_force(self):
        self.assertEqual((pdf_prepare.WINDOW_PAGES, pdf_prepare.WINDOW_OVERLAP, pdf_prepare.MAX_PAGES), (7, 2, 1200))
        self.assertEqual(
            (system_config.setting("similarity", "threshold"), system_config.setting("similarity", "strong_threshold")),
            (0.85, 0.93),
        )


class PromptFileTests(SimpleTestCase):
    NAMES = (
        "extract_system",
        "extract_examples",
        "convert_system",
        "convert_rescue_note",
        "area_sort_system",
        "completeness_system",
        "panel_rescue_system",
        "answer_lookup_system",
        "question_helper_rules",
        "image_text_system",
    )

    def test_every_prompt_is_a_file_with_text(self):
        for name in self.NAMES:
            self.assertGreater(len(prompt(name)), 100, name)
        self.assertEqual(sorted(path.stem for path in FOLDER.glob("*.md")), sorted(self.NAMES))

    def test_the_pipeline_uses_the_file_texts_and_keeps_the_untrusted_data_rule(self):
        self.assertEqual(pdf_prompts.EXTRACT_SYSTEM, prompt("extract_system"))
        self.assertEqual(model_shapes.CONVERT_SYSTEM, prompt("convert_system"))
        self.assertEqual(pdf_prompts.ANSWER_SYSTEM, prompt("answer_lookup_system"))
        self.assertIn("untrusted", prompt("image_text_system").lower())
        self.assertTrue(
            pdf_extract.SYSTEM.startswith(prompt("extract_system")) and prompt("extract_examples") in pdf_extract.SYSTEM
        )
        self.assertIn(prompt("convert_rescue_note"), pdf_build.RESCUE_NOTE)
        self.assertEqual(pdf_areas.SYSTEM, prompt("area_sort_system"))
        for name in ("extract_system", "convert_system", "area_sort_system"):
            self.assertIn("untrusted", prompt(name).lower(), name)

    def test_the_known_exam_practice_text_comes_from_its_data_file(self):
        self.assertIn("This question is part of a series", boilerplate.KNOWN_TEXT)
        self.assertGreater(len(boilerplate.KNOWN_SENTENCES), 5)
