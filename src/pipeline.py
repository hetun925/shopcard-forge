"""Cross-module orchestration for CLI commands (owned by main, never edited by branches)."""

from __future__ import annotations

import math
from argparse import Namespace
from pathlib import Path
from typing import Any, Mapping

from src.contracts import (
    ComplianceRequest,
    ComplianceReport,
    ErrorCode,
    ForgeError,
    PreviewWriteResult,
    ProductSpec,
    ReportFormat,
    RenderOptions,
    SuiteRenderRequest,
    SuiteRenderResult,
    canonical_kinds,
    canonical_ratios,
    read_json,
    validate_seed,
    write_json_atomic,
)
from src.contracts.compliance import DEFAULT_PASS_THRESHOLD
from src.demo_data import make_demo_product


def _validate_int_range(value: Any, field: str, minimum: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not (minimum <= value <= maximum):
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            f"{field} must be an integer in [{minimum}, {maximum}]",
            details={"field": field, "value": value if isinstance(value, (int, str)) else str(value)},
        )


def _validate_common(ns: Namespace) -> None:
    if hasattr(ns, "seed"):
        validate_seed(ns.seed)
    if hasattr(ns, "scale"):
        if isinstance(ns.scale, bool) or not isinstance(ns.scale, (int, float)) or not math.isfinite(ns.scale):
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, "scale must be a finite number")
        if not (0.25 <= float(ns.scale) <= 2.0):
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, "scale must be within [0.25, 2.0]", details={"scale": ns.scale})
    if getattr(ns, "color_count", None) is not None:
        _validate_int_range(ns.color_count, "color_count", 1, 64)
    if getattr(ns, "pass_threshold", None) is not None:
        _validate_int_range(ns.pass_threshold, "pass_threshold", 0, 100)
    if getattr(ns, "fail_under", None) is not None:
        _validate_int_range(ns.fail_under, "fail_under", 0, 100)
    if getattr(ns, "lock_title_length", None) is not None:
        _validate_int_range(ns.lock_title_length, "lock_title_length", 0, 2000)


def _parse_csv(text: str, field: str) -> tuple[str, ...]:
    if not isinstance(text, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"{field} must be a comma-separated string")
    parts = tuple(item.strip() for item in text.split(",") if item.strip())
    if not parts:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"{field} must not be empty")
    return parts


def _coerce_manifest(value: Any) -> SuiteRenderResult:
    if isinstance(value, SuiteRenderResult):
        return value
    if isinstance(value, Mapping):
        return SuiteRenderResult.from_dict(value, validate=True)
    raise ForgeError(ErrorCode.MANIFEST_INVALID, "render_suite returned an invalid manifest object")


def _coerce_report(value: Any) -> ComplianceReport:
    if isinstance(value, ComplianceReport):
        return value
    if isinstance(value, Mapping):
        return ComplianceReport.from_dict(value, validate=True)
    raise ForgeError(ErrorCode.REPORT_SERIALIZATION_FAILED, "evaluate_compliance returned an invalid report object")


def _gate_passed(report: ComplianceReport, fail_under: int | None, forbid_banned: bool) -> bool:
    if fail_under is not None and report.score < fail_under:
        return False
    if forbid_banned and any(issue.category == "banned" for issue in report.issues):
        return False
    return True


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _image_files(manifest: SuiteRenderResult) -> list[str]:
    files: list[str] = []
    for artifact in manifest.artifacts:
        files.append(artifact.png_rel_path)
        if artifact.svg_rel_path is not None:
            files.append(artifact.svg_rel_path)
    return files


def _load_product_file(input_path: Path) -> ProductSpec:
    if not input_path.is_file():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"Product input JSON not found: '{input_path.name}'",
            details={"filename": input_path.name},
        )
    return ProductSpec.from_dict(read_json(input_path), validate=True)


