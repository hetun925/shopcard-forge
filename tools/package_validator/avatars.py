"""Deterministic, font-free geometric avatar generator (Pillow only).

Draws at 1024x1024, downsamples with LANCZOS to 512x512, and writes clean PNG
bytes through ``atomic_write_bytes``. No fonts, timestamps, or random sources are
used, so repeated runs produce byte-identical PNG files well under 500 KiB.
"""

from __future__ import annotations

import argparse
import io
import math
import sys
from pathlib import Path

from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.io import atomic_write_bytes

CANVAS_SIZE = 1024
OUTPUT_SIZE = 512


def _lerp_color(start: tuple[int, int, int], end: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(start[i] + (end[i] - start[i]) * t) for i in range(3))


def _gradient_canvas(top: tuple[int, int, int], bottom: tuple[int, int, int]):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (CANVAS_SIZE, CANVAS_SIZE), top)
    draw = ImageDraw.Draw(img)
    for y in range(CANVAS_SIZE):
        draw.line([(0, y), (CANVAS_SIZE, y)], fill=_lerp_color(top, bottom, y / (CANVAS_SIZE - 1)))
    return img


def _rounded_frame(draw) -> None:
    draw.rounded_rectangle((28, 28, 996, 996), radius=180, outline=(255, 255, 255), width=8)
    draw.rounded_rectangle((46, 46, 978, 978), radius=164, outline=(255, 255, 255), width=2)


def _check_mark(draw, cx: float, cy: float, scale: float, color: tuple[int, int, int], width: int) -> None:
    pts = [
        (cx - 0.46 * scale, cy + 0.02 * scale),
        (cx - 0.12 * scale, cy + 0.36 * scale),
        (cx + 0.50 * scale, cy - 0.34 * scale),
    ]
    draw.line(pts, fill=color, width=width, joint="curve")
    r = width // 2
    for px, py in (pts[0], pts[-1]):
        draw.ellipse((px - r, py - r, px + r, py + r), fill=color)


def _draw_solo() -> bytes:
    img = _gradient_canvas((38, 70, 112), (44, 140, 138))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    # Soft ambient geometric glow circles.
    draw.ellipse((610, 60, 1010, 460), fill=(70, 132, 150))
    draw.ellipse((20, 680, 320, 980), fill=(56, 116, 128))
    # Back layered card (offset shadow + body).
    draw.rounded_rectangle((252, 206, 802, 796), radius=56, fill=(30, 64, 88))
    draw.rounded_rectangle((228, 182, 778, 772), radius=56, fill=(178, 214, 224))
    # Front main-image card.
    draw.rounded_rectangle((276, 248, 826, 822), radius=52, fill=(24, 52, 74))
    draw.rounded_rectangle((292, 232, 810, 798), radius=48, fill=(250, 250, 247))
    # Picture window inside front card.
    draw.rounded_rectangle((338, 278, 764, 624), radius=32, fill=(224, 238, 242))
    # Sun disc and geometric mountains (pure shapes, no text).
    draw.ellipse((606, 318, 700, 412), fill=(242, 166, 96))
    draw.polygon([(338, 580), (476, 410), (610, 580)], fill=(76, 144, 154))
    draw.polygon([(486, 580), (622, 446), (764, 580)], fill=(42, 105, 122))
    # Abstract caption bars.
    draw.rounded_rectangle((340, 664, 660, 696), radius=16, fill=(38, 70, 92))
    draw.rounded_rectangle((340, 716, 566, 742), radius=13, fill=(148, 176, 186))
    # Check badge with shadow.
    draw.ellipse((682, 684, 910, 912), fill=(22, 62, 70))
    draw.ellipse((670, 670, 894, 894), fill=(46, 196, 138))
    draw.ellipse((684, 684, 880, 880), outline=(186, 248, 220), width=6)
    _check_mark(draw, 782, 782, 140, (255, 255, 255), 30)
    _rounded_frame(draw)
    return _encode_png(img)


