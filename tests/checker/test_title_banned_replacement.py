"""Unit tests for title limits, banned scanning, and length-locked replacement."""

from __future__ import annotations

import unittest

from src.checker import api
from src.contracts import (
    ByteEncoding,
    BannedTermRule,
    ComplianceRequest,
    CountMode,
    ErrorCode,
    ForgeError,
    MatchMode,
    Severity,
    TermCategory,
    TermSeverity,
    TitleLimits,
    compute_score_from_issues,
)

from tests.checker._fixtures import make_pack


def _limits(
    *,
    min_chars: int = 2,
    max_chars: int = 30,
    max_bytes: int | None = None,
    byte_encoding: ByteEncoding = ByteEncoding.UTF_8,
    count_mode: CountMode = CountMode.CODEPOINT,
) -> TitleLimits:
    return TitleLimits(
        min_chars=min_chars,
        max_chars=max_chars,
        max_bytes=max_bytes,
        byte_encoding=byte_encoding,
        count_mode=count_mode,
    )


def _rule(
    term: str,
    replacements: tuple[str, ...],
    *,
    severity: TermSeverity = TermSeverity.HIGH,
    match_mode: MatchMode = MatchMode.SUBSTRING,
) -> BannedTermRule:
    return BannedTermRule(
        term=term,
        category=TermCategory.EXTREME,
        severity=severity,
        replacements=replacements,
        match_mode=match_mode,
    )


