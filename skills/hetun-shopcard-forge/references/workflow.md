# 端到端工作流、输入 JSON 与产物字段参考

## 1. 信息收集清单（一次问全，减少来回）

向用户确认或从对话中提取：
1. 商品基础：`title`（标题）、`subtitle`（副标题）、`selling_points`（卖点，最多 6 条）、`keywords`（核心搜索词）、`category_label`、`price_text`、`badge_text`。
2. 色卡：`colors` 数组，每项 `code`（如 `C01`）、`name`（如 `雾蓝`）、`hex_color`（如 `#A3B8CC`）、可选 `note`。
3. SKU：`skus` 数组，每项 `sku_id`、`label`、`attributes`（`[{"key": "容量", "value": "500 mL"}]` 形式）、`price_text`、`badge`；以及顶层 `spec_columns` 对比表列名（建议与 `attributes` 的 `key` 对齐）。
4. 平台与画幅：`--platform`（6 内置之一或自定义 slug + `--rules-dir`）、`--ratios`（`1:1,3:4` 或子集）、`--kinds`（四种图种或子集）、`--scale`、`--seed`、`--font` / `--strict-fonts`、`--no-svg`。
5. 合规门禁要求：是否需要 `--fail-under N`（如 CI/上架前门禁 80）或 `--forbid-banned`；是否要求锁定标题长度（`--original-title` 或 `--lock-title-length`）。

若用户没有真实商品资料、只想看能力演示：直接运行 `demo`（中文默认）或 `demo --platform shopify_amazon_en --locale en-US`（英文演示），或加 `--clean-demo` 看无风险干净版本。

## 2. `ProductSpec` JSON 字段约束

对应 `src/contracts/product.py` 与 `product_spec.schema.json`；`from_dict(..., validate=True)` 先过 JSON Schema 再校验数据类约束，**未知字段一律拒绝**。

| 字段 | 类型 | 必填/默认 | 约束 |
|---|---|---|---|
| `schema_version` | string | 默认 `"1.0.0"` | 固定 `"1.0.0"` |
| `product_id` | string | 必填 | `^[A-Za-z0-9_-]{1,64}$` |
| `title` | string | 必填 | 1..500 字符，非纯空白 |
| `subtitle` | string | 默认 `""` | 0..200 字符 |
| `selling_points` | string[] | 默认 `[]` | 最多 6 条，每条 1..120 字符非空白 |
| `keywords` | string[] | 默认 `[]` | 最多 32 条，每条 1..60 字符非空白 |
| `category_label` | string | 默认 `""` | 0..80 字符 |
| `price_text` | string | 默认 `""` | 0..40 字符（纯展示文本，非交易金额字段） |
| `badge_text` | string | 默认 `""` | 0..24 字符 |
| `colors` | object[] | 默认 `[]` | 0..64 项；每项 `code`（`^[A-Za-z0-9_-]{1,16}$`）、`name`（1..60 非空白）、`hex_color`（合法 hex，会归一化为 `#RRGGBB`）、`note`（0..200） |
| `skus` | object[] | 默认 `[]` | 0..24 项；每项 `sku_id`（`^[A-Za-z0-9_-]{1,64}$`）、`label`（1..80 非空白）、`attributes`（0..24 项 `{key: 1..64非空白, value: 0..500}`）、`price_text`（0..40）、`badge`（0..24） |
| `spec_columns` | string[] | 默认 `[]` | 最多 16 项，每项 1..32 字符 |
| `image_rel_path` | string 或 null | 默认 `null` | 相对 POSIX 路径（不能绝对路径、不能 `..`、不能反斜杠或冒号）；相对 `--input` JSON 所在目录解析（`asset_root`），渲染时经 Pillow 重编码剥离 EXIF/GPS |
| `demo_art` | object | 默认 `arch` / `#264653` / `#2A9D8F` / `#E9C46A` | `motif` 取 `orb` / `arch` / `stack` / `wave`；`primary_hex`、`secondary_hex`、`accent_hex` 为合法 hex |

最小可用骨架（仅演示字段形状，实际请替换为真实商品数据）：

```json
{
  "schema_version": "1.0.0",
  "product_id": "demo-cup-001",
  "title": "双层隔热随行杯 便携大容量水杯",
  "subtitle": "通勤桌面两用",
  "selling_points": ["双层锁温", "轻量杯身", "细腻磨砂"],
  "keywords": ["随行杯", "水杯"],
  "colors": [
    {"code": "C01", "name": "雾蓝", "hex_color": "#A3B8CC", "note": ""}
  ],
  "skus": [
    {"sku_id": "SKU-500", "label": "500 mL 标准款", "attributes": [{"key": "容量", "value": "500 mL"}], "price_text": "", "badge": ""}
  ],
  "spec_columns": ["容量"],
  "image_rel_path": null
}
```

## 3. 端到端命令链（从 JSON 到审图页）

假设技能脚本路径为 `RUN="${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py"`（在 bash 中也可直接写完整路径）：

```bash
python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" render --input product.json --out-dir out/render --platform generic --ratios 1:1,3:4 --kinds selling_point,color_matrix,sku_compare
python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" check --input product.json --manifest out/render/manifest.json --out-dir out/render --platform generic --format both --pass-threshold 80
python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" preview --manifest out/render/manifest.json --report out/render/report.json --out out/render/preview.html
```

需要保标题字数改写时：

```bash
python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" check --input product.json --original-title "用户原始标题" --manifest out/render/manifest.json --out-dir out/render --platform generic
```

