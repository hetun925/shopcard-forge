from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from src.cli import main
from src.contracts.errors import (
    EXIT_CODE_BY_ERROR,
    ErrorCode,
    ForgeError,
    exit_code_for,
    not_implemented,
)


class ErrorAndExitTests(unittest.TestCase):
    def test_exit_code_table_complete(self) -> None:
        self.assertEqual(set(EXIT_CODE_BY_ERROR.keys()), set(ErrorCode))
        expected = {
            ErrorCode.NOT_IMPLEMENTED: 70,
            ErrorCode.INVALID_ARGUMENT: 2,
            ErrorCode.SCHEMA_VALIDATION_FAILED: 2,
            ErrorCode.UNKNOWN_PLATFORM: 2,
            ErrorCode.UNKNOWN_ASPECT_RATIO: 2,
            ErrorCode.INVALID_COLOR: 2,
            ErrorCode.INVALID_SEED: 2,
            ErrorCode.INPUT_NOT_FOUND: 3,
            ErrorCode.INVALID_PATH: 3,
            ErrorCode.IO_READ_FAILED: 3,
            ErrorCode.IO_WRITE_FAILED: 3,
            ErrorCode.ATOMIC_WRITE_FAILED: 3,
            ErrorCode.MANIFEST_INVALID: 3,
            ErrorCode.RULE_PACK_INVALID: 3,
            ErrorCode.REPORT_SERIALIZATION_FAILED: 3,
            ErrorCode.FONT_NOT_FOUND: 4,
            ErrorCode.FONT_GLYPH_MISSING: 4,
            ErrorCode.RENDER_FAILED: 4,
            ErrorCode.COMPLIANCE_GATE_FAILED: 5,
            ErrorCode.PACKAGE_VALIDATION_FAILED: 6,
            ErrorCode.INTERNAL_ERROR: 1,
        }
        self.assertEqual(EXIT_CODE_BY_ERROR, expected)
        for code, code_num in expected.items():
            self.assertEqual(exit_code_for(code.value), code_num)
        self.assertEqual(exit_code_for("NON_EXISTENT_CODE"), 1)

    def test_not_implemented_dual_inheritance(self) -> None:
        err = not_implemented("rules.load_rule_pack")
        self.assertIsInstance(err, ForgeError)
        self.assertIsInstance(err, NotImplementedError)
        self.assertEqual(err.code, ErrorCode.NOT_IMPLEMENTED)
        self.assertEqual(err.code.value, "NOT_IMPLEMENTED")
        self.assertEqual(err.exit_code, 70)
        self.assertIn("NOT_IMPLEMENTED", err.message)
        self.assertIn("NOT_IMPLEMENTED", str(err))
        payload = err.to_dict()
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "NOT_IMPLEMENTED")
        self.assertEqual(payload["error"]["details"]["feature"], "rules.load_rule_pack")

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_exit_70_structured_single_line_json(self) -> None:
        with patch("src.pipeline.run_demo", side_effect=not_implemented("demo")):
            code, out, err = self._run_main(["demo"])
        self.assertEqual(code, 70)
        self.assertEqual(out, "")
        self.assertEqual(err.count("\n"), 1)
        parsed = json.loads(err)
        self.assertFalse(parsed["ok"])
        self.assertEqual(parsed["error"]["code"], "NOT_IMPLEMENTED")

    def test_forge_error_exit_mappings_and_internal_error(self) -> None:
        cases = [
            (ForgeError(ErrorCode.INVALID_COLOR, "bad hex"), 2, "INVALID_COLOR"),
            (ForgeError(ErrorCode.INPUT_NOT_FOUND, "missing"), 3, "INPUT_NOT_FOUND"),
            (ForgeError(ErrorCode.FONT_NOT_FOUND, "no font"), 4, "FONT_NOT_FOUND"),
            (RuntimeError("secret internal detail"), 1, "INTERNAL_ERROR"),
        ]
        for exc, expected_code, expected_label in cases:
            with self.subTest(code=expected_label), patch("src.pipeline.run_render", side_effect=exc):
                with patch.dict(os.environ, {"SHOPCARD_FORGE_DEBUG": "0"}):
                    code, out, err = self._run_main(["render", "--input", "nonexistent.json"])
            self.assertEqual(code, expected_code)
            self.assertEqual(out, "")
            parsed = json.loads(err)
            self.assertEqual(parsed["error"]["code"], expected_label)
            if expected_label == "INTERNAL_ERROR":
                self.assertNotIn("secret internal detail", err)

    def test_compliance_gate_exit_5_prints_summary_not_stderr_error(self) -> None:
        summary = {"ok": True, "score": 40, "gate_passed": False, "files": ["report.json"]}
        with patch("src.pipeline.run_check", return_value=summary):
            code, out, err = self._run_main(["check", "--title", "测试", "--fail-under", "80"])
        self.assertEqual(code, 5)
        self.assertEqual(err, "")
        self.assertEqual(json.loads(out)["gate_passed"], False)

    def test_help_and_version_exit_zero(self) -> None:
        code, out, _ = self._run_main(["--help"])
        self.assertEqual(code, 0)
        for sub in ("demo", "render", "check", "preview"):
            self.assertIn(sub, out)
        code, out, _ = self._run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertIn("shopcard-forge 0.1.0", out)
        code, out, _ = self._run_main(["demo", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--color-count", out)

    def test_unknown_flag_abbreviation_and_missing_subcommand_exit_2(self) -> None:
        for argv in (["demo", "--bogus"], ["demo", "--out-d", "x"], []):
            with self.subTest(argv=argv):
                code, out, err = self._run_main(list(argv))
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertEqual(json.loads(err)["error"]["code"], "INVALID_ARGUMENT")


if __name__ == "__main__":
    unittest.main()
