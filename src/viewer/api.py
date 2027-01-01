"""Frozen public API for the offline preview workbench. Owned by feat/offline-preview."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from src.contracts import ErrorCode, ForgeError, PreviewBundle, PreviewWriteResult, SuiteRenderResult
from src.contracts.compliance import ComplianceReport
from src.contracts.io import atomic_write_text, sha256_bytes
from src.contracts.paths import normalize_rel_posix, safe_join
from src.contracts.preview import EmbeddedAsset
from src.viewer.template import build_workbench_document

DEFAULT_PAGE_TITLE = "shopcard-forge 离线审图台"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _read_utf8_text(source: Path, missing_label: str) -> str:
    """Read UTF-8 (optionally BOM-prefixed) text without leaking absolute paths in errors."""
    try:
        raw = source.read_bytes()
    except FileNotFoundError as exc:
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"{missing_label} not found: '{source.name}'",
            details={"filename": source.name},
        ) from exc
    except OSError as exc:
        raise ForgeError(
            ErrorCode.IO_READ_FAILED,
            f"Unable to read '{source.name}': {exc.strerror or 'I/O error'}",
            details={"filename": source.name},
        ) from exc
    return raw.decode("utf-8-sig")


def _invalid_details(source: Path, exc: Exception) -> dict[str, Any]:
    details: dict[str, Any] = {"filename": source.name}
    if isinstance(exc, ForgeError):
        issues = exc.details.get("issues")
        if isinstance(issues, list) and issues and isinstance(issues[0], dict):
            first = issues[0]
            field_path = str(first.get("path", "$"))
            details["field"] = field_path[:120] if field_path.startswith("$") else "$"
            details["reason"] = str(first.get("keyword") or exc.code.value)[:80]
        else:
            details["reason"] = exc.code.value
            field_name = exc.details.get("field")
            if isinstance(field_name, str) and field_name.replace("_", "").isalnum():
                details["field"] = field_name[:80]
    else:
        details["reason"] = type(exc).__name__
    return details


def _manifest_error(source: Path, exc: Exception, label: str) -> ForgeError:
    return ForgeError(
        ErrorCode.MANIFEST_INVALID,
        f"{label} is not valid or does not match its contract schema: '{source.name}'",
        details=_invalid_details(source, exc),
    )


def _parse_error_code(exc: Exception) -> ErrorCode | None:
    if isinstance(exc, ForgeError):
        return exc.code
    return None


def _load_manifest(manifest_file: Path) -> SuiteRenderResult:
    try:
        text = _read_utf8_text(manifest_file, "Manifest file")
        data = json.loads(text)
        return SuiteRenderResult.from_dict(data, validate=True)
    except (ForgeError, ValueError, TypeError, KeyError, RecursionError) as exc:
        if _parse_error_code(exc) in (ErrorCode.INPUT_NOT_FOUND, ErrorCode.IO_READ_FAILED):
            raise
        raise _manifest_error(manifest_file, exc, "Manifest") from exc


def _load_report(report_file: Path) -> ComplianceReport:
    try:
        text = _read_utf8_text(report_file, "Report file")
        data = json.loads(text)
        return ComplianceReport.from_dict(data, validate=True)
    except (ForgeError, ValueError, TypeError, KeyError, RecursionError) as exc:
        if _parse_error_code(exc) in (ErrorCode.INPUT_NOT_FOUND, ErrorCode.IO_READ_FAILED):
            raise
        raise _manifest_error(report_file, exc, "Compliance report") from exc


def _resolve_page_title(page_title: str | None) -> str:
    if page_title is None:
        return DEFAULT_PAGE_TITLE
    if not isinstance(page_title, str) or not page_title.strip():
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            "page_title must be a non-blank string when provided",
            details={"field": "page_title"},
        )
    if len(page_title) > 120:
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            "page_title must be at most 120 characters",
            details={"field": "page_title", "max_length": 120},
        )
    return page_title


def build_preview_html(bundle: PreviewBundle) -> str:
    """Build the self-contained, byte-deterministic offline review HTML string."""
    return build_workbench_document(bundle)


def load_preview_bundle(
    manifest_path: Path,
    *,
    report_path: Path | None = None,
    page_title: str | None = None,
) -> PreviewBundle:
    """Load manifest, optional explicit report, and verified PNG bytes into a bundle.

    ``report_path=None`` leaves ``report`` as ``None`` (sibling auto-detection belongs to
    the caller pipeline). Explicit report JSON or schema failures are wrapped as
    ``MANIFEST_INVALID`` (exit 3); missing files raise ``INPUT_NOT_FOUND`` (exit 3).
    """
    manifest_file = Path(manifest_path)
    if not manifest_file.is_file():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"Manifest file not found: '{manifest_file.name}'",
            details={"filename": manifest_file.name},
        )
    resolved_title = _resolve_page_title(page_title)
    manifest = _load_manifest(manifest_file)

    report: ComplianceReport | None = None
    if report_path is not None:
        report_file = Path(report_path)
        if not report_file.is_file():
            raise ForgeError(
                ErrorCode.INPUT_NOT_FOUND,
                f"Report file not found: '{report_file.name}'",
                details={"filename": report_file.name},
            )
        report = _load_report(report_file)

    manifest_dir = manifest_file.resolve().parent
    assets: list[EmbeddedAsset] = []
    for art in manifest.artifacts:
        png_path = safe_join(manifest_dir, art.png_rel_path, must_exist=True)
        try:
            png_bytes = png_path.read_bytes()
        except OSError as exc:
            raise ForgeError(
                ErrorCode.IO_READ_FAILED,
                f"Unable to read image '{png_path.name}': {exc.strerror or 'I/O error'}",
                details={"filename": png_path.name, "artifact_id": art.artifact_id},
            ) from exc
        if not png_bytes.startswith(PNG_MAGIC):
            raise ForgeError(
                ErrorCode.MANIFEST_INVALID,
                f"Image is not a PNG file (bad magic bytes) for '{art.artifact_id}'",
                details={"filename": png_path.name, "artifact_id": art.artifact_id},
            )
        digest = sha256_bytes(png_bytes)
        if digest != art.sha256_png.lower():
            raise ForgeError(
                ErrorCode.MANIFEST_INVALID,
                f"PNG sha256 does not match manifest for '{art.artifact_id}'",
                details={"filename": png_path.name, "artifact_id": art.artifact_id},
            )
        assets.append(
            EmbeddedAsset(
                artifact_id=art.artifact_id,
                mime_type="image/png",
                data_base64=base64.b64encode(png_bytes).decode("ascii"),
                sha256=digest,
            )
        )

    return PreviewBundle(
        page_title=resolved_title,
        manifest=manifest,
        report=report,
        assets=tuple(assets),
    )


def write_preview(bundle: PreviewBundle, output_path: Path) -> PreviewWriteResult:
    """Atomically write preview HTML and report its relative name and byte digest."""
    target = Path(output_path)
    html = build_preview_html(bundle)
    atomic_write_text(target, html)
    raw = target.read_bytes()
    return PreviewWriteResult(
        html_rel_path=normalize_rel_posix(target.name),
        artifact_count=len(bundle.manifest.artifacts),
        embedded_report=(bundle.report is not None),
        sha256_html=sha256_bytes(raw),
    )
