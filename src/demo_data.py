"""Deterministic, fictional demo product data (owned by main, read-only for branches)."""

from __future__ import annotations

from src.contracts import AttributeKV, ColorVariant, DemoArtStyle, ProductSpec, SkuItem

DEMO_RISK_TERM_ZH = "顶级"
DEMO_RISK_REPLACEMENT_ZH = "优选"
DEMO_RISK_TERM_EN = "best"
DEMO_RISK_REPLACEMENT_EN = "fine"

PALETTE_HEX: tuple[str, ...] = (
    "#A3B8CC", "#D9C8A9", "#8FA98F", "#C97B63", "#5C7893", "#E3D5B8", "#7A8B6F", "#D49CA3",
    "#3F5E78", "#B5C4B1", "#E0B084", "#6E5A7E", "#C4D6DF", "#8C6D53", "#4F6F64", "#D8E2DC",
    "#B86B77", "#334E68", "#E8C468", "#6C8EAD", "#9B6A4F", "#DCE3E8", "#2F4858", "#F2EFE9",
    "#5E7CE2", "#8E6C88", "#3B7A57", "#C0B283", "#7D5A50", "#4A6FA5", "#B56576", "#6D6875",
    "#2A9D8F", "#E76F51", "#264653", "#F4A261", "#606C38", "#283618", "#BC6C25", "#DDA15E",
    "#457B9D", "#1D3557", "#A8DADC", "#CEB5A7", "#7F5539", "#B08968", "#EDE0D4", "#9C6644",
    "#5F6F65", "#A7C957", "#386641", "#6A994E", "#F2E8CF", "#8D99AE", "#EDF2F4", "#EF233C",
    "#7209B7", "#3A0CA3", "#4CC9F0", "#F72585", "#560BAD", "#480CA8", "#B5179E", "#4895EF",
)

NAMED_SWATCHES_ZH: tuple[str, ...] = (
    "雾蓝", "砂岩米", "苔绿", "陶土橘", "灰海军蓝", "燕麦米白", "橄榄灰绿", "裸粉",
    "深海蓝", "鼠尾草绿", "暖杏", "暮紫", "冰川蓝", "焦糖棕", "松石绿", "灰豆绿",
    "干枯玫瑰", "墨青", "琥珀黄", "雾霾蓝", "栗棕", "珍珠灰", "炭蓝", "暖瓷白",
)

NAMED_SWATCHES_EN: tuple[str, ...] = (
    "Mist Blue", "Sandstone Beige", "Moss Green", "Terracotta", "Slate Navy", "Oat Cream", "Olive Grey", "Soft Blush",
    "Deep Ocean", "Sage", "Warm Apricot", "Dusk Violet", "Glacier Blue", "Caramel", "Pine Teal", "Grey Mint",
    "Dusty Rose", "Ink Cyan", "Amber Yellow", "Haze Blue", "Chestnut", "Pearl Grey", "Charcoal Blue", "Porcelain White",
)


def _hex_for_index(index_zero_based: int) -> str:
    return PALETTE_HEX[index_zero_based % len(PALETTE_HEX)]


