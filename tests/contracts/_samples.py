"""Reusable valid contract fixtures built from real frozen dataclasses."""

from __future__ import annotations

import base64

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ByteEncoding,
    BannedTermRule,
    CanvasPreset,
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
    CountMode,
    EmbeddedAsset,
    FitStatus,
    KeywordCount,
    KeywordReport,
    MatchMode,
    PreviewBundle,
    Rect,
    RenderedArtifact,
    RenderOptions,
    RulePack,
    Severity,
    SuiteRenderResult,
    SafeAreaRatios,
    TermCategory,
    TermSeverity,
    TextBoxLayout,
    TextSpan,
    TitleCheckResult,
    TitleLimits,
    artifact_id_for,
    canonical_kinds,
    canonical_ratios,
    compute_score_from_issues,
    compute_title_metrics,
    contrast_ratio,
    grade_for_score,
    sha256_bytes,
)
from src.demo_data import make_demo_product


def sample_rule_pack(platform_id: str = "generic", language: str = "zh-CN") -> RulePack:
    return RulePack(
        platform_id=platform_id,
        pack_id=f"{platform_id.replace('_', '-')}-core",
        version="0.1.0",
        display_name_zh="通用基线" if language == "zh-CN" else "英文基线",
        display_name_en="Generic Baseline" if language == "zh-CN" else "English Baseline",
        language=language,
        title_limits=TitleLimits(
            min_chars=6,
            max_chars=30,
            max_bytes=90,
            byte_encoding=ByteEncoding.UTF_8,
            count_mode=CountMode.CODEPOINT,
        ),
        safe_area_1x1=SafeAreaRatios(top=0.08, right=0.08, bottom=0.10, left=0.08),
        safe_area_3x4=SafeAreaRatios(top=0.08, right=0.08, bottom=0.14, left=0.08),
        canvas_presets=(
            CanvasPreset(ratio=AspectRatio.R1_1, width=1080, height=1080),
            CanvasPreset(ratio=AspectRatio.R3_4, width=1080, height=1440),
        ),
        source_note="Original conservative engineering heuristic baseline for contract tests.",
        banned_terms=(
            BannedTermRule(
                term="顶级",
                category=TermCategory.EXTREME,
                severity=TermSeverity.HIGH,
                replacements=("优选",),
                match_mode=MatchMode.SUBSTRING,
            ),
            BannedTermRule(
                term="赠",
                category=TermCategory.INDUCEMENT,
                severity=TermSeverity.LOW,
                replacements=("享",),
                match_mode=MatchMode.SUBSTRING,
            ),
        ),
    )


def sample_product():
    return make_demo_product(color_count=6, include_demo_risk=True, locale="zh-CN")


def sample_text_box(
    element_id: str = "title-1",
    *,
    overflow_px: int = 0,
    wcag_pass: bool = True,
    within_safe_area: bool = True,
) -> TextBoxLayout:
    text = "双层隔热随行杯"
    ratio = round(contrast_ratio("#FFFFFF", "#264653" if wcag_pass else "#B5B5B5"), 4)
    bg = "#264653" if wcag_pass else "#B5B5B5"
    ink = Rect(105, 110, 180 if overflow_px else 120, 70 if overflow_px else 40)
    return TextBoxLayout(
        element_id=element_id,
        role="title",
        text=text,
        lines=("双层隔热", "随行杯"),
        box=Rect(100, 100, 100 if overflow_px else 600, 60 if overflow_px else 140),
        ink_box=ink,
        font_size_px=40 if overflow_px else 44,
        line_height_px=52,
        fit_status=FitStatus.OVERFLOW if overflow_px > 0 else FitStatus.SHRUNK,
        overflow_px=overflow_px,
        fg_hex="#FFFFFF",
        bg_hex=bg,
        contrast_ratio=ratio,
        is_large_text=True,
        wcag_pass=wcag_pass,
        within_safe_area=within_safe_area,
    )


def sample_artifact(
    kind: ArtifactKind = ArtifactKind.SELLING_POINT,
    ratio: AspectRatio = AspectRatio.R1_1,
    *,
    svg: bool = True,
) -> RenderedArtifact:
    pack = sample_rule_pack()
    width, height = (1080, 1080) if ratio is AspectRatio.R1_1 else (1080, 1440)
    aid = artifact_id_for(kind, ratio)
    return RenderedArtifact(
        artifact_id=aid,
        kind=kind,
        ratio=ratio,
        width=width,
        height=height,
        png_rel_path=f"images/{aid}.png",
        sha256_png="a" * 64,
        safe_area_px=pack.safe_area_for(ratio).to_px_rect(width, height),
        svg_rel_path=f"images/{aid}.svg" if svg else None,
        sha256_svg="b" * 64 if svg else None,
        text_boxes=(sample_text_box(),),
        warnings=(),
    )


def sample_manifest(
    kinds=(ArtifactKind.SELLING_POINT,),
    ratios=(AspectRatio.R1_1,),
) -> SuiteRenderResult:
    ks = canonical_kinds(kinds)
    rs = canonical_ratios(ratios)
    arts = tuple(sample_artifact(k, r) for k in ks for r in rs)
    return SuiteRenderResult(
        platform="generic",
        product_id=sample_product().product_id,
        rule_pack_id="generic-core",
        rule_pack_version="0.1.0",
        seed=42,
        artifacts=arts,
    )


def sample_report(manifest: SuiteRenderResult | None = None) -> ComplianceReport:
    title = "顶级双层隔热随行杯"
    metrics = compute_title_metrics(title, byte_encoding=ByteEncoding.UTF_8, count_mode=CountMode.CODEPOINT)
    title_check = TitleCheckResult(
        metrics=metrics,
        min_chars=6,
        max_chars=30,
        max_bytes=90,
        char_ok=True,
        byte_ok=True,
        lock_length=None,
        lock_ok=True,
        passed=True,
    )
    kw = KeywordReport(
        total_keywords=1,
        counts=(KeywordCount(keyword="随行杯", count=1),),
        covered_keywords=("随行杯",),
        missing_keywords=(),
        coverage_ratio=1.0,
        max_single_count=1,
        keyword_score=100,
    )
    issues = (
        ComplianceIssue(
            code="BANNED_TERM_HIGH",
            category="banned",
            severity=Severity.ERROR,
            field="title",
            message_zh="标题命中极限词「顶级」",
            message_en="Title contains high-severity extreme claim",
            deduction=15,
            spans=(TextSpan(0, 2),),
            suggestions=("优选",),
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
        keyword_report=kw,
        issues=issues,
        suggested_title="优选双层隔热随行杯",
        warnings=list(manifest.warnings) if manifest is not None else [],
    )


def sample_compliance_request() -> ComplianceRequest:
    product = sample_product()
    return ComplianceRequest(
        title=product.title,
        pack=sample_rule_pack(),
        selling_points=product.selling_points,
        subtitle=product.subtitle,
        keywords=product.keywords,
        manifest=sample_manifest(),
        pass_threshold=80,
    )


def sample_bundle() -> PreviewBundle:
    manifest = sample_manifest()
    report = sample_report(manifest)
    raw_png = b"\x89PNG\r\n\x1a\n" + bytes(range(32))
    b64 = base64.b64encode(raw_png).decode("ascii")
    digest = sha256_bytes(raw_png)
    assets = tuple(
        EmbeddedAsset(artifact_id=a.artifact_id, mime_type="image/png", data_base64=b64, sha256=digest)
        for a in manifest.artifacts
    )
    return PreviewBundle(
        page_title="shopcard-forge 离线审图台",
        manifest=manifest,
        report=report,
        assets=assets,
    )
