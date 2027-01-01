"""Frozen public API for the compliance checker. Owned by feat/compliance-checker."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from src.contracts import (
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
    KeywordReport,
    ReplacementResult,
    ReportFormat,
    RulePack,
    TitleCheckResult,
    TitleMetrics,
    not_implemented,
)


def count_title(text: str, pack: RulePack) -> TitleMetrics:
    raise not_implemented("checker.count_title")


def lock_length_from_original(original: str, pack: RulePack) -> int:
    raise not_implemented("checker.lock_length_from_original")


def check_title(
    title: str,
    pack: RulePack,
    *,
    lock_length: int | None = None,
    field: str = "title",
) -> TitleCheckResult:
    raise not_implemented("checker.check_title")


def scan_banned_terms(
    text: str,
    pack: RulePack,
    *,
    field: str = "title",
) -> tuple[ComplianceIssue, ...]:
    raise not_implemented("checker.scan_banned_terms")


def suggest_replacement(
    text: str,
    pack: RulePack,
    *,
    lock_length: int | None = None,
) -> ReplacementResult:
    raise not_implemented("checker.suggest_replacement")


def score_keywords(
    text: str,
    keywords: Sequence[str],
    pack: RulePack,
) -> KeywordReport:
    raise not_implemented("checker.score_keywords")


def evaluate_compliance(request: ComplianceRequest) -> ComplianceReport:
    raise not_implemented("checker.evaluate_compliance")


def render_markdown_report(report: ComplianceReport) -> str:
    raise not_implemented("checker.render_markdown_report")


def write_reports(
    report: ComplianceReport,
    output_dir: Path,
    *,
    formats: tuple[ReportFormat, ...] = (ReportFormat.JSON, ReportFormat.MARKDOWN),
) -> tuple[str, ...]:
    raise not_implemented("checker.write_reports")
