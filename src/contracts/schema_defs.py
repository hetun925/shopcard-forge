"""Programmatic source of truth for the checked-in Draft 2020-12 JSON Schemas."""

from __future__ import annotations

import dataclasses
import types
from dataclasses import MISSING
from enum import Enum
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

from src.contracts.compliance import (
    ISSUE_CATEGORIES,
    SCORING_POLICY_VERSION,
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
)
from src.contracts.enums import (
    ByteEncoding,
    CountMode,
    FitStatus,
    Severity,
    TermCategory,
    TermSeverity,
    MatchMode,
    TextAlign,
)
from src.contracts.io import write_json_atomic
from src.contracts.preview import EmbeddedAsset, PreviewBundle
from src.contracts.product import PRODUCT_ID_PATTERN, SKU_ID_PATTERN, SWATCH_CODE_PATTERN, DemoArtStyle, ProductSpec
from src.contracts.render import (
    RenderOptions,
    RenderedArtifact,
    SingleCardRequest,
    SuiteRenderRequest,
    SuiteRenderResult,
    TextBoxLayout,
    TextStyle,
)
from src.contracts.rules import (
    PACK_ID_PATTERN,
    PLATFORM_ID_PATTERN,
    SEMVER_PATTERN,
    BannedTermRule,
    CanvasPreset,
    KeywordPolicy,
    LayoutPolicy,
    RulePack,
    SafeAreaRatios,
    TitleLimits,
)
SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ID_BASE = "https://github.com/hetun925/shopcard-forge/schemas/v1"

SCHEMA_FILE_BY_CLASS: dict[type, str] = {
    ProductSpec: "product_spec.schema.json",
    RulePack: "rule_pack.schema.json",
    RenderOptions: "render_options.schema.json",
    SingleCardRequest: "single_card_request.schema.json",
    SuiteRenderRequest: "suite_render_request.schema.json",
    RenderedArtifact: "rendered_artifact.schema.json",
    SuiteRenderResult: "suite_render_result.schema.json",
    ComplianceRequest: "compliance_request.schema.json",
    ComplianceReport: "compliance_report.schema.json",
    PreviewBundle: "preview_bundle.schema.json",
}

TOP_LEVEL_ORDER: tuple[type, ...] = tuple(SCHEMA_FILE_BY_CLASS.keys())

_STRICT_REQUIRED_CLASSES = {
    RenderedArtifact,
    SuiteRenderResult,
    ComplianceReport,
    PreviewBundle,
}

_HEX = {"pattern": r"^#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})$"}
_SHA = {"pattern": r"^[0-9a-f]{64}$"}