def _load_manifest_file(manifest_path: Path) -> SuiteRenderResult:
    if not manifest_path.is_file():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"Manifest file not found: '{manifest_path.name}'",
            details={"filename": manifest_path.name},
        )
    data = read_json(manifest_path)
    try:
        return SuiteRenderResult.from_dict(data, validate=True)
    except ForgeError as exc:
        if exc.code is ErrorCode.SCHEMA_VALIDATION_FAILED:
            raise ForgeError(
                ErrorCode.MANIFEST_INVALID,
                f"Manifest does not match contract: {exc.message}",
                details=exc.details,
            ) from exc
        raise


def run_demo(ns: Namespace) -> dict[str, Any]:
    from src.checker import api as checker_api
    from src.renderer import api as renderer_api
    from src.rules import api as rules_api
    from src.viewer import api as viewer_api

    _validate_common(ns)
    platform_id = rules_api.normalize_platform(ns.platform)
    pack = rules_api.load_rule_pack(platform_id)
    locale = ns.locale or ("en-US" if pack.language == "en-US" else "zh-CN")
    product = make_demo_product(
        color_count=ns.color_count,
        include_demo_risk=not ns.clean_demo,
        locale=locale,
        platform=platform_id,
    )
    options = RenderOptions(
        seed=ns.seed,
        scale=ns.scale,
        emit_svg=not ns.no_svg,
        strict_fonts=ns.strict_fonts,
        font_path=ns.font,
    )
    suite_request = SuiteRenderRequest(product=product, rule_pack=pack, options=options)
    out_dir = Path(ns.out_dir)
    manifest = _coerce_manifest(renderer_api.render_suite(suite_request, output_dir=out_dir))

    write_json_atomic(out_dir / "input" / "product.synthetic.json", product.to_dict())

    check_request = ComplianceRequest(
        title=product.title,
        pack=pack,
        selling_points=product.selling_points,
        subtitle=product.subtitle,
        keywords=product.keywords,
        lock_length=None,
        manifest=manifest,
        pass_threshold=DEFAULT_PASS_THRESHOLD,
    )
    report = _coerce_report(checker_api.evaluate_compliance(check_request))
    written_reports = tuple(
        checker_api.write_reports(
            report,
            out_dir,
            formats=(ReportFormat.JSON, ReportFormat.MARKDOWN),
        )
    )
    bundle = viewer_api.load_preview_bundle(out_dir / "manifest.json", report_path=out_dir / "report.json")
    preview_result = viewer_api.write_preview(bundle, out_dir / "preview.html")
    if not isinstance(preview_result, PreviewWriteResult):
        preview_result = PreviewWriteResult.from_dict(preview_result, validate=False)

    gate_ok = _gate_passed(report, ns.fail_under, ns.forbid_banned)
    return {
        "ok": True,
        "command": "demo",
        "platform": pack.platform_id,
        "score": report.score,
        "grade": report.grade,
        "passed": report.passed,
        "gate_passed": gate_ok,
        "artifact_count": len(manifest.artifacts),
        "warnings": _dedupe(list(manifest.warnings) + list(report.warnings)),
        "files": {
            "product": "input/product.synthetic.json",
            "manifest": "manifest.json",
            "reports": list(written_reports),
            "preview_html": preview_result.html_rel_path,
            "images": _image_files(manifest),
        },
    }


def run_render(ns: Namespace) -> dict[str, Any]:
    from src.renderer import api as renderer_api
    from src.rules import api as rules_api

    _validate_common(ns)
    aspects = canonical_ratios(_parse_csv(ns.ratios, "ratios"))
    kinds = canonical_kinds(_parse_csv(ns.kinds, "kinds"))
    input_path = Path(ns.input_path)
    product = _load_product_file(input_path)
    pack = rules_api.load_rule_pack(rules_api.normalize_platform(ns.platform), pack_dir=ns.rules_dir)
    options = RenderOptions(
        seed=ns.seed,
        scale=ns.scale,
        emit_svg=not ns.no_svg,
        strict_fonts=ns.strict_fonts,
        font_path=ns.font,
    )
    request = SuiteRenderRequest(
        product=product,
        rule_pack=pack,
        aspects=aspects,
        kinds=kinds,
        options=options,
        asset_root=input_path.resolve().parent,
    )
    manifest = _coerce_manifest(renderer_api.render_suite(request, output_dir=Path(ns.out_dir)))
    return {
        "ok": True,
        "command": "render",
        "platform": pack.platform_id,
        "seed": manifest.seed,
        "artifact_count": len(manifest.artifacts),
        "warnings": list(manifest.warnings),
        "files": {
            "manifest": "manifest.json",
            "images": _image_files(manifest),
        },
    }


