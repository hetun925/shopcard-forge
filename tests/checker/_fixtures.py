"""Pure contract fixtures for checker unit tests (no sibling module imports)."""

from __future__ import annotations

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ByteEncoding,
    BannedTermRule,
    CanvasPreset,
    CountMode,
    FitStatus,
    KeywordPolicy,
    KIND_ORDER,
    LayoutPolicy,
    MatchMode,
    RATIO_ORDER,
    Rect,
    RenderedArtifact,
    RulePack,
    SafeAreaRatios,
    SuiteRenderResult,
    TermCategory,
    TermSeverity,
    TextBoxLayout,
    TitleLimits,
    artifact_id_for,
    contrast_ratio,
)


def make_pack(
    *,
    title_limits: TitleLimits | None = None,
    keyword_policy: KeywordPolicy | None = None,
    banned_terms: tuple[BannedTermRule, ...] | None = None,
    platform_id: str = "generic",
    language: str = "zh-CN",
) -> RulePack:
    if title_limits is None:
        title_limits = TitleLimits(
            min_chars=2,
            max_chars=30,
            max_bytes=None,
            byte_encoding=ByteEncoding.UTF_8,
            count_mode=CountMode.CODEPOINT,
        )
    if keyword_policy is None:
        keyword_policy = KeywordPolicy(
            min_coverage_ratio=0.5,
            max_repeat_count=2,
            max_density_ratio=0.2,
        )
    if banned_terms is None:
        banned_terms = (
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
            BannedTermRule(
                term="赠送",
                category=TermCategory.INDUCEMENT,
                severity=TermSeverity.LOW,
                replacements=("享礼",),
                match_mode=MatchMode.SUBSTRING,
            ),
            BannedTermRule(
                term="best",
                category=TermCategory.EXTREME,
                severity=TermSeverity.HIGH,
                replacements=("fine",),
                match_mode=MatchMode.WORD_BOUNDARY,
            ),
            BannedTermRule(
                term="限时",
                category=TermCategory.INDUCEMENT,
                severity=TermSeverity.MEDIUM,
                replacements=("现货",),
                match_mode=MatchMode.SUBSTRING,
            ),
            BannedTermRule(
                term="绝版",
                category=TermCategory.EXTREME,
                severity=TermSeverity.LOW,
                replacements=("经典",),
                match_mode=MatchMode.SUBSTRING,
            ),
        )
    return RulePack(
        platform_id=platform_id,
        pack_id="generic-checker-test",
        version="1.2.3",
        display_name_zh="测试规则包",
        display_name_en="Checker Test Pack",
        language=language,
        title_limits=title_limits,
        safe_area_1x1=SafeAreaRatios(top=0.08, right=0.08, bottom=0.10, left=0.08),
        safe_area_3x4=SafeAreaRatios(top=0.08, right=0.08, bottom=0.14, left=0.08),
        canvas_presets=(
            CanvasPreset(ratio=AspectRatio.R1_1, width=1080, height=1080),
            CanvasPreset(ratio=AspectRatio.R3_4, width=1080, height=1440),
        ),
        source_note="Synthetic checker unit-test rule pack built from frozen contracts.",
        layout_policy=LayoutPolicy(),
        keyword_policy=keyword_policy,
        banned_terms=banned_terms,
    )


def make_box(
    element_id: str,
    *,
    text: str = "双层杯",
    overflow_px: int = 0,
    fit_status: FitStatus | None = None,
    fg_hex: str = "#264653",
    bg_hex: str = "#FFFFFF",
    wcag_pass: bool = True,
    is_large_text: bool = True,
    within_safe_area: bool = True,
    box_rect: Rect | None = None,
    ink_rect: Rect | None = None,
) -> TextBoxLayout:
    if fit_status is None:
        fit_status = FitStatus.OVERFLOW if overflow_px > 0 else FitStatus.WRAPPED
    ratio = round(contrast_ratio(fg_hex, bg_hex), 4)
    return TextBoxLayout(
        element_id=element_id,
        role="title",
        text=text,
        lines=(text,),
        box=box_rect or Rect(100, 100, 600, 120),
        ink_box=ink_rect or Rect(105, 110, 560, 100),
        font_size_px=32,
        line_height_px=40,
        fit_status=fit_status,
        overflow_px=overflow_px,
        fg_hex=fg_hex,
        bg_hex=bg_hex,
        contrast_ratio=ratio,
        is_large_text=is_large_text,
        wcag_pass=wcag_pass,
        within_safe_area=within_safe_area,
    )


def make_artifact(
    kind: ArtifactKind = ArtifactKind.SELLING_POINT,
    ratio: AspectRatio = AspectRatio.R1_1,
    *,
    boxes: tuple[TextBoxLayout, ...] = (),
    warnings: tuple[str, ...] = (),
) -> RenderedArtifact:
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
        safe_area_px=Rect(86, 86, 908, 886 if ratio is AspectRatio.R1_1 else 1246),
        svg_rel_path=None,
        sha256_svg=None,
        text_boxes=boxes,
        warnings=warnings,
    )


def make_manifest(
    artifacts: tuple[RenderedArtifact, ...] | None = None,
    *,
    warnings: tuple[str, ...] = (),
    platform: str = "generic",
) -> SuiteRenderResult:
    if artifacts is None:
        artifacts = (make_artifact(),)
    ordered = tuple(
        sorted(
            artifacts,
            key=lambda art: (KIND_ORDER.index(art.kind), RATIO_ORDER.index(art.ratio)),
        )
    )
    return SuiteRenderResult(
        platform=platform,
        product_id="synthetic-product-01",
        rule_pack_id="generic-checker-test",
        rule_pack_version="1.2.3",
        seed=42,
        artifacts=ordered,
        warnings=warnings,
    )
