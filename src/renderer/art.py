"""Seed-driven geometric motifs and user-photo composition (all local RNG state)."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageOps

from src.contracts import DemoArtStyle, ErrorCode, ForgeError, Rect, derive_seed, round_half_up
from src.renderer import palette
from src.renderer.canvas import ArtBoard, CardCanvas

_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")


def _arch_polygon(cx: float, y_bottom: float, w: float, h: float) -> list[tuple[float, float]]:
    r = w / 2.0
    straight = max(0.0, h - r)
    sy = y_bottom - straight
    pts: list[tuple[float, float]] = [(cx - r, y_bottom), (cx - r, sy)]
    steps = 32
    for i in range(steps + 1):
        rad = math.radians(180.0 + 180.0 * (i / steps))
        pts.append((cx + r * math.cos(rad), sy + r * math.sin(rad)))
    pts.append((cx + r, y_bottom))
    return pts


def _orbit_polyline(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    tilt_deg: float,
) -> list[tuple[float, float]]:
    tilt = math.radians(tilt_deg)
    ct, st = math.cos(tilt), math.sin(tilt)
    pts: list[tuple[float, float]] = []
    steps = 96
    for i in range(steps):
        rad = 2.0 * math.pi * (i / steps)
        ex = rx * math.cos(rad)
        ey = ry * math.sin(rad)
        pts.append((cx + ex * ct - ey * st, cy + ex * st + ey * ct))
    return pts


def _draw_dot_grid(board: ArtBoard, base_hex: str, dot_hex: str) -> None:
    step = max(16, round_half_up(min(board.w, board.h) / 10.0))
    r = max(1.0, step * 0.055)
    y = step * 0.5
    while y < board.h:
        x = step * 0.5
        while x < board.w:
            board.circle(x, y, r, dot_hex)
            x += step
        y += step


def _draw_seed_accents(
    board: ArtBoard,
    primary: str,
    secondary: str,
    accent: str,
    seed: int,
    namespace: str,
    count: int,
) -> None:
    rng = random.Random(derive_seed(seed, namespace, 17))
    colors = [accent, secondary, primary]
    m = max(1.0, min(board.w, board.h))
    for _ in range(max(0, count)):
        # Bias accents toward outer frame margins so the central motif stays legible.
        side = rng.randrange(4)
        if side == 0:
            px = rng.uniform(0.02, 0.98) * board.w
            py = rng.uniform(0.02, 0.20) * board.h
        elif side == 1:
            px = rng.uniform(0.02, 0.98) * board.w
            py = rng.uniform(0.80, 0.98) * board.h
        elif side == 2:
            px = rng.uniform(0.02, 0.18) * board.w
            py = rng.uniform(0.18, 0.82) * board.h
        else:
            px = rng.uniform(0.82, 0.98) * board.w
            py = rng.uniform(0.18, 0.82) * board.h
        kind = rng.randrange(3)
        col = colors[rng.randrange(len(colors))]
        size = rng.uniform(0.012, 0.034) * m
        if kind == 0:
            board.circle(px, py, max(1.5, size * 0.6), col)
        elif kind == 1:
            board.ring(px, py, max(3.0, size), col, max(1.5, size * 0.24))
        else:
            r = max(2.0, size * 0.75)
            board.polygon(
                [(px, py - r), (px + r, py), (px, py + r), (px - r, py)],
                col,
            )


def _draw_orb(board: ArtBoard, primary: str, secondary: str, accent: str, rng: random.Random) -> None:
    m = min(board.w, board.h)
    cx, cy = board.w * 0.5, board.h * 0.52
    R = m * 0.28

    orbit_specs = (
        (1.55, 0.34, -24.0, secondary, m * 0.010),
        (1.85, 0.42, 28.0, accent, m * 0.008),
        (2.15, 0.30, -6.0, primary, m * 0.006),
    )
    for ratio_rx, ratio_ry, tilt, col, lw in orbit_specs:
        tilt_j = tilt + rng.uniform(-5.0, 5.0)
        pts = _orbit_polyline(cx, cy, R * ratio_rx, R * ratio_rx * ratio_ry, tilt_j)
        board.polyline(pts, col, lw, closed=True)

    board.circle(cx, cy, R * 1.06, palette.tint(primary, 0.18, board.bg_hex))
    steps = 12
    for i in range(steps, 0, -1):
        t = i / steps
        rr = R * t
        shade = palette.mix(palette.mix(primary, secondary, 0.45), primary, t)
        col = palette.mix("#FFFFFF", shade, 0.25 + 0.75 * t)
        board.circle(cx - R * 0.22 * (1.0 - t), cy - R * 0.22 * (1.0 - t), rr, col)
    board.circle(cx - R * 0.34, cy - R * 0.36, R * 0.11, palette.mix(primary, "#FFFFFF", 0.72))

    board.arc(cx, cy, R * 1.55, 20.0, 158.0, accent, max(2.0, m * 0.011))

    sat_angles = sorted(rng.uniform(0.0, 2.0 * math.pi) for _ in range(5))
    for idx, ang in enumerate(sat_angles):
        dist = R * (1.55 + 0.28 * (idx % 3))
        sx = cx + dist * math.cos(ang)
        sy = cy + dist * math.sin(ang) * 0.72
        sr = m * (0.025 + 0.012 * (idx % 3))
        col = (accent, secondary, primary)[idx % 3]
        board.circle(sx, sy, sr, col)
        board.circle(sx - sr * 0.3, sy - sr * 0.3, sr * 0.32, palette.mix(col, "#FFFFFF", 0.6))


def _draw_arch(board: ArtBoard, primary: str, secondary: str, accent: str, rng: random.Random) -> None:
    m = min(board.w, board.h)
    cx = board.w * 0.5
    y_base = board.h * 0.82
    aw = min(board.w * 0.60, m * 1.18)
    ah = min(board.h * 0.74, m * 1.22)

    board.rect(cx - aw * 0.68, y_base, aw * 1.36, m * 0.045, palette.mix(primary, "#FFFFFF", 0.25), rx=m * 0.01)
    board.rect(cx - aw * 0.56, y_base - m * 0.04, aw * 1.12, m * 0.045, primary, rx=m * 0.008)

    layers = (
        (1.00, 1.00, primary),
        (0.80, 0.86, secondary),
        (0.61, 0.72, accent),
        (0.43, 0.58, palette.mix(primary, "#101A24", 0.35)),
    )
    for li, (wr, hr, col) in enumerate(layers):
        lw = aw * wr
        lh = ah * hr
        board.polygon(_arch_polygon(cx, y_base - m * 0.04, lw, lh), col)
        if li == 2:
            sun_r = lw * (0.24 + rng.uniform(-0.03, 0.03))
            sun_y = y_base - m * 0.04 - lh * 0.64
            board.circle(cx, sun_y, sun_r, palette.mix(accent, "#FFFFFF", 0.65))

    inner_w = aw * 0.43
    inner_h = ah * 0.58
    board.rect(
        cx - inner_w * 0.5,
        y_base - m * 0.04 - inner_h * 0.06,
        inner_w,
        inner_h * 0.06 + m * 0.01,
        palette.mix(accent, "#FFFFFF", 0.4),
    )

    flute_x = (cx - aw * 0.5 + aw * 0.07, cx - aw * 0.5 + aw * 0.14, cx + aw * 0.5 - aw * 0.14, cx + aw * 0.5 - aw * 0.07)
    top_y = y_base - ah * 0.55
    bot_y = y_base - m * 0.06
    for fx in flute_x:
        board.polyline([(fx, top_y), (fx, bot_y)], palette.mix(primary, "#FFFFFF", 0.32), max(1.2, m * 0.005))

    for side in (-1, 1):
        sx = cx + side * aw * 0.78
        sy = y_base - ah * (0.42 + rng.uniform(0.0, 0.12))
        board.ring(sx, sy, m * 0.045, secondary, max(2.0, m * 0.008))


def _draw_iso_slab(
    board: ArtBoard,
    sx: float,
    ty: float,
    hw: float,
    hd: float,
    th: float,
    color: str,
) -> None:
    t_pt = (sx, ty - hd)
    r_pt = (sx + hw, ty)
    b_pt = (sx, ty + hd)
    l_pt = (sx - hw, ty)
    left_face = [l_pt, b_pt, (b_pt[0], b_pt[1] + th), (l_pt[0], l_pt[1] + th)]
    right_face = [b_pt, r_pt, (r_pt[0], r_pt[1] + th), (b_pt[0], b_pt[1] + th)]
    top_face = [t_pt, r_pt, b_pt, l_pt]
    board.polygon(left_face, palette.mix(color, "#101A24", 0.30))
    board.polygon(right_face, palette.mix(color, "#101A24", 0.14))
    board.polygon(top_face, palette.mix(color, "#FFFFFF", 0.20))


def _draw_stack(board: ArtBoard, primary: str, secondary: str, accent: str, rng: random.Random) -> None:
    m = min(board.w, board.h)
    cx = board.w * 0.5
    base_y = board.h * 0.80
    layer_colors = (primary, secondary, palette.mix(primary, secondary, 0.5), secondary, accent, primary)
    layers = 5
    pitch = m * 0.125
    th = m * 0.068
    for k in range(layers):
        frac = 1.0 - 0.075 * (k % 3)
        hw = m * 0.33 * frac
        hd = hw * 0.52
        jx = rng.uniform(-m * 0.045, m * 0.045)
        jy = rng.uniform(-m * 0.012, m * 0.012)
        ty = base_y - k * pitch + jy
        col = layer_colors[k % len(layer_colors)]
        _draw_iso_slab(board, cx + jx, ty, hw, hd, th, col)

    top_y = base_y - (layers - 1) * pitch
    for idx in range(3):
        ox = cx + (idx - 1) * m * 0.20 + rng.uniform(-m * 0.02, m * 0.02)
        oy = top_y - m * (0.20 + 0.06 * (idx % 2))
        hw = m * 0.055
        _draw_iso_slab(board, ox, oy, hw, hw * 0.52, hw * 0.75, (accent, secondary, primary)[idx])
    board.ring(cx, top_y - m * 0.08, m * 0.40, palette.mix(accent, primary, 0.3), max(1.5, m * 0.005))


def _wave_y(x: float, w: float, base_y: float, amp: float, freq: float, phase: float) -> float:
    safe_w = max(1.0, w)
    return base_y + amp * math.sin(2.0 * math.pi * freq * (x / safe_w) + phase)


def _draw_wave(board: ArtBoard, primary: str, secondary: str, accent: str, rng: random.Random) -> None:
    band_colors = (
        palette.mix(board.bg_hex, secondary, 0.22),
        palette.mix(secondary, "#FFFFFF", 0.45),
        palette.mix(primary, secondary, 0.55),
        palette.mix(secondary, primary, 0.35),
        palette.mix(primary, secondary, 0.18),
        primary,
    )
    params: list[tuple[float, float, float, float]] = []
    w, h = board.w, board.h
    for b in range(6):
        base_y = h * (0.24 + 0.115 * b)
        amp = h * (0.06 + 0.018 * (b % 3)) * rng.uniform(0.8, 1.2)
        freq = rng.uniform(1.1, 2.0)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        params.append((base_y, amp, freq, phase))

    for b, col in enumerate(band_colors):
        base_y, amp, freq, phase = params[b]
        pts: list[tuple[float, float]] = []
        steps = 72
        for i in range(steps + 1):
            x = -12.0 + (w + 24.0) * (i / steps)
            pts.append((x, _wave_y(x, w, base_y, amp, freq, phase)))
        pts.append((w + 12.0, h + 12.0))
        pts.append((-12.0, h + 12.0))
        board.polygon(pts, col)

    for idx in range(14):
        bx = w * (0.04 + 0.92 * (idx / 13.0)) + rng.uniform(-w * 0.02, w * 0.02)
        band_idx = rng.randrange(0, 4)
        base_y, amp, freq, phase = params[band_idx]
        by = _wave_y(bx, w, base_y, amp, freq, phase)
        rr = min(w, h) * rng.uniform(0.010, 0.026)
        col = accent if idx % 3 == 0 else palette.mix(band_colors[band_idx], "#FFFFFF", 0.65)
        board.circle(bx, by - rr * 1.4, max(2.0, rr), col)


def draw_motif(
    board: ArtBoard,
    demo_art: DemoArtStyle,
    seed: int,
    namespace: str,
    *,
    accent_count: int = 22,
    show_dot_grid: bool = True,
) -> None:
    if not board.active:
        return
    primary = demo_art.primary_hex
    secondary = demo_art.secondary_hex
    accent = demo_art.accent_hex

    if show_dot_grid:
        _draw_dot_grid(board, board.bg_hex, palette.mix(board.bg_hex, primary, 0.16))
    _draw_seed_accents(board, primary, secondary, accent, seed, namespace, accent_count)

    motif_rng = random.Random(derive_seed(seed, namespace, 3))
    motif = demo_art.motif
    if motif == "orb":
        _draw_orb(board, primary, secondary, accent, motif_rng)
    elif motif == "arch":
        _draw_arch(board, primary, secondary, accent, motif_rng)
    elif motif == "stack":
        _draw_stack(board, primary, secondary, accent, motif_rng)
    else:
        _draw_wave(board, primary, secondary, accent, motif_rng)


def draw_background_bleed(canvas: CardCanvas, primary: str, secondary: str, accent: str, seed: int, namespace: str) -> None:
    """Canvas-edge decorative shapes (allowed to bleed outside safe area; never behind bare text)."""
    canvas.rect(0, 0, canvas.width, canvas.height, palette.CANVAS_BG)
    m = min(canvas.width, canvas.height)
    rng = random.Random(derive_seed(seed, namespace, 29))
    shift = rng.uniform(-0.04, 0.04) * m
    canvas.circle(canvas.width * 0.92 + shift, canvas.height * 0.06, m * 0.24, palette.tint(secondary, 0.14, palette.CANVAS_BG))
    canvas.circle(canvas.width * 0.05, canvas.height * 0.95 + shift, m * 0.20, palette.tint(accent, 0.20, palette.CANVAS_BG))
    canvas.ring(canvas.width * 0.95, canvas.height * 0.88, m * 0.14, palette.tint(primary, 0.20, palette.CANVAS_BG), max(2.0, m * 0.006))
    bar_h = max(3, round_half_up(canvas.height * 0.012))
    canvas.rect(0, 0, canvas.width, bar_h, primary)
    canvas.rect(0, bar_h, canvas.width, max(2, bar_h // 3), accent)


def draw_user_photo(
    canvas: CardCanvas,
    image_path: Path,
    hero: Rect,
    demo_art: DemoArtStyle,
    *,
    seed: int,
    namespace: str,
) -> None:
    path = Path(image_path)
    if not path.is_file():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            "Product image file not found",
            details={"filename": path.name},
        )
    try:
        with Image.open(path) as raw:
            upright = ImageOps.exif_transpose(raw)
            rgb = upright.convert("RGB")
            rgb.load()
    except FileNotFoundError as exc:
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            "Product image file not found",
            details={"filename": path.name},
        ) from exc
    except ForgeError:
        raise
    except Exception as exc:
        raise ForgeError(
            ErrorCode.IO_READ_FAILED,
            "Product image could not be decoded",
            details={"filename": path.name},
            hint="Provide a valid PNG, JPEG, or WebP image file.",
        ) from exc

    rx = max(0, round_half_up(min(hero.width, hero.height) * 0.06))
    canvas.rect(hero.x, hero.y, hero.width, hero.height, palette.SURFACE, rx=rx, outline=palette.BORDER, width=1)

    # Side studio accents on the mat frame user photos of any aspect ratio cleanly.
    m = min(hero.width, hero.height)
    if hero.width > hero.height * 1.4 and m > 8:
        rng = random.Random(derive_seed(seed, namespace, 41))
        mat_c = palette.tint(demo_art.secondary_hex, 0.14, palette.SURFACE)
        accent_c = palette.tint(demo_art.accent_hex, 0.45, palette.SURFACE)
        for side in (0, 1):
            band_w = int(hero.width * 0.16)
            bx = hero.x + int(hero.width * 0.03) if side == 0 else hero.right - band_w - int(hero.width * 0.03)
            by = hero.y + int(hero.height * 0.12)
            bh = max(1, int(hero.height * 0.76))
            canvas.rect(bx, by, max(1, band_w), bh, mat_c, rx=max(1, band_w // 4))
            for k in range(3):
                cy = by + int(bh * (0.22 + 0.28 * k)) + int(rng.uniform(-2, 2))
                cx = bx + band_w // 2
                r = max(2, min(band_w, bh) // 10)
                canvas.circle(cx, cy, r, accent_c)

    if hero.width <= 0 or hero.height <= 0:
        return
    pad = max(2, round_half_up(min(hero.width, hero.height) * 0.05))
    avail_w = max(1, hero.width - 2 * pad)
    avail_h = max(1, hero.height - 2 * pad)
    scale = min(avail_w / max(1, rgb.width), avail_h / max(1, rgb.height))
    nw = max(1, round_half_up(rgb.width * scale))
    nh = max(1, round_half_up(rgb.height * scale))
    resized = rgb.resize((nw, nh), _LANCZOS)
    px = hero.x + (hero.width - nw) // 2
    py = hero.y + (hero.height - nh) // 2
    canvas.rect(px - 2, py - 2, nw + 4, nh + 4, palette.SURFACE_SOFT, outline=palette.BORDER, width=1)
    canvas.paste_photo(resized, px, py)