def make_demo_product(
    color_count: int = 21,
    include_demo_risk: bool = True,
    locale: str = "zh-CN",
    platform: str = "generic",
) -> ProductSpec:
    """Return a fully synthetic product spec with numbered swatches and synthetic SKUs."""
    if isinstance(color_count, bool) or not isinstance(color_count, int) or not (1 <= color_count <= 64):
        from src.contracts import ErrorCode, ForgeError

        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "color_count must be an integer in [1, 64]")
    if locale not in ("zh-CN", "en-US"):
        from src.contracts import ErrorCode, ForgeError

        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "locale must be zh-CN or en-US")
    if not isinstance(platform, str) or not platform.strip():
        from src.contracts import ErrorCode, ForgeError

        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "platform label must be non-empty")

    colors: list[ColorVariant] = []
    for idx in range(color_count):
        if locale == "zh-CN":
            name = NAMED_SWATCHES_ZH[idx] if idx < len(NAMED_SWATCHES_ZH) else f"合成色 {idx + 1:02d}"
        else:
            name = NAMED_SWATCHES_EN[idx] if idx < len(NAMED_SWATCHES_EN) else f"Synthetic Tone {idx + 1:02d}"
        colors.append(
            ColorVariant(
                code=f"C{idx + 1:02d}",
                name=name,
                hex_color=_hex_for_index(idx),
                note="Synthetic swatch (demo)" if locale == "en-US" else "合成演示色卡",
            )
        )

    if locale == "zh-CN":
        clean_title = "双层隔热随行杯 大容量便携水杯 哑光质感多色可选"
        title = f"{DEMO_RISK_TERM_ZH}{clean_title}" if include_demo_risk else clean_title
        selling_points = ("双层锁温结构 冷热皆宜", "轻量杯身 单手持握", "细密磨砂表面 不易留痕")
        keywords = ("随行杯", "水杯", "大容量", "便携")
        sku_specs = (
            ("SKU-350", "350 mL 轻巧款", "210 g", "16.5 cm", "6.8 cm"),
            ("SKU-500", "500 mL 标准款", "265 g", "19.2 cm", "7.0 cm"),
            ("SKU-750", "750 mL 畅饮款", "340 g", "23.0 cm", "7.5 cm"),
        )
        skus = tuple(
            SkuItem(
                sku_id=sku_id,
                label=label,
                attributes=(
                    AttributeKV("容量", label.split(" ")[0] + " " + label.split(" ")[1]),
                    AttributeKV("杯高", height),
                    AttributeKV("口径", diameter),
                    AttributeKV("净重", weight),
                    AttributeKV("材质", "双层不锈钢"),
                ),
                price_text=f"演示价 ¥{price}",
                badge="合成SKU",
            )
            for (sku_id, label, weight, height, diameter), price in zip(sku_specs, ("39", "49", "59"))
        )
        return ProductSpec(
            product_id="demo-vessel-001",
            title=title,
            subtitle="日常通勤 · 桌面补水 · 轻巧随行",
            selling_points=selling_points,
            keywords=keywords,
            category_label="日用器皿 · 合成演示类目",
            price_text="演示价 ¥49 起",
            badge_text="DEMO",
            colors=tuple(colors),
            skus=skus,
            spec_columns=("容量", "杯高", "口径", "净重", "材质"),
            demo_art=DemoArtStyle(motif="arch", primary_hex="#264653", secondary_hex="#2A9D8F", accent_hex="#E9C46A"),
        )

    clean_title_en = "double wall insulated tumbler travel cup matte finish"
    title_en = f"{DEMO_RISK_TERM_EN} {clean_title_en}" if include_demo_risk else clean_title_en
    en_rows = (
        ("SKU-350", "350 mL Compact", "210 g", "16.5 cm", "6.8 cm", "$12"),
        ("SKU-500", "500 mL Standard", "265 g", "19.2 cm", "7.0 cm", "$15"),
        ("SKU-750", "750 mL Large", "340 g", "23.0 cm", "7.5 cm", "$18"),
    )
    skus_en = tuple(
        SkuItem(
            sku_id=sku_id,
            label=label,
            attributes=(
                AttributeKV("Capacity", f"{label.split()[0]} {label.split()[1]}"),
                AttributeKV("Height", height),
                AttributeKV("Diameter", diameter),
                AttributeKV("Weight", weight),
                AttributeKV("Material", "Double-wall steel"),
            ),
            price_text=f"Demo {price}",
            badge="SYNTHETIC",
        )
        for sku_id, label, weight, height, diameter, price in en_rows
    )
    return ProductSpec(
        product_id="demo-tumbler-001",
        title=title_en,
        subtitle="Commute · Desk hydration · Lightweight carry",
        selling_points=(
            "Double-wall insulated body",
            "Lightweight one-hand carry",
            "Fine matte scratch-resistant finish",
        ),
        keywords=("tumbler", "insulated", "travel cup", "matte"),
        category_label="Drinkware · Synthetic Demo",
        price_text="Demo from $15",
        badge_text="DEMO",
        colors=tuple(colors),
        skus=skus_en,
        spec_columns=("Capacity", "Height", "Diameter", "Weight", "Material"),
        demo_art=DemoArtStyle(motif="wave", primary_hex="#1D3557", secondary_hex="#457B9D", accent_hex="#E9C46A"),
    )