def _field_ov(**fields: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return fields


FIELD_OVERRIDES: dict[str, dict[str, dict[str, Any]]] = {
    "ProductSpec": {
        "product_id": {"pattern": PRODUCT_ID_PATTERN},
        "title": {"minLength": 1, "maxLength": 500},
        "selling_points": {"maxItems": 6},
        "keywords": {"maxItems": 32},
        "colors": {"maxItems": 64},
        "skus": {"maxItems": 24},
        "spec_columns": {"maxItems": 16},
        **_field_ov(schema_version={"const": "1.0.0"}),
    },
    "ColorVariant": {
        "code": {"pattern": SWATCH_CODE_PATTERN},
        "name": {"minLength": 1, "maxLength": 60},
        "hex_color": dict(_HEX),
    },
    "AttributeKV": {"key": {"minLength": 1, "maxLength": 64}},
    "SkuItem": {"sku_id": {"pattern": SKU_ID_PATTERN}, "label": {"minLength": 1, "maxLength": 80}},
    "DemoArtStyle": {
        "motif": {"enum": ["orb", "arch", "stack", "wave"]},
        "primary_hex": dict(_HEX),
        "secondary_hex": dict(_HEX),
        "accent_hex": dict(_HEX),
    },
    "RulePack": {
        "platform_id": {"pattern": PLATFORM_ID_PATTERN},
        "pack_id": {"pattern": PACK_ID_PATTERN},
        "version": {"pattern": SEMVER_PATTERN},
        "display_name_zh": {"minLength": 1},
        "display_name_en": {"minLength": 1},
        "language": {"enum": ["zh-CN", "en-US"]},
        "source_note": {"minLength": 1},
        "canvas_presets": {"minItems": 2, "maxItems": 2},
        "schema_version": {"const": "1.0.0"},
    },
    "TitleLimits": {
        "min_chars": {"minimum": 0},
        "max_chars": {"minimum": 1, "maximum": 2000},
        "max_bytes": {"minimum": 1},
    },
    "SafeAreaRatios": {
        "top": {"minimum": 0.0, "maximum": 0.45},
        "right": {"minimum": 0.0, "maximum": 0.45},
        "bottom": {"minimum": 0.0, "maximum": 0.45},
        "left": {"minimum": 0.0, "maximum": 0.45},
    },
    "CanvasPreset": {"width": {"minimum": 64, "maximum": 8192}, "height": {"minimum": 64, "maximum": 8192}},
    "LayoutPolicy": {"max_title_lines": {"minimum": 1, "maximum": 8}, "max_badges": {"minimum": 0, "maximum": 8}},
    "KeywordPolicy": {
        "min_coverage_ratio": {"minimum": 0.0, "maximum": 1.0},
        "max_repeat_count": {"minimum": 1},
        "max_density_ratio": {"minimum": 0.001, "maximum": 1.0},
    },
    "BannedTermRule": {
        "term": {"minLength": 1, "maxLength": 80},
        "replacements": {"maxItems": 8},
        "category": {"enum": [e.value for e in TermCategory]},
        "severity": {"enum": [e.value for e in TermSeverity]},
        "match_mode": {"enum": [e.value for e in MatchMode]},
    },
    "RenderOptions": {
        "seed": {"minimum": 0, "maximum": 2**63 - 1},
        "scale": {"minimum": 0.25, "maximum": 2.0},
        "color_columns": {"minimum": 1, "maximum": 16},
        "schema_version": {"const": "1.0.0"},
    },
    "TextStyle": {
        "color_hex": dict(_HEX),
        "background_hex": dict(_HEX),
        "font_size_px": {"minimum": 1, "maximum": 600},
        "min_font_size_px": {"minimum": 1, "maximum": 600},
        "max_lines": {"minimum": 1, "maximum": 20},
    },
    "TextBoxLayout": {
        "element_id": {"pattern": r"^[A-Za-z0-9_.-]{1,64}$"},
        "role": {"minLength": 1, "maxLength": 40},
        "lines": {"minItems": 1},
        "font_size_px": {"minimum": 1, "maximum": 600},
        "line_height_px": {"minimum": 1},
        "overflow_px": {"minimum": 0},
        "fg_hex": dict(_HEX),
        "bg_hex": dict(_HEX),
        "contrast_ratio": {"minimum": 1.0, "maximum": 21.0},
        "fit_status": {"enum": [e.value for e in FitStatus]},
    },
    "RenderedArtifact": {
        "artifact_id": {"minLength": 1, "maxLength": 64},
        "width": {"minimum": 64, "maximum": 16384},
        "height": {"minimum": 64, "maximum": 16384},
        "png_rel_path": {"minLength": 1, "pattern": r"^images/[A-Za-z0-9_-]+\.png$"},
        "svg_rel_path": {"pattern": r"^images/[A-Za-z0-9_-]+\.svg$"},
        "sha256_png": dict(_SHA),
        "sha256_svg": dict(_SHA),
        "schema_version": {"const": "1.0.0"},
    },
    "SingleCardRequest": {"schema_version": {"const": "1.0.0"}},
    "SuiteRenderRequest": {"schema_version": {"const": "1.0.0"}},
    "SuiteRenderResult": {
        "platform": {"pattern": PLATFORM_ID_PATTERN},
        "product_id": {"pattern": PRODUCT_ID_PATTERN},
        "seed": {"minimum": 0, "maximum": 2**63 - 1},
        "artifacts": {"minItems": 1},
        "schema_version": {"const": "1.0.0"},
    },
    "TitleMetrics": {},
    "TitleCheckResult": {},
    "TextSpan": {"start": {"minimum": 0}, "end": {"minimum": 0}},
    "ReplacementCandidate": {"start": {"minimum": 0}, "end": {"minimum": 1}},
    "ReplacementResult": {},
    "KeywordCount": {"keyword": {"minLength": 1}, "count": {"minimum": 0}},
    "KeywordReport": {
        "total_keywords": {"minimum": 0},
        "coverage_ratio": {"minimum": 0.0, "maximum": 1.0},
        "max_single_count": {"minimum": 0},
        "keyword_score": {"minimum": 0, "maximum": 100},
    },
    "ComplianceIssue": {
        "code": {"minLength": 1, "maxLength": 64},
        "category": {"enum": list(ISSUE_CATEGORIES)},
        "severity": {"enum": [e.value for e in Severity]},
        "field": {"minLength": 1, "maxLength": 80},
        "message_zh": {"minLength": 1, "maxLength": 500},
        "message_en": {"minLength": 1, "maxLength": 500},
        "deduction": {"minimum": 0, "maximum": 100},
    },
    "ComplianceRequest": {
        "title": {"minLength": 0, "maxLength": 1000},
        "lock_length": {"minimum": 0, "maximum": 2000},
        "pass_threshold": {"minimum": 0, "maximum": 100},
        "schema_version": {"const": "1.0.0"},
    },
    "ComplianceReport": {
        "platform": {"pattern": PLATFORM_ID_PATTERN},
        "score": {"minimum": 0, "maximum": 100},
        "grade": {"enum": ["A", "B", "C", "D", "F"]},
        "pass_threshold": {"minimum": 0, "maximum": 100},
        "suggested_title": {"type": "string"},
        "scoring_policy_version": {"const": SCORING_POLICY_VERSION},
        "schema_version": {"const": "1.0.0"},
    },
    "EmbeddedAsset": {
        "artifact_id": {"minLength": 1, "maxLength": 64},
        "mime_type": {"const": "image/png"},
        "data_base64": {"minLength": 4, "pattern": r"^[A-Za-z0-9+/]+={0,2}$"},
        "sha256": dict(_SHA),
    },
    "PreviewBundle": {
        "page_title": {"minLength": 1, "maxLength": 120},
        "schema_version": {"const": "1.0.0"},
    },
}

_ENUM_OVERRIDES = {
    ByteEncoding: [e.value for e in ByteEncoding],
    CountMode: [e.value for e in CountMode],
    TextAlign: [e.value for e in TextAlign],
}


def _hint_schema(hint: Any, defs: dict[str, Any], root_class: type) -> dict[str, Any]:
    if hint is Any:
        return {}
    origin = get_origin(hint)
    if origin in (Union, types.UnionType):
        branches = [_hint_schema(arg, defs, root_class) for arg in get_args(hint) if arg is not type(None)]
        if type(None) in get_args(hint):
            branches.append({"type": "null"})
        return branches[0] if len(branches) == 1 else {"anyOf": branches}
    if origin is tuple:
        args = get_args(hint)
        item_hint = args[0] if args else Any
        return {"type": "array", "items": _hint_schema(item_hint, defs, root_class)}
    if hint is str:
        return {"type": "string"}
    if hint is int:
        return {"type": "integer"}
    if hint is float:
        return {"type": "number"}
    if hint is bool:
        return {"type": "boolean"}
    if isinstance(hint, type) and issubclass(hint, Enum):
        return {"type": "string", "enum": list(_ENUM_OVERRIDES.get(hint, [e.value for e in hint]))}
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        if hint in SCHEMA_FILE_BY_CLASS and hint is not root_class:
            return {"$ref": SCHEMA_FILE_BY_CLASS[hint]}
        if hint.__name__ not in defs:
            defs[hint.__name__] = {}  # cycle guard placeholder
            defs[hint.__name__] = _object_schema(hint, defs, root_class)
        return {"$ref": f"#/$defs/{hint.__name__}"}
    raise ValueError(f"Unsupported schema type hint: {hint!r} in {root_class.__name__}")


def _object_schema(cls: type, defs: dict[str, Any], root_class: type) -> dict[str, Any]:
    hints = get_type_hints(cls)
    properties: dict[str, Any] = {}
    required: list[str] = []
    overrides = FIELD_OVERRIDES.get(cls.__name__, {})
    for field_info in dataclasses.fields(cls):
        if field_info.metadata.get("transient", False):
            continue
        name = field_info.name
        schema = _hint_schema(hints[name], defs, root_class)
        if name in overrides:
            schema = {**schema, **overrides[name]}
        properties[name] = schema
        has_default = field_info.default is not MISSING or field_info.default_factory is not MISSING
        if cls in _STRICT_REQUIRED_CLASSES or not has_default:
            required.append(name)
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def build_schema_definitions() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for cls in TOP_LEVEL_ORDER:
        name = SCHEMA_FILE_BY_CLASS[cls]
        defs: dict[str, Any] = {}
        body = _object_schema(cls, defs, cls)
        doc: dict[str, Any] = {
            "$schema": SCHEMA_DRAFT,
            "$id": f"{SCHEMA_ID_BASE}/{name}",
            "title": f"shopcard-forge {cls.__name__}",
            **body,
        }
        if defs:
            doc["$defs"] = dict(sorted(defs.items()))
        result[name] = doc
    return result


SCHEMA_DEFINITIONS: dict[str, dict[str, Any]] = build_schema_definitions()


def write_schema_files(target_dir: Path) -> tuple[Path, ...]:
    target = Path(target_dir)
    written: list[Path] = []
    for name in sorted(SCHEMA_DEFINITIONS):
        written.append(write_json_atomic(target / name, SCHEMA_DEFINITIONS[name]))
    return tuple(written)
