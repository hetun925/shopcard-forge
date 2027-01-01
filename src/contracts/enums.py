"""Locked string enumerations shared by every module."""

from __future__ import annotations

from enum import Enum


class PlatformId(str, Enum):
    GENERIC = "generic"
    PINDUODUO = "pinduoduo"
    TAOBAO_TMALL = "taobao_tmall"
    DOUYIN_SHOP = "douyin_shop"
    XIAOHONGSHU = "xiaohongshu"
    SHOPIFY_AMAZON_EN = "shopify_amazon_en"


BUILTIN_PLATFORMS: tuple[str, ...] = tuple(item.value for item in PlatformId)


class AspectRatio(str, Enum):
    R1_1 = "1:1"
    R3_4 = "3:4"


RATIO_ORDER: tuple[AspectRatio, ...] = (AspectRatio.R1_1, AspectRatio.R3_4)


class ArtifactKind(str, Enum):
    SELLING_POINT = "selling_point"
    COLOR_MATRIX = "color_matrix"
    SKU_COMPARE = "sku_compare"
    GEOMETRIC_DEMO = "geometric_demo"


KIND_ORDER: tuple[ArtifactKind, ...] = (
    ArtifactKind.SELLING_POINT,
    ArtifactKind.COLOR_MATRIX,
    ArtifactKind.SKU_COMPARE,
    ArtifactKind.GEOMETRIC_DEMO,
)


class TermCategory(str, Enum):
    EXTREME = "extreme"
    EFFICACY = "efficacy"
    INDUCEMENT = "inducement"
    DIVERSION = "diversion"
    PLATFORM = "platform"


class TermSeverity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MatchMode(str, Enum):
    SUBSTRING = "substring"
    WORD_BOUNDARY = "word_boundary"


class FitStatus(str, Enum):
    EXACT = "exact"
    WRAPPED = "wrapped"
    SHRUNK = "shrunk"
    OVERFLOW = "overflow"


class TextAlign(str, Enum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ReportFormat(str, Enum):
    JSON = "json"
    MARKDOWN = "markdown"


class ByteEncoding(str, Enum):
    UTF_8 = "utf-8"
    GBK = "gbk"


class CountMode(str, Enum):
    CODEPOINT = "codepoint"
    UTF16_UNIT = "utf16_unit"
