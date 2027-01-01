"""Unit tests for builtin platform rule packs and platform normalization."""

from __future__ import annotations

import json
import re
import unittest
from collections import Counter
from pathlib import Path

from src.contracts import (
    BUILTIN_PLATFORMS,
    ErrorCode,
    ForgeError,
    MatchMode,
    RulePack,
    TermCategory,
    TermSeverity,
    validate_payload,
)
from src.rules.api import list_platforms, load_rule_pack, normalize_platform

PACKS_DIR = Path(__file__).resolve().parents[2] / "src" / "rules" / "packs"
EXPECTED_BUILTIN_ORDER = (
    "generic",
    "pinduoduo",
    "taobao_tmall",
    "douyin_shop",
    "xiaohongshu",
    "shopify_amazon_en",
)
REQUIRED_CORE_CATEGORIES = ("extreme", "efficacy", "inducement", "diversion")


def rule_matches_text(term: str, match_mode: MatchMode | str, text: str) -> bool:
    """Pure-Python banned-term matcher aligned with the frozen matching rules."""
    mode = match_mode.value if isinstance(match_mode, MatchMode) else str(match_mode)
    if mode == "word_boundary":
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])"
        return re.search(pattern, text, re.IGNORECASE) is not None
    return term.casefold() in text.casefold()


