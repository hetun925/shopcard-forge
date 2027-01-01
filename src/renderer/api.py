"""Frozen public API for the deterministic renderer. Owned by feat/card-renderer."""

from __future__ import annotations

from pathlib import Path

from src.contracts import (
    RenderedArtifact,
    SingleCardRequest,
    SuiteRenderRequest,
    SuiteRenderResult,
    TextBoxLayout,
    TextStyle,
    not_implemented,
)


def render_card(spec: SingleCardRequest, *, output_dir: Path) -> RenderedArtifact:
    """Render one artifact to <output_dir>/images/<artifact_id>.png (+ .svg if emit_svg)."""
    raise not_implemented("renderer.render_card")


def render_suite(request: SuiteRenderRequest, *, output_dir: Path) -> SuiteRenderResult:
    """Render requested kinds x ratios in canonical order and atomically write manifest.json."""
    raise not_implemented("renderer.render_suite")


def measure_and_wrap_text(
    text: str,
    *,
    box_width: int,
    box_height: int,
    style: TextStyle,
    font_path: Path | None = None,
    strict_fonts: bool = False,
) -> TextBoxLayout:
    """Pure measurement (no file writes) with lossless wrapping, shrink-to-fit, WCAG contrast."""
    raise not_implemented("renderer.measure_and_wrap_text")
