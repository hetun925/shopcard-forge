"""Four deterministic card layouts rendered with Pillow and mirrored into SVG."""

from __future__ import annotations

import math
from pathlib import Path

from src.contracts import (
    AspectRatio,
    ErrorCode,
    ForgeError,
    ProductSpec,
    Rect,
    RenderOptions,
    RulePack,
    TextAlign,
    TextBoxLayout,
    TextStyle,
    ratio_slug,
    round_half_up,
    safe_join,
)
from src.renderer import art, palette
from src.renderer.canvas import ArtBoard, CardCanvas
from src.renderer.text import TextEngine, draw_card_text


def resolve_color_columns(n: int, color_columns: int | None) -> int:
    """Resolve matrix columns: explicit option clamped to [1, min(n, 8)], else ceil(sqrt(n)) capped 1..8."""
    count = max(1, int(n))
    if color_columns is not None:
        return max(1, min(min(count, 8), int(color_columns)))
    return max(1, min(8, math.ceil(math.sqrt(count))))


def _price_fallback(price_text: str) -> str:
    digits = "".join(ch for ch in str(price_text) if ch.isascii() and ch.isdigit())
    if digits:
        return f"PRICE {digits[:10]}"
    return "PRICE"


def _spec_keys(product: ProductSpec) -> list[str]:
    if product.spec_columns:
        return list(product.spec_columns)
    keys: list[str] = []
    seen: set[str] = set()
    for sku in product.skus:
        for attr in sku.attributes:
            if attr.key not in seen:
                seen.add(attr.key)
                keys.append(attr.key)
    return keys


def _sku_attr_value(sku, key: str) -> str:
    found: str | None = None
    for attr in sku.attributes:
        if attr.key == key:
            found = attr.value
            break
    if found is None or not found.strip():
        return "—"
    return found


def _spec_max_lines(row_h: int, u: float, threshold_px: float = 48.0) -> int:
    return 2 if row_h >= max(4, round_half_up(threshold_px * u)) else 1


class _CardBuilder:
    def __init__(
        self,
        *,
        canvas: CardCanvas,
        engine: TextEngine,
        safe_area: Rect,
        unit: float,
    ) -> None:
        self.canvas = canvas
        self.engine = engine
        self.safe_area = safe_area
        self.u = unit
        self.text_boxes: list[TextBoxLayout] = []
        self.warnings: list[str] = []
        self._ids: set[str] = set()

    def _unique_id(self, base: str) -> str:
        clean = "".join(ch if (ch.isalnum() and ch.isascii()) or ch in "._-" else "-" for ch in str(base))[:64]
        clean = clean.strip(".-") or "text"
        clean = clean[:64]
        if clean not in self._ids:
            self._ids.add(clean)
            return clean
        for k in range(2, 10000):
            suffix = f"-{k}"
            cand = f"{clean[:64 - len(suffix)]}{suffix}"
            if cand not in self._ids:
                self._ids.add(cand)
                return cand
        return clean[:63] + "z"

    def px(self, base_px: float) -> int:
        return max(1, min(600, round_half_up(base_px * self.u)))

    def text(
        self,
        *,
        element_id: str,
        role: str,
        text: str,
        box: Rect,
        size_px: float,
        min_size_px: float,
        fg: str,
        bg: str,
        max_lines: int = 1,
        bold: bool = False,
        align: TextAlign = TextAlign.LEFT,
        lh_ratio: float = 1.25,
        fallback: str | None = None,
        backdrop: bool = False,
        pad_x: int | None = None,
        pad_y: int | None = None,
        radius: int = 0,
    ) -> TextBoxLayout:
        font_size = max(1, min(600, round_half_up(size_px)))
        min_font_size = max(1, min(font_size, round_half_up(min_size_px)))
        style = TextStyle(
            font_size_px=font_size,
            min_font_size_px=min_font_size,
            color_hex=fg,
            max_lines=max(1, min(20, int(max_lines))),
            background_hex=None,
            bold=bool(bold),
            line_height_ratio=max(0.8, min(3.0, float(lh_ratio))),
            align=align,
        )
        safe_box = Rect(
            x=int(box.x),
            y=int(box.y),
            width=max(0, int(box.width)),
            height=max(0, int(box.height)),
        )
        tb, warns = draw_card_text(
            self.canvas,
            self.engine,
            box=safe_box,
            text=text,
            style=style,
            element_id=self._unique_id(element_id),
            role=role,
            bg_hex=bg,
            safe_area=self.safe_area,
            fallback_text=fallback,
            backdrop=backdrop,
            pad_x=max(0, int(pad_x)) if pad_x is not None else max(1, round_half_up(4 * self.u)),
            pad_y=max(0, int(pad_y)) if pad_y is not None else max(1, round_half_up(2 * self.u)),
            radius=max(0, int(radius)),
        )
        self.text_boxes.append(tb)
        self.warnings.extend(warns)
        return tb

    def result(self) -> tuple[CardCanvas, tuple[TextBoxLayout, ...], tuple[str, ...]]:
        deduped = tuple(dict.fromkeys(self.warnings))
        return self.canvas, tuple(self.text_boxes), deduped


