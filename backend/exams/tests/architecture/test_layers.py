"""The backend's areas depend on each other in one direction only; this fails when an import goes upwards."""

import ast
from pathlib import Path

from django.test import SimpleTestCase

EXAMS = Path(__file__).resolve().parents[2]
BACKEND = EXAMS.parent

# A package may import only from a package with a lower number (or from itself).
LAYERS = {
    "core": 0,
    "store": 1,
    "ai": 2,
    "accounts": 2,
    "catalog": 3,
    "questions": 4,
    "study": 5,
    "imports": 5,
    "exports": 5,
    "admin_api": 5,
    "assistants": 6,
    "media": 7,
}
TOOLING = {"management", "backup", "peersync", "tests", "urls", "apps", "build_info", "models", "__init__", "README"}


def modules():
    for path in sorted(EXAMS.rglob("*.py")):
        relative = path.relative_to(EXAMS).parts
        if relative[0] in LAYERS:
            yield relative[0], path


def imported_packages(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                yield "relative", node.lineno
            elif node.module and node.module.split(".")[0] == "exams" and len(node.module.split(".")) > 1:
                yield node.module.split(".")[1], node.lineno
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "exams" and len(parts) > 1:
                    yield parts[1], node.lineno


class LayerTests(SimpleTestCase):
    def test_every_top_level_module_and_package_has_an_area(self):
        stray = sorted(
            entry.name
            for entry in EXAMS.iterdir()
            if not entry.name.startswith(".")
            and entry.name != "__pycache__"
            and (entry.stem if entry.is_file() else entry.name) not in set(LAYERS) | TOOLING
        )
        self.assertEqual(stray, [], "put it into one of the area packages")

    def test_no_area_imports_from_an_area_above_it(self):
        wrong = []
        for package, path in modules():
            for target, line in imported_packages(path):
                if target == "relative":
                    wrong.append(f"{path.relative_to(EXAMS)}:{line} uses a relative import; use exams.<area>.<module>")
                elif target in LAYERS and target != package and LAYERS[target] >= LAYERS[package]:
                    wrong.append(
                        f"{path.relative_to(EXAMS)}:{line} ({package}) imports {target}, which is not below it"
                    )
        self.assertEqual(wrong, [])

    def test_the_data_layer_and_the_shared_core_know_nothing_of_the_rest(self):
        for package in ("core", "store"):
            for _, path in (item for item in modules() if item[0] == package):
                self.assertFalse(
                    [t for t, _ in imported_packages(path) if t in LAYERS and LAYERS[t] > LAYERS[package]],
                    str(path.relative_to(EXAMS)),
                )

    def test_the_separate_mcp_server_only_reaches_the_data_layer_and_the_assistant_logic(self):
        allowed = {"core", "store", "ai", "accounts", "assistants", "study", "questions", "catalog"}
        wrong = []
        for path in sorted((BACKEND / "mcp_server").rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("exams."):
                    area = node.module.split(".")[1]
                    if area not in allowed:
                        wrong.append(f"{path.name}:{node.lineno} imports {node.module}")
        self.assertEqual(wrong, [])
