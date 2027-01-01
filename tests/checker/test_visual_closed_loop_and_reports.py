"""Unit tests for visual findings, category caps, closed-loop re-check, and report outputs."""

from __future__ import annotations

import dataclasses
import json
import re
import tempfile
import unittest
from pathlib import Path

from src.checker import api
from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
    DEDUCTIONS,
    ErrorCode,
    FitStatus,
    ForgeError,
    Rect,
    ReportFormat,
    Severity,
    compute_score_from_issues,
    contrast_ratio,
    validate_payload,
)

from tests.checker._fixtures import make_artifact, make_box, make_manifest, make_pack


def _count_unescaped_pipes(line: str) -> int:
    return len(re.split(r"(?<!\\)\|", line))


class VisualFindingsTests(unittest.TestCase):
    def test_visual_issues_links_deductions_and_caps(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#777777", "#FFFFFF"), 4.478, places=3)

        box_overflow = make_box("title-overflow", overflow_px=12)
        box_contrast = make_box(
            "subtitle-contrast",
            fg_hex="#777777",
            bg_hex="#FFFFFF",
            wcag_pass=False,
            is_large_text=False,
        )
        self.assertFalse(box_contrast.wcag_pass)
        self.assertLess(box_contrast.contrast_ratio, 4.5)

        box_safe = make_box(
            "badge-safe",
            within_safe_area=False,
            ink_rect=Rect(10, 20, 300, 60),
        )
        box_multi = make_box(
            "both-bad",
            overflow_px=8,
            fit_status=FitStatus.OVERFLOW,
            fg_hex="#777777",
            bg_hex="#FFFFFF",
            wcag_pass=False,
            is_large_text=False,
        )

        art1 = make_artifact(
            ArtifactKind.SELLING_POINT,
            AspectRatio.R1_1,
            boxes=(box_overflow, box_contrast, box_safe),
        )
        art2 = make_artifact(
            ArtifactKind.COLOR_MATRIX,
            AspectRatio.R1_1,
            boxes=(box_multi,),
        )
        manifest = make_manifest(
            (art2, art1),
            warnings=("FONT_FALLBACK_ASCII", "FONT_FALLBACK_ASCII", "CUSTOM_LAYOUT_NOTE"),
        )
        pack = make_pack()
        report = api.evaluate_compliance(
            ComplianceRequest(
                title="双层隔热随行杯",
                pack=pack,
                keywords=(),
                manifest=manifest,
                pass_threshold=80,
            )
        )

        self.assertIn("FONT_FALLBACK_ASCII", report.warnings)
        self.assertEqual(report.warnings, ("FONT_FALLBACK_ASCII", "CUSTOM_LAYOUT_NOTE"))

        visual = [i for i in report.issues if i.related_artifact_id is not None]
        self.assertTrue(visual)
        for issue in visual:
            self.assertEqual(issue.field, "manifest")
            self.assertEqual(issue.spans, ())
            self.assertEqual(issue.deduction, DEDUCTIONS[issue.code])
            self.assertTrue(issue.message_zh and issue.message_en)

        by_key = {(i.code, i.related_artifact_id, i.related_element_id): i for i in visual}
        aid1 = art1.artifact_id
        aid2 = art2.artifact_id
        self.assertIn(("TEXT_OVERFLOW", aid1, "title-overflow"), by_key)
        self.assertIn(("CONTRAST_BELOW_WCAG", aid1, "subtitle-contrast"), by_key)
        self.assertIn(("SAFE_AREA_INTRUSION", aid1, "badge-safe"), by_key)
        self.assertIn(("TEXT_OVERFLOW", aid2, "both-bad"), by_key)
        self.assertIn(("CONTRAST_BELOW_WCAG", aid2, "both-bad"), by_key)

        self.assertEqual(by_key[("TEXT_OVERFLOW", aid1, "title-overflow")].category, "overflow")
        self.assertEqual(by_key[("CONTRAST_BELOW_WCAG", aid1, "subtitle-contrast")].category, "contrast")
        self.assertEqual(by_key[("SAFE_AREA_INTRUSION", aid1, "badge-safe")].category, "safe_area")

        contrast_msg = by_key[("CONTRAST_BELOW_WCAG", aid1, "subtitle-contrast")].message_zh
        self.assertIn("4.5", contrast_msg)
        self.assertIn("12", by_key[("TEXT_OVERFLOW", aid1, "title-overflow")].message_zh)

        # Issue ordering matches the deterministic contract sort key.
        keys = [
            (
                i.category,
                -i.deduction,
                i.code,
                i.field,
                i.related_artifact_id or "",
                i.related_element_id or "",
            )
            for i in report.issues
        ]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(report.score, compute_score_from_issues(report.issues))

    def test_overflow_category_cap_30_with_20_boxes(self) -> None:
        boxes = tuple(make_box(f"overflow-{i:02d}", overflow_px=12) for i in range(20))
        manifest = make_manifest(
            (make_artifact(ArtifactKind.SELLING_POINT, AspectRatio.R1_1, boxes=boxes),)
        )
        report = api.evaluate_compliance(
            ComplianceRequest(
                title="双层隔热随行杯",
                pack=make_pack(),
                keywords=(),
                manifest=manifest,
                pass_threshold=80,
            )
        )
        overflow_issues = [i for i in report.issues if i.code == "TEXT_OVERFLOW"]
        self.assertEqual(len(overflow_issues), 20)
        self.assertEqual(sum(i.deduction for i in overflow_issues), 200)
        self.assertEqual(len(report.issues), 20)
        self.assertEqual(report.score, 70)
        self.assertEqual(report.grade, "C")
        self.assertFalse(report.passed)
        self.assertEqual(report.score, compute_score_from_issues(report.issues))


class ClosedLoopRecheckTests(unittest.TestCase):
    def test_suggested_title_rescores_higher_and_satisfies_lock(self) -> None:
        pack = make_pack()
        title = "顶级限时赠保温杯"
        lock = api.lock_length_from_original(title, pack)
        req1 = ComplianceRequest(
            title=title,
            pack=pack,
            keywords=("保温杯",),
            lock_length=lock,
            pass_threshold=80,
        )
        report1 = api.evaluate_compliance(req1)
        self.assertLess(report1.score, 80)
        self.assertFalse(report1.passed)
        self.assertNotIn("顶级", report1.suggested_title)
        self.assertNotIn("赠", report1.suggested_title)

        req2 = ComplianceRequest(
            title=report1.suggested_title,
            pack=pack,
            keywords=("保温杯",),
            lock_length=lock,
            pass_threshold=80,
        )
        report2 = api.evaluate_compliance(req2)
        self.assertGreater(report2.score, report1.score)
        self.assertTrue(report2.title_check.lock_ok)
        self.assertTrue(report2.title_check.passed)
        self.assertTrue(report2.passed)
        self.assertNotIn("限时", report2.suggested_title)
        self.assertEqual(api.count_title(report2.suggested_title, pack).comparable_count, lock)


class MarkdownAndWriteTests(unittest.TestCase):
    def _dirty_report(self) -> ComplianceReport:
        pack = make_pack()
        manifest = make_manifest(warnings=("FONT_FALLBACK_ASCII",))
        base = api.evaluate_compliance(
            ComplianceRequest(
                title="顶级双层随行杯 赠",
                pack=pack,
                keywords=("随行杯", "不存在的词"),
                manifest=manifest,
            )
        )
        dirty_issue = ComplianceIssue(
            code="BANNED_TERM_HIGH",
            category="banned",
            severity=Severity.ERROR,
            field="title",
            message_zh="左侧|右侧\n第二行带`反引号`与\\符号",
            message_en="pipe | and newline\nsecond",
            deduction=15,
            spans=(),
            suggestions=("优选|方案A", "换行\n方案B"),
        )
        return dataclasses.replace(base, issues=(dirty_issue,) + tuple(base.issues))

    def test_markdown_structure_escaping_determinism_and_no_timestamp(self) -> None:
        report = self._dirty_report()
        md1 = api.render_markdown_report(report)
        md2 = api.render_markdown_report(report)

        self.assertEqual(md1, md2)
        self.assertEqual(md1.encode("utf-8"), md2.encode("utf-8"))
        self.assertNotIn("\r", md1)
        self.assertTrue(md1.endswith("\n"))
        self.assertFalse(md1.endswith("\n\n"))

        self.assertIn("# shopcard-forge 合规体检报告", md1)
        self.assertIn("一键替换建议", md1)
        self.assertIn("```text", md1)
        self.assertIn(report.suggested_title, md1)
        self.assertIn(report.scoring_policy_version, md1)
        self.assertIn("FONT_FALLBACK_ASCII", md1)
        self.assertIn("左", md1)

        # Escaped pipe appears and raw pipe never splits cells into extra columns.
        self.assertIn("左侧\\|右侧 第二行带'反引号'与\\符号", md1)
        self.assertNotIn("```text\n\n", md1)
        table_blocks: list[list[int]] = []
        current: list[int] = []
        for line in md1.split("\n"):
            if line.startswith("|"):
                current.append(_count_unescaped_pipes(line))
                self.assertNotIn("`", line)
            else:
                if current:
                    table_blocks.append(current)
                    current = []
        if current:
            table_blocks.append(current)
        self.assertGreaterEqual(len(table_blocks), 4)
        for counts in table_blocks:
            self.assertGreater(len(counts), 1)
            self.assertEqual(len(set(counts)), 1, counts)

        # No wall-clock timestamps.
        self.assertIsNone(re.search(r"\b\d{4}-\d{2}-\d{2}\b", md1))
        self.assertIsNone(re.search(r"\b\d{2}:\d{2}:\d{2}\b", md1))

        # No email or absolute drive paths (patterns assembled without forbidden literals).
        email_re = re.compile(r"[A-Za-z0-9._%+-]+" + chr(64) + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        drive_re = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]" + chr(58) + r"[\\/]")
        self.assertIsNone(email_re.search(md1))
        self.assertIsNone(drive_re.search(md1))

    def test_markdown_clean_report_writes_expected_phrase(self) -> None:
        report = api.evaluate_compliance(
            ComplianceRequest(
                title="双层隔热随行杯",
                pack=make_pack(),
                keywords=(),
            )
        )
        self.assertEqual(report.issues, ())
        md = api.render_markdown_report(report)
        self.assertIn("未发现扣分问题", md)
        self.assertNotIn("\r", md)

    def test_write_reports_canonical_order_schema_roundtrip_and_no_tmp_left(self) -> None:
        report = self._dirty_report()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "reports"
            written = api.write_reports(
                report,
                out,
                formats=(ReportFormat.MARKDOWN, ReportFormat.JSON),
            )
            self.assertEqual(written, ("report.json", "report.md"))
            names = sorted(p.name for p in out.iterdir())
            self.assertEqual(names, ["report.json", "report.md"])
            for p in out.iterdir():
                self.assertFalse(p.name.endswith(".tmp"))
                self.assertFalse(p.name.startswith(".report"))

            raw_json = (out / "report.json").read_bytes()
            self.assertNotIn(b"\r", raw_json)
            self.assertTrue(raw_json.endswith(b"\n"))
            data = json.loads(raw_json.decode("utf-8"))
            validate_payload(data, "compliance_report.schema.json")
            self.assertEqual(ComplianceReport.from_dict(data), report)
            self.assertEqual(ComplianceReport.from_dict(data, validate=True), report)

            raw_md = (out / "report.md").read_bytes()
            self.assertNotIn(b"\r", raw_md)
            self.assertEqual(raw_md.decode("utf-8"), api.render_markdown_report(report))

            # Passing strings and reversed order still yields canonical tuple order.
            written2 = api.write_reports(report, out, formats=("markdown", "json"))  # type: ignore[arg-type]
            self.assertEqual(written2, ("report.json", "report.md"))

    def test_write_reports_subsets_empty_and_invalid_formats(self) -> None:
        report = self._dirty_report()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            md_only = root / "md_only"
            self.assertEqual(api.write_reports(report, md_only, formats=(ReportFormat.MARKDOWN,)), ("report.md",))
            self.assertEqual([p.name for p in md_only.iterdir()], ["report.md"])

            json_only = root / "json_only"
            self.assertEqual(api.write_reports(report, json_only, formats=("json",)), ("report.json",))  # type: ignore[arg-type]
            self.assertEqual([p.name for p in json_only.iterdir()], ["report.json"])

            dup = root / "dup"
            self.assertEqual(
                api.write_reports(report, dup, formats=(ReportFormat.JSON, "json")),  # type: ignore[arg-type]
                ("report.json",),
            )

            empty_dir = root / "empty"
            self.assertEqual(api.write_reports(report, empty_dir, formats=()), ())
            self.assertFalse(empty_dir.exists())

            bad_dir = root / "bad"
            for bad in (("xml",), ("JSON",), (123,)):
                with self.subTest(bad=bad):
                    with self.assertRaises(ForgeError) as ctx:
                        api.write_reports(report, bad_dir, formats=bad)  # type: ignore[arg-type]
                    self.assertEqual(ctx.exception.code, ErrorCode.INVALID_ARGUMENT)
            self.assertFalse(bad_dir.exists())


if __name__ == "__main__":
    unittest.main()
