"""Dual PIL / SVG vector canvas with deterministic formatting and escaping."""

from __future__ import annotations

import base64
import io
import math
from xml.sax.saxutils import escape as xml_escape

from PIL import Image, ImageDraw

from src.contracts.color import normalize_hex
from src.contracts.geometry import round_half_up

_ATTR_ESCAPES = {'"': "&quot;", "'": "&apos;"}


def fmt_num(value: float | int) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def esc(value: str) -> str:
    normalized = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ")
    return xml_escape(normalized)


def esc_attr(value: str) -> str:
    return xml_escape(str(value), _ATTR_ESCAPES)


def _resample_lanczos():
    return getattr(getattr(Image, "Resampling", Image), "LANCZOS")


def encode_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def _style_attrs(fill: str | None, outline: str | None, width: float) -> str:
    parts: list[str] = []
    if fill is not None:
        parts.append(f'fill="{esc_attr(normalize_hex(fill))}"')
    else:
        parts.append('fill="none"')
    if outline is not None and width > 0:
        parts.append(f'stroke="{esc_attr(normalize_hex(outline))}"')
        parts.append(f'stroke-width="{fmt_num(width)}"')
    return " ".join(parts)


class CardCanvas:
    """Main 1x RGB canvas mirrored into an ordered list of SVG elements."""

    def __init__(self, width: int, height: int, bg_hex: str) -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self.img = Image.new("RGB", (self.width, self.height), normalize_hex(bg_hex))
        self.draw = ImageDraw.Draw(self.img)
        self.svg_parts: list[str] = []

    def rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        fill: str,
        *,
        rx: int = 0,
        outline: str | None = None,
        width: int = 1,
    ) -> None:
        x, y, w, h = int(x), int(y), int(w), int(h)
        if w <= 0 or h <= 0:
            return
        fill_norm = normalize_hex(fill)
        out_norm = normalize_hex(outline) if outline is not None else None
        radius = max(0, int(rx))
        if radius > 0 and w >= 3 and h >= 3:
            radius_eff = min(radius, w // 2, h // 2)
            self.draw.rounded_rectangle(
                (x, y, x + w - 1, y + h - 1),
                radius=radius_eff,
                fill=fill_norm,
                outline=out_norm,
                width=max(1, int(width)) if out_norm else 1,
            )
            attrs = f'{_style_attrs(fill_norm, out_norm, width)} rx="{fmt_num(radius_eff)}"'
        else:
            self.draw.rectangle((x, y, x + w - 1, y + h - 1), fill=fill_norm, outline=out_norm)
            attrs = _style_attrs(fill_norm, out_norm, width)
        self.svg_parts.append(
            f'<rect x="{fmt_num(x)}" y="{fmt_num(y)}" width="{fmt_num(w)}" '
            f'height="{fmt_num(h)}" {attrs}/>'
        )

    def ellipse(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str | None,
        *,
        outline: str | None = None,
        stroke_width: float = 1,
    ) -> None:
        if w <= 0 or h <= 0:
            return
        box = (int(round_half_up(x)), int(round_half_up(y)), int(round_half_up(x + w - 1)), int(round_half_up(y + h - 1)))
        out_norm = normalize_hex(outline) if outline is not None else None
        self.draw.ellipse(
            box,
            fill=normalize_hex(fill) if fill is not None else None,
            outline=out_norm,
            width=max(1, round_half_up(stroke_width)) if out_norm else 1,
        )
        attrs = _style_attrs(fill, out_norm, stroke_width)
        self.svg_parts.append(
            f'<ellipse cx="{fmt_num(x + w / 2.0)}" cy="{fmt_num(y + h / 2.0)}" '
            f'rx="{fmt_num(w / 2.0)}" ry="{fmt_num(h / 2.0)}" {attrs}/>'
        )

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        fill: str | None,
        *,
        stroke: str | None = None,
        stroke_width: float = 1,
    ) -> None:
        if r <= 0:
            return
        self.ellipse(cx - r, cy - r, 2 * r, 2 * r, fill, outline=stroke, stroke_width=stroke_width)

    def ring(self, cx: float, cy: float, r: float, color: str, stroke_width: float) -> None:
        if r <= 0 or stroke_width <= 0:
            return
        col = normalize_hex(color)
        box = (int(round_half_up(cx - r)), int(round_half_up(cy - r)), int(round_half_up(cx + r)), int(round_half_up(cy + r)))
        self.draw.ellipse(box, fill=None, outline=col, width=max(1, round_half_up(stroke_width)))
        self.svg_parts.append(
            f'<circle cx="{fmt_num(cx)}" cy="{fmt_num(cy)}" r="{fmt_num(r)}" '
            f'fill="none" stroke="{esc_attr(col)}" stroke-width="{fmt_num(stroke_width)}"/>'
        )

    def polygon(self, points: list[tuple[float, float]] | tuple[tuple[float, float], ...], fill: str) -> None:
        if len(points) < 3:
            return
        pts = [(float(px), float(py)) for px, py in points]
        self.draw.polygon(pts, fill=normalize_hex(fill))
        pts_str = " ".join(f"{fmt_num(px)},{fmt_num(py)}" for px, py in pts)
        self.svg_parts.append(f'<polygon points="{pts_str}" fill="{esc_attr(normalize_hex(fill))}"/>')

    def polyline(
        self,
        points: list[tuple[float, float]] | tuple[tuple[float, float], ...],
        stroke: str,
        width: float = 2,
        *,
        closed: bool = False,
    ) -> None:
        if len(points) < 2 or width <= 0:
            return
        pts = [(float(px), float(py)) for px, py in points]
        draw_pts = pts + [pts[0]] if closed else pts
        col = normalize_hex(stroke)
        w_px = max(1, round_half_up(width))
        try:
            self.draw.line(draw_pts, fill=col, width=w_px, joint="curve")
        except TypeError:
            self.draw.line(draw_pts, fill=col, width=w_px)
        pts_str = " ".join(f"{fmt_num(px)},{fmt_num(py)}" for px, py in pts)
        tag = "polygon" if closed else "polyline"
        self.svg_parts.append(
            f'<{tag} points="{pts_str}" fill="none" stroke="{esc_attr(col)}" '
            f'stroke-width="{fmt_num(width)}" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def line(self, x1: float, y1: float, x2: float, y2: float, stroke: str, width: float = 2) -> None:
        self.polyline([(x1, y1), (x2, y2)], stroke, width)

    def paste_photo(self, resized_rgb: Image.Image, x: int, y: int) -> None:
        px, py = int(x), int(y)
        self.img.paste(resized_rgb, (px, py))
        png_bytes = encode_png_bytes(resized_rgb)
        b64 = base64.b64encode(png_bytes).decode("ascii")
        self.svg_parts.append(
            f'<image x="{fmt_num(px)}" y="{fmt_num(py)}" width="{fmt_num(resized_rgb.width)}" '
            f'height="{fmt_num(resized_rgb.height)}" href="data:image/png;base64,{b64}"/>'
        )

    def text_line(
        self,
        line: str,
        *,
        x: int,
        y: int,
        font,
        fill_hex: str,
        size_px: int,
        bold: bool,
    ) -> None:
        self.draw.text((int(x), int(y)), line, font=font, fill=normalize_hex(fill_hex))
        ascent, _descent = font.getmetrics()
        baseline = float(y + ascent)
        weight = "700" if bold else "400"
        self.svg_parts.append(
            f'<text x="{fmt_num(x)}" y="{fmt_num(baseline)}" font-family="Arial, Helvetica, sans-serif" '
            f'font-size="{fmt_num(size_px)}" font-weight="{weight}" text-anchor="start" '
            f'fill="{esc_attr(normalize_hex(fill_hex))}">{esc(line)}</text>'
        )

    def svg_text(self) -> str:
        lines = [
            f'<svg viewBox="0 0 {self.width} {self.height}" width="{self.width}" height="{self.height}">',
            *self.svg_parts,
            "</svg>",
            "",
        ]
        return "\n".join(lines)


class ArtBoard:
    """Local-coordinate supersampled drawing board mirrored into vector SVG elements."""

    def __init__(self, w: int, h: int, bg_hex: str, *, origin_x: int = 0, origin_y: int = 0, ss: int = 2) -> None:
        self.w = max(0, int(w))
        self.h = max(0, int(h))
        self.ox = int(origin_x)
        self.oy = int(origin_y)
        self.ss = max(1, int(ss))
        self.active = self.w > 0 and self.h > 0
        self.bg_hex = normalize_hex(bg_hex)
        self.svg: list[str] = []
        if self.active:
            self.img = Image.new("RGB", (self.w * self.ss, self.h * self.ss), self.bg_hex)
            self.draw = ImageDraw.Draw(self.img)
        else:
            self.img = None
            self.draw = None

    def _p(self, x: float, y: float) -> tuple[int, int]:
        return (int(round_half_up(x * self.ss)), int(round_half_up(y * self.ss)))

    def _w(self, width: float) -> int:
        return max(1, int(round_half_up(width * self.ss)))

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        *,
        rx: float = 0,
        outline: str | None = None,
        width: float = 1,
    ) -> None:
        if not self.active or w <= 0 or h <= 0:
            return
        fill_norm = normalize_hex(fill)
        out_norm = normalize_hex(outline) if outline is not None else None
        x0, y0 = self._p(x, y)
        x1, y1 = self._p(x + w, y + h)
        if int(round_half_up(rx * self.ss)) > 0 and x1 - x0 >= 3 and y1 - y0 >= 3:
            self.draw.rounded_rectangle(
                (x0, y0, x1, y1),
                radius=int(round_half_up(rx * self.ss)),
                fill=fill_norm,
                outline=out_norm,
                width=self._w(width) if out_norm else 1,
            )
            attrs = f'{_style_attrs(fill_norm, out_norm, width)} rx="{fmt_num(min(rx, w / 2.0, h / 2.0))}"'
        else:
            self.draw.rectangle((x0, y0, x1, y1), fill=fill_norm, outline=out_norm)
            attrs = _style_attrs(fill_norm, out_norm, width)
        self.svg.append(
            f'<rect x="{fmt_num(self.ox + x)}" y="{fmt_num(self.oy + y)}" width="{fmt_num(w)}" '
            f'height="{fmt_num(h)}" {attrs}/>'
        )

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        fill: str | None,
        *,
        stroke: str | None = None,
        stroke_width: float = 1,
    ) -> None:
        if not self.active or r <= 0:
            return
        x0, y0 = self._p(cx - r, cy - r)
        x1, y1 = self._p(cx + r, cy + r)
        out_norm = normalize_hex(stroke) if stroke is not None else None
        self.draw.ellipse(
            (x0, y0, x1, y1),
            fill=normalize_hex(fill) if fill is not None else None,
            outline=out_norm,
            width=self._w(stroke_width) if out_norm else 1,
        )
        attrs = _style_attrs(fill, out_norm, stroke_width)
        self.svg.append(
            f'<circle cx="{fmt_num(self.ox + cx)}" cy="{fmt_num(self.oy + cy)}" r="{fmt_num(r)}" {attrs}/>'
        )

    def ring(self, cx: float, cy: float, r: float, color: str, stroke_width: float) -> None:
        self.circle(cx, cy, r, None, stroke=color, stroke_width=stroke_width)

    def polygon(self, points: list[tuple[float, float]], fill: str) -> None:
        if not self.active or len(points) < 3:
            return
        pts_ss = [self._p(px, py) for px, py in points]
        self.draw.polygon(pts_ss, fill=normalize_hex(fill))
        pts_str = " ".join(f"{fmt_num(self.ox + px)},{fmt_num(self.oy + py)}" for px, py in points)
        self.svg.append(f'<polygon points="{pts_str}" fill="{esc_attr(normalize_hex(fill))}"/>')

    def polyline(self, points: list[tuple[float, float]], stroke: str, width: float = 2, *, closed: bool = False) -> None:
        if not self.active or len(points) < 2 or width <= 0:
            return
        pts = list(points) + ([points[0]] if closed else [])
        pts_ss = [self._p(px, py) for px, py in pts]
        col = normalize_hex(stroke)
        try:
            self.draw.line(pts_ss, fill=col, width=self._w(width), joint="curve")
        except TypeError:
            self.draw.line(pts_ss, fill=col, width=self._w(width))
        pts_str = " ".join(f"{fmt_num(self.ox + px)},{fmt_num(self.oy + py)}" for px, py in points)
        tag = "polygon" if closed else "polyline"
        self.svg.append(
            f'<{tag} points="{pts_str}" fill="none" stroke="{esc_attr(col)}" '
            f'stroke-width="{fmt_num(width)}" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def arc(self, cx: float, cy: float, r: float, start_deg: float, end_deg: float, color: str, width: float) -> None:
        if r <= 0 or end_deg == start_deg:
            return
        steps = max(8, int(abs(end_deg - start_deg) / 3.0))
        pts: list[tuple[float, float]] = []
        for i in range(steps + 1):
            deg = start_deg + (end_deg - start_deg) * (i / steps)
            rad = math.radians(deg)
            pts.append((cx + r * math.cos(rad), cy + r * math.sin(rad)))
        self.polyline(pts, color, width)

    def finish_to(self, canvas: CardCanvas) -> None:
        if not self.active or self.img is None:
            return
        resized = self.img.resize((self.w, self.h), _resample_lanczos())
        canvas.img.paste(resized, (self.ox, self.oy))
        canvas.svg_parts.extend(self.svg)
