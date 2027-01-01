"""Platform rule pack and safe-area contracts (pure JSON data, hot-swappable)."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.contracts.checks import check_int, check_number, check_str
from src.contracts.enums import ByteEncoding, CountMode, MatchMode, TermCategory, TermSeverity, RATIO_ORDER, AspectRatio
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.geometry import Rect, round_half_up
from src.contracts.serialization import ContractSerializable, coerce_fields

PLATFORM_ID_PATTERN = r"^[a-z][a-z0-9_]{0,31}$"
PACK_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{1,63}$"
SEMVER_PATTERN = r"^\d+\.\d+\.\d+$"


@dataclass(frozen=True, slots=True)
class TitleLimits(ContractSerializable):
    min_chars: int
    max_chars: int
    max_bytes: int | None = None
    byte_encoding: ByteEncoding = ByteEncoding.UTF_8
    count_mode: CountMode = CountMode.CODEPOINT

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.min_chars, "min_chars", min_value=0, max_value=1000)
        check_int(self.max_chars, "max_chars", min_value=1, max_value=2000)
        if self.min_chars > self.max_chars:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "min_chars must be <= max_chars")
        if self.max_bytes is not None:
            check_int(self.max_bytes, "max_bytes", min_value=1, max_value=20000)


@dataclass(frozen=True, slots=True)
class SafeAreaRatios(ContractSerializable):
    top: float = 0.08
    right: float = 0.08
    bottom: float = 0.08
    left: float = 0.08

    def __post_init__(self) -> None:
        coerce_fields(self)
        for name in ("top", "right", "bottom", "left"):
            value = check_number(getattr(self, name), name, min_value=0.0, max_value=0.45)
            object.__setattr__(self, name, float(value))
        if self.top + self.bottom >= 0.9 or self.left + self.right >= 0.9:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Safe area margins leave no interior space")

    def to_px_rect(self, width: int, height: int) -> Rect:
        left_px = round_half_up(width * self.left)
        right_px = round_half_up(width * self.right)
        top_px = round_half_up(height * self.top)
        bottom_px = round_half_up(height * self.bottom)
        return Rect(
            x=left_px,
            y=top_px,
            width=max(0, width - left_px - right_px),
            height=max(0, height - top_px - bottom_px),
        )


@dataclass(frozen=True, slots=True)
class CanvasPreset(ContractSerializable):
    ratio: AspectRatio
    width: int
    height: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.width, "width", min_value=64, max_value=8192)
        check_int(self.height, "height", min_value=64, max_value=8192)
        if self.ratio is AspectRatio.R1_1 and self.width != self.height:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "1:1 preset must be square")
        if self.ratio is AspectRatio.R3_4 and self.width * 4 != self.height * 3:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "3:4 preset must have exact 3:4 proportions")


@dataclass(frozen=True, slots=True)
class LayoutPolicy(ContractSerializable):
    max_title_lines: int = 2
    min_body_contrast: float = 4.5
    min_large_contrast: float = 3.0
    max_badges: int = 3

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.max_title_lines, "max_title_lines", min_value=1, max_value=8)
        check_number(self.min_body_contrast, "min_body_contrast", min_value=1.0, max_value=21.0)
        check_number(self.min_large_contrast, "min_large_contrast", min_value=1.0, max_value=21.0)
        check_int(self.max_badges, "max_badges", min_value=0, max_value=8)


@dataclass(frozen=True, slots=True)
class KeywordPolicy(ContractSerializable):
    min_coverage_ratio: float = 0.6
    max_repeat_count: int = 2
    max_density_ratio: float = 0.2

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_number(self.min_coverage_ratio, "min_coverage_ratio", min_value=0.0, max_value=1.0)
        check_int(self.max_repeat_count, "max_repeat_count", min_value=1, max_value=100)
        check_number(self.max_density_ratio, "max_density_ratio", min_value=0.001, max_value=1.0)


@dataclass(frozen=True, slots=True)
class BannedTermRule(ContractSerializable):
    term: str
    category: TermCategory
    severity: TermSeverity = TermSeverity.MEDIUM
    replacements: tuple[str, ...] = ()
    match_mode: MatchMode = MatchMode.SUBSTRING
    note: str = ""

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.term, "term", min_len=1, max_len=80, non_blank=True)
        if self.term != self.term.strip():
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Banned term must not have leading/trailing whitespace")
        if len(self.replacements) > 8 or not isinstance(self.replacements, tuple):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "replacements must be a tuple of at most 8 strings")
        for rep in self.replacements:
            check_str(rep, "replacements", min_len=1, max_len=80, non_blank=True)
            if rep == self.term:
                raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Replacement must differ from the banned term")
        check_str(self.note, "note", min_len=0, max_len=200)


@dataclass(frozen=True, slots=True)
class RulePack(ContractSerializable):
    platform_id: str
    pack_id: str
    version: str
    display_name_zh: str
    display_name_en: str
    language: str
    title_limits: TitleLimits
    safe_area_1x1: SafeAreaRatios
    safe_area_3x4: SafeAreaRatios
    canvas_presets: tuple[CanvasPreset, ...]
    source_note: str
    layout_policy: LayoutPolicy = field(default_factory=LayoutPolicy)
    keyword_policy: KeywordPolicy = field(default_factory=KeywordPolicy)
    banned_terms: tuple[BannedTermRule, ...] = ()
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        check_str(self.platform_id, "platform_id", pattern=PLATFORM_ID_PATTERN)
        check_str(self.pack_id, "pack_id", pattern=PACK_ID_PATTERN)
        check_str(self.version, "version", pattern=SEMVER_PATTERN)
        check_str(self.display_name_zh, "display_name_zh", min_len=1, max_len=60, non_blank=True)
        check_str(self.display_name_en, "display_name_en", min_len=1, max_len=120, non_blank=True)
        if self.language not in ("zh-CN", "en-US"):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "language must be zh-CN or en-US")
        check_str(self.source_note, "source_note", min_len=1, max_len=500, non_blank=True)
        if not isinstance(self.canvas_presets, tuple) or len(self.canvas_presets) != 2:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "canvas_presets must list exactly 1:1 and 3:4")
        preset_ratios = {preset.ratio for preset in self.canvas_presets}
        if preset_ratios != set(RATIO_ORDER) or len(preset_ratios) != 2:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "canvas_presets must contain unique 1:1 and 3:4 entries")
        if not isinstance(self.banned_terms, tuple):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "banned_terms must be a tuple")

    def safe_area_for(self, ratio: AspectRatio | str) -> SafeAreaRatios:
        try:
            resolved = ratio if isinstance(ratio, AspectRatio) else AspectRatio(ratio)
        except ValueError as exc:
            raise ForgeError(ErrorCode.UNKNOWN_ASPECT_RATIO, f"Unsupported aspect ratio: {ratio}") from exc
        return self.safe_area_1x1 if resolved is AspectRatio.R1_1 else self.safe_area_3x4

    def canvas_preset_for(self, ratio: AspectRatio | str) -> CanvasPreset:
        try:
            resolved = ratio if isinstance(ratio, AspectRatio) else AspectRatio(ratio)
        except ValueError as exc:
            raise ForgeError(ErrorCode.UNKNOWN_ASPECT_RATIO, f"Unsupported aspect ratio: {ratio}") from exc
        for preset in self.canvas_presets:
            if preset.ratio is resolved:
                return preset
        raise ForgeError(ErrorCode.RULE_PACK_INVALID, f"Missing canvas preset for {resolved.value}")
