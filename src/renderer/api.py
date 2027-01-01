"""Frozen public API for the deterministic renderer. Owned by feat/card-renderer."""

from __future__ import annotations

from pathlib import Path

from src.contracts import (
    ArtifactKind,
    ErrorCode,
    ForgeError,
    RenderedArtifact,
    SingleCardRequest,
    SuiteRenderRequest,
    SuiteRenderResult,
    TextBoxLayout,
    TextStyle,
    artifact_id_for,
    atomic_write_bytes,
    atomic_write_text,
    round_half_up,
    sha256_bytes,
    write_json_atomic,
)
from src.renderer.canvas import encode_png_bytes
from src.renderer.layouts import (
    render_color_matrix,
    render_geometric_demo,
    render_selling_point,
    render_sku_compare,
)
from src.renderer.text import TextEngine, compute_text_layout


def _check_kind_prerequisites(kinds, product) -> None:
    for kind in kinds:
        if kind is ArtifactKind.COLOR_MATRIX and len(product.colors) < 1:
            raise ForgeError(
                ErrorCode.INVALID_ARGUMENT,
                "color_matrix requires at least one color in product.colors",
                details={"kind": ArtifactKind.COLOR_MATRIX.value, "colors": 0},
            )
        if kind is ArtifactKind.SKU_COMPARE and len(product.skus) < 1:
            raise ForgeError(
                ErrorCode.INVALID_ARGUMENT,
                "sku_compare requires at least one SKU in product.skus",
                details={"kind": ArtifactKind.SKU_COMPARE.value, "skus": 0},
            )


def render_card(spec: SingleCardRequest, *, output_dir: Path) -> RenderedArtifact:
    """Render one artifact to <output_dir>/images/<artifact_id>.png (+ .svg if emit_svg).

    Never writes manifest.json. For color_matrix, options.color_columns (when set) is
    clamped into [1, min(n, 8)] for readability; otherwise ceil(sqrt(n)) capped to 1..8.
    """
    product = spec.product
    pack = spec.rule_pack
    options = spec.options
    kind = spec.kind
    ratio = spec.ratio
    _check_kind_prerequisites((kind,), product)

    preset = pack.canvas_preset_for(ratio)
    width = min(16384, max(64, round_half_up(preset.width * options.scale)))
    height = min(16384, max(64, round_half_up(preset.height * options.scale)))
    safe_area_px = pack.safe_area_for(ratio).to_px_rect(width, height)

    if kind is ArtifactKind.SELLING_POINT:
        canvas, text_boxes, warnings = render_selling_point(
            product, pack, options, spec.asset_root, ratio, width, height, safe_area_px
        )
    elif kind is ArtifactKind.COLOR_MATRIX:
        canvas, text_boxes, warnings = render_color_matrix(
            product, pack, options, ratio, width, height, safe_area_px
        )
    elif kind is ArtifactKind.SKU_COMPARE:
        canvas, text_boxes, warnings = render_sku_compare(
            product, pack, options, ratio, width, height, safe_area_px
        )
    elif kind is ArtifactKind.GEOMETRIC_DEMO:
        canvas, text_boxes, warnings = render_geometric_demo(
            product, pack, options, ratio, width, height, safe_area_px
        )
    else:
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            "Unsupported artifact kind",
            details={"kind": str(getattr(kind, "value", kind))},
        )

    aid = artifact_id_for(kind, ratio)
    out_root = Path(output_dir)
    png_path = out_root / "images" / f"{aid}.png"
    svg_path = out_root / "images" / f"{aid}.svg"

    rgb_img = canvas.img.convert("RGB")
    png_bytes = encode_png_bytes(rgb_img)
    atomic_write_bytes(png_path, png_bytes)
    sha256_png = sha256_bytes(png_bytes)

    if options.emit_svg:
        svg_text = canvas.svg_text()
        svg_text = svg_text.replace("\r\n", "\n").replace("\r", "\n")
        atomic_write_text(svg_path, svg_text)
        svg_rel_path: str | None = f"images/{aid}.svg"
        sha256_svg: str | None = sha256_bytes(svg_text.encode("utf-8"))
    else:
        if svg_path.exists():
            try:
                svg_path.unlink()
            except OSError as exc:
                raise ForgeError(
                    ErrorCode.IO_WRITE_FAILED,
                    "Unable to remove stale SVG output",
                    details={"filename": svg_path.name},
                ) from exc
        svg_rel_path = None
        sha256_svg = None

    return RenderedArtifact(
        artifact_id=aid,
        kind=kind,
        ratio=ratio,
        width=width,
        height=height,
        png_rel_path=f"images/{aid}.png",
        sha256_png=sha256_png,
        safe_area_px=safe_area_px,
        svg_rel_path=svg_rel_path,
        sha256_svg=sha256_svg,
        text_boxes=tuple(text_boxes),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def render_suite(request: SuiteRenderRequest, *, output_dir: Path) -> SuiteRenderResult:
    """Render requested kinds x ratios in canonical order and atomically write manifest.json."""
    pack = request.rule_pack
    product = request.product
    _check_kind_prerequisites(request.kinds, product)

    out_root = Path(output_dir)
    artifacts: list[RenderedArtifact] = []
    for kind in request.kinds:
        for ratio in request.aspects:
            single = SingleCardRequest(
                product=product,
                rule_pack=pack,
                kind=kind,
                ratio=ratio,
                options=request.options,
                asset_root=request.asset_root,
            )
            artifacts.append(render_card(single, output_dir=out_root))

    merged_warnings = tuple(dict.fromkeys(w for item in artifacts for w in item.warnings))
    manifest = SuiteRenderResult(
        platform=pack.platform_id,
        product_id=product.product_id,
        rule_pack_id=pack.pack_id,
        rule_pack_version=pack.version,
        seed=request.options.seed,
        artifacts=tuple(artifacts),
        warnings=merged_warnings,
    )
    write_json_atomic(out_root / "manifest.json", manifest.to_dict())
    return manifest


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
    engine = TextEngine(font_path=font_path, strict_fonts=strict_fonts)
    bg_hex = style.background_hex if style.background_hex is not None else "#FFFFFF"
    layout, _warnings, _positions, _font = compute_text_layout(
        engine,
        text,
        box_width=box_width,
        box_height=box_height,
        style=style,
        element_id="measure",
        role="text",
        box_x=0,
        box_y=0,
        bg_hex=bg_hex,
        safe_area=None,
        fallback_text=None,
    )
    return layout
