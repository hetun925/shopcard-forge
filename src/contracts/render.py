"""Render request, typography measurement, and manifest contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.contracts.checks import check_int, check_number, check_str
from src.contracts.color import normalize_hex
from src.contracts.determinism import (
    artifact_id_for,
    canonical_kinds,
    canonical_ratios,
    validate_seed,
)
from src.contracts.enums import KIND_ORDER, RATIO_ORDER, ArtifactKind, AspectRatio, FitStatus, TextAlign
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.geometry import Rect
from src.contracts.paths import normalize_rel_posix
from src.contracts.product import ProductSpec
from src.contracts.rules import RulePack
from src.contracts.serialization import ContractSerializable, coerce_fields


def normalize_layout_text(text: str) -> str:
    """Non-whitespace character sequence used for lossless wrapping assertions."""
    return "".join(str(text).split())


@dataclass(frozen=True, slots=True)
class TextStyle(ContractSerializable):
    font_size_px: int
    min_font_size_px: int
    color_hex: str
    max_lines: int = 2
    background_hex: str | None = None
    bold: bool = False
    line_height_ratio: float = 1.25
    align: TextAlign = TextAlign.LEFT

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.font_size_px, "font_size_px", min_value=1, max_value=600)
        check_int(self.min_font_size_px, "min_font_size_px", min_value=1, max_value=600)
        if self.min_font_size_px > self.font_size_px:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "min_font_size_px must be <= font_size_px")
        check_int(self.max_lines, "max_lines", min_value=1, max_value=20)
        check_number(self.line_height_ratio, "line_height_ratio", min_value=0.8, max_value=3.0)
        object.__setattr__(self, "color_hex", normalize_hex(self.color_hex))
        if self.background_hex is not None:
            object.__setattr__(self, "background_hex", normalize_hex(self.background_hex))


@dataclass(frozen=True, slots=True)
class RenderOptions(ContractSerializable):
    seed: int = 42
    scale: float = 1.0
    emit_svg: bool = True
    strict_fonts: bool = False
    color_columns: int | None = None
    font_path: Path | None = field(default=None, metadata={"transient": True})
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        validate_seed(self.seed)
        check_number(self.scale, "scale", min_value=0.25, max_value=2.0)
        object.__setattr__(self, "scale", float(self.scale))
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        if self.color_columns is not None:
            check_int(self.color_columns, "color_columns", min_value=1, max_value=16)
        if self.font_path is not None and not isinstance(self.font_path, Path):
            raise ForgeError(ErrorCode.INVALID_PATH, "font_path must be a pathlib.Path")


@dataclass(frozen=True, slots=True)
class TextBoxLayout(ContractSerializable):
    element_id: str
    role: str
    text: str
    lines: tuple[str, ...]
    box: Rect
    ink_box: Rect
    font_size_px: int
    line_height_px: int
    fit_status: FitStatus
    overflow_px: int
    fg_hex: str
    bg_hex: str
    contrast_ratio: float
    is_large_text: bool
    wcag_pass: bool
    within_safe_area: bool

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.element_id, "element_id", pattern=r"^[A-Za-z0-9_.-]{1,64}$")
        check_str(self.role, "role", min_len=1, max_len=40)
        if not isinstance(self.text, str):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "text must be a string")
        if not isinstance(self.lines, tuple) or not self.lines or not all(isinstance(x, str) for x in self.lines):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "lines must be a non-empty tuple of strings")
        check_int(self.font_size_px, "font_size_px", min_value=1, max_value=600)
        check_int(self.line_height_px, "line_height_px", min_value=1, max_value=2000)
        check_int(self.overflow_px, "overflow_px", min_value=0)
        check_number(self.contrast_ratio, "contrast_ratio", min_value=1.0, max_value=21.0)
        object.__setattr__(self, "fg_hex", normalize_hex(self.fg_hex))
        object.__setattr__(self, "bg_hex", normalize_hex(self.bg_hex))
        if normalize_layout_text("".join(self.lines)) != normalize_layout_text(self.text):
            raise ForgeError(
                ErrorCode.RENDER_FAILED,
                "TextBoxLayout lost non-whitespace characters while wrapping text",
                details={"element_id": self.element_id},
            )
        if (self.fit_status is FitStatus.OVERFLOW) != (self.overflow_px > 0):
            raise ForgeError(
                ErrorCode.RENDER_FAILED,
                "fit_status OVERFLOW must match overflow_px > 0 exactly",
                details={"element_id": self.element_id},
            )


@dataclass(frozen=True, slots=True)
class RenderedArtifact(ContractSerializable):
    artifact_id: str
    kind: ArtifactKind
    ratio: AspectRatio
    width: int
    height: int
    png_rel_path: str
    sha256_png: str
    safe_area_px: Rect
    svg_rel_path: str | None = None
    sha256_svg: str | None = None
    text_boxes: tuple[TextBoxLayout, ...] = ()
    warnings: tuple[str, ...] = ()
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        expected_id = artifact_id_for(self.kind, self.ratio)
        if self.artifact_id != expected_id:
            raise ForgeError(
                ErrorCode.MANIFEST_INVALID,
                f"artifact_id must equal '{expected_id}'",
                details={"artifact_id": self.artifact_id},
            )
        check_int(self.width, "width", min_value=64, max_value=16384)
        check_int(self.height, "height", min_value=64, max_value=16384)
        expected_png = f"images/{self.artifact_id}.png"
        if normalize_rel_posix(self.png_rel_path) != expected_png:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, f"png_rel_path must be '{expected_png}'")
        object.__setattr__(self, "sha256_png", self.sha256_png.lower())
        check_str(self.sha256_png, "sha256_png", pattern=r"^[0-9a-f]{64}$")
        if self.svg_rel_path is not None:
            expected_svg = f"images/{self.artifact_id}.svg"
            if normalize_rel_posix(self.svg_rel_path) != expected_svg:
                raise ForgeError(ErrorCode.MANIFEST_INVALID, f"svg_rel_path must be '{expected_svg}'")
        if self.sha256_svg is not None:
            object.__setattr__(self, "sha256_svg", self.sha256_svg.lower())
            check_str(self.sha256_svg, "sha256_svg", pattern=r"^[0-9a-f]{64}$")
        if (self.svg_rel_path is None) != (self.sha256_svg is None):
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "svg_rel_path and sha256_svg must both be set or both be null")


@dataclass(frozen=True, slots=True)
class SingleCardRequest(ContractSerializable):
    product: ProductSpec
    rule_pack: RulePack
    kind: ArtifactKind
    ratio: AspectRatio
    options: RenderOptions = field(default_factory=RenderOptions)
    asset_root: Path | None = field(default=None, metadata={"transient": True})
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        if self.asset_root is not None and not isinstance(self.asset_root, Path):
            object.__setattr__(self, "asset_root", Path(self.asset_root))


@dataclass(frozen=True, slots=True)
class SuiteRenderRequest(ContractSerializable):
    product: ProductSpec
    rule_pack: RulePack
    aspects: tuple[AspectRatio, ...] = RATIO_ORDER
    kinds: tuple[ArtifactKind, ...] = KIND_ORDER
    options: RenderOptions = field(default_factory=RenderOptions)
    asset_root: Path | None = field(default=None, metadata={"transient": True})
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        object.__setattr__(self, "aspects", canonical_ratios(self.aspects))
        object.__setattr__(self, "kinds", canonical_kinds(self.kinds))
        if self.asset_root is not None and not isinstance(self.asset_root, Path):
            object.__setattr__(self, "asset_root", Path(self.asset_root))


def _artifact_sort_key(artifact: RenderedArtifact) -> tuple[int, int]:
    return (KIND_ORDER.index(artifact.kind), RATIO_ORDER.index(artifact.ratio))


@dataclass(frozen=True, slots=True)
class SuiteRenderResult(ContractSerializable):
    platform: str
    product_id: str
    rule_pack_id: str
    rule_pack_version: str
    seed: int
    artifacts: tuple[RenderedArtifact, ...]
    warnings: tuple[str, ...] = ()
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        validate_seed(self.seed)
        if not isinstance(self.artifacts, tuple) or len(self.artifacts) < 1:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "manifest artifacts must be a non-empty tuple")
        ids = [item.artifact_id for item in self.artifacts]
        if len(set(ids)) != len(ids):
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "manifest artifact_id values must be unique")
        if tuple(sorted(self.artifacts, key=_artifact_sort_key)) != self.artifacts:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "manifest artifacts must be ordered by kind then ratio")
