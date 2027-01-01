# shopcard-forge（中文说明）

**[English](./README.md)** | [仓库地址](https://github.com/hetun925/shopcard-forge)

- **Maintainer / 维护者**：`hetun925`
- **仓库地址**：`https://github.com/hetun925/shopcard-forge`
- **开源协议**：MIT（见 [LICENSE](LICENSE)）
- **运行环境**：Python >= 3.10 + Pillow（`Pillow>=9.1`）。契约、合规检查器、离线审图页构建器与仓库卫生检查器只用 Python 标准库。
- **产品定位**：确定性的本地/离线电商主图套图、色卡矩阵、SKU 参数对比、极限词与平台合规预检、单文件离线审图台工具。**零云端生图 API**：不上传任何商品资料或图片，也不调用扩散模型生图——画面由本地 Pillow 按几何与排版规则确定性绘制。

> **当前发布版：[v0.1.1](https://github.com/hetun925/shopcard-forge/releases/tag/v0.1.1)。** 规则、渲染、合规检查、离线审图与 WorkBuddy 打包功能均已实现并合入 `main`。本补丁修复 RAQM 排版崩溃及 Linux 中文字体兼容问题。冻结的 Python 元数据、CLI 版本与 WorkBuddy 清单仍为 `0.1.0`，识别本补丁请核对 Git 标签，不能只看 `--version`；`CONTRACT_VERSION` 与 `schema_version` 仍为 `1.0.0`。

## 复制给 AI 自动安装

把下面整段提示词复制给能运行终端命令的 Codex、Claude Code、Cursor 等编程 AI，即可安装指定源码版本、验证本地 demo，并下载三个已发布的 WorkBuddy ZIP 供你手动导入。无需等待 `shopcard-forge` 发布到 PyPI。

```text
请安装并验证 shopcard-forge v0.1.1，仓库为 https://github.com/hetun925/shopcard-forge。请实际执行以下步骤，最后汇报真实结果。

1. 检查操作系统、终端、Git、Python >=3.10、pip/venv，以及 GitHub/PyPI 网络连通性；缺少前置环境时，在权限允许的范围内用可用包管理器安装。选择全新的安装目录，保留已有项目。遇到阻断时说明原因并给出下一条可执行命令。
2. 获取固定版本源码：
   git clone --branch v0.1.1 --depth 1 https://github.com/hetun925/shopcard-forge.git shopcard-forge-v0.1.1
   cd shopcard-forge-v0.1.1
   git describe --tags --exact-match
   git rev-parse HEAD
   确认标签为 v0.1.1。用 python -m venv .venv 创建虚拟环境，必要时改用 python3 或 py -3。下文所有 python 命令均须使用该环境的解释器：Windows 为 .venv/Scripts/python.exe，macOS/Linux 为 .venv/bin/python。
3. 安装真实渲染依赖，并在仓库根目录运行源码 CLI：
   python -m pip install "Pillow>=9.1"
   python -m src.cli --version
   python -m src.cli demo --out-dir out/demo
   不要执行 pip install shopcard-forge，本项目直接从源码运行。v0.1.1 补丁保留了元数据与 CLI 版本 0.1.0，这一差异符合当前发布内容。
4. 验证退出码为 0、stdout JSON 中 ok=true 且 artifact_count>0，并检查 out/demo 下 manifest.json、report.json、report.md、preview.html 非空，images 中存在 PNG 与 SVG。默认 demo 故意含演示风险词，出现合规发现是预期行为，不能仅因 passed=false 判定安装失败。汇报 FONT_FALLBACK_ASCII 等警告。Debian/Ubuntu 缺少中文字体时，在权限允许时依次执行 sudo apt-get update、sudo apt-get install -y fonts-noto-cjk 后重跑；也可用 --font 指定已安装的中文字体。
5. 将以下三个原始 ZIP 下载并保留在 downloads/workbuddy-v0.1.1，方便用户手动导入；汇报成功前逐个核对 SHA-256：
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-forge.zip
   SHA-256: da2fc3a580d49049463692f1629683a729e6afcc79247d5b7a0424293b050ad9
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-maker.zip
   SHA-256: 1222333fcd9a728685c043726a7a94434a8371ef63c91ad9e188c862ed5366e5
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-team.zip
   SHA-256: f6e6966ec503db9038487595b30e6ff2e551250517a5f09e2b0c92b010cf559e
   告诉用户：forge 是独立 Skill，在 WorkBuddy 技能管理中导入；maker 是“电商主图制作”单人专家，team 是“电商主图专家团”四人团队，在专家/插件管理中导入。专家包已内嵌 Skill，无需把三个包全部导入。ZIP 内含 Python 源码，不含 Python 解释器和 Pillow。不要自动操作 WorkBuddy 界面导入。
6. 最终汇报环境与安装目录、Git 标签/提交和实际 CLI 版本、执行命令及退出码、demo 产物与警告、三个 ZIP 的保存位置和校验结果、手动导入步骤，以及以后可复用的本地 demo 命令。未完成的步骤如实说明。
```

## 发布分类推荐表（WorkBuddy 上架选择）

发布时「市场展示分类」与「服务类目（一级 → 二级）」是**两个不同的字段/列**，请分开选择。两个专家包的官方 `categoryId` 均为 `"07-SalesCommerce"`（属于官方 12 个合法 `categoryId` 之一）。

| 包名 | 形态 / categoryId | 市场展示分类 (Market display category) | 服务类目 (Service category: 一级 → 二级) |
|---|---|---|---|
| `hetun-shopcard-forge` | Skill（技能） | `效率工具 / 电商运营`（备选：`设计创意 → 电商视觉`） | `电商服务 → 商品主图与视觉制作` |
| `hetun-shopcard-maker` | 单人专家（`expertType: "agent"`，`categoryId: 07-SalesCommerce`） | `销售与电商 / 电商运营工具` | `商务服务 → 电商视觉设计` |
| `hetun-shopcard-team` | 4 人专家团（`expertType: "team"`，`categoryId: 07-SalesCommerce`） | `销售与电商 / 电商增长与合规` | `商务服务 → 电商全案视觉与合规` |

面向消费者的名字全部用大白话：单人叫 `电商主图制作`（英文 `E-commerce Main Image Maker`），团队叫 `电商主图专家团`（英文 `E-commerce Main Image Studio`）。所有包署名统一为 `author: {"name": "hetun925"}`（绝不写 `email` 键），协议 `MIT`，主页 `https://github.com/hetun925/shopcard-forge`。

## 核心特性

- **4 种图种 × 2 种比例**：卖点主图 `selling_point`、色卡矩阵 `color_matrix`、SKU 对比 `sku_compare`、几何演示 `geometric_demo`，支持 `1:1`（默认预设 1080x1080）与 `3:4`（默认预设 1080x1440），输出干净 PNG 与矢量 SVG（除非加 `--no-svg`）。
- **严格商品与色卡契约**：`ProductSpec` 支持 0..64 个色卡（编号 `code`、名称 `name`、色值 `hex_color`）和 0..24 个 SKU（`AttributeKV` 参数行与 `spec_columns` 对比列）。排版折行/缩字绝不丢非空白字符，也不加省略号静默截断。
- **合规体检与计分**：6 个内置规则包 + 别名 + `--rules-dir` 自定义规则热插拔；极限词/功效词/诱导词/导流词扫描（`substring` 与 `word_boundary` 两种匹配）、码点/UTF-16 单元与 UTF-8/GBK 字节上限、关键词覆盖率/重复/密度、关联 `manifest.json` 的视觉问题（`TEXT_OVERFLOW` 文字溢出、`CONTRAST_BELOW_WCAG` 对比度不足、`SAFE_AREA_INTRUSION` 安全区越界）。总分 0..100（各类别扣分有封顶），等级 `A/B/C/D/F`，`passed = (score >= pass_threshold)`（默认阈值 80）。
- **字数锁等长替换**：`--original-title` 或 `--lock-title-length N` 锁定长度，`suggested_title` 只采用与命中片段 `comparable_count` 相等的替换词；报告分数始终按原始输入计算。
- **确定性与原子写**：SHA-256 派生的局部随机数实例、不使用时钟时间戳、canonical JSON、干净 PNG 元数据、固定 XML 格式、临时文件 + fsync + `os.replace` 原子替换。相同输入产生逐字节相同输出（CI 通过跑两次 `demo` 验证）。
- **离线审图页**：单文件 `preview.html`，内嵌 base64 PNG 与报告 JSON，支持安全区/网格/文本框叠加层与 `<mark>` 问题高亮，具备三重防 XSS 与严格 CSP。
- **完整 WorkBuddy 交付物**：1 个独立 Skill（`hetun-shopcard-forge`）+ 2 种专家形态（单人专家 `hetun-shopcard-maker`、4 人专家团 `hetun-shopcard-team`），附 `tools/package_validator` 自检器与可复现确定性 ZIP 构建器。

## 零安装 Quick Start（快速上手）

需要 Python >= 3.10。先取得下方固定发布版，再在**仓库根目录**运行。本仓库本身无需 `pip install` 或构建，只有图像渲染需要 Pillow。建议创建虚拟环境，并用该环境的 Python 执行这些命令。

```bash
git clone --branch v0.1.1 --depth 1 https://github.com/hetun925/shopcard-forge.git shopcard-forge-v0.1.1
cd shopcard-forge-v0.1.1
python -m pip install "Pillow>=9.1"
python -m src.cli --version
python -m src.cli --help

# 零配置合成演示（默认 21 色，默认标题含 1 个演示极限词以展示检测与替换）
python -m src.cli demo --out-dir out/demo

# 不注入演示极限词的干净演示
python -m src.cli demo --out-dir out/demo-clean --clean-demo

# 用示例商品 JSON 渲染套图
python -m src.cli render --input examples/product.zh-CN.json --out-dir out/render --platform generic

# 关联 manifest 做视觉+文案合规联检并输出 report.json 与 report.md
python -m src.cli check --input examples/product.zh-CN.json --manifest out/render/manifest.json --out-dir out/render --platform generic

# 生成离线审图页 preview.html（省略 --report 时自动探测同目录 report.json）
python -m src.cli preview --manifest out/render/manifest.json --out out/render/preview.html

# 单元测试与仓库卫生门禁
python -m unittest discover -s tests -t . -v
python tools/check_repo_hygiene.py
```

`pyproject.toml` 也声明了可选安装后的命令行入口 `shopcard-forge = src.cli:main` 与 `shopcard-package-validator = tools.package_validator.api:main`。`src` 是常规 Python 包，导入时必须带 `src.` 前缀（如 `from src.contracts import ProductSpec`），或直接运行 `python -m src.cli`。

## 输入 JSON 字段说明（`ProductSpec`）

`ProductSpec.from_dict(data, validate=True)` 先校验 `product_spec.schema.json` 再校验数据类约束，**未知字段会被拒绝**。带默认值的字段在输入 JSON 中可省略，程序落盘的完整文档包含全部字段。示例见 `examples/product.zh-CN.json`、`examples/product.en.json` 与 `examples/README.md`（全部为虚构合成数据）。

| 字段 | 类型与默认值 | 约束 / 说明 |
|---|---|---|
| `schema_version` | string，默认 `"1.0.0"` | 固定 `"1.0.0"`。 |
| `product_id` | string（必填） | 匹配 `^[A-Za-z0-9_-]{1,64}$`。 |
| `title` | string（必填） | 1..500 字符且非纯空白。 |
| `subtitle` | string，默认 `""` | 0..200 字符；`check --input` 会扫描。 |
| `selling_points` | string[]，默认 `[]` | 最多 6 条，每条 1..120 非空白字符；`check --input` 会逐条扫描。 |
| `keywords` | string[]，默认 `[]` | 最多 32 条，每条 1..60 非空白字符；`check --input` 未给 `--keywords` 时默认使用它。 |
| `category_label` | string，默认 `""` | 0..80 字符。 |
| `price_text` | string，默认 `""` | 0..40 字符（展示文案，非支付字段）。 |
| `badge_text` | string，默认 `""` | 0..24 字符。 |
| `colors` | object[]，默认 `[]` | 0..64 项，每项含 `code`（`^[A-Za-z0-9_-]{1,16}$`）、`name`（1..60 非空白）、`hex_color`（合法 hex，归一化为 `#RRGGBB`）、`note`（0..200）。`color_matrix` 至少需要 1 个颜色。 |
| `skus` | object[]，默认 `[]` | 0..24 项，每项含 `sku_id`（`^[A-Za-z0-9_-]{1,64}$`）、`label`（1..80 非空白）、`attributes`（0..24 个 `{key: 1..64非空白, value: 0..500}`）、`price_text`（0..40）、`badge`（0..24）。`sku_compare` 至少需要 1 个 SKU。 |
| `spec_columns` | string[]，默认 `[]` | 最多 16 项，每项 1..32 字符，建议与 `attributes.key` 对齐。 |
| `image_rel_path` | string 或 null，默认 `null` | 安全相对 POSIX 路径（不能绝对路径、`..`、反斜杠、冒号）。相对 `asset_root`（`render --input` 时为输入 JSON 所在目录）经 `safe_join` 解析，并由 Pillow 重编码剥离 EXIF/GPS 信息。 |
| `demo_art` | object，有默认配色 | `motif` 为 `orb` / `arch` / `stack` / `wave`（默认 `arch`），以及 `primary_hex`（`#264653`）、`secondary_hex`（`#2A9D8F`）、`accent_hex`（`#E9C46A`）。纯几何视觉不依赖字体即可绘制。 |

**transient 运行时字段绝不从不可信 JSON 反序列化**：`RenderOptions.font_path`、`SingleCardRequest.asset_root`、`SuiteRenderRequest.asset_root` 标有 `metadata={"transient": True}`，不会出现在 `to_dict()` 中，`from_dict()` 也不接收。字体通过 CLI `--font` 传入，图片资产放在 `--input` 所在目录内通过相对路径引用。

## 4 个子命令与真实 flag（严格对照 `src/contracts/cli_spec.py`）

全局只有 `--help` 与 `--version`（输出 `shopcard-forge 0.1.0`）。子命令只有 **`demo`、`render`、`check`、`preview`** 四个且必填，解析器 `allow_abbrev=False`（禁止缩写 flag，拼错或缩写退出码 2）。布尔开关都是 `store_true`（写上即 true，不接值）。

### 1. `demo`：零配置合成演示

| Flag | 类型 / 取值 | 默认值 | 必填 |
|---|---|---|---|
| `--out-dir` | PATH | `out/demo` | 否 |
| `--platform` | str（内置平台或别名） | `generic` | 否 |
| `--seed` | int（`0 .. 2**63-1`） | `42` | 否 |
| `--scale` | float（`0.25 .. 2.0`） | `1.0` | 否 |
| `--color-count` | int（`1 .. 64`） | `21` | 否 |
| `--locale` | `zh-CN` / `en-US` | `None`（按规则包语言自动） | 否 |
| `--font` | PATH | `None` | 否 |
| `--strict-fonts` | flag | `False` | 否 |
| `--clean-demo` | flag | `False` | 否 |
| `--no-svg` | flag | `False` | 否 |
| `--fail-under` | N（int `0..100`） | `None` | 否 |
| `--forbid-banned` | flag | `False` | 否 |

`demo` **没有** `--input` 和 `--rules-dir` flag。它会生成 `manifest.json`、`input/product.synthetic.json`、`report.json`、`report.md`、`preview.html` 和 `images/*.{png,svg}`，并在 stdout 打印摘要 JSON（`ok`、`command`、`platform`、`score`、`grade`、`passed`、`gate_passed`、`artifact_count`、`warnings`、`files`）。默认标题带演示极限词（中文 `顶级`，英文 `best `），所以默认可能 `score` 较低、`passed == false`，但只要没设门禁失败，退出码仍是 `0` 且 `gate_passed == true`。

### 2. `render`：按商品 JSON 渲染套图

| Flag | 类型 | 默认值 | 必填 |
|---|---|---|---|
| `--input` | PATH | 无 | **是** |
| `--out-dir` | PATH | `out/render` | 否 |
| `--platform` | str | `generic` | 否 |
| `--rules-dir` | DIR | `None` | 否 |
| `--ratios` | CSV（`1:1`、`3:4`） | `"1:1,3:4"` | 否 |
| `--kinds` | CSV（4 种图种） | `"selling_point,color_matrix,sku_compare,geometric_demo"` | 否 |
| `--seed` | int | `42` | 否 |
| `--scale` | float | `1.0` | 否 |
| `--font` | PATH | `None` | 否 |
| `--strict-fonts` | flag | `False` | 否 |
| `--no-svg` | flag | `False` | 否 |

`render` 输出 `manifest.json` 与 `images/<artifact_id>.png`（未加 `--no-svg` 时还有 `.svg`）。`artifact_id` 为 `<kind>-1x1` 或 `<kind>-3x4`，`artifacts` 按 `KIND_ORDER` 再按 `RATIO_ORDER` 排序。`render` **不会**自动写 `report.json` 或 `preview.html`，需继续调用 `check` 与 `preview`。stdout 为摘要 JSON，`files` 内路径均为相对 `out_dir` 的 POSIX 路径（绝不写个人绝对路径）。缺少 `colors` 却选 `color_matrix`、缺少 `skus` 却选 `sku_compare` 会报 `INVALID_ARGUMENT`（退出码 2），不输出空白占位图。

### 3. `check`：合规体检

argparse 强制互斥组（违反退出码 **2**，`INVALID_ARGUMENT`）：
- **必填互斥组 `title_source`**：`--title TEXT` 与 `--input PATH` **二选一且必给一个**。
- **可选互斥组 `length_lock`**：`--original-title TEXT` 与 `--lock-title-length N` **最多给一个**。

| Flag | 类型 / 取值 | 默认值 | 说明 |
|---|---|---|---|
| `--title` | TEXT | `None` | 与 `--input` 互斥。 |
| `--input` | PATH | `None` | 读取 `ProductSpec`（含 `title`、`subtitle`、`selling_points` 与默认 `keywords`）。与 `--title` 互斥。 |
| `--platform` | str | `generic` | 内置平台/别名，或配合 `--rules-dir` 的自定义 slug。 |
| `--rules-dir` | DIR | `None` | 自定义规则包目录。 |
| `--original-title` | TEXT | `None` | 按该平台计数口径推导锁长 `lock_length`；与 `--lock-title-length` 互斥。 |
| `--lock-title-length` | int（`0..2000`） | `None` | 直接指定锁定可比长度；与 `--original-title` 互斥。 |
| `--keywords` | CSV | `None` | 非空时覆盖关键词（逗号分隔）；省略时 `--input` 用商品 `keywords`，否则为空。 |
| `--manifest` | PATH | `None` | 传入后检查清单中的溢出/对比度/安全区并合并其 `warnings`。 |
| `--pass-threshold` | int（`0..100`） | `80` | `passed = (score >= pass_threshold)`。 |
| `--fail-under` | N（int `0..100`） | `None` | 门禁：`score < N` 时门禁不过（退出码 5）。 |
| `--forbid-banned` | flag | `False` | 门禁：有 `category == "banned"` 问题时门禁不过（退出码 5）。 |
| `--out-dir` | DIR | `None` | 设置后把报告写入该目录。 |
| `--format` | `json` / `markdown` / `both` | `None`（有 `--out-dir` 时视为 `both`，无 `--out-dir` 时视为 `json`） | 输出格式。 |

**有无 `--out-dir` 时 stdout 输出的区别（关键）**：
- **不传 `--out-dir`**：不落盘报告文件。若 `--format markdown`，stdout 是 Markdown 报告正文（LF、结尾换行）；其余情况（`json`、`both` 或省略 `--format`）stdout 直接是 **`ComplianceReport` 报告 JSON 本体**（`score`、`grade`、`passed`、`title_check`、`keyword_report`、`issues`、`suggested_title`、`warnings` 等），**不是**带 `ok`/`files` 的摘要信封。
- **传 `--out-dir DIR`**：调用 `write_reports` 写报告（`json` 写 `report.json`，`markdown` 写 `report.md`，`both` 两者都写且 `files` 固定先 `report.json` 后 `report.md`），stdout 输出**摘要 JSON**（`ok`、`command: "check"`、`platform`、`score`、`grade`、`passed`、`gate_passed`、`files`）。

### 4. `preview`：生成离线审图页

| Flag | 类型 | 默认值 | 必填 |
|---|---|---|---|
| `--manifest` | PATH | 无 | **是** |
| `--out` | PATH | `None` -> `<manifest 所在目录>/preview.html` | 否 |
| `--report` | PATH | `None` -> 若同目录有 `report.json` 则自动嵌入，否则无报告空态 | 否 |
| `--title` | TEXT | `None`（默认页面标题 `shopcard-forge 离线审图台`） | 否 |

通过 `atomic_write_text` 写出 HTML，stdout 打印摘要 JSON（`ok`、`command: "preview"`、`html_rel_path`、`artifact_count`、`embedded_report`、`sha256_html`）。显式传了 `--report` 但文件不存在会报 `INPUT_NOT_FOUND`（退出码 3）。

## 退出码表（0 / 1 / 2 / 3 / 4 / 5 / 6 / 70）

`ForgeError` 带 `.code`（`ErrorCode`）、`.exit_code`、`.message`、`.details`、`.hint` 与 `.to_dict()`（结构为 `{"ok": false, "error": {"code", "message", "details", "hint"}}`）。

| 退出码 | 含义 / 对应 ErrorCode | stdout / stderr 行为 |
|---|---|---|
| `0` | 成功（包含未触发失败门禁的低分情况，`gate_passed` 为 true）。 | 正常 stdout；stderr 为空。 |
| `1` | `INTERNAL_ERROR`（未预期异常）。 | stdout 为空；stderr 单行紧凑 JSON 错误信封（只有设环境变量 `SHOPCARD_FORGE_DEBUG=1` 时才额外打印本地 traceback）。 |
| `2` | `INVALID_ARGUMENT`、`SCHEMA_VALIDATION_FAILED`、`UNKNOWN_PLATFORM`、`UNKNOWN_ASPECT_RATIO`、`INVALID_COLOR`、`INVALID_SEED`（以及 argparse 参数错误）。 | stdout 为空；stderr 单行紧凑 JSON 错误信封。 |
| `3` | `INPUT_NOT_FOUND`、`INVALID_PATH`、`IO_READ_FAILED`、`IO_WRITE_FAILED`、`ATOMIC_WRITE_FAILED`、`MANIFEST_INVALID`、`RULE_PACK_INVALID`、`REPORT_SERIALIZATION_FAILED`（另外 `run_forge.py` 找不到运行时 `src/cli.py` 时也返回 3）。 | 同上（`run_forge.py` 引导缺失时输出清晰 stderr 文本）。 |
| `4` | `FONT_NOT_FOUND`、`FONT_GLYPH_MISSING`、`RENDER_FAILED`。 | stdout 为空；stderr 单行 JSON。 |
| `5` | 合规门禁未过：`--fail-under N` 且 `score < N`，或 `--forbid-banned` 且存在 `category == "banned"` 问题。 | **正常 stdout 照常打印、报告文件已经写好**（摘要里 `gate_passed: false`），stderr **不**写错误信封。应读取报告给出修改建议。 |
| `6` | `PACKAGE_VALIDATION_FAILED`（由 `tools/package_validator` 使用，不由 `src.cli` 使用）。 | validator 先把完整 findings 的 canonical JSON 打到 stdout，然后返回 6。 |
| `70` | `NOT_IMPLEMENTED`（`NotImplementedFeatureError` 同时继承 `ForgeError` 与 `NotImplementedError`）。 | stdout 为空；stderr 单行 JSON 且 `error.code == "NOT_IMPLEMENTED"`。**绝不能声称已出图成功**。 |

## 热插拔规则包（RulePack）

内置 6 个 JSON 规则包位于 `src/rules/packs/`：`generic`、`pinduoduo`、`taobao_tmall`、`douyin_shop`、`xiaohongshu`、`shopify_amazon_en`。每个 JSON 内 `platform_id` 等于其文件名 stem；`list_platforms()` 按枚举声明顺序返回 `BUILTIN_PLATFORMS`。常见别名在 `.strip()` 后不区分大小写解析（例如 `pdd`/`拼多多` -> `pinduoduo`，`taobao`/`tmall`/`天猫` -> `taobao_tmall`，`douyin`/`抖音小店` -> `douyin_shop`，`xhs`/`小红书` -> `xiaohongshu`，`shopify`/`amazon` -> `shopify_amazon_en`）。

自定义规则包规则：
- 自定义 `platform_id` slug 必须匹配 `^[a-z][a-z0-9_]{0,31}$`（可含下划线）。`..`、`/`、`\`、空串、非字符串一律以 `UNKNOWN_PLATFORM`（退出码 2）拒绝；自定义 slug 只有在 `<pack_dir>/<slug>.json` 真实存在时才会被识别。
- 在 `render` 或 `check` 上传 `--platform <slug> --rules-dir <DIR>`。若 `<DIR>/<platform_id>.json` 存在则加载外部文件（若请求的是内置平台且该外部文件不存在则回退 `src/rules/packs/<platform_id>.json`）；外部文件内 `platform_id` 必须等于解析后的请求平台 ID，否则报 `RULE_PACK_INVALID`（退出码 3）。
- 同一规则包内 `banned_terms` 的 `term` 不得重复（重复报 `RULE_PACK_INVALID`）。`pack_id` 必须匹配 `^[a-z0-9][a-z0-9-]{1,63}$`（kebab-case，**不含下划线**），`version` 为 `x.y.z` semver。
- `canvas_presets` 必须恰好包含 `1:1`（正方形）与 `3:4`（严格 `width*4 == height*3`）两个预设（如 1080x1080 与 1080x1440）。`safe_area_1x1` 与 `safe_area_3x4` 边距用 round-half-up 转成像素，装饰背景可以出血到画布边，关键文字和色卡标签 `ink_box` 必须落在 `safe_area_px` 内。
- 示例：把 `examples/custom_rule_pack.example.json`（其中 `platform_id` 为 `"my_shop_custom"`，`pack_id` 为 `"my-shop-custom-example"`）复制为 `<rules_dir>/my_shop_custom.json` 后运行 `python -m src.cli render --input examples/product.zh-CN.json --platform my_shop_custom --rules-dir <rules_dir> --out-dir out/custom`。详细说明见 `examples/README.md` 与技能内 `references/rule-packs.md`。所有阈值在 `source_note` 中声明为原创保守工程启发式数值，非抓取的平台私有官方规则。
- API 层 `load_rule_pack(..., overrides=...)` 还支持深合并覆盖（dict 递归合并、list/scalar 整体替换、合并后重新校验，且强制保持请求 `platform_id`）；CLI 只暴露 `--rules-dir`，没有 overrides 参数。

## 字数锁与等长替换

- 指标计算（`compute_title_metrics`）：`codepoint_count = len(text)`，`utf16_units = len(text.encode("utf-16-le")) // 2`；`comparable_count` 按规则包 `title_limits.count_mode`（`codepoint` 或 `utf16_unit`）取值；`byte_length` 按 `byte_encoding`（`utf-8` 或 `gbk`）统计字节。
- `TitleCheckResult.passed == (char_ok and byte_ok and lock_ok)`；仅当传入 `lock_length` 时要求 `comparable_count == lock_length` 才算 `lock_ok`。
- `check --original-title "<原文>"` 由 checker 的锁长推导函数算出 `lock_length`（与 `--lock-title-length N` 互斥）。
- 候选替换词合格条件：`compute_title_metrics(rep).comparable_count` 等于被替换片段的 `comparable_count`，且 `rep != matched_segment`。找不到等长候选时保持原文不变，把词记入底层 `ReplacementResult.skipped_due_to_lock`，同时 `evaluate_compliance` 生成提示 issue，绝不静默略过。
- 匹配规则：`substring` 用 `re.escape(term)` 加 `re.IGNORECASE`；`word_boundary` 用 `(?<![A-Za-z0-9_])` + `re.escape(term)` + `(?![A-Za-z0-9_])`（避免 `best` 误中 `bestow`、`ambient`）。重叠候选按 `(start 升序, 跨度长度降序, rule_index 升序, term 升序)` 排序后从左到右贪心取不重叠区间。
- `evaluate_compliance` **永远对原始输入标题/文案打分**，不会先用 `suggested_title` 替换再刷分；`suggested_title` 只是确定性一键建议。契约演示词中文 `顶级` -> `优选`（均 2 码点）、英文 `best` -> `fine`（均 4 码点），因此 `--original-title` 等长替换能干净生效。所有规则包满足“任何 high/medium 违禁词单独扫描都不能命中其 `replacements` 替换词”的安全不变量。

## 字体降级机制（`FONT_FALLBACK_ASCII`、`--font`、`--strict-fonts`）

字体解析顺序：显式 `--font`（`font_path`）-> 环境变量 `SHOPCARD_FORGE_FONT` -> 操作系统候选字体（Windows 用 `WINDIR` 或各系统标准字体目录）-> Pillow 默认字体（优先 `ImageFont.load_default(size=...)`，兼容旧 Pillow 的 `TypeError`；重采样统一用 Pillow 9.1 起的 `Image.Resampling.LANCZOS`）。

- **显式 `--font` 缺失或不可加载**：无论 `--strict-fonts` 是否开启，一律抛 `FONT_NOT_FOUND`（退出码 4）。
- **缺字形检测**：非空白字符渲染位图与 `.notdef` 豆腐块掩码对比。需要渲染的 CJK 字符缺字形时：
  - 默认 `strict_fonts=False`：自动替换为确定性的 ASCII 功能标签（例如 `POINT 01`、`C01 #A3B8CC`），并在图片/manifest/report 的 `warnings` 中按首次出现顺序去重追加 `FONT_FALLBACK_ASCII`。**绝不画静默豆腐块，也绝不假装中文已完整还原**。交付时必须向用户披露 `FONT_FALLBACK_ASCII`，建议用 `--font` 指定中文字体（如 Noto Sans CJK SC / 思源黑体 / 微软雅黑）或安装中文字体（Debian/Ubuntu Linux 可执行 `sudo apt-get install -y fonts-noto-cjk`）。字体测量统一使用 FreeType `BASIC` 排版引擎，保证跨平台字宽口径一致并避免 RAQM 对换行/段落分隔符（U+2028/U+2029）崩溃。
  - `strict_fonts=True`（`--strict-fonts`）：直接抛 `FONT_GLYPH_MISSING`（退出码 4），拒绝降级输出。
- 纯几何美术背景本身不依赖任何字体即可绘制。

## 确定性与原子写

1. **禁用时钟时间**：manifest、report、SVG、HTML 和包元数据中绝不使用 `datetime.now`、`time.time` 或随机 UUID 时间戳。
2. **局部随机实例**：从不调用全局 `random.seed()`，只用 `random.Random(derive_seed(options.seed, namespace, index))`（SHA-256 派生），第 N 项随机性与前面项是否被跳过无关。有序输出绝不遍历 Python `set`，并有 `PYTHONHASHSEED` 无关性测试。
3. **Canonical JSON**（`canonical_json_text` / `write_json_atomic`）：UTF-8 无 BOM，`sort_keys=True`、`indent=2`、`allow_nan=False`、LF 换行、末尾恰好一个换行。
4. **图片与 SVG**：PNG 使用 RGB/RGBA，`img.save(..., format="PNG", optimize=False, compress_level=6)`，不带 `tIME`、EXIF 或源 ICC；SVG 为纯 XML，文本与属性经 `xml.sax.saxutils.escape` 转义、固定浮点格式（去尾零）、显式 `viewBox`、固定元素顺序、LF 换行；如引用用户照片则嵌入 PNG base64 `data:` URI。
5. **原子写文件**：统一走 `atomic_write_bytes` / `atomic_write_text` / `write_json_atomic`——在目标同目录建临时文件，写入后 `flush` + `os.fsync`，再 `os.replace` 原子替换（Windows `PermissionError` 有有限次数退避重试，失败清理临时文件），绝不直接往最终路径写半截文件。

## 离线审图页：功能与三重防 XSS

`preview` 生成**单文件、自包含、离线可用**的 HTML（双击 `file://` 即可打开，零网络请求）：

- **交互与展示功能**：4 个图种页签（卖点主图 / 色卡矩阵 / SKU 对比 / 几何演示）加 `1:1`/`3:4` 子切换（缺失组合优雅降级）；安全区边框与三分网格开关（按 `G`）；文本框叠加层开关（按 `B`），按状态着色（绿=正常、红=溢出、琥珀=低对比度、紫色虚线=超出安全区）；问题面板展示 `score`/`grade`/`passed` 并在标题中用 `<mark>` 高亮（把重叠/相邻区间夹在 `[0, len(text)]` 后确定性合并为非重叠区间）；原标题与 `suggested_title` 切换预览（纯本地状态，不依赖 `file://` 下剪贴板权限）；点击带 `related_artifact_id` 的 issue 自动切到对应图并高亮 `related_element_id` 文本框；警告横幅（含 `FONT_FALLBACK_ASCII`）始终可见；`report is None` 时显示干净的空态；叠加框按 `x/width*100` 百分比定位，随任意视口缩放。`build_preview_html` 对同一 `bundle` 字节确定且永远 LF。

**三重防 XSS / 离线安全防线**（契约第 10 节）：
1. **资产路径收口与完整性校验**：PNG 路径经 `safe_join(manifest_path.parent, art.png_rel_path, must_exist=True)` 约束在 manifest 目录内（防路径逃逸），校验 PNG magic bytes `b"\x89PNG\r\n\x1a\n"` 与 `manifest` 记录的 `art.sha256_png`（不符抛 `MANIFEST_INVALID`），仅作为 `data:image/png;base64,...` 内嵌——没有外部图片 URL、不嵌入可执行 SVG 内容；加载的 manifest 和 report 都先经 `from_dict(..., validate=True)` schema 校验。
2. **数据块全转义惰性 JSON + 严格 CSP**：内嵌 JSON 用 `json.dumps(..., ensure_ascii=False)` 后把 `<` -> `\u003c`、`>` -> `\u003e`、`&` -> `\u0026`、U+2028 -> `\u2028`、U+2029 -> `\u2029` 全部转义，放在 `<script id="scf-data" type="application/json">...</script>` 中——数据块里**没有任何字面量 `<` 字符**，无法闭合 `<script>` 逃逸成 HTML 标签，同时用非贪婪正则提取后 `json.loads` 能精确还原 `bundle.to_dict()`。页面带严格 CSP meta：`default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`。全文件不含任何 `http://` 或 `https://` 字符串（也不含 SVG `xmlns` 字符串），`<script` 和 `</script>` 各恰好出现 2 次（一个数据块 + 一个静态脚本）。
3. **前端只用安全 DOM API 构建文本节点**：静态 JS 代码绝不包含 `innerHTML`、`outerHTML`、`document.write`、`insertAdjacentHTML`、`eval`、`new Function`、`fetch(`、`XMLHttpRequest`。所有用户文本、报告文字与 `<mark>` 高亮都用 `document.createElement` 创建节点并通过 `.textContent` 写入，从根上杜绝 HTML 注入执行。

## 架构目录、契约冻结与 `CONTRACTS_TODO.md` 规则

```text
shopcard-forge/
├── src/
│   ├── contracts/            # 冻结 schema、dataclass、CLI_SPEC、IO/路径/计分纯函数（main 独占）
│   ├── contracts/schemas/    # 11 个独立 JSON Schema 文件
│   ├── cli.py                # 冻结 argparse 解析与分发（main 独占）
│   ├── pipeline.py           # 冻结 demo/render/check/preview 编排（main 独占）
│   ├── demo_data.py          # 冻结合成演示数据与演示风险词常量（main 独占）
│   ├── rules/                # B1：规则包 JSON + 热插拔加载（feat/platform-rules）
│   ├── renderer/             # B2：Pillow 渲染器（feat/card-renderer）
│   ├── checker/              # B3：纯文本/manifest 检查器，禁止 import Pillow（feat/compliance-checker）
│   └── viewer/               # B4：纯标准库 HTML 构建器（feat/offline-preview）
├── tools/
│   ├── package_validator/    # B5：Skill/专家自检器、严格 frontmatter 解析、头像生成器、确定性 ZIP 构建
│   ├── __init__.py           # main 独占，分支禁改
│   └── check_repo_hygiene.py # main 独占卫生检查脚本，分支禁改
├── skills/hetun-shopcard-forge/     # Skill 源码（SKILL.md、scripts/run_forge.py、references/）
├── experts/
│   ├── hetun-shopcard-maker/        # 单人专家源码（.workbuddy-plugin/plugin.json、agents/、avatars/）
│   └── hetun-shopcard-team/         # 团队专家源码（.workbuddy-plugin/、settings.json、agents/、avatars/）
├── examples/                        # 合成商品 JSON、自定义规则包示例与说明
├── tests/                           # tests/contracts（main）、各分支测试目录（本分支 tests/skill_docs）、fixtures
├── ARCHITECTURE.md                  # 冻结架构契约文档（main 独占）
├── CONTRACTS_TODO.md                # 各分支契约变更建议分区（锚点注释隔离）
└── pyproject.toml                   # 包元数据与入口点（main 独占）
```

**单向依赖铁律**：领域模块（`src/rules`、`src/renderer`、`src/checker`、`src/viewer`）只能依赖 `src/contracts/`，**绝不互相 import 实现**。`renderer` 只通过参数接收 `RulePack`、从不 import `src.rules`；`checker` 从不 import `src.rules`/`src.renderer` 也不 import Pillow。

**所有 feature 分支只读禁改**：`src/contracts/**`、`src/cli.py`、`src/pipeline.py`、`src/demo_data.py`、`src/__init__.py`、`src/__main__.py`、`pyproject.toml`、`.gitignore`、`.gitattributes`、`LICENSE`、`ARCHITECTURE.md`、`tools/__init__.py`、`tools/check_repo_hygiene.py`、`tests/contracts/**`、`tests/fixtures/**`、其他分支目录，以及根目录 `SKILL.md`（仓库根**故意不建** `SKILL.md`，技能文件在 `skills/hetun-shopcard-forge/SKILL.md`）。

**`CONTRACTS_TODO.md` 变更通道**：
1. 分支禁止直接改 `src/contracts/` 或 `ARCHITECTURE.md`；优先用现有字段派生计算规避。
2. 确需契约变更时，**只在自己分支的锚点注释之间追加**（`<!-- SECTION:feat/<分支名> -->` 与对应 `<!-- END SECTION:... -->`），起止锚点行本身不动、不碰其他分区，避免 5 分支合并冲突。
3. 每条记录统一格式：`日期(UTC+8) | 提议人分支 | 目标文件/类型 | 建议新增或修改字段与类型 | 默认值 | 原因与兼容性影响`。绝不写邮箱地址或个人绝对路径。

**仓库卫生与测试隔离**：所有文本文件 UTF-8 无 BOM、LF 换行、末尾换行、无行尾空格，不含任何邮箱字面量或个人绝对路径（`tools/check_repo_hygiene.py` 强制检查）。任何分支单独运行时测试都必须通过（不要求兄弟分支已实现）：`tests/contracts/` 在测退出码 70 时 mock `src.pipeline.*` 抛 `not_implemented`；各分支测试使用 `src/contracts` 类型、`src.demo_data` 和 mock 边界，不直接调用兄弟分支未实现的领域函数。CI 矩阵覆盖 Ubuntu / Windows / macOS × Python 3.10、3.12，外加 Ubuntu + Python 3.13，`fail-fast: false`，且 `permissions: contents: read`。

## WorkBuddy Skill 与双形态专家安装说明

### 三种交付形态的结构与硬规则

本机注册器同时识别 `.workbuddy-plugin/plugin.json`（本项目默认且源码只用这个）与 `.codebuddy-plugin/plugin.json`（仅当 `build_packages(..., codebuddy_compat=True)` 时在**临时组装目录和 ZIP 内**镜像生成，仓库 `experts/` 源码里绝不创建 `.codebuddy-plugin`）。

1. **Skill：`hetun-shopcard-forge`**（源码 `skills/hetun-shopcard-forge/`）
   - 包根 `SKILL.md`：frontmatter `name: "hetun-shopcard-forge"` 与目录名一致，`description` 双引号非空不含 `<`/`>`，`version: "0.1.0"` semver，`license: "MIT"`，`author: "hetun925"`，`examples` 必填且为 0..3 条不重复非空字符串（本技能给 3 条中英提示）。
   - 严格 frontmatter 语法（自研零 PyYAML 解析器）：第 1 行精确 `---`、下一个独立 `---` 闭合、UTF-8 无 BOM、无 CR、无 Tab；顶层 `key: value` 冒号后**恰好一个空格**且值非空；2 空格缩进的一层 map 或 4 空格的两层 map；块列表 `  - "..."`；行内字符串列表 `["a", "b"]`；`true`/`false`；整数；双引号字符串用 `json.loads` 严格解析；凡含 `:` 或 `#` 或前导特殊字符的字符串必须双引号；禁止块标量 `|`、`>`。
   - `scripts/run_forge.py`：解析 `Path(__file__).resolve()`，依次检查 `here.parents[1]`（组装后 skill 根，含 `src/cli.py`）与 `here.parents[3]`（源码位置向上三级即仓库根）；找到第一个存在 `src/cli.py` 的目录插入 `sys.path[0]` 并调用 `src.cli.main(sys.argv[1:])`；两者都没有时 stderr 写清晰说明并返回 3。任意 cwd 可运行、无需安装。
   - 独立 Skill ZIP 内嵌 `src/` 运行时，解压后离线独立运行；另含按需加载的 `references/cli-contract.md`、`references/rule-packs.md`、`references/workflow.md`。
2. **单人全能专家：`hetun-shopcard-maker`**（源码 `experts/hetun-shopcard-maker/`）
   - `name = plugin = agentName = "hetun-shopcard-maker"`，`expertType: "agent"`，`agents/hetun-shopcard-maker.md`（`maxTurns: 80`），`avatar: "avatars/expert.png"`，`categoryId: "07-SalesCommerce"`，`displayName` 为 `{"zh": "电商主图制作", "en": "E-commerce Main Image Maker"}`，`profession` 为 `电商视觉与文案专员`（agent 型不强制等于 `displayName`）。
   - `displayDescription.zh` 精算为 **45 字符**（规则 40–50 且含中文）。
   - 一个人完成文案、`render`/`check`/`preview` 出图体检、字数锁改写与交付清单，所有图片与分数走真实 CLI。
   - 组装后的专家包内嵌完整 `skills/hetun-shopcard-forge/`（含 `SKILL.md`、脚本、参考资料与内嵌 `src/`），单专家 ZIP 即可离线干活。
3. **4 人专家团：`hetun-shopcard-team`**（源码 `experts/hetun-shopcard-team/`）
   - `name = plugin = "hetun-shopcard-team"`，`agentName = "hetun-shopcard-team-lead"`，`expertType: "team"`，`settings.json` 严格为 `{"agent": "hetun-shopcard-team-lead"}`，`avatar: "avatars/team.png"`，`profession == displayName`（zh 和 en 两键都完全相等：`电商主图专家团` / `E-commerce Main Image Studio`），`displayDescription.zh` 为 **44 字符**。
   - 4 个成员（`members` 固定顺序 lead、copywriter、compliance、visual，`teamInfo.memberAgents` 为后 3 个 ID）：
     - `hetun-shopcard-team-lead`：`role: "lead"`，`maxTurns: 160`，displayName zh `操盘团长`，profession zh `电商主图操盘`（lead 只在 `teamInfo.leadAgent`，**不进** `teamInfo.memberAgents`）。
     - `hetun-shopcard-copywriter`：`role: "member"`，`maxTurns: 50`，displayName zh `文案`，profession zh `卖点文案策划`。
     - `hetun-shopcard-compliance`：`role: "member"`，`maxTurns: 50`，displayName zh `合规风控`，profession zh `平台合规风控`。
     - `hetun-shopcard-visual`：`role: "member"`，`maxTurns: 50`，displayName zh `视觉策划`，profession zh `电商视觉策划`。
   - 5 个互不共用的头像路径（`avatars/team.png` + 4 个成员各自头像）。主理人 MD 含预设 Workflow A（并行文案+视觉 -> 主理人 CLI 出图 -> 合规审核 -> 修订复检 -> `preview.html` 交付）与 Workflow B（合规急救：文案改写 ∥ 视觉复核 -> 合规终审 -> 主理人汇编），以及单 Agent 直接路由表与真实协作铁律（主理人亲自 `TeamCreate`、用 `Agent` 工具且 `name` 与 `subagent_type` 都传成员 Agent ID 而非中文名、跨成员消息经主理人 `SendMessage` 中转、严禁代写/模拟成员产出、严禁跳前序阶段、严禁 spawn 主理人自己、必须等成员结论回传）。3 个成员 MD 各自含角色定义、擅长领域、分析框架、真实 CLI 取数命令、结构化模板与明确的 `SendMessage` 回传要求（合规成员必须给出“通过 / 不通过 + 必改项”裁决）。所有 Agent MD 的 frontmatter **禁止出现 `tools` 键**。
4. **通用字段与头像规则**
   - `plugin.json` 的 `version` 为 `"0.1.0"`，`description` 为非空英文一句话，`author: {"name": "hetun925"}`（无 `email`），`license: "MIT"`，`homepage: "https://github.com/hetun925/shopcard-forge"`，`agents` 为 `./agents/<id>.md` 列表，`skills` 为 `["./skills/hetun-shopcard-forge"]`。
   - `displayDescription.zh` 长度 **40–50 字符**（标点计入，须含中文），`displayDescription.en` 非空；`tags` 恰好 3 个 `{en, zh}` 且 zh 互不重复；`quickPrompts` 恰好 3 个 `{en, zh}`；`defaultInitPrompt` 作为整个 dict 等于 `quickPrompts[0]`。
   - 头像由 `tools/package_validator/avatars.py` 纯 Pillow 原创几何绘制（1024x1024 画好后 LANCZOS 降到 **512x512**，纯几何图标不依赖任何字体、不写时间戳、重复生成字节一致），保存为真实 PNG（`img.format == "PNG"`，JPG 改名 `.png` 无效）且字节数 **<= 512000（500 KiB）**。
   - 禁止 `hooks/`、`commands/`、`.lsp.json`、`.git`、`.gitkeep`、`__pycache__`、`*.pyc`、`.DS_Store`、`Thumbs.db`；`agents`、`skills`、`avatars`、`bin` 必须在包根，不得放进 `.workbuddy-plugin/` 内。
   - 仓库 `experts/` 源码**故意不提交内嵌 `skills/` 与 `src/`**，由 `build_packages` 在组装时注入；因此直接对未组装的 `experts/<名称>` 调 `validate_expert` 会因缺 `skills/hetun-shopcard-forge/SKILL.md` 而返回 `valid=False`（这是预期的防假通过设计）。

### 构建与在 WorkBuddy 中安装

在仓库根目录执行（纯本地文件复制、校验与确定性压缩，不运行 demo、不调用生图 API）：

```bash
python -m tools.package_validator build --repo-root . --out-dir out/packages
# 如需在 ZIP 内额外镜像 .codebuddy-plugin/plugin.json（可选）：
python -m tools.package_validator build --repo-root . --out-dir out/packages-cb --codebuddy-compat
```

`build_packages` 产出 3 个确定性 ZIP（每个只有一个顶层目录 `<包名>/`，内部文件时间统一为 `1980-01-01T00:00:00`）：
- `hetun-shopcard-forge.zip`（Skill 包）：在 WorkBuddy 技能管理入口导入该 ZIP，或把解压出的 `hetun-shopcard-forge` 文件夹（根含 `SKILL.md`）放到 WorkBuddy 的技能目录下，保持文件夹名为 `hetun-shopcard-forge`。加载后 `${CODEBUDDY_SKILL_DIR}` 即指向该技能根目录，提示词里统一调用 `python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" <子命令>`。
- `hetun-shopcard-maker.zip`（单人专家包）：在 WorkBuddy 专家/插件管理入口导入该 ZIP，或用本机 WorkBuddy 注册流程注册解压后的 `hetun-shopcard-maker` 目录。包内已自带完整技能与 Python 源码；Python >= 3.10 和 Pillow 需在本机另行安装。
- `hetun-shopcard-team.zip`（4 人专家团包）：同样导入 ZIP 或注册解压目录。每个专家包都是自包含的，因此只向最终用户分发某一个专家 ZIP 也能离线运行其中的 Skill；若面向特定场景做单包交付，按需选择对应 ZIP 即可。上架时按上文「发布分类推荐表」分别选择市场展示分类与服务类目（两个专家包 `categoryId` 都选 `07-SalesCommerce`）。

## `package_validator` 用法与检查项清单

CLI（在仓库根目录运行，`python -m tools.package_validator` 调用 `tools.package_validator.api:main` 的 `main(argv)`，`argparse` 均 `allow_abbrev=False`）：

```bash
python -m tools.package_validator skill --path DIR [--zip ZIP]
python -m tools.package_validator expert --path DIR [--zip ZIP]
python -m tools.package_validator zip --zip ZIP --source DIR
python -m tools.package_validator build --repo-root DIR --out-dir DIR [--codebuddy-compat]
python -m tools.package_validator.avatars   # 重新确定性生成 6 张头像 PNG
```

- **成功**：stdout 输出 canonical JSON（`report.to_dict()`，build 子命令输出 `BuildResult.to_dict()`），返回退出码 `0`。
- **普通校验不通过**：先把完整 findings JSON 打印到 stdout，然后返回退出码 **6**（`EXIT_PACKAGE_VALIDATION`），绝不抛异常吞掉详情。内部 `ForgeError`（例如 API 参数类型本身传错、仓库缺少必需构建源目录）会被捕获并把错误 JSON 打到 stderr，返回 `err.exit_code`。
- **冻结公开接口**（`tools/package_validator/api.py` 的 dataclass 字段与签名不改）：`validate_skill(skill_dir, *, zip_path=None)`、`validate_expert(expert_dir, *, zip_path=None)`、`validate_zip(zip_path, *, source_dir)`、`build_packages(repo_root, output_dir, *, codebuddy_compat=False)`、`main(argv=None)`；数据结构 `ValidationFinding(code, message, path="", severity="error")`、`ValidationReport`（自动区分 `errors`/`warnings`，`valid == (len(errors) == 0)`，warning 不影响 `valid`）、`BuiltPackage`（含 `zip_rel_path`、zip 文件 `sha256`、`size_bytes`、`valid`）、`BuildResult`（`output_dir_name = Path(output_dir).name`，`ok == (bool(packages) and all(p.valid for p in packages))`）。所有 finding 的 `path` 都是包内相对 POSIX 路径，`target` 是包名或 ZIP 文件名 stem，绝不出现本机绝对路径。

**检查项清单**：
1. **严格 frontmatter 子集解析器**（`frontmatter.py`）：第 1 行精确 `---`、闭合 `---`、无 BOM/CR/Tab、frontmatter 内无空行；`key: value` 冒号后恰好 1 空格且值非空不以空格开头；2/4 空格缩进的一至两层 map；`  - "..."` 块字符串列表；行内 JSON 字符串列表；`true`/`false`、整数；双引号字符串严格走 `json.loads`；未加引号字符串禁止含 `:`、`#` 或前导特殊字符；禁块标量 `|`/`>`；重复 key 报错。解析失败给出明确行号、列号与键名（不回显原始文件内容或绝对路径），普通校验转成 finding 不抛未捕获异常。
2. **`validate_skill`**：`SKILL.md` 存在于包根、目录名为 `hetun-` kebab-case 且等于 `name`、`description` 非空无 `<`/`>`、`version` 必填且为 semver、`license == "MIT"`、`author == "hetun925"`、`examples` 必填且为长度 <=3 的不重复非空字符串列表、`scripts/run_forge.py` 存在；目录模式下若存在 `src/` 则检查 `src/cli.py` 存在（纯源码模式不强求内嵌 `src/`）；包内文本 UTF-8 无 BOM、无 CR、无邮箱正则命中、无个人绝对路径正则命中；无禁项垃圾文件。传入 `zip_path` 时额外合并 `validate_zip(zip_path, source_dir=skill_dir)` 结果。
3. **`validate_expert`**（输入视为组装后完整包）：`.workbuddy-plugin/plugin.json` 存在且为合法 JSON dict；`name == plugin` 且 `hetun-` kebab-case、`version` semver、`description` 非空英文 ASCII 一句话、`author == {"name": "hetun925"}` 且 JSON 全树无邮箱、`license == "MIT"`、`homepage` 正确、`categoryId` 属于官方 12 个 ID（本项目用 `07-SalesCommerce`）、`expertType` 为 `agent`/`team`、`agentName` 非裸 `team-lead`；`displayDescription.zh` 40–50 字且含中文（`DISPLAY_DESCRIPTION_LENGTH` 等）、`en` 非空；3 个 `{en, zh}` tags 且 zh 唯一；3 个 `{en, zh}` quickPrompts 且 `defaultInitPrompt == quickPrompts[0]`；Team `profession == displayName`；`skills` 声明正确且包内 `skills/hetun-shopcard-forge/SKILL.md` 真实存在（未组装源码目录因此报 `EXPERT_SKILL_MISSING`）。
4. **头像规则**：相对路径在 `avatars/*.png` 内、无 `..` 等逃逸；文件存在、Pillow 能打开解码、`img.format == "PNG"`、尺寸严格 `(512, 512)`、文件字节数 `<= 512000`；Team 的顶层头像加 4 个成员头像共 5 个路径互不重复。
5. **Team 双对齐与 Agent MD**：`members` 恰好 1 个 `role == "lead"`；`settings.json` 严格等于 `{"agent": "<agentName>"}` 且满足 `settings["agent"] == teamInfo["leadAgent"] == plugin["agentName"] == lead member id`；`lead.id not in teamInfo.memberAgents`；`Counter(teamInfo.memberAgents) == Counter(m["id"] for m in members if m["role"] == "member")`（无遗漏、无多余、无重复，并单独检查重复 ID 与 `memberAgents` 重复）；`{members[].id} == {agents/*.md 文件名 stem} == {plugin["agents"] 规范化 ./agents/<id>.md stem}`；`members[].displayName`/`profession` 与对应 MD frontmatter 一致；`maxTurns` 符合 80（solo）/160（lead）/50（member）。每个 MD 的 `name` 等于文件名 stem、`description` 非空、含 `{en, zh}` map，且**没有 `tools` 键或 `tools:` 行**。
6. **四向命名一致（统一 code `NAME_4WAY_MISMATCH`）**：目录级 `Path(expert_dir).name`（传 `zip_path` 时也含 `Path(zip_path).stem`）== `plugin["name"]` == `plugin["plugin"]`；主 Agent 链 `plugin["agentName"]` == 对应 `agents/<agentName>.md` stem == 该 MD frontmatter `name` == 第 4 锚点（team 取 `settings.json["agent"]`，solo 取 `plugin["agents"]` 对应声明 stem）；成员链 `members[].id` == 成员 MD stem == MD frontmatter `name` == `teamInfo` 对应引用（lead 对 `leadAgent`，member 在 `memberAgents` 内）。
7. **协作提示词静态检查与镜像兼容**：主理人 MD 含 `TeamCreate`、`Agent`、`subagent_type`、`SendMessage` 及全部成员 ID；各非 lead 成员 MD 含 `SendMessage`。包内若存在 `.codebuddy-plugin/plugin.json`，校验其解析后 JSON 与 `.workbuddy-plugin/plugin.json` **完全相等**（不一致报 `CODEBUDDY_PLUGIN_MISMATCH`）；不存在 `.codebuddy-plugin` 时完全正常。
8. **确定性 ZIP 与文件集/逐字节校验（`validate_zip`）**：ZIP 不存在报 `ZIP_NOT_FOUND`、源目录不存在报 `SOURCE_NOT_FOUND`（均返回 `valid=False` 不抛异常）；`BadZipFile` 捕获为 `ZIP_INVALID`。`infolist()` 检查无重复文件名、不以 `/` 开头、不含 `\`、不含 `:`、无 `..`/`.` 段、不含目录 entry；所有 entry 顶层目录统一为 `<source_dir.name>/`。ZIP 相对文件集合与打包器过滤后的 `source_dir` 文件集合**完全相等**（不等报 `ZIP_FILE_SET_MISMATCH`）。过滤规则排除 `.git`、`__pycache__`、`*.pyc`、`.DS_Store`、`Thumbs.db`、`.gitkeep`、`.pytest_cache`、`*.tmp`、`.workbuddy-build`，**显式放行 `.workbuddy-plugin`**（以及显式镜像的 `.codebuddy-plugin`）。
9. **CRC 与逐字节双重核对**：对每个非目录 entry 调 `zf.read(info)`，捕获 `BadZipFile`、`RuntimeError`、`EOFError`、`OSError`（以及 `zlib.error`、`ValueError`）记为 `ZIP_CRC_MISMATCH` finding 并继续，不崩溃；成功读出 bytes 后再显式检查 `len(data) == info.file_size`、`(zlib.crc32(data) & 0xffffffff) == info.CRC`，并与 `(source_dir / rel).read_bytes()` **逐字节比较**（不同报 `ZIP_BYTES_DIFFER`）；文本后缀（`.py`、`.json`、`.md`、`.yml`、`.yaml`、`.txt`、`.html`、`.css`、`.js`、`.toml`）检查不含 `b"\r"`。因此“压缩数据区被篡改导致 CRC 失败”和“重新打包合法 CRC 但内容改了一个字节”两类破坏都会被独立抓到。
10. **确定性 ZIP 格式与 staging 清理**：`arcname = f"{staged_dir.name}/{rel_posix}"` 并排序，每个 entry 使用 `zipfile.ZipInfo(arcname, date_time=(1980,1,1,0,0,0))`、`create_system=3`、`external_attr=(0o100644 << 16)`、`compress_type=zipfile.ZIP_DEFLATED`，以 `compresslevel=9` 写入 `io.BytesIO`，再用 `atomic_write_bytes` 原子落盘为 `output_dir / f"{包名}.zip"`。同输入两次构建 SHA-256 完全相同。`build_packages` 在 `tempfile.TemporaryDirectory()` 里组装 staging 并自动清理，不在 `output_dir` 留下 staging 子目录或临时垃圾（也不删除用户放在 `output_dir` 里的无关文件），依次跑目录校验与带 `zip_path` 的完整校验，汇总 `BuiltPackage.valid` 与 `reports` 构造 `BuildResult`。