class BuiltinPackTests(unittest.TestCase):
    def test_list_platforms_exact_order_and_tuple(self) -> None:
        platforms = list_platforms()
        self.assertIsInstance(platforms, tuple)
        self.assertEqual(platforms, EXPECTED_BUILTIN_ORDER)
        self.assertEqual(platforms, BUILTIN_PLATFORMS)
        self.assertEqual(tuple(list_platforms()), EXPECTED_BUILTIN_ORDER)

    def test_all_builtin_packs_load_validate_and_roundtrip(self) -> None:
        self.assertEqual(set(EXPECTED_BUILTIN_ORDER), set(list_platforms()))
        for pid in EXPECTED_BUILTIN_ORDER:
            with self.subTest(platform=pid):
                pack = load_rule_pack(pid)
                self.assertIsInstance(pack, RulePack)
                self.assertEqual(pack.platform_id, pid)
                self.assertEqual(pack.schema_version, "1.0.0")
                validate_payload(pack.to_dict(), "rule_pack.schema.json")
                self.assertEqual(RulePack.from_dict(pack.to_dict()), pack)
                self.assertEqual(RulePack.from_dict(pack.to_dict(), validate=True), pack)
                pack_again = load_rule_pack(pid)
                self.assertIsNot(pack, pack_again)
                self.assertEqual(pack, pack_again)

    def test_pack_metadata_presets_and_policies(self) -> None:
        max_chars_seen = set()
        for pid in EXPECTED_BUILTIN_ORDER:
            with self.subTest(platform=pid):
                pack = load_rule_pack(pid)
                self.assertRegex(pack.platform_id, r"^[a-z][a-z0-9_]{0,31}$")
                self.assertRegex(pack.pack_id, r"^[a-z0-9][a-z0-9-]{1,63}$")
                self.assertNotIn("_", pack.pack_id)
                self.assertRegex(pack.version, r"^\d+\.\d+\.\d+$")
                self.assertEqual(pack.language, "en-US" if pid == "shopify_amazon_en" else "zh-CN")
                self.assertTrue(1 <= len(pack.source_note) <= 500)
                self.assertEqual(pack.source_note, pack.source_note.strip())

                presets = pack.canvas_presets
                self.assertEqual(len(presets), 2)
                by_ratio = {item.ratio.value: item for item in presets}
                self.assertEqual(set(by_ratio), {"1:1", "3:4"})
                self.assertEqual((by_ratio["1:1"].width, by_ratio["1:1"].height), (1080, 1080))
                self.assertEqual((by_ratio["3:4"].width, by_ratio["3:4"].height), (1080, 1440))
                self.assertEqual(pack.canvas_preset_for("3:4").height, 1440)
                self.assertEqual(pack.canvas_preset_for("1:1").width, 1080)

                sa1 = pack.safe_area_1x1
                sa3 = pack.safe_area_3x4
                for s in (sa1, sa3):
                    for v in (s.top, s.right, s.bottom, s.left):
                        self.assertTrue(0.0 <= v <= 0.45)
                    self.assertLess(s.top + s.bottom, 0.9)
                    self.assertLess(s.left + s.right, 0.9)
                self.assertGreater(sa3.bottom, sa1.bottom)
                self.assertEqual(pack.safe_area_for("1:1"), sa1)
                self.assertEqual(pack.safe_area_for("3:4"), sa3)

                tl = pack.title_limits
                self.assertIsNotNone(tl.max_bytes)
                self.assertIsInstance(tl.max_chars, int)
                self.assertTrue(0 <= tl.min_chars <= tl.max_chars <= 2000)
                self.assertTrue(1 <= int(tl.max_bytes) <= 20000)
                if pack.language == "zh-CN":
                    self.assertTrue(30 <= tl.max_chars <= 60, tl.max_chars)
                    self.assertTrue(4 <= tl.min_chars <= 8, tl.min_chars)
                    self.assertEqual(tl.byte_encoding.value, "utf-8")
                    self.assertEqual(tl.count_mode.value, "codepoint")
                else:
                    self.assertTrue(150 <= tl.max_chars <= 200, tl.max_chars)
                    self.assertIn(tl.count_mode.value, ("utf16_unit", "codepoint"))
                max_chars_seen.add(tl.max_chars)

                layout = pack.layout_policy
                self.assertTrue(1 <= layout.max_title_lines <= 8)
                self.assertTrue(1.0 <= layout.min_body_contrast <= 21.0)
                self.assertTrue(1.0 <= layout.min_large_contrast <= 21.0)
                self.assertTrue(0 <= layout.max_badges <= 8)

                kp = pack.keyword_policy
                self.assertTrue(0.0 <= kp.min_coverage_ratio <= 1.0)
                self.assertTrue(1 <= kp.max_repeat_count <= 100)
                self.assertTrue(0.001 <= kp.max_density_ratio <= 1.0)
        self.assertGreaterEqual(len(max_chars_seen), 3, "expected differentiated title max_chars")

    def test_term_counts_categories_and_no_bare_single_chars(self) -> None:
        for pid in EXPECTED_BUILTIN_ORDER:
            with self.subTest(platform=pid):
                pack = load_rule_pack(pid)
                terms = [rule.term for rule in pack.banned_terms]
                self.assertEqual(len(terms), len(set(terms)), f"duplicate term in {pid}")
                self.assertNotIn("最", terms)
                self.assertNotIn("一", terms)
                for term in terms:
                    self.assertEqual(term, term.strip())
                    self.assertTrue(1 <= len(term) <= 80)
                    if len(term) == 1:
                        self.assertEqual(term, "赠")
                counts = Counter(rule.category.value for rule in pack.banned_terms)
                for category in REQUIRED_CORE_CATEGORIES:
                    self.assertGreater(counts[category], 0, f"{pid} missing category {category}")
                if pid == "generic":
                    self.assertGreaterEqual(len(set(terms)), 40)
                elif pid == "shopify_amazon_en":
                    self.assertGreaterEqual(len(set(terms)), 30)
                else:
                    self.assertGreaterEqual(len(set(terms)), 50)

    def test_cross_branch_demo_contract_and_match_modes(self) -> None:
        zh_ids = [pid for pid in EXPECTED_BUILTIN_ORDER if pid != "shopify_amazon_en"]
        for pid in zh_ids:
            with self.subTest(platform=pid):
                pack = load_rule_pack(pid)
                top_rules = [r for r in pack.banned_terms if r.term == "顶级"]
                self.assertEqual(len(top_rules), 1)
                top = top_rules[0]
                self.assertEqual(top.category, TermCategory.EXTREME)
                self.assertEqual(top.severity, TermSeverity.HIGH)
                self.assertEqual(top.match_mode, MatchMode.SUBSTRING)
                self.assertEqual(top.replacements, ("优选",))

                zeng_rules = [r for r in pack.banned_terms if r.term == "赠"]
                self.assertTrue(zeng_rules)
                self.assertTrue(any("享" in r.replacements for r in zeng_rules))

                raw = json.loads((PACKS_DIR / f"{pid}.json").read_text(encoding="utf-8"))
                self.assertIn(
                    {
                        "term": "顶级",
                        "category": "extreme",
                        "severity": "high",
                        "match_mode": "substring",
                        "replacements": ["优选"],
                    },
                    raw["banned_terms"],
                )

        en_pack = load_rule_pack("shopify_amazon_en")
        best_rules = [r for r in en_pack.banned_terms if r.term == "best"]
        self.assertEqual(len(best_rules), 1)
        best = best_rules[0]
        self.assertEqual(best.category, TermCategory.EXTREME)
        self.assertEqual(best.severity, TermSeverity.HIGH)
        self.assertEqual(best.match_mode, MatchMode.WORD_BOUNDARY)
        self.assertEqual(best.replacements, ("fine",))
        for rule in en_pack.banned_terms:
            self.assertEqual(rule.match_mode, MatchMode.WORD_BOUNDARY)
        raw_en = json.loads((PACKS_DIR / "shopify_amazon_en.json").read_text(encoding="utf-8"))
        self.assertIn(
            {
                "term": "best",
                "category": "extreme",
                "severity": "high",
                "match_mode": "word_boundary",
                "replacements": ["fine"],
            },
            raw_en["banned_terms"],
        )

    def test_replacement_safety_invariant_across_all_packs(self) -> None:
        for pid in EXPECTED_BUILTIN_ORDER:
            with self.subTest(platform=pid):
                pack = load_rule_pack(pid)
                high_medium = [
                    rule for rule in pack.banned_terms
                    if rule.severity in (TermSeverity.HIGH, TermSeverity.MEDIUM)
                ]
                self.assertTrue(high_medium)
                for rule in pack.banned_terms:
                    self.assertLessEqual(len(rule.replacements), 8)
                    for rep in rule.replacements:
                        self.assertTrue(rep.strip())
                        self.assertNotEqual(rep, rule.term)
                        for hm in high_medium:
                            self.assertFalse(
                                rule_matches_text(hm.term, hm.match_mode, rep),
                                f"{pid}: replacement {rep!r} of {rule.term!r} hits {hm.term!r}",
                            )
                if pid != "shopify_amazon_en":
                    for hm in high_medium:
                        self.assertFalse(rule_matches_text(hm.term, hm.match_mode, "享"))

    def test_safety_matcher_helper_detects_planted_violations(self) -> None:
        self.assertTrue(rule_matches_text("顶级", "substring", "非常顶级优选"))
        self.assertTrue(rule_matches_text("best", "word_boundary", "Best tumbler"))
        self.assertFalse(rule_matches_text("best", "word_boundary", "bestow"))
        self.assertFalse(rule_matches_text("best", "word_boundary", "ambient"))

    def test_word_boundary_avoids_substring_false_positives(self) -> None:
        pack = load_rule_pack("shopify_amazon_en")
        best = next(r for r in pack.banned_terms if r.term == "best")
        self.assertFalse(rule_matches_text(best.term, best.match_mode, "bestow ambient"))
        self.assertTrue(rule_matches_text(best.term, best.match_mode, "the BEST choice"))