def _draw_header_panel(
    b: _CardBuilder,
    product: ProductSpec,
    pack: RulePack,
    *,
    summary_text: str,
    summary_fallback: str,
    header_h: int,
    title_role: str = "title",
    title_base_px: float = 36.0,
) -> None:
    S = b.safe_area
    u = b.u
    canvas = b.canvas
    canvas.rect(S.x, S.y, S.width, header_h, palette.SURFACE, rx=max(1, b.px(20)), outline=palette.BORDER, width=1)
    hpad = max(1, b.px(20))
    h_inner_w = max(1, S.width - 2 * hpad)
    h_inner_h = max(1, header_h - 2 * hpad)
    hy0 = S.y + hpad

    pill_w = max(1, min(b.px(180), int(h_inner_w * 0.30)))
    pill_h = max(1, min(h_inner_h, b.px(46)))
    pill_y = hy0 + max(0, (h_inner_h - pill_h) // 2)
    p_bg, p_fg = palette.safe_pill(product.demo_art.primary_hex)
    b.text(
        element_id="summary",
        role="badge",
        text=summary_text,
        box=Rect(S.right - hpad - pill_w, pill_y, pill_w, pill_h),
        size_px=b.px(22),
        min_size_px=b.px(11),
        fg=p_fg,
        bg=p_bg,
        max_lines=1,
        bold=True,
        align=TextAlign.CENTER,
        fallback=summary_fallback,
        backdrop=True,
        radius=pill_h // 2,
    )

    gap = max(1, b.px(16))
    title_w = max(1, h_inner_w - pill_w - gap)
    t_lines = max(1, min(2, int(pack.layout_policy.max_title_lines)))
    b.text(
        element_id="title",
        role=title_role,
        text=product.title,
        box=Rect(S.x + hpad, hy0, title_w, h_inner_h),
        size_px=b.px(title_base_px),
        min_size_px=b.px(18),
        fg=palette.INK,
        bg=palette.SURFACE,
        max_lines=t_lines,
        bold=True,
        align=TextAlign.LEFT,
        fallback="PRODUCT HIGHLIGHTS",
        backdrop=False,
    )


def render_selling_point(
    product: ProductSpec,
    pack: RulePack,
    options: RenderOptions,
    asset_root: Path | None,
    ratio: AspectRatio,
    width: int,
    height: int,
    safe_area: Rect,
) -> tuple[CardCanvas, tuple[TextBoxLayout, ...], tuple[str, ...]]:
    rslug = ratio_slug(ratio)
    canvas = CardCanvas(width, height, palette.CANVAS_BG)
    art.draw_background_bleed(
        canvas,
        product.demo_art.primary_hex,
        product.demo_art.secondary_hex,
        product.demo_art.accent_hex,
        options.seed,
        f"selling_point.{rslug}",
    )
    engine = TextEngine(font_path=options.font_path, strict_fonts=options.strict_fonts)
    u = width / 1080.0
    b = _CardBuilder(canvas=canvas, engine=engine, safe_area=safe_area, unit=u)
    S = safe_area

    canvas.rect(S.x, S.y, S.width, S.height, palette.SURFACE, rx=max(2, b.px(26)), outline=palette.BORDER, width=1)
    pad = max(2, b.px(26))
    ix0 = S.x + pad
    inner_w = max(1, S.width - 2 * pad)
    iy0 = S.y + pad
    iy1 = S.bottom - pad
    inner_h = max(1, iy1 - iy0)

    cy = iy0
    has_badge = bool(product.badge_text and product.badge_text.strip())
    has_price = bool(product.price_text and product.price_text.strip())
    if has_badge or has_price:
        h1 = max(1, min(b.px(54), int(inner_h * 0.08)))
        if has_badge:
            wb = max(1, int(inner_w * (0.36 if has_price else 0.48)))
            b_bg, b_fg = palette.safe_pill(product.demo_art.accent_hex)
            b.text(
                element_id="badge",
                role="badge",
                text=product.badge_text,
                box=Rect(ix0, cy, wb, h1),
                size_px=b.px(24),
                min_size_px=b.px(12),
                fg=b_fg,
                bg=b_bg,
                max_lines=1,
                bold=True,
                align=TextAlign.CENTER,
                fallback="FEATURED",
                backdrop=True,
                radius=h1 // 2,
            )
        if has_price:
            wp = max(1, int(inner_w * (0.40 if has_badge else 0.52)))
            p_bg, p_fg = palette.safe_pill(product.demo_art.primary_hex)
            b.text(
                element_id="price",
                role="price",
                text=product.price_text,
                box=Rect(ix0 + inner_w - wp, cy, wp, h1),
                size_px=b.px(28),
                min_size_px=b.px(13),
                fg=p_fg,
                bg=p_bg,
                max_lines=1,
                bold=True,
                align=TextAlign.CENTER,
                fallback=_price_fallback(product.price_text),
                backdrop=True,
                radius=h1 // 2,
            )
        cy += h1 + max(1, b.px(14))

    t_max_lines = max(1, min(20, int(pack.layout_policy.max_title_lines)))
    t_lh = max(1, round_half_up(b.px(48) * 1.25))
    h_title = max(1, min(max(1, t_max_lines * t_lh + b.px(16)), int(inner_h * 0.30)))
    b.text(
        element_id="title",
        role="title",
        text=product.title,
        box=Rect(ix0, cy, inner_w, h_title),
        size_px=b.px(48),
        min_size_px=b.px(25),
        fg=palette.INK,
        bg=palette.SURFACE,
        max_lines=t_max_lines,
        bold=True,
        align=TextAlign.LEFT,
        fallback="PRODUCT HIGHLIGHTS",
        backdrop=False,
    )
    cy += h_title + max(1, b.px(10))

    if product.subtitle:
        h_sub = max(1, min(b.px(76), int(inner_h * 0.12)))
        b.text(
            element_id="subtitle",
            role="subtitle",
            text=product.subtitle,
            box=Rect(ix0, cy, inner_w, h_sub),
            size_px=b.px(28),
            min_size_px=b.px(16),
            fg=palette.INK_MUTED,
            bg=palette.SURFACE,
            max_lines=2,
            bold=False,
            align=TextAlign.LEFT,
            fallback="PRODUCT OVERVIEW",
            backdrop=False,
        )
        cy += h_sub + max(1, b.px(16))

    pts = list(product.selling_points)
    pts_area_h = 0
    cols_pts = 1
    rows_pts = 1
    if pts:
        n_pts = len(pts)
        cols_pts = 2 if n_pts == 4 else min(3, n_pts)
        rows_pts = max(1, math.ceil(n_pts / cols_pts))
        if rows_pts == 1:
            pts_area_h = max(1, min(b.px(180), int(inner_h * 0.26)))
        else:
            raw_pts_h = b.px(rows_pts * 112 + (rows_pts - 1) * 12)
            pts_area_h = max(1, min(raw_pts_h, int(inner_h * 0.38)))

    hero_bottom_limit = iy1
    if pts:
        pts_y = iy1 - pts_area_h
        hero_bottom_limit = pts_y - max(1, b.px(18))
        _draw_selling_points(b, pts, ix0, pts_y, inner_w, pts_area_h, cols_pts, rows_pts, product)
    hero_h = max(0, min(hero_bottom_limit, iy1) - cy)
    hero = Rect(ix0, cy, inner_w, hero_h)
    if hero.width > 0 and hero.height > 0:
        if product.image_rel_path:
            root = Path(asset_root) if asset_root is not None else Path.cwd()
            img_path = safe_join(root, product.image_rel_path, must_exist=True)
            art.draw_user_photo(
                canvas,
                img_path,
                hero,
                product.demo_art,
                seed=options.seed,
                namespace=f"selling_point.photo.{rslug}",
            )
        else:
            bg_tint = palette.mix(palette.SURFACE, product.demo_art.primary_hex, 0.07)
            board = ArtBoard(
                hero.width,
                hero.height,
                bg_tint,
                origin_x=hero.x,
                origin_y=hero.y,
                ss=2,
            )
            art.draw_motif(
                board,
                product.demo_art,
                options.seed,
                f"selling_point.motif.{rslug}",
                accent_count=20,
            )
            board.finish_to(canvas)
            canvas.polyline(
                [
                    (hero.x, hero.y),
                    (hero.right, hero.y),
                    (hero.right, hero.bottom),
                    (hero.x, hero.bottom),
                ],
                palette.BORDER,
                max(1, b.px(2)),
                closed=True,
            )

    return b.result()


def _draw_selling_points(
    b: _CardBuilder,
    pts: list[str],
    ix0: int,
    pts_y: int,
    inner_w: int,
    pts_area_h: int,
    cols_pts: int,
    rows_pts: int,
    product: ProductSpec,
) -> None:
    u = b.u
    card_gap = max(1, b.px(12))
    card_w = max(1, (inner_w - (cols_pts - 1) * card_gap) // max(1, cols_pts))
    row_h = max(1, (pts_area_h - (rows_pts - 1) * card_gap) // max(1, rows_pts))
    accents = (product.demo_art.primary_hex, product.demo_art.secondary_hex, product.demo_art.accent_hex)
    pill_bg, pill_fg = palette.safe_pill(product.demo_art.primary_hex)

    for idx, pt in enumerate(pts):
        r = idx // cols_pts
        c = idx % cols_pts
        px = ix0 + c * (card_w + card_gap)
        py = pts_y + r * (row_h + card_gap)
        if px + card_w > b.safe_area.right or py + row_h > b.safe_area.bottom:
            continue
        b.canvas.rect(px, py, card_w, row_h, palette.SURFACE_SOFT, rx=max(1, b.px(14)))
        bar_w = max(1, b.px(5))
        b.canvas.rect(px + max(1, b.px(6)), py + max(1, b.px(10)), bar_w, max(1, row_h - 2 * b.px(10)), accents[idx % 3])

        inset = max(1, b.px(14))
        inner_x = px + inset
        inner_card_w = max(1, card_w - 2 * inset)
        inner_y = py + max(1, b.px(10))
        inner_card_h = max(1, row_h - 2 * max(1, b.px(10)))

        pill_h = max(1, min(b.px(32), int(inner_card_h * 0.32)))
        pill_w = max(1, min(inner_card_w, b.px(56)))
        b.text(
            element_id=f"point-num-{idx + 1}",
            role="label",
            text=f"{idx + 1:02d}",
            box=Rect(inner_x, inner_y, pill_w, pill_h),
            size_px=max(2, round_half_up(min(pill_h * 0.56, pill_w * 0.34))),
            min_size_px=max(1, round_half_up(min(pill_h * 0.56, pill_w * 0.34) * 0.6)),
            fg=pill_fg,
            bg=pill_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback=f"{idx + 1:02d}",
            backdrop=True,
            radius=pill_h // 2,
            pad_x=0,
            pad_y=0,
        )

        pt_y = inner_y + pill_h + max(1, b.px(8))
        pt_h = max(0, (inner_y + inner_card_h) - pt_y)
        text_w = max(1, inner_card_w - bar_w - max(1, b.px(4)))
        b.text(
            element_id=f"point-{idx + 1}",
            role="selling_point",
            text=pt,
            box=Rect(inner_x + bar_w + max(1, b.px(4)), pt_y, text_w, pt_h),
            size_px=b.px(23),
            min_size_px=b.px(13),
            fg=palette.INK,
            bg=palette.SURFACE_SOFT,
            max_lines=3,
            bold=False,
            align=TextAlign.LEFT,
            fallback=f"POINT {idx + 1:02d} - KEY FEATURE",
            backdrop=False,
        )


def render_color_matrix(
    product: ProductSpec,
    pack: RulePack,
    options: RenderOptions,
    ratio: AspectRatio,
    width: int,
    height: int,
    safe_area: Rect,
) -> tuple[CardCanvas, tuple[TextBoxLayout, ...], tuple[str, ...]]:
    if len(product.colors) < 1:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "color_matrix requires at least one color swatch")

    rslug = ratio_slug(ratio)
    canvas = CardCanvas(width, height, palette.CANVAS_BG)
    art.draw_background_bleed(
        canvas,
        product.demo_art.primary_hex,
        product.demo_art.secondary_hex,
        product.demo_art.accent_hex,
        options.seed,
        f"color_matrix.{rslug}",
    )
    engine = TextEngine(font_path=options.font_path, strict_fonts=options.strict_fonts)
    u = width / 1080.0
    b = _CardBuilder(canvas=canvas, engine=engine, safe_area=safe_area, unit=u)
    S = safe_area
    n = len(product.colors)

    header_h = max(1, min(b.px(144), int(S.height * 0.21)))
    _draw_header_panel(
        b,
        product,
        pack,
        summary_text=f"{n} COLORS",
        summary_fallback=f"{n} COLORS",
        header_h=header_h,
        title_base_px=38.0,
    )

    gap = max(1, b.px(14))
    grid_top = S.y + header_h + gap
    grid_w = max(0, S.width)
    grid_h = max(0, S.bottom - grid_top)
    cols = resolve_color_columns(n, options.color_columns)
    rows = max(1, math.ceil(n / cols))
    cell_gap = max(1, b.px(12))
    cell_w = max(1, (grid_w - (cols - 1) * cell_gap) // cols) if grid_w > 0 else 1
    cell_h = max(1, (grid_h - (rows - 1) * cell_gap) // rows) if grid_h > 0 else 1

    pad = max(1, round_half_up(8 * u))
    sg = max(1, round_half_up(4 * u))
    sw_ratio_w = 0.38

    for idx, c in enumerate(product.colors):
        r = idx // cols
        col = idx % cols
        x = S.x + col * (cell_w + cell_gap)
        y = grid_top + r * (cell_h + cell_gap)
        if x + cell_w > S.right or y + cell_h > S.bottom:
            continue
        canvas.rect(x, y, cell_w, cell_h, palette.SURFACE, rx=max(1, round_half_up(10 * u)), outline=palette.BORDER, width=1)
        sw_w = max(1, int(cell_w * sw_ratio_w))
        sw_h = max(1, cell_h - 2 * pad)
        canvas.rect(x + pad, y + pad, sw_w, sw_h, c.hex_color, rx=max(1, round_half_up(6 * u)))

        lx = x + pad + sw_w + pad
        lw = max(1, (x + cell_w - pad) - lx)
        lh_total = max(1, cell_h - 2 * pad)

        num_h = max(1, int(lh_total * 0.26))
        num_size = max(4, round_half_up(min(num_h * 0.56, lw * 0.30)))
        np_bg, np_fg = palette.safe_pill(product.demo_art.primary_hex)
        b.text(
            element_id=f"swatch-num-{idx + 1}",
            role="swatch_index",
            text=f"{idx + 1:02d}",
            box=Rect(lx, y + pad, lw, num_h),
            size_px=num_size,
            min_size_px=max(1, round_half_up(num_size * 0.6)),
            fg=np_fg,
            bg=np_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback=f"{idx + 1:02d}",
            backdrop=True,
            radius=max(1, num_h // 3),
            pad_x=0,
            pad_y=0,
        )

        code_h = max(1, int(lh_total * 0.25))
        code_y = y + pad + num_h + sg
        code_size = max(4, round_half_up(min(code_h * 0.60, lw * 0.26)))
        b.text(
            element_id=f"swatch-code-{idx + 1}",
            role="swatch_code",
            text=c.code,
            box=Rect(lx, code_y, lw, code_h),
            size_px=code_size,
            min_size_px=max(1, round_half_up(code_size * 0.6)),
            fg=palette.INK,
            bg=palette.SURFACE,
            max_lines=1,
            bold=True,
            align=TextAlign.LEFT,
            fallback=c.code if c.code.isascii() else f"{idx + 1:02d}",
            backdrop=False,
        )

        name_y = code_y + code_h + sg
        name_h = max(1, (y + pad + lh_total) - name_y)
        name_size = max(4, round_half_up(min(name_h * 0.34, lw * 0.23)))
        b.text(
            element_id=f"swatch-name-{idx + 1}",
            role="swatch_name",
            text=c.name,
            box=Rect(lx, name_y, lw, name_h),
            size_px=name_size,
            min_size_px=max(1, round_half_up(name_size * 0.55)),
            fg=palette.INK_MUTED,
            bg=palette.SURFACE,
            max_lines=2,
            bold=False,
            align=TextAlign.LEFT,
            fallback=f"{c.code} {c.hex_color}" if c.code.isascii() else f"SWATCH {idx + 1:02d}",
            backdrop=False,
        )

    return b.result()


def render_sku_compare(
    product: ProductSpec,
    pack: RulePack,
    options: RenderOptions,
    ratio: AspectRatio,
    width: int,
    height: int,
    safe_area: Rect,
) -> tuple[CardCanvas, tuple[TextBoxLayout, ...], tuple[str, ...]]:
    if len(product.skus) < 1:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "sku_compare requires at least one SKU")

    rslug = ratio_slug(ratio)
    canvas = CardCanvas(width, height, palette.CANVAS_BG)
    art.draw_background_bleed(
        canvas,
        product.demo_art.primary_hex,
        product.demo_art.secondary_hex,
        product.demo_art.accent_hex,
        options.seed,
        f"sku_compare.{rslug}",
    )
    engine = TextEngine(font_path=options.font_path, strict_fonts=options.strict_fonts)
    u = width / 1080.0
    b = _CardBuilder(canvas=canvas, engine=engine, safe_area=safe_area, unit=u)
    S = safe_area
    n_skus = len(product.skus)
    spec_keys = _spec_keys(product)

    header_h = max(1, min(b.px(136), int(S.height * 0.19)))
    _draw_header_panel(
        b,
        product,
        pack,
        summary_text=f"{n_skus} SKUS",
        summary_fallback=f"{n_skus} SKUS",
        header_h=header_h,
        title_base_px=36.0,
    )

    gap = max(1, b.px(10))
    table_top = S.y + header_h + max(1, b.px(14))
    table_h = max(0, S.bottom - table_top)

    if n_skus <= 3:
        _sku_table_columns(b, product, spec_keys, table_top, table_h, gap)
    else:
        _sku_table_rows(b, product, spec_keys, table_top, table_h, gap)

    return b.result()


def _sku_identity_boxes_in_column(
    b: _CardBuilder,
    sku,
    sku_index: int,
    accent_col: str,
    card_x: int,
    card_y: int,
    card_w: int,
    card_h: int,
) -> None:
    canvas = b.canvas
    canvas.rect(card_x, card_y, card_w, card_h, palette.SURFACE, rx=max(1, b.px(12)), outline=palette.BORDER, width=1)
    inset = max(1, b.px(12))
    pad_top = inset + max(1, b.px(8))
    b.canvas.rect(card_x + inset, card_y + inset, max(1, card_w - 2 * inset), max(1, b.px(8)), accent_col, rx=1)

    iw = max(1, card_w - 2 * inset)
    rem_top = card_y + pad_top
    rem_bottom = card_y + card_h - inset
    rem_h = max(1, rem_bottom - rem_top)

    has_price = bool(sku.price_text and sku.price_text.strip())
    has_badge = bool(sku.badge and sku.badge.strip())
    lbl_h = max(1, int(rem_h * (0.56 if (has_price or has_badge) else 1.0)))
    b.text(
        element_id=f"sku-{sku_index}-label",
        role="sku_label",
        text=sku.label,
        box=Rect(card_x + inset, rem_top, iw, lbl_h),
        size_px=b.px(26),
        min_size_px=b.px(14),
        fg=palette.INK,
        bg=palette.SURFACE,
        max_lines=2,
        bold=True,
        align=TextAlign.LEFT,
        fallback=sku.sku_id if sku.sku_id.isascii() else f"SKU {sku_index + 1:02d}",
        backdrop=False,
    )
    if not (has_price or has_badge):
        return

    br_y = rem_top + lbl_h + inset
    br_h = max(1, rem_bottom - br_y)
    pill_h = max(1, min(br_h, b.px(36)))
    pill_y = br_y + max(0, (br_h - pill_h) // 2)

    if has_price and has_badge:
        price_w = max(1, int(iw * 0.57))
        badge_w = max(1, iw - price_w - max(1, b.px(6)))
    elif has_price:
        price_w = iw
        badge_w = 0
    else:
        price_w = 0
        badge_w = iw

    if has_price:
        p_bg, p_fg = palette.safe_pill("#E9C46A")
        b.text(
            element_id=f"sku-{sku_index}-price",
            role="price",
            text=sku.price_text,
            box=Rect(card_x + inset, pill_y, price_w, pill_h),
            size_px=b.px(20),
            min_size_px=b.px(11),
            fg=p_fg,
            bg=p_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback=_price_fallback(sku.price_text),
            backdrop=True,
            radius=pill_h // 2,
            pad_x=1,
            pad_y=0,
        )
    if has_badge:
        s_bg, s_fg = palette.safe_pill("#264653")
        bx = card_x + inset + price_w + max(1, b.px(6)) if has_price else card_x + inset
        b.text(
            element_id=f"sku-{sku_index}-badge",
            role="badge",
            text=sku.badge,
            box=Rect(bx, pill_y, badge_w, pill_h),
            size_px=b.px(16),
            min_size_px=b.px(9),
            fg=s_fg,
            bg=s_bg,
            max_lines=1,
            bold=False,
            align=TextAlign.CENTER,
            fallback="BADGE",
            backdrop=True,
            radius=pill_h // 2,
            pad_x=1,
            pad_y=0,
        )


def _sku_table_columns(
    b: _CardBuilder,
    product: ProductSpec,
    spec_keys: list[str],
    table_top: int,
    table_h: int,
    gap: int,
) -> None:
    S = b.safe_area
    skus = product.skus
    n_skus = len(skus)
    hdr_h = max(1, min(b.px(176), int(table_h * 0.30)))
    has_keys = len(spec_keys) > 0
    key_col_w = int(S.width * 0.20) if has_keys else 0
    sku_area_w = max(1, S.width - key_col_w - (gap if has_keys else 0))
    sku_col_w = max(1, (sku_area_w - (n_skus - 1) * gap) // n_skus)

    fallback_accents = (product.demo_art.primary_hex, product.demo_art.secondary_hex, product.demo_art.accent_hex)
    accents = [
        product.colors[j % len(product.colors)].hex_color if product.colors else fallback_accents[j % 3]
        for j in range(n_skus)
    ]

    if has_keys and key_col_w > 0:
        canvas = b.canvas
        canvas.rect(S.x, table_top, key_col_w, hdr_h, palette.DEEP_PANEL, rx=max(1, b.px(10)))
        cp = max(1, b.px(10))
        b.text(
            element_id="spec-corner",
            role="label",
            text="SPEC",
            box=Rect(S.x + cp, table_top + cp, max(1, key_col_w - 2 * cp), max(1, hdr_h - 2 * cp)),
            size_px=b.px(22),
            min_size_px=b.px(12),
            fg=palette.DEEP_PANEL_FG,
            bg=palette.DEEP_PANEL,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback="SPEC",
            backdrop=False,
        )

    for j, sku in enumerate(skus):
        x = S.x + (key_col_w + gap if has_keys else 0) + j * (sku_col_w + gap)
        if x + sku_col_w > S.right:
            continue
        _sku_identity_boxes_in_column(b, sku, j, accents[j], x, table_top, sku_col_w, hdr_h)

    n_rows = len(spec_keys)
    if not n_rows:
        return
    body_top = table_top + hdr_h + gap
    body_h = max(0, S.bottom - body_top)
    row_gap = max(1, b.px(8))
    row_h = max(1, (body_h - (n_rows - 1) * row_gap) // n_rows) if body_h > 0 else 1
    cp = max(1, min(b.px(10), row_h // 5))
    inner_rh = max(1, row_h - 2 * cp)
    min_sz = max(2, min(b.px(12), round_half_up(inner_rh * 0.55)))
    base_sz = max(min_sz, min(b.px(24), round_half_up(inner_rh * 0.62)))
    ml = _spec_max_lines(row_h, b.u, 48.0)

    for r, key in enumerate(spec_keys):
        ry = body_top + r * (row_h + row_gap)
        if ry + row_h > S.bottom:
            continue
        b.canvas.rect(S.x, ry, key_col_w, row_h, palette.KEY_CELL_BG, rx=max(1, b.px(10)))
        if key_col_w > 0:
            b.text(
                element_id=f"spec-key-{r}",
                role="spec_key",
                text=key,
                box=Rect(S.x + cp, ry + cp, max(1, key_col_w - 2 * cp), max(1, inner_rh)),
                size_px=base_sz,
                min_size_px=min_sz,
                fg=palette.INK,
                bg=palette.KEY_CELL_BG,
                max_lines=ml,
                bold=True,
                align=TextAlign.LEFT,
                fallback=f"SPEC {r + 1:02d}",
                backdrop=False,
            )
        for j, sku in enumerate(skus):
            x = S.x + (key_col_w + gap if has_keys else 0) + j * (sku_col_w + gap)
            if x + sku_col_w > S.right:
                continue
            b.canvas.rect(x, ry, sku_col_w, row_h, palette.SURFACE, rx=max(1, b.px(10)))
            val = _sku_attr_value(sku, key)
            b.text(
                element_id=f"sku-{j}-{r}",
                role="spec_value",
                text=val,
                box=Rect(x + cp, ry + cp, max(1, sku_col_w - 2 * cp), max(1, inner_rh)),
                size_px=base_sz,
                min_size_px=min_sz,
                fg=palette.INK,
                bg=palette.SURFACE,
                max_lines=ml,
                bold=False,
                align=TextAlign.CENTER,
                fallback="-" if val == "—" else None,
                backdrop=False,
            )


def _sku_table_rows(
    b: _CardBuilder,
    product: ProductSpec,
    spec_keys: list[str],
    table_top: int,
    table_h: int,
    gap: int,
) -> None:
    S = b.safe_area
    skus = product.skus
    n_skus = len(skus)
    has_keys = len(spec_keys) > 0
    key_col_w = int(S.width * 0.30) if has_keys else S.width
    hdr_h = max(1, min(b.px(80), int(table_h * 0.16))) if has_keys else 0
    n_spec = len(spec_keys)
    spec_col_w = max(1, (S.width - key_col_w - n_spec * gap) // n_spec) if n_spec > 0 else 1

    if has_keys:
        k_bg, k_fg = palette.safe_pill(product.demo_art.primary_hex)
        canvas = b.canvas
        cp = max(1, b.px(8))
        canvas.rect(S.x, table_top, key_col_w, hdr_h, k_bg, rx=max(1, b.px(8)))
        b.text(
            element_id="sku-corner",
            role="label",
            text="SKU",
            box=Rect(S.x + cp, table_top + cp, max(1, key_col_w - 2 * cp), max(1, hdr_h - 2 * cp)),
            size_px=b.px(22),
            min_size_px=b.px(11),
            fg=k_fg,
            bg=k_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.LEFT,
            fallback="SKU",
            backdrop=False,
        )
        for j, key in enumerate(spec_keys):
            sx = S.x + key_col_w + gap + j * (spec_col_w + gap)
            if sx + spec_col_w > S.right:
                continue
            canvas.rect(sx, table_top, spec_col_w, hdr_h, palette.KEY_CELL_BG, rx=max(1, b.px(8)))
            b.text(
                element_id=f"spec-col-{j}",
                role="spec_key",
                text=key,
                box=Rect(sx + cp, table_top + cp, max(1, spec_col_w - 2 * cp), max(1, hdr_h - 2 * cp)),
                size_px=b.px(20),
                min_size_px=b.px(10),
                fg=palette.INK,
                bg=palette.KEY_CELL_BG,
                max_lines=2,
                bold=True,
                align=TextAlign.CENTER,
                fallback=f"SPEC {j + 1:02d}",
                backdrop=False,
            )

    body_top = table_top + hdr_h + (gap if has_keys else 0)
    body_h = max(0, S.bottom - body_top)
    row_gap = max(1, b.px(6))
    row_h = max(1, (body_h - (n_skus - 1) * row_gap) // n_skus) if body_h > 0 else 1
    cp = max(1, min(b.px(6), row_h // 5))
    inner_rh = max(1, row_h - 2 * cp)
    min_sz_val = max(2, min(b.px(10), round_half_up(inner_rh * 0.55)))
    base_sz_val = max(min_sz_val, min(b.px(20), round_half_up(inner_rh * 0.62)))
    ml = _spec_max_lines(row_h, b.u, 44.0)
    compact = row_h < max(4, b.px(72))

    for i, sku in enumerate(skus):
        ry = body_top + i * (row_h + row_gap)
        if ry + row_h > S.bottom:
            continue
        b.canvas.rect(S.x, ry, key_col_w, row_h, palette.SURFACE, rx=max(1, b.px(8)))
        bar_w = max(1, min(b.px(5), key_col_w))
        b.canvas.rect(S.x, ry, bar_w, row_h, product.demo_art.secondary_hex)
        ix = S.x + bar_w + cp
        iw = max(1, key_col_w - bar_w - 2 * cp)
        has_price = bool(sku.price_text and sku.price_text.strip())
        has_badge = bool(sku.badge and sku.badge.strip())

        if compact:
            # Single-band horizontal identity: label, price, badge side by side.
            avail_w = max(1, iw - 2 * cp)
            if has_price and has_badge:
                lw_part = max(1, int(avail_w * 0.42))
                pw = max(1, int(avail_w * 0.30))
                bw = max(1, avail_w - lw_part - pw)
            elif has_price:
                lw_part = max(1, int(avail_w * 0.58))
                pw = max(1, avail_w - lw_part)
                bw = 0
            elif has_badge:
                lw_part = max(1, int(avail_w * 0.62))
                pw = 0
                bw = max(1, avail_w - lw_part)
            else:
                lw_part = avail_w
                pw = 0
                bw = 0

            b.text(
                element_id=f"sku-{i}-label",
                role="sku_label",
                text=sku.label,
                box=Rect(ix, ry + cp, lw_part, max(1, row_h - 2 * cp)),
                size_px=b.px(20),
                min_size_px=b.px(10),
                fg=palette.INK,
                bg=palette.SURFACE,
                max_lines=1,
                bold=True,
                align=TextAlign.LEFT,
                fallback=sku.sku_id if sku.sku_id.isascii() else f"SKU {i + 1:02d}",
                backdrop=False,
            )
            cursor_x = ix + lw_part + cp
            if has_price:
                p_bg, p_fg = palette.safe_pill("#E9C46A")
                b.text(
                    element_id=f"sku-{i}-price",
                    role="price",
                    text=sku.price_text,
                    box=Rect(cursor_x, ry + cp, pw, max(1, row_h - 2 * cp)),
                    size_px=b.px(17),
                    min_size_px=b.px(9),
                    fg=p_fg,
                    bg=p_bg,
                    max_lines=1,
                    bold=True,
                    align=TextAlign.CENTER,
                    fallback=_price_fallback(sku.price_text),
                    backdrop=True,
                    radius=max(1, row_h // 4),
                    pad_x=0,
                    pad_y=0,
                )
                cursor_x += pw + cp
            if has_badge:
                s_bg, s_fg = palette.safe_pill("#264653")
                b.text(
                    element_id=f"sku-{i}-badge",
                    role="badge",
                    text=sku.badge,
                    box=Rect(cursor_x, ry + cp, bw, max(1, row_h - 2 * cp)),
                    size_px=b.px(15),
                    min_size_px=b.px(8),
                    fg=s_fg,
                    bg=s_bg,
                    max_lines=1,
                    bold=False,
                    align=TextAlign.CENTER,
                    fallback="BADGE",
                    backdrop=True,
                    radius=max(1, row_h // 4),
                    pad_x=0,
                    pad_y=0,
                )
        else:
            inner_h = max(1, row_h - 2 * cp)
            lbl_h = max(1, int(inner_h * (0.54 if (has_price or has_badge) else 1.0)))
            b.text(
                element_id=f"sku-{i}-label",
                role="sku_label",
                text=sku.label,
                box=Rect(ix, ry + cp, iw, lbl_h),
                size_px=b.px(24),
                min_size_px=b.px(12),
                fg=palette.INK,
                bg=palette.SURFACE,
                max_lines=1,
                bold=True,
                align=TextAlign.LEFT,
                fallback=sku.sku_id if sku.sku_id.isascii() else f"SKU {i + 1:02d}",
                backdrop=False,
            )
            if has_price or has_badge:
                br_y = ry + cp + lbl_h + cp
                br_h = max(1, (ry + cp + inner_h) - br_y)
                price_w = max(1, int(iw * 0.60)) if (has_price and has_badge) else iw if has_price else 0
                badge_w = max(1, iw - price_w - cp) if (has_price and has_badge) else iw
                if has_price:
                    p_bg, p_fg = palette.safe_pill("#E9C46A")
                    b.text(
                        element_id=f"sku-{i}-price",
                        role="price",
                        text=sku.price_text,
                        box=Rect(ix, br_y, price_w, br_h),
                        size_px=b.px(19),
                        min_size_px=b.px(10),
                        fg=p_fg,
                        bg=p_bg,
                        max_lines=1,
                        bold=True,
                        align=TextAlign.CENTER,
                        fallback=_price_fallback(sku.price_text),
                        backdrop=True,
                        radius=max(1, br_h // 2),
                        pad_x=1,
                        pad_y=0,
                    )
                if has_badge:
                    s_bg, s_fg = palette.safe_pill("#264653")
                    bx = ix + price_w + cp if has_price else ix
                    b.text(
                        element_id=f"sku-{i}-badge",
                        role="badge",
                        text=sku.badge,
                        box=Rect(bx, br_y, badge_w, br_h),
                        size_px=b.px(15),
                        min_size_px=b.px(8),
                        fg=s_fg,
                        bg=s_bg,
                        max_lines=1,
                        bold=False,
                        align=TextAlign.CENTER,
                        fallback="BADGE",
                        backdrop=True,
                        radius=max(1, br_h // 2),
                        pad_x=1,
                        pad_y=0,
                    )

        for j, key in enumerate(spec_keys):
            sx = S.x + key_col_w + gap + j * (spec_col_w + gap)
            if sx + spec_col_w > S.right:
                continue
            b.canvas.rect(sx, ry, spec_col_w, row_h, palette.SURFACE, rx=max(1, b.px(8)))
            val = _sku_attr_value(sku, key)
            b.text(
                element_id=f"sku-{i}-{j}",
                role="spec_value",
                text=val,
                box=Rect(sx + cp, ry + cp, max(1, spec_col_w - 2 * cp), max(1, inner_rh)),
                size_px=base_sz_val,
                min_size_px=min_sz_val,
                fg=palette.INK,
                bg=palette.SURFACE,
                max_lines=ml,
                bold=False,
                align=TextAlign.CENTER,
                fallback="-" if val == "—" else None,
                backdrop=False,
            )


def render_geometric_demo(
    product: ProductSpec,
    pack: RulePack,
    options: RenderOptions,
    ratio: AspectRatio,
    width: int,
    height: int,
    safe_area: Rect,
) -> tuple[CardCanvas, tuple[TextBoxLayout, ...], tuple[str, ...]]:
    S = safe_area
    rslug = ratio_slug(ratio)
    canvas = CardCanvas(width, height, palette.CANVAS_BG)
    u = width / 1080.0
    engine = TextEngine(font_path=options.font_path, strict_fonts=options.strict_fonts)
    b = _CardBuilder(canvas=canvas, engine=engine, safe_area=safe_area, unit=u)

    header_h = max(1, min(b.px(184), int(S.height * 0.24)))
    strip_h = max(1, min(b.px(84), int(S.height * 0.12)))
    strip_y = S.bottom - strip_h

    # 1. Background and full-bleed art stage FIRST (before any panel or text).
    canvas.rect(0, 0, width, height, palette.mix(palette.CANVAS_BG, product.demo_art.primary_hex, 0.05))
    stage_top = max(0, min(height, S.y + header_h + b.px(10)))
    stage_bottom = max(stage_top, min(height, strip_y - b.px(10)))
    stage_h = max(0, stage_bottom - stage_top)
    board_bg = palette.mix(palette.CANVAS_BG, product.demo_art.primary_hex, 0.09)
    board = ArtBoard(width, stage_h, board_bg, origin_x=0, origin_y=stage_top, ss=2)
    art.draw_motif(
        board,
        product.demo_art,
        options.seed,
        f"geometric_demo.{rslug}.{product.demo_art.motif}",
        accent_count=30,
        show_dot_grid=True,
    )
    board.finish_to(canvas)

    # 2. Solid panels and non-text chrome.
    canvas.rect(S.x, S.y, S.width, header_h, palette.SURFACE, rx=max(2, b.px(22)), outline=palette.BORDER, width=1)
    canvas.rect(S.x, strip_y, S.width, strip_h, palette.SURFACE, rx=max(2, b.px(20)), outline=palette.BORDER, width=1)
    dot_r = max(2, round_half_up(strip_h * 0.24))
    dot_cy = strip_y + strip_h // 2
    dot_cx = S.x + b.px(44)
    palette_cols = (product.demo_art.primary_hex, product.demo_art.secondary_hex, product.demo_art.accent_hex)
    for k, col in enumerate(palette_cols):
        canvas.circle(dot_cx + k * (2 * dot_r + b.px(12)), dot_cy, dot_r, col)

    # 3. Text and text pills on top.
    hpad = max(2, b.px(24))
    h_inner_w = max(1, S.width - 2 * hpad)
    h_inner_h = max(1, header_h - 2 * hpad)
    hx0 = S.x + hpad
    hy0 = S.y + hpad

    motif_pill_w = max(1, min(b.px(170), int(h_inner_w * 0.28)))
    motif_pill_h = max(1, min(b.px(46), h_inner_h))
    m_bg, m_fg = palette.safe_pill(product.demo_art.primary_hex)
    b.text(
        element_id="motif",
        role="badge",
        text=product.demo_art.motif.upper(),
        box=Rect(S.right - hpad - motif_pill_w, hy0, motif_pill_w, motif_pill_h),
        size_px=b.px(22),
        min_size_px=b.px(11),
        fg=m_fg,
        bg=m_bg,
        max_lines=1,
        bold=True,
        align=TextAlign.CENTER,
        fallback=product.demo_art.motif.upper(),
        backdrop=True,
        radius=motif_pill_h // 2,
    )

    gap = max(1, b.px(16))
    title_w = max(1, h_inner_w - motif_pill_w - gap)
    has_sub = bool(product.subtitle and product.subtitle.strip())
    t_h = h_inner_h if not has_sub else max(1, int(h_inner_h * 0.72))
    t_max_lines = max(1, min(2, int(pack.layout_policy.max_title_lines)))
    b.text(
        element_id="title",
        role="title",
        text=product.title,
        box=Rect(hx0, hy0, title_w, t_h),
        size_px=b.px(38),
        min_size_px=b.px(20),
        fg=palette.INK,
        bg=palette.SURFACE,
        max_lines=t_max_lines,
        bold=True,
        align=TextAlign.LEFT,
        fallback="GEOMETRIC COMPOSITION",
        backdrop=False,
    )
    if has_sub:
        sub_y = hy0 + t_h + max(1, b.px(4))
        sub_h = max(1, (hy0 + h_inner_h) - sub_y)
        b.text(
            element_id="subtitle",
            role="subtitle",
            text=product.subtitle,
            box=Rect(hx0, sub_y, title_w, sub_h),
            size_px=b.px(24),
            min_size_px=b.px(12),
            fg=palette.INK_MUTED,
            bg=palette.SURFACE,
            max_lines=1,
            bold=False,
            align=TextAlign.LEFT,
            fallback="GEOMETRIC ART STUDY",
            backdrop=False,
        )
    dot_r = max(2, round_half_up(strip_h * 0.24))
    dot_cy = strip_y + strip_h // 2
    dot_cx = S.x + b.px(44)
    palette_cols = (product.demo_art.primary_hex, product.demo_art.secondary_hex, product.demo_art.accent_hex)
    for k, col in enumerate(palette_cols):
        canvas.circle(dot_cx + k * (2 * dot_r + b.px(12)), dot_cy, dot_r, col)

    right_x = S.right - b.px(24)
    has_badge = bool(product.badge_text and product.badge_text.strip())
    has_price = bool(product.price_text and product.price_text.strip())
    pill_h = max(1, min(round_half_up(strip_h * 0.62), b.px(46)))
    py = strip_y + max(0, (strip_h - pill_h) // 2)
    if has_price:
        pw = max(1, min(int(S.width * 0.36), b.px(260)))
        p_bg, p_fg = palette.safe_pill(product.demo_art.primary_hex)
        b.text(
            element_id="price",
            role="price",
            text=product.price_text,
            box=Rect(right_x - pw, py, pw, pill_h),
            size_px=b.px(22),
            min_size_px=b.px(11),
            fg=p_fg,
            bg=p_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback=_price_fallback(product.price_text),
            backdrop=True,
            radius=pill_h // 2,
        )
        right_x -= pw + max(1, b.px(12))
    if has_badge:
        bw = max(1, min(int(S.width * 0.24), b.px(170)))
        b_bg, b_fg = palette.safe_pill(product.demo_art.accent_hex)
        b.text(
            element_id="badge",
            role="badge",
            text=product.badge_text,
            box=Rect(right_x - bw, py, bw, pill_h),
            size_px=b.px(20),
            min_size_px=b.px(10),
            fg=b_fg,
            bg=b_bg,
            max_lines=1,
            bold=True,
            align=TextAlign.CENTER,
            fallback="FEATURED",
            backdrop=True,
            radius=pill_h // 2,
        )

    return b.result()