class TitleCheckTests(unittest.TestCase):
    def test_count_title_emoji_codepoint_vs_utf16(self) -> None:
        text = "杯🥤A"
        pack_cp = make_pack(title_limits=_limits(count_mode=CountMode.CODEPOINT))
        pack_u16 = make_pack(title_limits=_limits(count_mode=CountMode.UTF16_UNIT))
        m_cp = api.count_title(text, pack_cp)
        self.assertEqual(m_cp.codepoint_count, 3)
        self.assertEqual(m_cp.utf16_units, 4)
        self.assertEqual(m_cp.comparable_count, 3)
        self.assertEqual(m_cp.byte_count, 8)
        self.assertEqual(m_cp.byte_encoding, ByteEncoding.UTF_8)
        self.assertEqual(m_cp.count_mode, CountMode.CODEPOINT)
        m_u16 = api.count_title(text, pack_u16)
        self.assertEqual(m_u16.comparable_count, 4)
        self.assertEqual(m_u16.count_mode, CountMode.UTF16_UNIT)
        self.assertEqual(api.lock_length_from_original(text, pack_cp), 3)
        self.assertEqual(api.lock_length_from_original(text, pack_u16), 4)

    def test_emoji_char_boundary_differs_by_count_mode(self) -> None:
        pack_cp = make_pack(title_limits=_limits(min_chars=3, max_chars=3, count_mode=CountMode.CODEPOINT))
        pack_u16 = make_pack(title_limits=_limits(min_chars=3, max_chars=3, count_mode=CountMode.UTF16_UNIT))
        r_cp = api.check_title("杯🥤A", pack_cp)
        r_u16 = api.check_title("杯🥤A", pack_u16)
        self.assertTrue(r_cp.char_ok)
        self.assertTrue(r_cp.passed)
        self.assertFalse(r_u16.char_ok)
        self.assertFalse(r_u16.passed)

    def test_utf8_and_gbk_byte_limits_exact_and_plus_one(self) -> None:
        # UTF-8: "杯" is 3 bytes, "a" is 1 byte -> "杯a" is 4 bytes.
        pack_utf8_ok = make_pack(
            title_limits=_limits(max_bytes=4, byte_encoding=ByteEncoding.UTF_8)
        )
        pack_utf8_fail = make_pack(
            title_limits=_limits(max_bytes=3, byte_encoding=ByteEncoding.UTF_8)
        )
        self.assertTrue(api.check_title("杯a", pack_utf8_ok).byte_ok)
        self.assertFalse(api.check_title("杯a", pack_utf8_fail).byte_ok)

        # GBK: "杯" is 2 bytes, "a" is 1 byte -> "杯a" is 3 bytes.
        pack_gbk_ok = make_pack(
            title_limits=_limits(max_bytes=3, byte_encoding=ByteEncoding.GBK)
        )
        pack_gbk_fail = make_pack(
            title_limits=_limits(max_bytes=2, byte_encoding=ByteEncoding.GBK)
        )
        ok_res = api.check_title("杯a", pack_gbk_ok)
        fail_res = api.check_title("杯a", pack_gbk_fail)
        self.assertEqual(ok_res.metrics.byte_count, 3)
        self.assertEqual(ok_res.metrics.byte_encoding, ByteEncoding.GBK)
        self.assertTrue(ok_res.byte_ok)
        self.assertFalse(fail_res.byte_ok)

        # Unencodable emoji in GBK is conservatively counted per contract helper (2 bytes).
        emoji_gbk = api.count_title("🥤", pack_gbk_ok)
        self.assertEqual(emoji_gbk.byte_count, 2)

    def test_max_bytes_none_means_unbounded(self) -> None:
        pack = make_pack(title_limits=_limits(max_bytes=None, max_chars=30))
        res = api.check_title("长" * 25, pack)
        self.assertIsNone(res.max_bytes)
        self.assertTrue(res.byte_ok)
        self.assertTrue(res.passed)

    def test_lock_length_and_passed_invariant_matrix(self) -> None:
        cases = (
            ("杯🥤A", _limits(min_chars=3, max_chars=3), 3, True),
            ("杯🥤A", _limits(min_chars=3, max_chars=3), 4, False),
            ("杯🥤A", _limits(min_chars=4, max_chars=4), 3, False),
            ("杯a", _limits(min_chars=1, max_chars=10, max_bytes=4), None, True),
            ("杯a", _limits(min_chars=1, max_chars=10, max_bytes=3), None, False),
            ("杯a", _limits(min_chars=1, max_chars=10, max_bytes=3), 2, False),
            ("", _limits(min_chars=0, max_chars=5), 0, True),
            ("短", _limits(min_chars=2, max_chars=5), 1, False),
            ("超长标题文字内容十二个字符数", _limits(min_chars=1, max_chars=5), None, False),
        )
        for title, limits, lock, expected in cases:
            with self.subTest(title=title, limits=limits, lock=lock):
                pack = make_pack(title_limits=limits)
                res = api.check_title(title, pack, lock_length=lock)
                self.assertEqual(res.passed, res.char_ok and res.byte_ok and res.lock_ok)
                self.assertEqual(res.passed, expected)
                self.assertEqual(res.min_chars, limits.min_chars)
                self.assertEqual(res.max_chars, limits.max_chars)
                self.assertEqual(res.max_bytes, limits.max_bytes)
                self.assertEqual(res.lock_length, lock)

    def test_invalid_lock_length_raises_invalid_argument(self) -> None:
        pack = make_pack()
        for bad in (-1, True, False, 1.5, "3"):
            with self.subTest(bad=bad):
                with self.assertRaises(ForgeError) as ctx:
                    api.check_title("测试标题", pack, lock_length=bad)  # type: ignore[arg-type]
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_ARGUMENT)

    def test_title_limit_issue_codes_in_report(self) -> None:
        pack_short = make_pack(title_limits=_limits(min_chars=5, max_chars=10))
        rep_short = api.evaluate_compliance(
            ComplianceRequest(title="短标题", pack=pack_short, keywords=())
        )
        self.assertIn("TITLE_CHAR_MIN", {i.code for i in rep_short.issues})

        pack_long = make_pack(title_limits=_limits(min_chars=1, max_chars=4))
        rep_long = api.evaluate_compliance(
            ComplianceRequest(title="这是一个超长的标题文字", pack=pack_long, keywords=())
        )
        self.assertIn("TITLE_CHAR_MAX", {i.code for i in rep_long.issues})

        pack_byte = make_pack(
            title_limits=_limits(min_chars=1, max_chars=20, max_bytes=5, byte_encoding=ByteEncoding.UTF_8)
        )
        rep_byte = api.evaluate_compliance(
            ComplianceRequest(title="杯杯", pack=pack_byte, keywords=())
        )
        byte_issues = [i for i in rep_byte.issues if i.code == "TITLE_BYTE_MAX"]
        self.assertEqual(len(byte_issues), 1)
        self.assertIn("6", byte_issues[0].message_zh)
        self.assertIn("5", byte_issues[0].message_zh)
        self.assertIn("utf-8", byte_issues[0].message_zh)

        rep_lock = api.evaluate_compliance(
            ComplianceRequest(title="普通标题文字", pack=make_pack(), lock_length=3, keywords=())
        )
        lock_issues = [i for i in rep_lock.issues if i.code == "TITLE_LOCK_MISMATCH"]
        self.assertEqual(len(lock_issues), 1)
        self.assertIn("3", lock_issues[0].message_zh)
        for issue in rep_lock.issues:
            self.assertTrue(issue.message_zh)
            self.assertTrue(issue.message_en)
            self.assertEqual(issue.deduction, issue.deduction)