def run_check(ns: Namespace) -> dict[str, Any]:
    from src.checker import api as checker_api
    from src.rules import api as rules_api

    _validate_common(ns)
    pack = rules_api.load_rule_pack(rules_api.normalize_platform(ns.platform), pack_dir=ns.rules_dir)
    product: ProductSpec | None = None
    if ns.title is not None:
        title = ns.title
    else:
        product = _load_product_file(Path(ns.input_path))
        title = product.title

    if ns.original_title is not None:
        lock_length = checker_api.lock_length_from_original(ns.original_title, pack)
    else:
        lock_length = ns.lock_title_length

    if ns.keywords is not None:
        keywords = tuple(dict.fromkeys(item.strip() for item in ns.keywords.split(",") if item.strip()))
    else:
        keywords = product.keywords if product is not None else ()

    manifest = _load_manifest_file(Path(ns.manifest_path)) if ns.manifest_path is not None else None
    request = ComplianceRequest(
        title=title,
        pack=pack,
        selling_points=product.selling_points if product is not None else (),
        subtitle=product.subtitle if product is not None else "",
        keywords=keywords,
        lock_length=lock_length,
        manifest=manifest,
        pass_threshold=ns.pass_threshold,
    )
    report = _coerce_report(checker_api.evaluate_compliance(request))
    gate_ok = _gate_passed(report, ns.fail_under, ns.forbid_banned)
    fmt = ns.format or ("both" if ns.out_dir is not None else "json")

    if ns.out_dir is None:
        if fmt == "markdown":
            raw = checker_api.render_markdown_report(report).replace("\r\n", "\n").replace("\r", "\n")
            if not raw.endswith("\n"):
                raw += "\n"
        else:
            from src.contracts.io import canonical_json_text

            raw = canonical_json_text(report.to_dict())
        return {"ok": True, "gate_passed": gate_ok, "_raw_output": raw}

    formats = (ReportFormat.JSON, ReportFormat.MARKDOWN) if fmt == "both" else (ReportFormat(fmt),)
    written = tuple(checker_api.write_reports(report, Path(ns.out_dir), formats=formats))
    return {
        "ok": True,
        "command": "check",
        "platform": pack.platform_id,
        "score": report.score,
        "grade": report.grade,
        "passed": report.passed,
        "gate_passed": gate_ok,
        "files": list(written),
    }


def run_preview(ns: Namespace) -> dict[str, Any]:
    from src.viewer import api as viewer_api

    manifest_path = Path(ns.manifest_path)
    if ns.report_path is not None:
        report_path: Path | None = Path(ns.report_path)
    else:
        sibling = manifest_path.parent / "report.json"
        report_path = sibling if sibling.is_file() else None
    out_path = Path(ns.out_path) if ns.out_path is not None else manifest_path.parent / "preview.html"
    bundle = viewer_api.load_preview_bundle(manifest_path, report_path=report_path, page_title=ns.title)
    result = viewer_api.write_preview(bundle, out_path)
    if not isinstance(result, PreviewWriteResult):
        result = PreviewWriteResult.from_dict(result, validate=False)
    return {
        "ok": True,
        "command": "preview",
        "html_rel_path": result.html_rel_path,
        "artifact_count": result.artifact_count,
        "embedded_report": result.embedded_report,
        "sha256_html": result.sha256_html,
    }
