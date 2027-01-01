"""Unit tests for keyword coverage, counting, thresholds, and keyword scoring."""

from __future__ import annotations

import unittest

from src.checker import api
from src.contracts import (
    DEDUCTIONS,
    ComplianceRequest,
    KeywordPolicy,
    Severity,
    TitleLimits,
    compute_keyword_score,
    compute_score_from_issues,
)

from tests.checker._fixtures import make_pack


class KeywordScoreTests(unittest.TestCase):
    def test_empty_and_blank_keywords_are_neutral(self) -> None:
        pack = make_pack()
        for raw in ((), ("", "   ", "\t"), []):
            kr = api.score_keywords("双层随行杯", raw, pack)  # type: ignore[arg-type]
            self.assertEqual(kr.total_keywords, 0)
            self.assertEqual(kr.counts, ())
            self.assertEqual(kr.covered_keywords, ())
            self.assertEqual(kr.missing_keywords, ())
            self.assertEqual(kr.coverage_ratio, 1.0)
            self.assertEqual(kr.max_single_count, 0)
            self.assertEqual(kr.keyword_score, 100)

        report = api.evaluate_compliance(
            ComplianceRequest(title="双层随行杯", pack=pack, keywords=(" ", ""))
        )
        self.assertEqual([i for i in report.issues if i.category == "keyword"], [])
        self.assertEqual(report.keyword_report.keyword_score, 100)

    def test_keyword_dedupe_casefold_preserves_first_spelling_and_order(self) -> None:
        pack = make_pack()
        kr = api.score_keywords(
            "Tumbler 随行杯",
            ("Tumbler", " tumbler ", "TUMBLER", "随行杯", "随行杯", " 水杯 "),
            pack,
        )
        self.assertEqual(kr.total_keywords, 3)
        self.assertEqual([c.keyword for c in kr.counts], ["Tumbler", "随行杯", "水杯"])
        self.assertEqual([c.count for c in kr.counts], [1, 1, 0])
        self.assertEqual(kr.covered_keywords, ("Tumbler", "随行杯"))
        self.assertEqual(kr.missing_keywords, ("水杯",))

    def test_coverage_ratio_four_decimal_round_half_up(self) -> None:
        pack = make_pack()
        # 1 / 32 = 0.03125 -> exact .5 tie at 4 decimals -> 0.0313 (banker's would give 0.0312).
        kws_32 = tuple(f"kw{i}" for i in range(32))
        kr_half = api.score_keywords("kw0", kws_32, pack)
        self.assertEqual(kr_half.total_keywords, 32)
        self.assertEqual(kr_half.coverage_ratio, 0.0313)
        self.assertEqual(
            kr_half.keyword_score,
            compute_keyword_score(kr_half.coverage_ratio, kr_half.counts, pack.keyword_policy),
        )

        for total, covered, expected in ((3, 1, 0.3333), (6, 1, 0.1667), (7, 1, 0.1429), (8, 3, 0.375)):
            with self.subTest(total=total, covered=covered):
                kws = tuple(f"term{i}" for i in range(total))
                text = " ".join(f"term{i}" for i in range(covered))
                kr = api.score_keywords(text, kws, pack)
                self.assertEqual(kr.coverage_ratio, expected)
                self.assertEqual(len(kr.covered_keywords), covered)
                self.assertEqual(len(kr.missing_keywords), total - covered)

    def test_english_word_boundary_casefold_and_cjk_substring_counts(self) -> None:
        pack = make_pack()
        text = "tumbler TUMBLER tumblers atumbler 水杯杯盖"
        kr = api.score_keywords(text, ("Tumbler", "tumblers", "杯", "杯盖"), pack)
        counts = {item.keyword: item.count for item in kr.counts}
        self.assertEqual(counts["Tumbler"], 2)
        self.assertEqual(counts["tumblers"], 1)
        self.assertEqual(counts["杯"], 2)
        self.assertEqual(counts["杯盖"], 1)
        self.assertEqual(kr.max_single_count, 2)

    def test_repeat_threshold_equal_does_not_trigger_and_exceed_triggers(self) -> None:
        policy = KeywordPolicy(min_coverage_ratio=0.5, max_repeat_count=2, max_density_ratio=1.0)
        pack = make_pack(keyword_policy=policy)

        r_eq = api.evaluate_compliance(
            ComplianceRequest(title="保温杯杯", pack=pack, keywords=("杯",))
        )
        self.assertEqual(r_eq.keyword_report.counts[0].count, 2)
        self.assertNotIn("KEYWORD_OVER_REPEAT", {i.code for i in r_eq.issues})
        self.assertNotIn("KEYWORD_DENSITY_HIGH", {i.code for i in r_eq.issues})
        self.assertEqual(r_eq.keyword_report.keyword_score, 100)

        r_over = api.evaluate_compliance(
            ComplianceRequest(title="保温杯杯杯", pack=pack, keywords=("杯",))
        )
        over_issues = [i for i in r_over.issues if i.code == "KEYWORD_OVER_REPEAT"]
        self.assertEqual(len(over_issues), 1)
        issue = over_issues[0]
        self.assertEqual(issue.deduction, DEDUCTIONS["KEYWORD_OVER_REPEAT"])
        self.assertEqual(issue.severity, Severity.WARNING)
        self.assertEqual(issue.category, "keyword")
        self.assertEqual(issue.field, "title")
        self.assertEqual(len(issue.spans), 3)
        for span in issue.spans:
            self.assertEqual("保温杯杯杯"[span.start:span.end], "杯")
        self.assertEqual(r_over.keyword_report.keyword_score, 95)
        self.assertEqual(r_over.score, 100 - 6)

    def test_density_threshold_equal_does_not_trigger_and_exceed_triggers(self) -> None:
        policy = KeywordPolicy(min_coverage_ratio=0.1, max_repeat_count=20, max_density_ratio=0.2)
        pack = make_pack(keyword_policy=policy)

        title_eq = "杯a杯bcdefgh"
        self.assertEqual(len(title_eq), 10)
        r_eq = api.evaluate_compliance(
            ComplianceRequest(title=title_eq, pack=pack, keywords=("杯",))
        )
        self.assertEqual(r_eq.keyword_report.counts[0].count, 2)
        self.assertNotIn("KEYWORD_DENSITY_HIGH", {i.code for i in r_eq.issues})

        title_over = "杯a杯b杯defgh"
        self.assertEqual(len(title_over), 10)
        r_over = api.evaluate_compliance(
            ComplianceRequest(title=title_over, pack=pack, keywords=("杯",))
        )
        density_issues = [i for i in r_over.issues if i.code == "KEYWORD_DENSITY_HIGH"]
        self.assertEqual(len(density_issues), 1)
        issue = density_issues[0]
        self.assertEqual(issue.deduction, DEDUCTIONS["KEYWORD_DENSITY_HIGH"])
        self.assertEqual(len(issue.spans), 3)
        for span in issue.spans:
            self.assertEqual(title_over[span.start:span.end], "杯")
        # Title length 10 < min? min_chars default 2, max 30 -> title ok; keyword covered -> score 100 - 6 = 94.
        self.assertEqual(r_over.score, 94)

    def test_coverage_low_issue_lists_missing_keywords(self) -> None:
        policy = KeywordPolicy(min_coverage_ratio=0.6, max_repeat_count=2, max_density_ratio=0.5)
        pack = make_pack(keyword_policy=policy)
        report = api.evaluate_compliance(
            ComplianceRequest(
                title="随行杯保温杯",
                pack=pack,
                keywords=("随行杯", "水杯", "便携"),
            )
        )
        low_issues = [i for i in report.issues if i.code == "KEYWORD_COVERAGE_LOW"]
        self.assertEqual(len(low_issues), 1)
        issue = low_issues[0]
        self.assertEqual(issue.deduction, DEDUCTIONS["KEYWORD_COVERAGE_LOW"])
        self.assertEqual(issue.category, "keyword")
        self.assertEqual(issue.spans, ())
        self.assertIn("水杯", issue.message_zh)
        self.assertIn("便携", issue.message_zh)
        self.assertEqual(report.keyword_report.coverage_ratio, 0.3333)

    def test_keyword_category_cap_24_applies_to_report_score(self) -> None:
        # Force many keyword deductions: coverage low (8) + several over-repeat (6 each).
        policy = KeywordPolicy(min_coverage_ratio=0.9, max_repeat_count=1, max_density_ratio=1.0)
        pack = make_pack(
            keyword_policy=policy,
            title_limits=TitleLimits(min_chars=1, max_chars=100),
        )
        report = api.evaluate_compliance(
            ComplianceRequest(
                title="alpha alpha beta beta gamma gamma",
                pack=pack,
                keywords=("alpha", "beta", "gamma", "delta"),
            )
        )
        kw_issues = [i for i in report.issues if i.category == "keyword"]
        raw_kw_deduction = sum(i.deduction for i in kw_issues)
        self.assertGreater(raw_kw_deduction, 24)
        self.assertEqual(report.score, 100 - 24)
        self.assertEqual(report.score, compute_score_from_issues(report.issues))
        self.assertEqual(report.grade, "C")


if __name__ == "__main__":
    unittest.main()
