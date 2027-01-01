"""Frozen public contracts for shopcard-forge (maintained only on main)."""

from __future__ import annotations

CONTRACT_VERSION = "1.0.0"

from src.contracts.compliance import (  # noqa: E402
    CATEGORY_CAPS,
    DEDUCTIONS,
    SCORING_POLICY_VERSION,
    SEVERITY_BY_DEDUCTION_CODE,
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
    KeywordCount,
    KeywordReport,
    ReplacementCandidate,
    ReplacementResult,
    TextSpan,
    TitleCheckResult,
    TitleMetrics,
    byte_length,
    compute_keyword_score,
    compute_score_from_issues,
    compute_title_metrics,
    grade_for_score,
    utf16_length,
)
from src.contracts.color import (  # noqa: E402
    WCAG_LARGE_TEXT,
    WCAG_NORMAL_TEXT,
    contrast_ratio,
    is_large_text,
    meets_wcag,
    normalize_hex,
    parse_hex,
    relative_luminance,
)
from src.contracts.determinism import (  # noqa: E402
    artifact_id_for,
    canonical_kinds,
    canonical_ratios,
    derive_seed,
    ratio_slug,
    validate_seed,
)
from src.contracts.enums import (  # noqa: E402
    BUILTIN_PLATFORMS,
    KIND_ORDER,
    RATIO_ORDER,
    ArtifactKind,
    AspectRatio,
    ByteEncoding,
    CountMode,
    FitStatus,
    MatchMode,
    PlatformId,
    ReportFormat,
    Severity,
    TermCategory,
    TermSeverity,
    TextAlign,
)
from src.contracts.errors import (  # noqa: E402
    ErrorCode,
    ForgeError,
    NotImplementedFeatureError,
    exit_code_for,
    not_implemented,
)
from src.contracts.geometry import Rect, round_half_up  # noqa: E402
from src.contracts.io import (  # noqa: E402
    atomic_write_bytes,
    atomic_write_text,
    canonical_json_bytes,
    canonical_json_text,
    read_json,
    sha256_bytes,
    sha256_file,
    write_json_atomic,
)
from src.contracts.paths import normalize_rel_posix, safe_join, to_posix_rel  # noqa: E402
from src.contracts.preview import EmbeddedAsset, PreviewBundle, PreviewWriteResult  # noqa: E402
from src.contracts.product import (  # noqa: E402
    AttributeKV,
    ColorVariant,
    DemoArtStyle,
    ProductSpec,
    SkuItem,
)
from src.contracts.render import (  # noqa: E402
    RenderOptions,
    RenderedArtifact,
    SingleCardRequest,
    SuiteRenderRequest,
    SuiteRenderResult,
    TextBoxLayout,
    TextStyle,
    normalize_layout_text,
)
from src.contracts.rules import (  # noqa: E402
    BannedTermRule,
    CanvasPreset,
    KeywordPolicy,
    LayoutPolicy,
    RulePack,
    SafeAreaRatios,
    TitleLimits,
)
from src.contracts.schemas import load_schema, validate_dataclass_instance, validate_payload  # noqa: E402

__all__ = [
    name for name in globals() if not name.startswith("_")
]
