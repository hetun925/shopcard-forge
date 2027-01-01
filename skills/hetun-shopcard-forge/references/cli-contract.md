# CLI 契约速查（与 `src/contracts/cli_spec.py` 一致）

本文件逐项对应冻结的 `CLI_SPEC` 与 `src/cli.py`、`src/pipeline.py` 行为。程序名为 `shopcard-forge`，版本 `0.1.0`。全局参数只有 `--help` 与 `--version`；子命令只有 `demo`、`render`、`check`、`preview` 四个。所有解析器均 `allow_abbrev=False`（不允许缩写 flag），子命令必填。布尔 flag 均为 `store_true`（写上即为 true，不接值）。

通用数值约束（`src/pipeline.py` `_validate_common` 与 `determinism.py`）：
- `--seed`：整数，范围 `[0, 2**63 - 1]`（默认 42），越界报 `INVALID_SEED`（退出码 2）。
- `--scale`：浮点数，范围 `[0.25, 2.0]`（默认 `1.0`），越界报 `INVALID_ARGUMENT`（退出码 2）。
- `--color-count`：整数，范围 `1..64`（默认 21）。
- `--pass-threshold`、`--fail-under`：整数，范围 `0..100`。
- `--lock-title-length`：整数，范围 `0..2000`。

## 1. `demo`：零配置合成演示

作用：用纯合成商品数据（默认 21 色、纯几何主视觉）生成套图、合规报告和离线审图页，不需要 `--input`。默认包含演示极限词（中文默认 `顶级`，英文站英文 locale 默认 `best `），所以默认输出会展示风险检测与等长替换；加 `--clean-demo` 则使用干净标题。

| Flag | 类型 / 取值 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `--out-dir` | PATH | 否 | `out/demo` | 输出目录 |
| `--platform` | str | 否 | `generic` | 内置平台 ID 或别名（`demo` 不支持 `--rules-dir`） |
| `--seed` | int | 否 | `42` | 确定性种子 |
| `--scale` | float | 否 | `1.0` | 画布缩放比例（0.25..2.0） |
| `--color-count` | int | 否 | `21` | 合成色卡数量（1..64） |
| `--locale` | `zh-CN` 或 `en-US` | 否 | `None`（按规则包语言自动选择） | 合成文案语言 |
| `--font` | PATH | 否 | `None` | 显式字体文件路径 |
| `--strict-fonts` | flag | 否 | `False` | 缺字形时直接报错退出 4，不降级为 ASCII |
| `--clean-demo` | flag | 否 | `False` | 不注入演示极限词 |
| `--no-svg` | flag | 否 | `False` | 不输出 SVG，只输出 PNG |
| `--fail-under` | N (int) | 否 | `None` | `score < N` 时触发合规门禁（退出码 5） |
| `--forbid-banned` | flag | 否 | `False` | 存在 `category == "banned"` 问题时触发门禁（退出码 5） |

产物与 stdout：
- 写出 `manifest.json`、`input/product.synthetic.json`、`report.json`、`report.md`、`preview.html`、`images/<artifact_id>.png`（未加 `--no-svg` 时还有对应 `.svg`）。
- stdout 为 canonical JSON 摘要：`ok`、`command: "demo"`、`platform`、`score`、`grade`、`passed`、`gate_passed`、`artifact_count`、`warnings`、`files`（含 `product`、`manifest`、`reports`、`preview_html`、`images` 相对路径）。
- 注意：`passed` 表示 `score >= 80`；默认带演示风险时可能 `passed == false`，但只要没触发 `--fail-under` / `--forbid-banned` 门禁，退出码仍为 `0`，`gate_passed` 为 `true`。

## 2. `render`：按 `ProductSpec` JSON 渲染套图

| Flag | 类型 / 取值 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `--input` | PATH | **是** | 无 | `ProductSpec` JSON 路径（`asset_root` 取该 JSON 所在目录） |
| `--out-dir` | PATH | 否 | `out/render` | 输出目录 |
| `--platform` | str | 否 | `generic` | 平台 ID / 别名 / 自定义 slug（配合 `--rules-dir`） |
| `--rules-dir` | DIR | 否 | `None` | 自定义规则包目录，查找 `<DIR>/<platform_id>.json` |
| `--ratios` | CSV | 否 | `"1:1,3:4"` | 比例子集（`1:1`、`3:4`），空 CSV 报 `INVALID_ARGUMENT` |
| `--kinds` | CSV | 否 | `"selling_point,color_matrix,sku_compare,geometric_demo"` | 图种子集（四个合法 kind） |
| `--seed` | int | 否 | `42` | 随机种子（局部 SHA-256 派生，结果确定） |
| `--scale` | float | 否 | `1.0` | 画布缩放（0.25..2.0） |
| `--font` | PATH | 否 | `None` | 显式字体路径（不存在/不可加载必报 `FONT_NOT_FOUND`，退出码 4） |
| `--strict-fonts` | flag | 否 | `False` | 缺 CJK 字形时报 `FONT_GLYPH_MISSING`（退出码 4） |
| `--no-svg` | flag | 否 | `False` | 只输出 PNG |

