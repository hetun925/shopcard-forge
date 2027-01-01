"""Local fixtures for viewer tests (stdlib + contracts; no sibling domain modules)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ByteEncoding,
    ComplianceIssue,
    ComplianceReport,
    CountMode,
    EmbeddedAsset,
    FitStatus,
    KeywordCount,
    KeywordReport,
    KIND_ORDER,
    PreviewBundle,
    RATIO_ORDER,
    Rect,
    RenderedArtifact,
    Severity,
    SuiteRenderResult,
    TextBoxLayout,
    TextSpan,
    TitleCheckResult,
    artifact_id_for,
    compute_score_from_issues,
    compute_title_metrics,
    grade_for_score,
    sha256_bytes,
)
from src.contracts.io import write_json_atomic


def load_xss_payloads() -> list[str]:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "xss_payloads.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    return list(data["payloads"])


def make_fake_png(aid: str, salt: int = 0) -> bytes:
    body = (f"viewer-test-payload:{aid}:{salt}:".encode("ascii")) + bytes(range(64))
    return b"\x89PNG\r\n\x1a\n" + body


def make_box(
    element_id: str,
    role: str,
    text: str,
    rect: Rect,
    *,
    fit_status: FitStatus = FitStatus.WRAPPED,
    overflow_px: int = 0,
    wcag_pass: bool = True,
    within_safe_area: bool = True,
    contrast_ratio: float = 7.25,
) -> TextBoxLayout:
    return TextBoxLayout(
        element_id=element_id,
        role=role,
        text=text,
        lines=(text,) if len(text) <= 12 else (text[: len(text) // 2], text[len(text) // 2 :]),
        box=rect,
        ink_box=rect,
        font_size_px=44,
        line_height_px=54,
        fit_status=fit_status,
        overflow_px=overflow_px,
        fg_hex="#FFFFFF",
        bg_hex="#264653" if wcag_pass else "#CFCFCF",
        contrast_ratio=contrast_ratio,
        is_large_text=True,  # large-text threshold tested via contract flag
        wcag_pass=wcag_pass,
        within_safe_area=within_safe_area,
    )


def default_boxes(width: int, height: int) -> tuple[TextBoxLayout, ...]:
    return (
        make_box(
            "title-ok",
            "title",
            "顶级双层隔热随行杯 大容量",
            Rect(int(width * 0.08), int(height * 0.08), int(width * 0.84), max(12, int(height * 0.10))),
            fit_status=FitStatus.WRAPPED,
            contrast_ratio=8.4,
        ),
        make_box(
            "title-overflow",
            "subtitle",
            "OverflowBox",
            Rect(int(width * 0.06), int(height * 0.22), int(width * 0.90), max(12, int(height * 0.07))),
            fit_status=FitStatus.OVERFLOW,
            overflow_px=14,
            contrast_ratio=6.1,
        ),
        make_box(
            "sub-low-contrast",
            "badge",
            "ContrastLow",
            Rect(int(width * 0.08), int(height * 0.33), max(20, int(width * 0.28)), max(10, int(height * 0.06))),
            wcag_pass=False,
            contrast_ratio=1.9,
        ),
        make_box(
            "point-outside-safe",
            "selling_point",
            "SafeEdge",
            Rect(4, max(0, height - int(height * 0.16)), max(20, int(width * 0.30)), max(10, int(height * 0.06))),
            within_safe_area=False,
            contrast_ratio=5.2,
        ),
    )


def build_manifest(specs: list[tuple[ArtifactKind, AspectRatio, int, int]]) -> SuiteRenderResult:
    ordered = sorted(specs, key=lambda s: (KIND_ORDER.index(s[0]), RATIO_ORDER.index(s[1])))
    artifacts = []
    for kind, ratio, width, height in ordered:
        aid = artifact_id_for(kind, ratio)
        raw = make_fake_png(aid)
        artifacts.append(
            RenderedArtifact(
                artifact_id=aid,
                kind=kind,
                ratio=ratio,
                width=width,
                height=height,
                png_rel_path=f"images/{aid}.png",
                sha256_png=sha256_bytes(raw),
                safe_area_px=Rect(int(width * 0.08), int(height * 0.08), int(width * 0.84), int(height * 0.78)),
                svg_rel_path=None,
                sha256_svg=None,
                text_boxes=default_boxes(width, height),
                warnings=(),
            )
        )
    return SuiteRenderResult(
        platform="generic",
        product_id="demo-vessel-001",
        rule_pack_id="generic-core",
        rule_pack_version="0.1.0",
        seed=42,
        artifacts=tuple(artifacts),
        warnings=("FONT_FALLBACK_ASCII", "TEXT_OVERFLOW", "FONT_FALLBACK_ASCII"),
    )


def make_rich_manifest() -> SuiteRenderResult:
    return build_manifest(
        [
            (ArtifactKind.SELLING_POINT, AspectRatio.R1_1, 1080, 1080),
            (ArtifactKind.SELLING_POINT, AspectRatio.R3_4, 1080, 1440),
            (ArtifactKind.COLOR_MATRIX, AspectRatio.R1_1, 1080, 1080),
            (ArtifactKind.SKU_COMPARE, AspectRatio.R1_1, 1080, 1080),
            (ArtifactKind.GEOMETRIC_DEMO, AspectRatio.R1_1, 1080, 1080),
            (ArtifactKind.GEOMETRIC_DEMO, AspectRatio.R3_4, 1080, 1440),
        ]
    )


def make_rich_report(manifest: SuiteRenderResult) -> ComplianceReport:
    title = "顶级双层隔热随行杯 大容量"
    metrics = compute_title_metrics(title, byte_encoding=ByteEncoding.UTF_8, count_mode=CountMode.CODEPOINT)
    title_check = TitleCheckResult(
        metrics=metrics,
        min_chars=6,
        max_chars=30,
        max_bytes=120,
        char_ok=True,
        byte_ok=True,
        lock_length=16,
        lock_ok=True,
        passed=True,
    )
    first_id = manifest.artifacts[0].artifact_id
    second_id = manifest.artifacts[1].artifact_id
    issues = (
        ComplianceIssue(
            code="BANNED_TERM_HIGH",
            category="banned",
            severity=Severity.ERROR,
            field="title",
            message_zh="标题命中极限词「顶级」，建议替换",
            message_en="Title contains high-severity extreme claim",
            deduction=15,
            spans=(TextSpan(0, 2), TextSpan(1, 3), TextSpan(6, 9)),
            suggestions=("优选", "高品质"),
        ),
        ComplianceIssue(
            code="TEXT_OVERFLOW",
            category="overflow",
            severity=Severity.ERROR,
            field="manifest",
            message_zh="副标题文本超出文本框 14px",
            message_en="Subtitle text overflows box",
            deduction=10,
            related_artifact_id=first_id,
            related_element_id="title-overflow",
        ),
        ComplianceIssue(
            code="CONTRAST_BELOW_WCAG",
            category="contrast",
            severity=Severity.WARNING,
            field="manifest",
            message_zh="徽标文字对比度低于 WCAG 阈值",
            message_en="Badge contrast below WCAG",
            deduction=10,
            related_artifact_id=second_id,
            related_element_id="sub-low-contrast",
        ),
        ComplianceIssue(
            code="INFO_CHECK_NOTE",
            category="keyword",
            severity=Severity.INFO,
            field="title",
            message_zh="提示性检查说明（零扣分）",
            message_en="Informational note",
            deduction=0,
            spans=(TextSpan(4, 6),),
            suggestions=("随行杯",),
        ),
    )
    score = compute_score_from_issues(issues)
    return ComplianceReport(
        platform="generic",
        rule_pack_id="generic-core",
        rule_pack_version="0.1.0",
        score=score,
        grade=grade_for_score(score),
        passed=score >= 80,
        pass_threshold=80,
        title_check=title_check,
        keyword_report=KeywordReport(
            total_keywords=4,
            counts=(
                KeywordCount(keyword="随行杯", count=1),
                KeywordCount(keyword="大容量", count=1),
            ),
            covered_keywords=("随行杯", "大容量"),
            missing_keywords=("保温", "便携"),
            coverage_ratio=0.5,
            max_single_count=1,
            keyword_score=50,
        ),
        issues=issues,
        suggested_title="优选双层隔热随行杯 大容量",
        warnings=("FONT_FALLBACK_ASCII",),
    )


def make_rich_bundle(*, with_report: bool = True, page_title: str = "shopcard-forge 离线审图台") -> PreviewBundle:
    manifest = make_rich_manifest()
    report = make_rich_report(manifest) if with_report else None
    assets = tuple(
        EmbeddedAsset(
            artifact_id=art.artifact_id,
            mime_type="image/png",
            data_base64=base64.b64encode(make_fake_png(art.artifact_id)).decode("ascii"),
            sha256=sha256_bytes(make_fake_png(art.artifact_id)),
        )
        for art in manifest.artifacts
    )
    return PreviewBundle(
        page_title=page_title,
        manifest=manifest,
        report=report,
        assets=assets,
    )


def write_real_png(path: Path, width: int, height: int, color: tuple[int, int, int]) -> bytes:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), color)
    img.save(path, format="PNG", optimize=False, compress_level=6)
    return path.read_bytes()


def make_disk_manifest_and_report(
    root: Path,
) -> tuple[Path, Path, SuiteRenderResult, ComplianceReport]:
    """Write two real PNG files plus matching manifest.json and report.json."""
    specs = [
        (ArtifactKind.SELLING_POINT, AspectRatio.R1_1, 120, 120, (38, 70, 83)),
        (ArtifactKind.COLOR_MATRIX, AspectRatio.R1_1, 160, 120, (90, 140, 120)),
    ]
    arts: list[RenderedArtifact] = []
    for kind, ratio, width, height, color in specs:
        aid = artifact_id_for(kind, ratio)
        png_rel = f"images/{aid}.png"
        png_bytes = write_real_png(root / png_rel, width, height, color)
        arts.append(
            RenderedArtifact(
                artifact_id=aid,
                kind=kind,
                ratio=ratio,
                width=width,
                height=height,
                png_rel_path=png_rel,
                sha256_png=sha256_bytes(png_bytes),
                safe_area_px=Rect(10, 10, width - 20, height - 20),
                svg_rel_path=None,
                sha256_svg=None,
                text_boxes=default_boxes(width, height),
                warnings=("FONT_FALLBACK_ASCII",),
            )
        )
    manifest = SuiteRenderResult(
        platform="generic",
        product_id="demo-vessel-001",
        rule_pack_id="generic-core",
        rule_pack_version="0.1.0",
        seed=42,
        artifacts=tuple(arts),
        warnings=("FONT_FALLBACK_ASCII",),
    )
    report = make_rich_report(manifest)
    manifest_path = root / "manifest.json"
    report_path = root / "report.json"
    write_json_atomic(manifest_path, manifest.to_dict())
    write_json_atomic(report_path, report.to_dict())
    return manifest_path, report_path, manifest, report
