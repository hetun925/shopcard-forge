"""Product, color swatch, SKU, and synthetic art input contracts."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.contracts.checks import check_int, check_str, check_str_tuple
from src.contracts.color import normalize_hex
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.paths import normalize_rel_posix
from src.contracts.serialization import ContractSerializable, coerce_fields

PRODUCT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
SKU_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
SWATCH_CODE_PATTERN = r"^[A-Za-z0-9_-]{1,16}$"
DEMO_MOTIFS = ("orb", "arch", "stack", "wave")


@dataclass(frozen=True, slots=True)
class AttributeKV(ContractSerializable):
    key: str
    value: str

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.key, "key", min_len=1, max_len=64, non_blank=True)
        check_str(self.value, "value", min_len=0, max_len=500)


@dataclass(frozen=True, slots=True)
class ColorVariant(ContractSerializable):
    code: str
    name: str
    hex_color: str
    note: str = ""

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.code, "code", min_len=1, max_len=16, pattern=SWATCH_CODE_PATTERN)
        check_str(self.name, "name", min_len=1, max_len=60, non_blank=True)
        object.__setattr__(self, "hex_color", normalize_hex(self.hex_color))
        check_str(self.note, "note", min_len=0, max_len=200)


@dataclass(frozen=True, slots=True)
class SkuItem(ContractSerializable):
    sku_id: str
    label: str
    attributes: tuple[AttributeKV, ...] = ()
    price_text: str = ""
    badge: str = ""

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.sku_id, "sku_id", min_len=1, max_len=64, pattern=SKU_ID_PATTERN)
        check_str(self.label, "label", min_len=1, max_len=80, non_blank=True)
        if len(self.attributes) > 24 or not all(isinstance(item, AttributeKV) for item in self.attributes):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "attributes must contain at most 24 AttributeKV items")
        check_str(self.price_text, "price_text", min_len=0, max_len=40)
        check_str(self.badge, "badge", min_len=0, max_len=24)


@dataclass(frozen=True, slots=True)
class DemoArtStyle(ContractSerializable):
    motif: str = "arch"
    primary_hex: str = "#264653"
    secondary_hex: str = "#2A9D8F"
    accent_hex: str = "#E9C46A"

    def __post_init__(self) -> None:
        coerce_fields(self)
        if self.motif not in DEMO_MOTIFS:
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"Unsupported demo motif: {self.motif}", details={"motif": self.motif})
        for field_name in ("primary_hex", "secondary_hex", "accent_hex"):
            object.__setattr__(self, field_name, normalize_hex(getattr(self, field_name)))


@dataclass(frozen=True, slots=True)
class ProductSpec(ContractSerializable):
    product_id: str
    title: str
    subtitle: str = ""
    selling_points: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    category_label: str = ""
    price_text: str = ""
    badge_text: str = ""
    colors: tuple[ColorVariant, ...] = ()
    skus: tuple[SkuItem, ...] = ()
    spec_columns: tuple[str, ...] = ()
    image_rel_path: str | None = None
    demo_art: DemoArtStyle = field(default_factory=DemoArtStyle)
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        check_str(self.product_id, "product_id", pattern=PRODUCT_ID_PATTERN)
        check_str(self.title, "title", min_len=1, max_len=500, non_blank=True)
        check_str(self.subtitle, "subtitle", min_len=0, max_len=200)
        check_str_tuple(self.selling_points, "selling_points", max_items=6, item_min_len=1, item_max_len=120)
        check_str_tuple(self.keywords, "keywords", max_items=32, item_min_len=1, item_max_len=60)
        check_str(self.category_label, "category_label", min_len=0, max_len=80)
        check_str(self.price_text, "price_text", min_len=0, max_len=40)
        check_str(self.badge_text, "badge_text", min_len=0, max_len=24)
        if len(self.colors) > 64 or not all(isinstance(c, ColorVariant) for c in self.colors):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "colors must contain 0..64 ColorVariant items")
        if len(self.skus) > 24 or not all(isinstance(s, SkuItem) for s in self.skus):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "skus must contain 0..24 SkuItem items")
        check_str_tuple(self.spec_columns, "spec_columns", max_items=16, item_min_len=1, item_max_len=32)
        if self.image_rel_path is not None:
            object.__setattr__(self, "image_rel_path", normalize_rel_posix(self.image_rel_path))
        check_int(len(self.product_id), "product_id_length", min_value=1)
