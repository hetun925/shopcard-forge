"""AST dependency-isolation and frozen public signature tests for src/checker."""

from __future__ import annotations

import ast
import inspect
import sys
import unittest
from pathlib import Path

from src.checker import api

ROOT = Path(__file__).resolve().parents[2]
CHECKER_DIR = ROOT / "src" / "checker"

_FORBIDDEN_PREFIXES = ("PIL", "src.rules", "src.renderer", "src.viewer", "rules", "renderer", "viewer")
_FORBIDDEN_SIBLINGS = {"rules", "renderer", "viewer"}


def _module_is_forbidden(module: str) -> bool:
    if any(module == bad or module.startswith(bad + ".") for bad in _FORBIDDEN_PREFIXES):
        return True
    parts = module.split(".")
    if parts and parts[0] == "src" and len(parts) > 1 and parts[1] in _FORBIDDEN_SIBLINGS:
        return True
    return False


class CheckerIsolationTests(unittest.TestCase):
    def test_source_files_exist(self) -> None:
        files = sorted(CHECKER_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(files), 1)
        self.assertIn(CHECKER_DIR / "api.py", files)

    def test_ast_imports_are_stdlib_or_contracts_only(self) -> None:
        for path in sorted(CHECKER_DIR.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            _module_is_forbidden(alias.name),
                            f"Forbidden import {alias.name} in {path.name}",
                        )
                        top = alias.name.split(".")[0]
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "src",
                            f"Non-stdlib top-level import {alias.name} in {path.name}",
                        )
                        if top == "src":
                            self.assertFalse(
                                _module_is_forbidden(alias.name),
                                f"Non-contract src import {alias.name} in {path.name}",
                            )
                            parts = alias.name.split(".")
                            if len(parts) > 1:
                                self.assertIn(parts[1], ("contracts", "checker"))
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        continue
                    mod = node.module or ""
                    self.assertFalse(
                        _module_is_forbidden(mod),
                        f"Forbidden from-import {mod} in {path.name}",
                    )
                    if mod:
                        top = mod.split(".")[0]
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "src",
                            f"Non-stdlib import root {top} in {path.name}",
                        )
                    if mod == "src":
                        for alias in node.names:
                            self.assertNotIn(alias.name, _FORBIDDEN_SIBLINGS)
                    elif mod.startswith("src."):
                        parts = mod.split(".")
                        self.assertIn(parts[1], ("contracts", "checker"))
                    elif top_if_present(mod) in _FORBIDDEN_SIBLINGS:
                        self.fail(f"Sibling import {mod} in {path.name}")
                elif isinstance(node, ast.Call):
                    func = node.func
                    is_dynamic = (isinstance(func, ast.Name) and func.id == "__import__") or (
                        isinstance(func, ast.Attribute) and func.attr == "import_module"
                    )
                    self.assertFalse(is_dynamic, f"Dynamic import call in {path.name}")


def top_if_present(module: str) -> str:
    return module.split(".")[0] if module else ""


class PublicSignatureTests(unittest.TestCase):
    def _param_spec(self, fn) -> tuple[tuple[str, inspect._ParameterKind, object], ...]:
        sig = inspect.signature(fn)
        return tuple((p.name, p.kind, p.default) for p in sig.parameters.values())

    def test_ten_public_signatures_unchanged(self) -> None:
        empty = inspect.Parameter.empty
        pos = inspect.Parameter.POSITIONAL_OR_KEYWORD
        kw_only = inspect.Parameter.KEYWORD_ONLY
        expected = {
            "count_title": (
                ("text", pos, empty),
                ("pack", pos, empty),
            ),
            "lock_length_from_original": (
                ("original", pos, empty),
                ("pack", pos, empty),
            ),
            "check_title": (
                ("title", pos, empty),
                ("pack", pos, empty),
                ("lock_length", kw_only, None),
                ("field", kw_only, "title"),
            ),
            "scan_banned_terms": (
                ("text", pos, empty),
                ("pack", pos, empty),
                ("field", kw_only, "title"),
            ),
            "suggest_replacement": (
                ("text", pos, empty),
                ("pack", pos, empty),
                ("lock_length", kw_only, None),
            ),
            "score_keywords": (
                ("text", pos, empty),
                ("keywords", pos, empty),
                ("pack", pos, empty),
            ),
            "evaluate_compliance": (
                ("request", pos, empty),
            ),
            "render_markdown_report": (
                ("report", pos, empty),
            ),
            "write_reports": (
                ("report", pos, empty),
                ("output_dir", pos, empty),
                ("formats", kw_only, (api.ReportFormat.JSON, api.ReportFormat.MARKDOWN)),
            ),
        }
        public_defs = {
            name
            for name, value in vars(api).items()
            if not name.startswith("_") and inspect.isfunction(value) and value.__module__ == api.__name__
        }
        self.assertEqual(len(expected), 9)
        self.assertEqual(set(expected), public_defs)
        for name, params in expected.items():
            with self.subTest(function=name):
                self.assertEqual(self._param_spec(getattr(api, name)), params)


if __name__ == "__main__":
    unittest.main()