class BannedScanTests(unittest.TestCase):
    def test_multiple_hits_merge_into_one_issue_with_exact_spans(self) -> None:
        pack = make_pack()
        text = "顶级好杯顶级保温限时秒杀赠"
        issues = api.scan_banned_terms(text, pack)
        by_code = {}
        for issue in issues:
            by_code.setdefault(issue.code, []).append(issue)
        self.assertEqual(len(by_code["BANNED_TERM_HIGH"]), 1)
        high_issue = by_code["BANNED_TERM_HIGH"][0]
        self.assertEqual(len(high_issue.spans), 2)
        for span in high_issue.spans:
            self.assertEqual(text[span.start:span.end], "顶级")
        self.assertEqual(high_issue.deduction, 15)
        self.assertEqual(high_issue.severity, Severity.ERROR)
        self.assertEqual(high_issue.category, "banned")
        self.assertEqual(high_issue.suggestions, ("优选",))
        self.assertIsNone(high_issue.related_artifact_id)
        self.assertIsNone(high_issue.related_element_id)

        # Sorting by first span start then rule index.
        starts = [issue.spans[0].start for issue in issues]
        self.assertEqual(starts, sorted(starts))

        # Each span slice reconstructs the exact matched token.
        all_slices = sorted(text[s.start:s.end] for i in issues for s in i.spans)
        self.assertEqual(all_slices, sorted(["顶级", "顶级", "限时", "赠"]))

    def test_severities_and_deductions_high_medium_low(self) -> None:
        pack = make_pack()
        issues = api.scan_banned_terms("顶级 限时 绝版", pack)
        mapping = {issue.code: issue for issue in issues}
        self.assertEqual(set(mapping), {"BANNED_TERM_HIGH", "BANNED_TERM_MEDIUM", "BANNED_TERM_LOW"})
        self.assertEqual(mapping["BANNED_TERM_HIGH"].deduction, 15)
        self.assertEqual(mapping["BANNED_TERM_HIGH"].severity, Severity.ERROR)
        self.assertEqual(mapping["BANNED_TERM_MEDIUM"].deduction, 8)
        self.assertEqual(mapping["BANNED_TERM_MEDIUM"].severity, Severity.WARNING)
        self.assertEqual(mapping["BANNED_TERM_LOW"].deduction, 4)
        self.assertEqual(mapping["BANNED_TERM_LOW"].severity, Severity.WARNING)
        for issue in issues:
            self.assertTrue(issue.message_zh and issue.message_en)
            self.assertNotIn("\n", issue.message_zh + issue.message_en)
            self.assertNotIn("\r", issue.message_zh + issue.message_en)

    def test_word_boundary_best_never_hits_embedded_words(self) -> None:
        pack = make_pack()
        positive = {
            "best price": (0, 4),
            "The best!": (4, 8),
            "BEST": (0, 4),
        }
        for text, expected_span in positive.items():
            with self.subTest(positive=text):
                issues = api.scan_banned_terms(text, pack)
                high = [i for i in issues if i.code == "BANNED_TERM_HIGH"]
                self.assertEqual(len(high), 1)
                self.assertEqual(len(high[0].spans), 1)
                span = high[0].spans[0]
                self.assertEqual((span.start, span.end), expected_span)
                self.assertEqual(text[span.start:span.end].lower(), "best")

        for text in ("bestow", "ambient", "thebest", "best_1", "best2", "2best", "_best"):
            with self.subTest(negative=text):
                self.assertEqual(api.scan_banned_terms(text, pack), ())

        multi = api.scan_banned_terms("best and BEST and Best", pack)
        self.assertEqual(len(multi), 1)
        self.assertEqual(len(multi[0].spans), 3)
        self.assertEqual(
            [span.start for span in multi[0].spans],
            [0, 9, 18],
        )

    def test_field_paths_and_empty_fields_in_report(self) -> None:
        pack = make_pack()
        sub_issues = api.scan_banned_terms("顶级副标题", pack, field="subtitle")
        self.assertTrue(all(i.field == "subtitle" for i in sub_issues))

        rep = api.evaluate_compliance(
            ComplianceRequest(
                title="干净主标题",
                pack=pack,
                subtitle="副标题有顶级",
                selling_points=("正常卖点", "", "卖点含赠字"),
                keywords=(),
            )
        )
        banned = [i for i in rep.issues if i.category == "banned"]
        fields_by_code = {}
        for issue in banned:
            fields_by_code.setdefault(issue.code, set()).add(issue.field)
        self.assertEqual(fields_by_code.get("BANNED_TERM_HIGH"), {"subtitle"})
        low_fields = fields_by_code.get("BANNED_TERM_LOW", set())
        self.assertEqual(low_fields, {"selling_points[2]"})

    def test_empty_text_and_duplicate_rule_terms_do_not_crash(self) -> None:
        pack = make_pack()
        self.assertEqual(api.scan_banned_terms("", pack), ())
        dup_pack = make_pack(
            banned_terms=(
                _rule("顶级", ("优选",)),
                _rule("顶级", ("精选",), severity=TermSeverity.MEDIUM),
            )
        )
        issues = api.scan_banned_terms("顶级", dup_pack)
        self.assertEqual(len(issues), 2)
        self.assertEqual([i.suggestions for i in issues], [("优选",), ("精选",)])