注意：
- 因为这里把 `check --out-dir` 指向了与 `render` 相同的 `out/render`，`report.json` 就落在 `manifest.json` 旁边，`preview` 省略 `--report` 也能自动找到它。若 `check` 输出到别的目录，`preview` 请显式传 `--report <check目录>/report.json`。
- 如果只想快速拿到 `report.json` 内容而不落盘文件：运行不带 `--out-dir` 的 `check`（可加 `--manifest` 做视觉联检），stdout 直接就是报告 JSON 本体（`--format markdown` 时为 Markdown 文本）。

## 4. `manifest.json` 关键结构（`SuiteRenderResult`）

- 顶层：`platform`、`product_id`、`rule_pack_id`、`rule_pack_version`、`seed`、`artifacts`（数组，按 kind 顺序 `selling_point, color_matrix, sku_compare, geometric_demo` 再按比例 `1:1, 3:4` 排序，`artifact_id` 唯一）、`warnings`（例如 `FONT_FALLBACK_ASCII`）、`schema_version`。
- 每个 `artifacts[i]`：
  - `artifact_id`：`<kind>-1x1` 或 `<kind>-3x4`（如 `selling_point-1x1`、`color_matrix-3x4`）。
  - `kind`、`ratio`、`width`、`height`。
  - `png_rel_path`：`images/<artifact_id>.png`；`sha256_png`：64 位小写 hex。
  - `svg_rel_path` / `sha256_svg`：要么同时为非空（`images/<artifact_id>.svg`），要么同时为 `null`（`--no-svg` 时为 null）。
  - `safe_area_px`：`{"x", "y", "width", "height"}` 像素安全区矩形。
  - `warnings`：该图警告码列表（如 `TEXT_OVERFLOW` 或 `FONT_FALLBACK_ASCII`）。
  - `text_boxes`：每个文本框布局：
    - `element_id`、`role`、`text`、`lines`（折行后行列表，拼接去空白后与 `text` 完全一致——绝不静默丢字或加省略号截断）。
    - `box`（分配框）与 `ink_box`（真实 `ImageDraw.textbbox` 墨迹框），均为 `{x, y, width, height}`。
    - `font_size_px`、`line_height_px`。
    - `fit_status`：`exact` / `wrapped` / `shrunk` / `overflow`；不变量：`fit_status == "overflow"` 当且仅当 `overflow_px > 0`。
    - `fg_hex`、`bg_hex`（文字背后实际实色背景色）、`contrast_ratio`（保留 4 位小数展示；`wcag_pass` 按未四舍五入原值与 4.5 或 3.0 阈值判定）、`is_large_text`、`wcag_pass`、`within_safe_area`（`ink_box` 是否完全在安全区内）。

视觉排障速查：
- `fit_status == "overflow"` / `overflow_px > 0` -> 缩短该条文案、减少每行字符数、加大画幅或调整 `scale`，重新 `render` 再 `check`。
- `wcag_pass == false` -> 调整文字色与背景色对比（正文 >= 4.5，大字 >= 3.0），或让文字落在已知实色底衬上。
- `within_safe_area == false` -> 关键文字/标签压到平台 UI 遮挡边缘，精简文案或检查规则包安全区边距。
- 报告中的视觉类 issue（`TEXT_OVERFLOW`、`CONTRAST_BELOW_WCAG`、`SAFE_AREA_INTRUSION`）带有 `related_artifact_id` 和 `related_element_id`，可在 `preview.html` 中点击 issue 自动切换对应图并高亮问题文本框。

## 5. `report.json` 关键结构（`ComplianceReport`）

- `score`（0..100 整数）、`grade`（`A/B/C/D/F`）、`passed`（`score >= pass_threshold`）、`pass_threshold`。
- `title_check`：`metrics`（`codepoint_count`、`utf16_units`、`byte_count`、`byte_encoding`、`count_mode`、`comparable_count`）、`min_chars`、`max_chars`、`max_bytes`、`char_ok`、`byte_ok`、`lock_length`、`lock_ok`、`passed`（`char_ok and byte_ok and lock_ok`）。
- `keyword_report`：`total_keywords`、`counts`、`covered_keywords`、`missing_keywords`、`coverage_ratio`（4 位小数）、`max_single_count`、`keyword_score`。空关键词列表时 `coverage_ratio=1.0`、`keyword_score=100`、不产生关键词 issue。CJK 关键词按子串计数，非 CJK 关键词按词边界计数。
- `issues`：按 `(category, -deduction, code, field, related_artifact_id or "", related_element_id or "")` 确定性排序。每条含 `code`、`category`、`severity`、`field`、`message_zh`、`message_en`、`deduction`、`spans`（`start`/`end` 半开区间）、`suggestions`、`related_artifact_id`、`related_element_id`。
- `suggested_title`：对原标题做确定性非重叠替换的结果；长度锁下只有等长替换才生效。
- `warnings`：合并 manifest 与 checker 警告（按首次出现去重），`FONT_FALLBACK_ASCII` 也会出现在这里。

## 6. 交付前核对清单

1. 命令退出码已检查（`0` / `5` 有正常输出；`2`/`3`/`4`/`1`/`70` 是错误，stdout 为空，读 stderr JSON）。
2. `manifest.json` 中列出的每个 `.png`（以及非 `--no-svg` 时的 `.svg`）都真实存在于输出目录。
3. 若有 `report.json` / `report.md` / `preview.html`，确认路径存在且大小非 0。
4. 汇报分数、`grade`、`passed`、`gate_passed`、违禁词数量与等长替换前后对照（原文 -> `suggested_title`）。
5. 明确列出所有未解决风险：`TEXT_OVERFLOW`、`CONTRAST_BELOW_WCAG`、`SAFE_AREA_INTRUSION`、长度锁未替换词，以及 `warnings` 中的 `FONT_FALLBACK_ASCII`。
6. 给用户的文件链接使用真实存在的本地文件路径（Markdown 链接），不要只贴 `out/render` 目录名冒充已交付图片。
