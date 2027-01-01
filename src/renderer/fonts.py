"""Font resolution, loading, and glyph coverage detection for the renderer."""

from __future__ import annotations

import io
import os
import sys
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from src.contracts import ErrorCode, ForgeError


def _basic_layout_engine():
    """Return the FreeType BASIC layout engine enum across Pillow >= 9.1 versions."""
    layout_enum = getattr(ImageFont, "Layout", None)
    if layout_enum is not None and hasattr(layout_enum, "BASIC"):
        return layout_enum.BASIC
    return getattr(ImageFont, "LAYOUT_BASIC", None)


def _ensure_basic_layout(font, size: int):
    """Force FreeType BASIC layout so RAQM never rejects separators such as U+2028/U+2029."""
    if not isinstance(font, ImageFont.FreeTypeFont):
        return font
    basic = _basic_layout_engine()
    if basic is None or getattr(font, "layout_engine", None) == basic:
        return font
    path = getattr(font, "path", None)
    source = None
    if isinstance(path, (str, bytes)):
        source = path
    elif hasattr(path, "getvalue"):
        source = io.BytesIO(path.getvalue())
    elif isinstance(getattr(font, "font_bytes", None), bytes) and font.font_bytes:
        source = io.BytesIO(font.font_bytes)
    if source is None:
        return font
    try:
        return ImageFont.truetype(source, size=size, layout_engine=basic)
    except Exception:
        return font


def _load_default_font(size: int):
    try:
        default_font = ImageFont.load_default(size=size)
    except TypeError:
        default_font = ImageFont.load_default()
    return _ensure_basic_layout(default_font, size)


@lru_cache(maxsize=128)
def _default_font_cached(size: int):
    return _load_default_font(size)


@lru_cache(maxsize=256)
def _truetype_cached(path_str: str, size: int):
    basic = _basic_layout_engine()
    if basic is not None:
        try:
            return ImageFont.truetype(path_str, size=size, layout_engine=basic)
        except TypeError:
            pass
    return ImageFont.truetype(path_str, size=size)


def resolve_font(size: int, font_path: Path | None = None):
    """Load a font instance for an exact pixel size.

    Tests may monkeypatch this single function to force an ASCII-only font.
    """
    pixel_size = max(1, min(600, int(size)))
    if font_path is not None:
        path = Path(font_path)
        try:
            if not path.is_file():
                raise OSError("missing font file")
            return _truetype_cached(str(path), pixel_size)
        except ForgeError:
            raise
        except Exception as exc:
            raise ForgeError(
                ErrorCode.FONT_NOT_FOUND,
                "Font file could not be loaded",
                details={"font_name": path.name},
                hint="Provide a valid TTF, OTF, or TTC font file.",
            ) from exc
    return _default_font_cached(pixel_size)


def _can_load_truetype(path: Path) -> bool:
    try:
        if not path.is_file():
            return False
        ImageFont.truetype(str(path), size=24)
        return True
    except Exception:
        return False


def validate_explicit_font(font_path: Path) -> Path:
    """Validate an explicitly supplied font path, always raising FONT_NOT_FOUND on failure."""
    path = Path(font_path)
    if not _can_load_truetype(path):
        raise ForgeError(
            ErrorCode.FONT_NOT_FOUND,
            "Explicit font file does not exist or cannot be loaded",
            details={"font_name": path.name},
            hint="Provide an existing TTF/OTF/TTC font file path.",
        )
    return path


def _system_font_candidates() -> tuple[Path, ...]:
    candidates: list[Path] = []
    if os.name == "nt":
        default_windir = "C:" + chr(92) + "Windows"
        windir = os.environ.get("WINDIR") or default_windir
        fonts_dir = Path(windir) / "Fonts"
        for name in (
            "msyh.ttc",
            "msyhbd.ttc",
            "simhei.ttf",
            "simsun.ttc",
            "NotoSansCJK-Regular.ttc",
            "arial.ttf",
            "arialbd.ttf",
            "segoeui.ttf",
        ):
            candidates.append(fonts_dir / name)
    elif sys.platform == "darwin":
        for raw in (
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ):
            candidates.append(Path(raw))
    else:
        for raw in (
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            "/usr/share/fonts/truetype/arphic/uming.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
        ):
            candidates.append(Path(raw))
    return tuple(candidates)


def resolve_font_source(explicit_font_path: Path | None = None) -> Path | None:
    """Resolve font file path in contract order, or None to use Pillow default font."""
    if explicit_font_path is not None:
        return validate_explicit_font(Path(explicit_font_path))

    env_font = os.environ.get("SHOPCARD_FORGE_FONT")
    if env_font and env_font.strip():
        env_path = Path(env_font)
        if _can_load_truetype(env_path):
            return env_path

    for candidate in _system_font_candidates():
        if _can_load_truetype(candidate):
            return candidate
    return None


def _mask_signature(font, ch: str) -> tuple[object, object, bytes] | None:
    try:
        mask = font.getmask(ch)
        return (getattr(mask, "mode", None), getattr(mask, "size", None), bytes(mask))
    except Exception:
        return None


def missing_glyphs(font, text: str) -> tuple[str, ...]:
    """Return non-whitespace characters whose rendered mask equals the .notdef mask."""
    try:
        notdef = font.getmask(chr(0xFFFF))
        notdef_sig = (
            getattr(notdef, "mode", None),
            getattr(notdef, "size", None),
            bytes(notdef),
        )
    except Exception:
        return ()

    result: list[str] = []
    seen: set[str] = set()
    for ch in text:
        if ch in seen or ch.isspace() or ord(ch) < 32:
            continue
        seen.add(ch)
        sig = _mask_signature(font, ch)
        if sig is not None and sig == notdef_sig:
            result.append(ch)
    return tuple(result)


def supports_text(font, text: str) -> bool:
    return not missing_glyphs(font, text)