class ReplacementTests(unittest.TestCase):
    def test_zh_demo_replacements_under_lock(self) -> None:
        pack = make_pack()
        original = "顶级保温杯赠"
        lock = api.lock_length_from_original(original, pack)
        self.assertEqual(lock, len(original))
        self.assertEqual(lock, 6)
        res = api.suggest_replacement(original, pack, lock_length=lock)
        self.assertEqual(res.text, "优选保温杯享")
        self.assertEqual(res.original_text, original)
        self.assertEqual(api.count_title(res.text, pack).comparable_count, lock)
        self.assertEqual(res.skipped_due_to_lock, ())
        self.assertEqual(len(res.applied), 2)
        for cand in res.applied:
            self.assertEqual(original[cand.start:cand.end], cand.original)

    def test_count_mode_parity_for_replacement_length_lock(self) -> None:
        # "🥤杯" is 2 codepoints but 3 UTF-16 units; "优选" is 2 codepoints / 2 UTF-16 units.
        pack = make_pack(
            title_limits=_limits(count_mode=CountMode.CODEPOINT),
            banned_terms=(_rule("顶级", ("🥤杯", "优选")),),
        )
        pack_u16 = make_pack(
            title_limits=_limits(count_mode=CountMode.UTF16_UNIT),
            banned_terms=(_rule("顶级", ("🥤杯", "优选")),),
        )
        self.assertEqual(api.suggest_replacement("顶级", pack, lock_length=2).text, "🥤杯")
        res_u16 = api.suggest_replacement("顶级", pack_u16, lock_length=2)
        self.assertEqual(res_u16.text, "优选")
        self.assertEqual(api.count_title(res_u16.text, pack_u16).comparable_count, 2)

        # 1 codepoint emoji (2 UTF-16 units) matches 2 UTF-16 units in utf16 mode only.
        emoji_rule_pack = make_pack(
            title_limits=_limits(count_mode=CountMode.UTF16_UNIT),
            banned_terms=(_rule("顶级", ("🥤",)),),
        )
        self.assertEqual(api.suggest_replacement("顶级", emoji_rule_pack, lock_length=2).text, "🥤")
        cp_pack = make_pack(
            title_limits=_limits(count_mode=CountMode.CODEPOINT),
            banned_terms=(_rule("顶级", ("🥤",)),),
        )
        cp_res = api.suggest_replacement("顶级", cp_pack, lock_length=2)
        self.assertEqual(cp_res.text, "顶级")
        self.assertEqual(cp_res.skipped_due_to_lock, ("顶级",))

    def test_unequal_first_candidate_and_equal_second_candidate(self) -> None:
        pack = make_pack(banned_terms=(_rule("顶级", ("超级优选", "优选")),))
        without_lock = api.suggest_replacement("顶级杯", pack)
        self.assertEqual(without_lock.text, "超级优选杯")
        self.assertEqual(without_lock.skipped_due_to_lock, ())

        with_lock = api.suggest_replacement("顶级杯", pack, lock_length=3)
        self.assertEqual(with_lock.text, "优选杯")
        self.assertEqual(api.count_title(with_lock.text, pack).comparable_count, 3)
        self.assertEqual(with_lock.skipped_due_to_lock, ())

    def test_all_candidates_unequal_reports_zero_deduction_info_issue(self) -> None:
        pack = make_pack(
            banned_terms=(
                _rule("顶级", ("超级优选", "至尊优选"), severity=TermSeverity.HIGH),
                _rule("赠", ("尽情享用好礼",), severity=TermSeverity.LOW),
            )
        )
        res = api.suggest_replacement("顶级赠顶级", pack, lock_length=5)
        self.assertEqual(res.text, "顶级赠顶级")
        self.assertEqual(res.applied, ())
        self.assertEqual(res.skipped_due_to_lock, ("顶级", "赠"))

        report = api.evaluate_compliance(
            ComplianceRequest(
                title="顶级赠",
                pack=pack,
                lock_length=3,
                keywords=(),
                pass_threshold=80,
            )
        )
        info_issues = [i for i in report.issues if i.code == "REPLACE_SKIPPED_BY_LOCK"]
        self.assertEqual(len(info_issues), 1)
        info = info_issues[0]
        self.assertEqual(info.deduction, 0)
        self.assertEqual(info.severity, Severity.INFO)
        self.assertEqual(info.category, "title")
        self.assertEqual(report.score, compute_score_from_issues(report.issues))
        without_info = tuple(i for i in report.issues if i.code != "REPLACE_SKIPPED_BY_LOCK")
        self.assertEqual(report.score, compute_score_from_issues(without_info))
        # Only banned deductions apply: 15 (顶级 high) + 4 (赠 low) = 19 -> score 81.
        self.assertEqual(report.score, 81)

    def test_overlap_longest_span_first_and_non_overlap(self) -> None:
        zeng = _rule("赠", ("享",), severity=TermSeverity.LOW)
        zengsong = _rule("赠送", ("享礼",), severity=TermSeverity.LOW)

        for rules in ((zeng, zengsong), (zengsong, zeng)):
            pack = make_pack(banned_terms=rules)
            res = api.suggest_replacement("赠送活动赠", pack, lock_length=5)
            self.assertEqual(res.text, "享礼活动享")
            self.assertEqual(len(res.applied), 2)
            first, second = res.applied
            self.assertEqual((first.start, first.end, first.original, first.replacement), (0, 2, "赠送", "享礼"))
            self.assertEqual((second.start, second.end, second.original, second.replacement), (4, 5, "赠", "享"))
            self.assertGreaterEqual(second.start, first.end)
            self.assertEqual(res.skipped_due_to_lock, ())

        # Same-start tie breaks by rule_index when spans have equal length.
        dup_pack = make_pack(
            banned_terms=(
                _rule("顶级", ("优选",)),
                _rule("顶级", ("精选",)),
            )
        )
        self.assertEqual(api.suggest_replacement("顶级", dup_pack).text, "优选")

    def test_skip_no_effect_replacement_equal_to_original_segment(self) -> None:
        pack = make_pack(
            banned_terms=(
                BannedTermRule(
                    term="best",
                    category=TermCategory.EXTREME,
                    severity=TermSeverity.HIGH,
                    replacements=("Best", "fine"),
                    match_mode=MatchMode.WORD_BOUNDARY,
                ),
            )
        )
        res = api.suggest_replacement("Best", pack, lock_length=4)
        self.assertEqual(res.text, "fine")


if __name__ == "__main__":
    unittest.main()