产物与 stdout：
- 写出 `manifest.json` 与 `images/<artifact_id>.png`（以及可选 `.svg`），**不会**自动写 `report.json` 或 `preview.html`；需继续调用 `check` 与 `preview`。
- `color_matrix` 要求 `product.colors` 非空，`sku_compare` 要求 `product.skus` 非空，否则报 `INVALID_ARGUMENT`（退出码 2），不会输出空白占位图。
- stdout 为摘要 JSON：`ok`、`command: "render"`、`platform`、`seed`、`artifact_count`、`warnings`、`files`（`manifest` 与 `images` 相对路径列表）。

## 3. `check`：标题/关键词/视觉合规体检

互斥组（由 argparse 强制，违反时退出码 2，`INVALID_ARGUMENT`）：
- **必填互斥组 `title_source`**：`--title TEXT` 与 `--input PATH` **二选一且必给其一**。`--input` 从 `ProductSpec` JSON 读取 `title`（并默认带出其 `selling_points`、`subtitle`、`keywords`）；`--title` 只检查给定标题（不自动带商品卖点/副标题，除非另加参数——`check` 没有单独 subtitle/points flag，所以检查商品完整文案优先用 `--input`）。
- **可选互斥组 `length_lock`**：`--original-title TEXT` 与 `--lock-title-length N` 互斥，最多给一个。都不给时不启用长度锁（`lock_length=None`）。

| Flag | 类型 / 取值 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `--title` | TEXT | 组内二选一 | `None` | 直接检查标题文本（与 `--input` 互斥） |
| `--input` | PATH | 组内二选一 | `None` | `ProductSpec` JSON 路径（与 `--title` 互斥） |
| `--platform` | str | 否 | `generic` | 平台 ID / 别名 / 自定义 slug |
| `--rules-dir` | DIR | 否 | `None` | 自定义规则包目录 |
| `--original-title` | TEXT | 否（互斥组） | `None` | 以该原标题的可比长度推导 `lock_length` |
| `--lock-title-length` | N (int) | 否（互斥组） | `None` | 直接指定锁定可比长度 N（0..2000） |
| `--keywords` | CSV | 否 | `None`（`--input` 时取商品 keywords，否则空） | 逗号分隔关键词列表（非空 CSV 解析后不能为空） |
| `--manifest` | PATH | 否 | `None` | `manifest.json` 路径，传入后追加 `TEXT_OVERFLOW`、`CONTRAST_BELOW_WCAG`、`SAFE_AREA_INTRUSION` 检查并合并 manifest `warnings` |
| `--pass-threshold` | int | 否 | `80` | `report.passed = (score >= pass_threshold)`（0..100） |
| `--fail-under` | N (int) | 否 | `None` | `score < N` 时 `gate_passed=false`（退出码 5） |
| `--forbid-banned` | flag | 否 | `False` | 有 `banned` 类 issue 时 `gate_passed=false`（退出码 5） |
| `--out-dir` | DIR | 否 | `None` | 设置后把报告写入该目录；不设置则报告直接打 stdout |
| `--format` | `json` / `markdown` / `both` | 否 | `None`（有 `--out-dir` 时视为 `both`，无 `--out-dir` 时视为 `json`） | 报告格式 |

**stdout 精确行为（重点）**：
1. **不传 `--out-dir`**：
   - 不写报告文件到磁盘。`--format markdown` 时 stdout 是 Markdown 报告正文（LF、结尾换行）；其余情况（`--format json`、`--format both` 或省略 `--format`）stdout 是 **`ComplianceReport.to_dict()` 的报告 JSON 本体**（canonical JSON，含 `score`、`grade`、`passed`、`title_check`、`keyword_report`、`issues`、`suggested_title`、`warnings` 等），**不是**带 `ok`/`files` 的摘要信封，也没有 `_raw_output` 字段。
2. **传 `--out-dir DIR`**：
   - 通过 `write_reports` 落盘报告：`--format json` 写 `report.json`，`--format markdown` 写 `report.md`，`both`（默认）写 `report.json` 和 `report.md`（固定先 `report.json` 后 `report.md`）。
   - stdout 是摘要 JSON：`ok`、`command: "check"`、`platform`、`score`、`grade`、`passed`、`gate_passed`、`files`（已写相对文件名列表）。