def _draw_team() -> bytes:
    img = _gradient_canvas((44, 52, 96), (70, 58, 124))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.ellipse((80, 80, 944, 944), outline=(108, 112, 176), width=4)
    # Connector spokes behind tiles and hub.
    for x1, y1, x2, y2 in ((512, 512, 300, 300), (512, 512, 724, 300), (512, 512, 300, 724), (512, 512, 724, 724)):
        draw.line([(x1, y1), (x2, y2)], fill=(206, 210, 242), width=28)

    tiles = [
        ((112, 112, 448, 448), (54, 132, 214)),
        ((576, 112, 912, 448), (232, 162, 64)),
        ((112, 576, 448, 912), (42, 176, 150)),
        ((576, 576, 912, 912), (150, 102, 218)),
    ]
    for (box, color) in tiles:
        x0, y0, x1, y1 = box
        draw.rounded_rectangle((x0 + 10, y0 + 14, x1 + 10, y1 + 14), radius=64, fill=(34, 38, 72))
        draw.rounded_rectangle(box, radius=64, fill=color)
        # Highlight top strip.
        draw.rounded_rectangle((x0 + 28, y0 + 24, x1 - 28, y0 + 40), radius=8, fill=tuple(min(255, c + 38) for c in color))

    # Distinct simple glyph inside each quadrant.
    # 1: layered bars
    for i, w in enumerate((150, 112, 76)):
        y = 228 + i * 46
        draw.rounded_rectangle((280 - w // 2, y, 280 + w // 2, y + 24), radius=12, fill=(255, 255, 255))
    # 2: diamond + dot
    draw.polygon([(744, 206), (816, 280), (744, 354), (672, 280)], fill=(255, 255, 255))
    draw.ellipse((724, 260, 764, 300), fill=(232, 162, 64))
    # 3: two overlapping circles
    draw.ellipse((192, 686, 304, 798), fill=(255, 255, 255))
    draw.ellipse((256, 690, 368, 802), outline=(255, 255, 255), width=20)
    # 4: four mini color swatches
    for dx in (-44, 28):
        for dy in (-44, 28):
            draw.rounded_rectangle((744 + dx, 744 + dy, 744 + dx + 36, 744 + dy + 36), radius=8, fill=(255, 255, 255))

    # Central collaboration hub.
    draw.ellipse((366, 366, 658, 658), fill=(28, 32, 62))
    draw.ellipse((380, 380, 644, 644), fill=(252, 253, 255))
    draw.ellipse((438, 438, 586, 586), fill=(66, 72, 138))
    for angle in (45, 135, 225, 315):
        rad = math.radians(angle)
        nx = 512 + 96 * math.cos(rad)
        ny = 512 + 96 * math.sin(rad)
        draw.ellipse((nx - 18, ny - 18, nx + 18, ny + 18), fill=(242, 184, 76))
    _rounded_frame(draw)
    return _encode_png(img)


def _draw_lead() -> bytes:
    img = _gradient_canvas((32, 68, 112), (52, 116, 158))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.ellipse((120, 140, 904, 924), fill=(22, 52, 88))
    draw.ellipse((136, 124, 888, 876), fill=(244, 248, 252))
    draw.ellipse((176, 164, 848, 836), fill=(30, 82, 128))
    draw.ellipse((214, 202, 810, 798), fill=(236, 245, 250))
    # Compass tick marks (fixed angles, trigonometric geometry only).
    for deg in range(0, 360, 15):
        rad = math.radians(deg - 90)
        outer = 286
        inner = 250 if deg % 45 == 0 else 264
        x1 = 512 + inner * math.cos(rad)
        y1 = 500 + inner * math.sin(rad)
        x2 = 512 + outer * math.cos(rad)
        y2 = 500 + outer * math.sin(rad)
        draw.line([(x1, y1), (x2, y2)], fill=(30, 82, 128), width=10 if deg % 45 == 0 else 5)
    # Target rings.
    draw.ellipse((332, 320, 692, 680), outline=(66, 150, 190), width=14)
    draw.ellipse((406, 394, 618, 606), outline=(232, 162, 64), width=10)
    # Compass needle (NE-SW diamond).
    draw.polygon([(642, 368), (548, 530), (512, 500)], fill=(232, 96, 76))
    draw.polygon([(642, 368), (512, 500), (476, 470)], fill=(246, 130, 104))
    draw.polygon([(382, 632), (476, 470), (512, 500)], fill=(32, 94, 146))
    draw.polygon([(382, 632), (512, 500), (548, 530)], fill=(58, 132, 188))
    draw.ellipse((476, 464, 548, 536), fill=(24, 54, 86))
    draw.ellipse((496, 484, 528, 516), fill=(248, 250, 252))
    _rounded_frame(draw)
    return _encode_png(img)


def _draw_copywriter() -> bytes:
    img = _gradient_canvas((128, 62, 76), (204, 108, 86))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.ellipse((620, 80, 1000, 460), fill=(158, 80, 92))
    # Document shadow + sheet.
    draw.rounded_rectangle((198, 168, 750, 868), radius=44, fill=(92, 40, 54))
    draw.rounded_rectangle((176, 144, 728, 844), radius=44, fill=(252, 249, 244))
    draw.rounded_rectangle((176, 144, 728, 248), radius=44, fill=(244, 224, 212))
    draw.rectangle((176, 204, 728, 248), fill=(244, 224, 212))
    # Accent badge bar + abstract lines.
    draw.rounded_rectangle((224, 176, 400, 214), radius=19, fill=(204, 92, 78))
    line_specs = (
        (292, 590, 28, (68, 56, 64)),
        (360, 640, 20, (132, 118, 124)),
        (412, 570, 20, (132, 118, 124)),
        (464, 622, 20, (132, 118, 124)),
        (540, 420, 22, (204, 108, 86)),
        (588, 610, 20, (132, 118, 124)),
        (640, 530, 20, (132, 118, 124)),
        (692, 410, 20, (132, 118, 124)),
    )
    for y, x_end, h, color in line_specs:
        draw.rounded_rectangle((226, y, x_end, y + h), radius=h // 2, fill=color)

    # Geometric pencil laid diagonally from bottom-left to top-right.
    # Drawn on its own transparent layer and rotated deterministically.
    from PIL import Image

    layer = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(layer)
    # Local horizontal pencil centered at (620, 700), length 640, thickness 92.
    pdraw.rounded_rectangle((310, 654, 860, 746), radius=12, fill=(242, 178, 62, 255))
    pdraw.rectangle((310, 654, 860, 676), fill=(250, 202, 104, 255))
    pdraw.rectangle((310, 724, 860, 746), fill=(208, 136, 40, 255))
    # Eraser + metal ferrule on left.
    pdraw.rounded_rectangle((252, 654, 314, 746), radius=16, fill=(232, 118, 128, 255))
    pdraw.rectangle((300, 654, 330, 746), fill=(196, 202, 212, 255))
    # Wood cone + graphite tip on right.
    pdraw.polygon([(860, 654), (960, 700), (860, 746)], fill=(244, 214, 172, 255))
    pdraw.polygon([(926, 684), (968, 700), (926, 716)], fill=(58, 62, 72, 255))
    rotated = layer.rotate(38, resample=Image.Resampling.BICUBIC, center=(600, 700))
    img.paste(rotated, (0, 0), rotated)
    draw = ImageDraw.Draw(img)
    _rounded_frame(draw)
    return _encode_png(img)


def _draw_compliance() -> bytes:
    img = _gradient_canvas((24, 104, 88), (46, 152, 118))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.ellipse((90, 90, 934, 934), outline=(104, 198, 166), width=4)
    shield = [(512, 140), (800, 248), (788, 548), (726, 704), (512, 862), (298, 704), (236, 548), (224, 248)]
    shadow = [(x + 12, y + 18) for x, y in shield]
    draw.polygon(shadow, fill=(16, 74, 64))
    draw.polygon(shield, fill=(244, 252, 248))
    inner = [(512, 188), (754, 278), (744, 540), (692, 674), (512, 804), (332, 674), (280, 540), (270, 278)]
    draw.polygon(inner, fill=(38, 164, 126))
    # Subtle inner facet.
    draw.polygon([(512, 188), (754, 278), (744, 540), (692, 674), (512, 804)], fill=(34, 150, 116))
    _check_mark(draw, 512, 496, 230, (255, 255, 255), 52)
    # Small geometric lock shackle accent at top.
    draw.arc((462, 206, 562, 286), start=180, end=360, fill=(214, 248, 234), width=12)
    _rounded_frame(draw)
    return _encode_png(img)


def _draw_visual() -> bytes:
    img = _gradient_canvas((76, 52, 134), (148, 72, 152))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.ellipse((680, 40, 1020, 380), fill=(124, 78, 170))
    # Palette body (organic union of circles + rounded body).
    draw.ellipse((132, 142, 806, 816), fill=(42, 28, 76))
    draw.ellipse((120, 126, 794, 800), fill=(250, 240, 226))
    draw.ellipse((184, 190, 730, 736), outline=(232, 214, 194), width=6)
    # Thumb hole (matches local background tint cleanly).
    draw.ellipse((560, 568, 694, 702), fill=(122, 66, 146))
    draw.ellipse((574, 582, 680, 688), fill=(132, 70, 148))
    # Paint dabs on palette.
    for cx, cy, r, color in (
        (296, 286, 52, (236, 86, 110)),
        (468, 248, 48, (246, 184, 66)),
        (622, 330, 46, (56, 176, 164)),
        (262, 468, 44, (76, 132, 224)),
    ):
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    # Four-color swatch card grid at lower-left foreground.
    draw.rounded_rectangle((176, 628, 552, 924), radius=36, fill=(38, 24, 68))
    draw.rounded_rectangle((164, 614, 540, 908), radius=36, fill=(252, 250, 246))
    swatches = [
        ((192, 642, 334, 774), (54, 132, 214)),
        ((362, 642, 504, 774), (242, 166, 70)),
        ((192, 796, 334, 880), (42, 176, 150)),
        ((362, 796, 504, 880), (222, 84, 132)),
    ]
    for box, color in swatches:
        draw.rounded_rectangle(box, radius=18, fill=color)
    _rounded_frame(draw)
    return _encode_png(img)


def _encode_png(img) -> bytes:
    from PIL import Image

    out = img.resize((OUTPUT_SIZE, OUTPUT_SIZE), resample=Image.Resampling.LANCZOS)
    if out.mode != "RGB":
        out = out.convert("RGB")
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def _avatar_payloads() -> list[tuple[str, bytes]]:
    from PIL import Image  # noqa: F401 - ensures Pillow available before drawing

    return [
        ("experts/hetun-shopcard-maker/avatars/expert.png", _draw_solo()),
        ("experts/hetun-shopcard-team/avatars/team.png", _draw_team()),
        ("experts/hetun-shopcard-team/avatars/hetun-shopcard-team-lead.png", _draw_lead()),
        ("experts/hetun-shopcard-team/avatars/hetun-shopcard-copywriter.png", _draw_copywriter()),
        ("experts/hetun-shopcard-team/avatars/hetun-shopcard-compliance.png", _draw_compliance()),
        ("experts/hetun-shopcard-team/avatars/hetun-shopcard-visual.png", _draw_visual()),
    ]


def generate_all_avatars(repo_root: Path) -> tuple[Path, ...]:
    """Generate and atomically write all 6 deterministic avatar PNG files."""

    if not isinstance(repo_root, Path):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "repo_root must be a pathlib.Path")
    root = repo_root.resolve()
    written: list[Path] = []
    for rel, payload in _avatar_payloads():
        if len(payload) > 512000:
            raise ForgeError(ErrorCode.INTERNAL_ERROR, f"Generated avatar exceeds 512000 bytes: {rel}")
        target = root.joinpath(*rel.split("/"))
        atomic_write_bytes(target, payload)
        written.append(target)
    return tuple(written)


def main(argv: list[str] | None = None) -> int:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Generate deterministic 512x512 geometric avatars.")
    parser.add_argument("--repo-root", type=Path, default=default_root)
    ns = parser.parse_args(argv)
    paths = generate_all_avatars(ns.repo_root)
    for path in paths:
        sys.stdout.write(f"{path.relative_to(ns.repo_root.resolve()).as_posix()} {path.stat().st_size} bytes\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
