# 合成示例输入与热插拔规则包示例（Examples）

本目录所有商品、颜色、SKU、价格与规则数据均为**纯虚构合成数据**（`Synthetic` / `合成演示` / `演示价` / `Demo` 标记），不对应任何真实品牌或店铺，也不包含任何真实消费者信息。规则包中的字数、字节、安全区与违禁词配置是原创保守工程启发式示例，不是抓取的各平台私有官方文档。

## 1. 文件说明

| 文件 | 对应契约 / Schema | 内容说明 |
|---|---|---|
| `product.zh-CN.json` | `ProductSpec`（`product_spec.schema.json`） | 中文合成随行杯：21 个色卡（`C01`–`C21`，含中文色名与 hex）、3 个 SKU（`SKU-350` / `SKU-500` / `SKU-750`）、5 个规格参数列 `spec_columns`。**标题刻意以演示极限词 `顶级` 开头**，用于演示高危词检测与等长替换（内置中文规则包中 `顶级` -> `优选`，两者都是 2 个码点）。 |
| `product.en.json` | `ProductSpec`（`product_spec.schema.json`） | 英文合成随行杯：21 个英文色卡、3 个英文 SKU，适配 `shopify_amazon_en` 英文规则包（`count_mode` 与词边界匹配）。标题刻意包含演示词 `best`，用于演示英文 `word_boundary` 替换（`best` -> `fine`，两者均 4 个字符）及避免误伤 `bestow`/`ambient` 等词。 |
| `custom_rule_pack.example.json` | `RulePack`（`rule_pack.schema.json`） | 自定义规则包示例：`platform_id` 为 `my_shop_custom`，`pack_id` 为无下划线 kebab-case `my-shop-custom-example`，`language: "zh-CN"`，含 5 条不同类别的原创合成词条与替换词，`source_note` 明确说明工程启发式性质。 |

三个 JSON 均由 `ProductSpec.from_dict(..., validate=True)` / `RulePack.from_dict(..., validate=True)` 校验并用 `write_json_atomic` 落盘（UTF-8 无 BOM、LF、key 排序、结尾单换行）。

## 2. 自定义规则包热插拔用法（重要：文件名必须与 `platform_id` 一致）

CLI 加载外部规则包时按 `<rules_dir>/<platform_id>.json` 查找，**不会**读取名为 `custom_rule_pack.example.json` 的文件来匹配 `my_shop_custom`。因此先复制（或重命名）为 `<rules_dir>/my_shop_custom.json`：

在仓库根目录执行（bash / Git Bash 示例）：

```bash
mkdir -p out/example-rules
cp examples/custom_rule_pack.example.json out/example-rules/my_shop_custom.json
```

确认 `out/example-rules/my_shop_custom.json` 内的 `"platform_id": "my_shop_custom"` 保持不变（外部文件内 `platform_id` 若与请求的平台 ID 不一致会报 `RULE_PACK_INVALID`，退出码 3）。

然后带上 `--platform my_shop_custom --rules-dir out/example-rules` 运行 `render` 和 `check`：

```bash
python -m src.cli render \
  --input examples/product.zh-CN.json \
  --platform my_shop_custom \
  --rules-dir out/example-rules \
  --out-dir out/examples/custom-zh \
  --ratios 1:1,3:4 \
  --kinds selling_point,color_matrix,sku_compare

python -m src.cli check \
  --input examples/product.zh-CN.json \
  --manifest out/examples/custom-zh/manifest.json \
  --platform my_shop_custom \
  --rules-dir out/example-rules \
  --out-dir out/examples/custom-zh \
  --format both
```

注意：`demo` 子命令**没有** `--rules-dir` flag，只能跑内置平台；`render` 和 `check` 支持 `--rules-dir`。自定义 `platform_id` slug 须匹配 `^[a-z][a-z0-9_]{0,31}$`（可含下划线），而 `pack_id` 须匹配 `^[a-z0-9][a-z0-9-]{1,63}$`（不可含下划线）。

## 3. 用内置平台跑示例 JSON（真实 CLI flag）

以下命令均在**仓库根目录**执行，只使用 `src/contracts/cli_spec.py` 中存在的真实 flag。产物写入 `out/`（已被 `.gitignore` 忽略，不会污染仓库提交）。

### 中文示例：渲染 -> 合规联检 -> 离线审图页

```bash
# 1. 渲染 PNG + SVG 与 manifest.json（可改用 --platform pinduoduo 等内置平台）
python -m src.cli render --input examples/product.zh-CN.json --out-dir out/examples/zh --platform generic --ratios 1:1,3:4 --kinds selling_point,color_matrix,sku_compare,geometric_demo

# 2. 带 manifest 联检并把 report.json + report.md 写入同一目录（--format both 为有 --out-dir 时的默认格式）
python -m src.cli check --input examples/product.zh-CN.json --manifest out/examples/zh/manifest.json --platform generic --out-dir out/examples/zh --format both

# 3. 生成离线审图页 preview.html（--report 省略时自动探测同目录 report.json）
python -m src.cli preview --manifest out/examples/zh/manifest.json --out out/examples/zh/preview.html
```

### 字数锁等长替换与直接 stdout 体检（不写报告文件）

```bash
# 传原标题启用等长字数锁（--original-title 与 --lock-title-length 互斥；不传 --out-dir 时 stdout 是报告 JSON 本体）
python -m src.cli check --input examples/product.zh-CN.json --original-title "顶级双层隔热随行杯 大容量便携水杯 哑光质感多色可选" --platform generic

# 只看 Markdown 报告文本到 stdout
python -m src.cli check --input examples/product.zh-CN.json --platform generic --format markdown

# 严格门禁演示：若命中违禁词或分数低于阈值，退出码为 5，但 stdout 仍输出正常报告 JSON
python -m src.cli check --input examples/product.zh-CN.json --platform generic --forbid-banned --fail-under 80
```

### 英文示例（适配 `shopify_amazon_en`）

```bash
python -m src.cli render --input examples/product.en.json --out-dir out/examples/en --platform shopify_amazon_en --ratios 1:1,3:4
python -m src.cli check --input examples/product.en.json --manifest out/examples/en/manifest.json --platform shopify_amazon_en --out-dir out/examples/en --format both
python -m src.cli preview --manifest out/examples/en/manifest.json --report out/examples/en/report.json --out out/examples/en/preview.html --title "Synthetic Tumbler Review"
```

### 零配置 `demo`（不需要 `--input`）

```bash
# 默认中文合成演示（默认 21 色，带演示风险词用于展示检测与替换）
python -m src.cli demo --out-dir out/examples/demo

# 干净中文演示（不注入演示极限词）
python -m src.cli demo --out-dir out/examples/demo-clean --clean-demo --color-count 12 --seed 42

# 英文平台 + 英文 locale 演示
python -m src.cli demo --platform shopify_amazon_en --locale en-US --out-dir out/examples/demo-en
```

## 4. 项目阶段说明（诚实提示）

在 `feat/skill-docs` 独立分支上，`src/rules`、`src/renderer`、`src/checker`、`src/viewer` 由各自的并行 feature 分支实现。合并前，上述领域命令可能以退出码 `70` 和 stderr 单行 JSON 返回 `NOT_IMPLEMENTED`（`stdout` 为空）——这表示对应模块尚未合并，**不代表已生成图片**。全部 5 个 feature 分支合入 `main` 后，上述命令端到端运行并产出真实 PNG/SVG/JSON/HTML。在 CI 中，合并后的完整仓库会执行双跑 `demo` 字节一致性与 `package_validator` 构建校验。