3. **门禁退出码 5**：无论有无 `--out-dir`，只要 `_gate_passed` 为 false，`src/cli.py` 仍照常输出上述 stdout 内容（摘要或报告本体/ Markdown），stderr 不写错误信封，进程退出码为 `5`。

长度锁语义：
- 长度口径由规则包 `title_limits.count_mode` 决定：`codepoint`（Unicode 码点数 `len(text)`）或 `utf16_unit`（UTF-16 code unit 数）。同时还会检查 `byte_encoding`（`utf-8` 或 `gbk`）下的 `max_bytes` 字节上限。
- 替换候选必须满足 `comparable_count` 与命中片段完全相等且 `rep != matched_segment` 才会应用到 `suggested_title`；无等长候选时保持原词不变并在报告中显式提示（底层 `ReplacementResult.skipped_due_to_lock` 记录跳过词）。
- 匹配模式：`substring`（不区分大小写子串）与 `word_boundary`（拉丁词边界，避免 `best` 误伤 `bestow`/`ambient`）。重叠命中按“起点升序、跨度长度降序、规则顺序、词序”贪心选取不重叠区间。

## 4. `preview`：离线单文件审图页

| Flag | 类型 / 取值 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `--manifest` | PATH | **是** | 无 | `manifest.json` 路径（PNG 从该文件所在目录按 `png_rel_path` 安全解析并校验 PNG magic 与 SHA-256） |
| `--out` | PATH | 否 | `None` -> `<manifest所在目录>/preview.html` | 输出 HTML 路径 |
| `--report` | PATH | 否 | `None` -> 若同目录存在 `report.json` 则自动嵌入，否则为无报告空态 | 显式指定不存在的 `--report` 报 `INPUT_NOT_FOUND`（退出码 3） |
| `--title` | TEXT | 否 | `None`（默认页面标题 `shopcard-forge 离线审图台`） | 页面标题 |

stdout 为摘要 JSON：`ok`、`command: "preview"`、`html_rel_path`（输出文件名）、`artifact_count`、`embedded_report`（是否嵌入报告）、`sha256_html`（HTML 文件 SHA-256）。

## 5. 退出码总表

| 退出码 | 含义 / 典型 ErrorCode | stdout / stderr 表现 |
|---|---|---|
| 0 | 成功（包含未设门禁或门禁通过的低分报告） | 正常 stdout；stderr 空 |
| 1 | `INTERNAL_ERROR` 未预期内部错误 | stdout 空；stderr 单行 JSON 错误信封（默认不含 traceback；环境变量 `SHOPCARD_FORGE_DEBUG=1` 时额外打印本地诊断堆栈） |
| 2 | `INVALID_ARGUMENT`、`SCHEMA_VALIDATION_FAILED`、`UNKNOWN_PLATFORM`、`UNKNOWN_ASPECT_RATIO`、`INVALID_COLOR`、`INVALID_SEED`、argparse 参数错误 | stdout 空；stderr 单行紧凑 JSON（`ok: false`，含 `error.code/message/details/hint`） |
| 3 | `INPUT_NOT_FOUND`、`INVALID_PATH`、`IO_READ_FAILED`、`IO_WRITE_FAILED`、`ATOMIC_WRITE_FAILED`、`MANIFEST_INVALID`、`RULE_PACK_INVALID`、`REPORT_SERIALIZATION_FAILED`（另外 `run_forge.py` 找不到内嵌/仓库 `src/cli.py` 时也返回 3） | 同上（`run_forge.py` 引导缺失时为清晰 stderr 文本） |
| 4 | `FONT_NOT_FOUND`、`FONT_GLYPH_MISSING`、`RENDER_FAILED` | stdout 空；stderr 单行 JSON |
| 5 | 合规门禁未过（`--fail-under N` 且 `score < N`，或 `--forbid-banned` 且有 banned 问题） | **正常 stdout 已输出，报告文件已写好**；stderr 空；读报告给修改建议 |
| 6 | `PACKAGE_VALIDATION_FAILED`（`tools.package_validator` 校验不通过时使用） | validator 先把完整 findings canonical JSON 打到 stdout，再返回 6 |
| 70 | `NOT_IMPLEMENTED`（领域模块在对应 feature 分支尚未实现） | stdout 空；stderr 单行 JSON，`error.code == "NOT_IMPLEMENTED"`；**绝不能声称已出图** |

除退出码 5 外，所有非 0 的 CLI 业务错误都遵循“stdout 为空、stderr 单行 JSON 错误信封”。总结摘要里的 `files` 路径均为相对 `out_dir` 的 POSIX 路径，不含本机绝对路径。
