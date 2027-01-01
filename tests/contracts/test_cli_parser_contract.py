from __future__ import annotations

import unittest
from pathlib import Path

from src.cli import build_parser
from src.contracts import ErrorCode, ForgeError
from src.contracts.cli_spec import CLI_SPEC


class CliParserContractTests(unittest.TestCase):
    def test_cli_spec_and_anchors_locked(self) -> None:
        self.assertEqual(
            [s["name"] for s in CLI_SPEC["subcommands"]],
            ["demo", "render", "check", "preview"],
        )
        for sub in CLI_SPEC["subcommands"]:
            flags = [a["flag"] for a in sub["arguments"]]
            self.assertEqual(len(flags), len(set(flags)))
            dests = [a["dest"] for a in sub["arguments"]]
            self.assertEqual(len(dests), len(set(dests)))
            for group in sub["mutex_groups"]:
                for flag in group["flags"]:
                    self.assertIn(flag, flags)

    def test_demo_zero_arg_defaults(self) -> None:
        ns = build_parser().parse_args(["demo"])
        self.assertEqual(ns.command, "demo")
        self.assertEqual(ns.out_dir, Path("out/demo"))
        self.assertEqual(ns.platform, "generic")
        self.assertEqual(ns.seed, 42)
        self.assertEqual(ns.scale, 1.0)
        self.assertEqual(ns.color_count, 21)
        self.assertIsNone(ns.locale)
        self.assertFalse(ns.strict_fonts)
        self.assertFalse(ns.clean_demo)
        self.assertFalse(ns.no_svg)
        self.assertIsNone(ns.fail_under)
        self.assertFalse(ns.forbid_banned)

    def test_render_requires_input_and_has_defaults(self) -> None:
        with self.assertRaises(ForgeError) as ctx:
            build_parser().parse_args(["render"])
        self.assertEqual(ctx.exception.code, ErrorCode.INVALID_ARGUMENT)
        ns = build_parser().parse_args(["render", "--input", "a.json"])
        self.assertEqual(ns.input_path, Path("a.json"))
        self.assertEqual(ns.out_dir, Path("out/render"))
        self.assertEqual(ns.ratios, "1:1,3:4")
        self.assertEqual(ns.kinds, "selling_point,color_matrix,sku_compare,geometric_demo")

    def test_check_mutually_exclusive_groups(self) -> None:
        parser = build_parser()
        with self.assertRaises(ForgeError):
            parser.parse_args(["check"])
        with self.assertRaises(ForgeError):
            parser.parse_args(["check", "--title", "a", "--input", "p.json"])
        with self.assertRaises(ForgeError):
            parser.parse_args(["check", "--title", "a", "--original-title", "b", "--lock-title-length", "3"])
        ns = parser.parse_args(["check", "--title", "a", "--lock-title-length", "5"])
        self.assertEqual(ns.title, "a")
        self.assertEqual(ns.lock_title_length, 5)
        self.assertEqual(ns.pass_threshold, 80)
        self.assertIsNone(ns.out_dir)
        self.assertIsNone(ns.format)

    def test_preview_defaults(self) -> None:
        parser = build_parser()
        with self.assertRaises(ForgeError):
            parser.parse_args(["preview"])
        ns = parser.parse_args(["preview", "--manifest", "m.json"])
        self.assertEqual(ns.manifest_path, Path("m.json"))
        self.assertIsNone(ns.out_path)
        self.assertIsNone(ns.report_path)
        self.assertIsNone(ns.title)

    def test_repo_layout_and_todo_section_anchors(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        self.assertTrue((repo_root / "ARCHITECTURE.md").is_file())
        self.assertTrue((repo_root / "LICENSE").is_file())
        self.assertFalse((repo_root / "SKILL.md").exists(), "Root SKILL.md is intentionally omitted")
        text = (repo_root / "CONTRACTS_TODO.md").read_text(encoding="utf-8")
        for branch in (
            "feat/platform-rules",
            "feat/card-renderer",
            "feat/compliance-checker",
            "feat/offline-preview",
            "feat/skill-docs",
        ):
            start = f"<!-- SECTION:{branch} -->"
            end = f"<!-- END SECTION:{branch} -->"
            self.assertEqual(text.count(start), 1)
            self.assertEqual(text.count(end), 1)
            self.assertLess(text.index(start), text.index(end))


if __name__ == "__main__":
    unittest.main()
