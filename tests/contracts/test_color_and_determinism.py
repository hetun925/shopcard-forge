from __future__ import annotations

import unittest

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ByteEncoding,
    ComplianceIssue,
    CountMode,
    ErrorCode,
    ForgeError,
    KeywordCount,
    KeywordPolicy,
    Severity,
    artifact_id_for,
    canonical_kinds,
    canonical_ratios,
    compute_keyword_score,
    compute_score_from_issues,
    compute_title_metrics,
    contrast_ratio,
    derive_seed,
    grade_for_score,
    is_large_text,
    meets_wcag,
    normalize_hex,
    validate_seed,
)


def _issue(code: str, category: str, deduction: int) -> ComplianceIssue:
    return ComplianceIssue(
        code=code,
        category=category,
        severity=Severity.WARNING,
        field="title",
        message_zh="测试扣分",
        message_en="Test deduction",
        deduction=deduction,
    )


class ColorAndDeterminismTests(unittest.TestCase):
    def test_wcag_reference_ratios(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#FFFFFF", "#000000"), 21.0, places=6)
        self.assertAlmostEqual(contrast_ratio("#000000", "#FFFFFF"), 21.0, places=6)
        self.assertAlmostEqual(contrast_ratio("#A3B8CC", "#A3B8CC"), 1.0, places=6)
        self.assertAlmostEqual(contrast_ratio("#777777", "#FFFFFF"), 4.478, places=3)
        self.assertFalse(meets_wcag("#777777", "#FFFFFF"))
        self.assertTrue(meets_wcag("#767676", "#FFFFFF"))
        # Large text threshold 3.0: #949494 on white is ~3.03
        self.assertFalse(meets_wcag("#949494", "#FFFFFF", is_large=False))
        self.assertTrue(meets_wcag("#949494", "#FFFFFF", is_large=True))

    def test_large_text_wcag_css_definition(self) -> None:
        self.assertTrue(is_large_text(24, False, 1.0))
        self.assertFalse(is_large_text(23, False, 1.0))
        self.assertTrue(is_large_text(19, True, 1.0))
        self.assertFalse(is_large_text(18, True, 1.0))
        self.assertTrue(is_large_text(12, False, 0.5))

    def test_hex_normalization_and_errors(self) -> None:
        self.assertEqual(normalize_hex("#a3b"), "#AA33BB")
        self.assertEqual(normalize_hex(" #264653 "), "#264653")
        for bad in ("red", "#12345", "#11223344", ""):
            with self.assertRaises(ForgeError) as ctx:
                normalize_hex(bad)
            self.assertEqual(ctx.exception.code, ErrorCode.INVALID_COLOR)

    def test_seed_derivation_order_independent(self) -> None:
        first_batch = [derive_seed(42, "geometric", i) for i in range(4)]
        direct = derive_seed(42, "geometric", 3)
        self.assertEqual(first_batch[3], direct)
        self.assertNotEqual(derive_seed(42, "geometric", 0), derive_seed(42, "palette", 0))
        self.assertNotEqual(derive_seed(42, "geometric", 0), derive_seed(43, "geometric", 0))
        for bad in (-1, True, 2**63):
            with self.assertRaises(ForgeError) as ctx:
                validate_seed(bad)
            self.assertEqual(ctx.exception.code, ErrorCode.INVALID_SEED)

    def test_canonical_order_and_artifact_ids(self) -> None:
        self.assertEqual(
            canonical_ratios(["3:4", "1:1", "1:1"]),
            (AspectRatio.R1_1, AspectRatio.R3_4),
        )
        self.assertEqual(
            canonical_kinds(["sku_compare", "selling_point"]),
            (ArtifactKind.SELLING_POINT, ArtifactKind.SKU_COMPARE),
        )
        self.assertEqual(artifact_id_for("color_matrix", "3:4"), "color_matrix-3x4")
        self.assertEqual(artifact_id_for(ArtifactKind.GEOMETRIC_DEMO, AspectRatio.R1_1), "geometric_demo-1x1")
        with self.assertRaises(ForgeError) as ctx:
            canonical_ratios(["16:9"])
        self.assertEqual(ctx.exception.code, ErrorCode.UNKNOWN_ASPECT_RATIO)
        with self.assertRaises(ForgeError):
            canonical_ratios([])

    def test_title_metrics_utf16_and_bytes(self) -> None:
        text = "杯🥤A"
        m = compute_title_metrics(text, byte_encoding=ByteEncoding.UTF_8, count_mode=CountMode.UTF16_UNIT)
        self.assertEqual(m.codepoint_count, 3)
        self.assertEqual(m.utf16_units, 4)
        self.assertEqual(m.comparable_count, 4)
        self.assertEqual(m.byte_count, len(text.encode("utf-8")))
        gbk = compute_title_metrics("中文", byte_encoding=ByteEncoding.GBK, count_mode=CountMode.CODEPOINT)
        self.assertEqual(gbk.byte_count, 4)
        self.assertEqual(gbk.comparable_count, 2)

    def test_grade_score_caps_and_keyword_score(self) -> None:
        expected_grades = {100: "A", 90: "A", 89: "B", 80: "B", 79: "C", 70: "C", 69: "D", 60: "D", 59: "F", 0: "F"}
        for score, grade in expected_grades.items():
            self.assertEqual(grade_for_score(score), grade)

        # 5 high banned * 15 = 75 -> capped at 60; 3 title * 20 = 60 -> capped at 40 -> 100 - 100 = 0
        issues = [_issue("BANNED_TERM_HIGH", "banned", 15) for _ in range(5)] + [
            _issue("TITLE_CHAR_MAX", "title", 20) for _ in range(3)
        ]
        self.assertEqual(compute_score_from_issues(issues), 0)
        # 2 medium banned = 16 -> score 84
        medium = [_issue("BANNED_TERM_MEDIUM", "banned", 8) for _ in range(2)]
        self.assertEqual(compute_score_from_issues(medium), 84)

        policy = KeywordPolicy(min_coverage_ratio=0.5, max_repeat_count=2, max_density_ratio=0.3)
        counts = (KeywordCount("a", 3), KeywordCount("b", 1))
        # coverage 0.5 -> 50 - 5*(3-2) = 45
        self.assertEqual(compute_keyword_score(0.5, counts, policy), 45)


if __name__ == "__main__":
    unittest.main()
