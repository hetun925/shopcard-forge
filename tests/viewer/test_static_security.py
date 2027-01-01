from __future__ import annotations

import ast
import inspect
import json
import os
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from src.contracts import PreviewBundle, PreviewWriteResult, validate_payload
from src.viewer.api import build_preview_html, load_preview_bundle, write_preview
from tests.viewer._helpers import make_rich_bundle

REPO_ROOT = Path(__file__).resolve().parents[2]
VIEWER_SRC = REPO_ROOT / "src" / "viewer"

EXPECTED_CSP = (
    "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
)

JS_FORBIDDEN_TOKENS = (
    "innerHTML",
    "outerHTML",
    "document.write",
    "insertAdjacentHTML",
    "eval(",
    "new Function",
    "fetch(",
    "XMLHttpRequest",
)


def _reference_build_preview_html(bundle: PreviewBundle) -> str: ...


def _reference_load_preview_bundle(
    manifest_path: Path,
    *,
    report_path: Path | None = None,
    page_title: str | None = None,
) -> PreviewBundle: ...


def _reference_write_preview(bundle: PreviewBundle, output_path: Path) -> PreviewWriteResult: ...


class _TagAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.script_bodies: list[str] = []
        self._in_script = False
        self._script_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag.lower(), dict(attrs)))
        if tag.lower() == "script":
            self._in_script = True
            self._script_chunks = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_script:
            self.script_bodies.append("".join(self._script_chunks))
            self._in_script = False
            self._script_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_chunks.append(data)


class StaticSecurityTests(unittest.TestCase):
    def test_viewer_python_ast_imports_are_stdlib_contracts_only(self) -> None:
        forbidden_prefixes = (
            "src.rules",
            "src.renderer",
            "src.checker",
            "rules",
            "renderer",
            "checker",
            "socket",
            "urllib",
            "http",
            "requests",
            "httpx",
            "aiohttp",
            "websocket",
            "websockets",
            "ftplib",
            "smtplib",
            "telnetlib",
            "ssl",
            "subprocess",
            "PIL",
            "lxml",
        )
        py_files = sorted(VIEWER_SRC.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 5)

        imported_modules: set[str] = set()
        for py_file in py_files:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=py_file.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_modules.add(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(node.level, 0, f"unexpected relative import in {py_file.name}")
                    if node.module:
                        imported_modules.add(node.module)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, ("__import__", "eval", "exec"))

        for module in sorted(imported_modules):
            with self.subTest(module=module):
                top = module.split(".")[0]
                for prefix in forbidden_prefixes:
                    self.assertFalse(
                        module == prefix or module.startswith(prefix + "."),
                        f"forbidden import {module}",
                    )
                self.assertTrue(
                    top in sys.stdlib_module_names or top == "src",
                    f"non-stdlib/non-contract import {module}",
                )

    def test_public_signatures_are_frozen(self) -> None:
        self.assertEqual(inspect.signature(build_preview_html), inspect.signature(_reference_build_preview_html))
        self.assertEqual(inspect.signature(load_preview_bundle), inspect.signature(_reference_load_preview_bundle))
        self.assertEqual(inspect.signature(write_preview), inspect.signature(_reference_write_preview))

    def test_workbench_js_forbidden_tokens_absent(self) -> None:
        js = (VIEWER_SRC / "assets" / "workbench.js").read_text(encoding="utf-8")
        self.assertTrue(js.strip())
        for token in JS_FORBIDDEN_TOKENS:
            with self.subTest(token=token):
                self.assertNotIn(token.lower(), js.lower())
        self.assertNotIn("eval", js.lower())
        self.assertNotIn("<script", js.lower())
        self.assertNotIn("</script", js.lower())
        self.assertNotIn("http://", js.lower())
        self.assertNotIn("https://", js.lower())

    def test_html_shell_csp_scripts_and_tags(self) -> None:
        bundle = make_rich_bundle()
        html = build_preview_html(bundle)
        lower = html.lower()

        self.assertTrue(html.startswith("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n"))
        self.assertIn('<meta charset="utf-8">', html)
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', html)
        self.assertIn(f'<meta http-equiv="Content-Security-Policy" content="{EXPECTED_CSP}">', html)
        self.assertEqual(lower.count("<script"), 2)
        self.assertEqual(lower.count("</script>"), 2)
        self.assertNotIn("<script src", lower)
        self.assertNotIn("<link", lower)
        self.assertNotIn("src=\"file:", lower)
        self.assertNotIn("src=\"http", lower)
        self.assertNotIn("http://", lower)
        self.assertNotIn("https://", lower)
        self.assertNotIn("\r", html)
        self.assertTrue(html.endswith("</html>\n"))
        self.assertFalse(html.endswith("\n\n"))

        for token in JS_FORBIDDEN_TOKENS:
            with self.subTest(html_token=token):
                self.assertNotIn(token.lower(), lower)

        parser = _TagAuditParser()
        parser.feed(html)
        parser.close()
        script_tags = [(tag, attrs) for tag, attrs in parser.tags if tag == "script"]
        self.assertEqual(len(script_tags), 2)
        self.assertEqual(len(parser.script_bodies), 2)
        self.assertEqual(
            script_tags[0][1],
            {"id": "scf-data", "type": "application/json"},
        )
        self.assertNotIn("src", script_tags[1][1])
        self.assertFalse(any(tag == "link" for tag, _ in parser.tags))
        for tag, attrs in parser.tags:
            if tag == "img":
                self.assertFalse(attrs.get("src", "").startswith(("file:", "http:")))

        block = parser.script_bodies[0]
        self.assertNotIn("<", block)
        self.assertEqual(json.loads(block), bundle.to_dict())
        validate_payload(json.loads(block), "preview_bundle.schema.json")

    def test_html_is_deterministic_and_cwd_independent(self) -> None:
        bundle = make_rich_bundle(with_report=False)
        before = bundle.to_dict()
        html_a = build_preview_html(bundle)
        html_b = build_preview_html(bundle)
        self.assertEqual(html_a, html_b)
        self.assertEqual(bundle.to_dict(), before)

        original_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                html_c = build_preview_html(bundle)
            finally:
                os.chdir(original_cwd)
        self.assertEqual(html_a, html_c)


if __name__ == "__main__":
    unittest.main()
