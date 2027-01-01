"""Frozen public API for the offline preview workbench. Owned by feat/offline-preview."""

from __future__ import annotations

from pathlib import Path

from src.contracts import PreviewBundle, PreviewWriteResult, not_implemented


def build_preview_html(bundle: PreviewBundle) -> str:
    raise not_implemented("viewer.build_preview_html")


def load_preview_bundle(
    manifest_path: Path,
    *,
    report_path: Path | None = None,
    page_title: str | None = None,
) -> PreviewBundle:
    raise not_implemented("viewer.load_preview_bundle")


def write_preview(bundle: PreviewBundle, output_path: Path) -> PreviewWriteResult:
    raise not_implemented("viewer.write_preview")