class NormalizePlatformTests(unittest.TestCase):
    def test_all_documented_aliases(self) -> None:
        cases = {
            "generic": "generic",
            "default": "generic",
            "通用": "generic",
            "通用基线": "generic",
            "pinduoduo": "pinduoduo",
            "pdd": "pinduoduo",
            "拼多多": "pinduoduo",
            "taobao_tmall": "taobao_tmall",
            "taobao": "taobao_tmall",
            "tmall": "taobao_tmall",
            "淘宝": "taobao_tmall",
            "天猫": "taobao_tmall",
            "淘宝/天猫": "taobao_tmall",
            "淘宝天猫": "taobao_tmall",
            "douyin_shop": "douyin_shop",
            "douyin": "douyin_shop",
            "抖店": "douyin_shop",
            "抖音": "douyin_shop",
            "抖音小店": "douyin_shop",
            "xiaohongshu": "xiaohongshu",
            "xhs": "xiaohongshu",
            "小红书": "xiaohongshu",
            "shopify_amazon_en": "shopify_amazon_en",
            "shopify": "shopify_amazon_en",
            "amazon": "shopify_amazon_en",
            "英文站": "shopify_amazon_en",
            "shopify/amazon": "shopify_amazon_en",
        }
        for alias, expected in cases.items():
            with self.subTest(alias=alias):
                self.assertEqual(normalize_platform(alias), expected)
                self.assertEqual(normalize_platform(f"  {alias}  "), expected)
        for upper in ("PDD", "TAOBAO", "Tmall", "DOUYIN", "XHS", "Shopify", "AMAZON", "Generic", "Default"):
            self.assertEqual(normalize_platform(upper), normalize_platform(upper.lower()))
        self.assertEqual(normalize_platform("  淘宝/天猫\n"), "taobao_tmall")
        self.assertEqual(normalize_platform("\tSHOPIFY/AMAZON "), "shopify_amazon_en")
        self.assertEqual(normalize_platform("Taobao_Tmall"), "taobao_tmall")
        self.assertEqual(normalize_platform("DOUYIN_SHOP"), "douyin_shop")
        self.assertEqual(normalize_platform("Xiaohongshu"), "xiaohongshu")

    def test_invalid_values_raise_unknown_platform_exit_2(self) -> None:
        backslash = chr(92)
        invalid_values = [
            "",
            "   ",
            "\t\n",
            None,
            123,
            True,
            ["pdd"],
            {"platform": "pdd"},
            "../pinduoduo",
            "..",
            ".",
            f"..{backslash}pinduoduo",
            "a/b",
            f"a{backslash}b",
            "/tmp/pdd",
            "未知",
            "未知平台xyz",
            "generic\x00",
            "pdd\x00extra",
            f"{'C'}:{backslash}packs",
            f"{'D'}:/packs",
            "a" * 33,
            "1abc",
            "_generic",
            "custom-brand",
        ]
        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ForgeError) as ctx:
                    normalize_platform(value)
                self.assertEqual(ctx.exception.code, ErrorCode.UNKNOWN_PLATFORM)
                self.assertEqual(ctx.exception.exit_code, 2)
                payload = ctx.exception.to_dict()
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["error"]["code"], "UNKNOWN_PLATFORM")

    def test_custom_slug_returned_lowercase(self) -> None:
        self.assertEqual(normalize_platform("Custom_Shop"), "custom_shop")
        self.assertEqual(normalize_platform("  MyBrand2026  "), "mybrand2026")
        self.assertEqual(normalize_platform("a"), "a")
        self.assertEqual(normalize_platform("a" * 32), "a" * 32)
        self.assertEqual(normalize_platform("shop_01"), "shop_01")


if __name__ == "__main__":
    unittest.main()
