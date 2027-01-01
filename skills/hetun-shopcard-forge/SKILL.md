---
name: "hetun-shopcard-forge"
description: "电商主图、1:1 与 3:4 套图、色卡矩阵、SKU 参数对比、平台极限词合规体检、等长标题改写与离线审图页的本地离线制作技能。"
version: "0.1.0"
license: "MIT"
author: "hetun925"
examples:
  - "帮我做一套 21 色随行杯主图、色卡矩阵和 SKU 对比图，并做一次极限词合规体检。"
  - "Create 1:1 and 3:4 product main images from my SKU specs and check the title for banned claims."
  - "保持原标题字数不变，替换标题里的极限词并重新生成离线审图页。"
---

# hetun-shopcard-forge：离线电商主图与合规审图

本技能在本地用 Python + Pillow 生成确定性的电商主图、色卡矩阵、SKU 对比图、合规报告和单文件离线审图页。**不调用任何云端生图 API，不联网上传商品资料。**

## 1. 什么时候触发 / 什么时候不触发

触发场景：
- 电商商品主图、卖点主图、1:1（如 1080x1080）与 3:4（如 1080x1440）比例套图。
- 多色商品色卡矩阵（编号、颜色名、hex 色值）、多 SKU 规格参数对比图。
- 标题/卖点极限词、功效词、诱导词、导流词合规体检；标题字数/字节上限检查；关键词覆盖与堆砌检查。
- 标题字数锁（`--original-title` 或 `--lock-title-length`）下的等长替换建议。
- 文字溢出（`TEXT_OVERFLOW`）、对比度不足（`CONTRAST_BELOW_WCAG`）、安全区越界（`SAFE_AREA_INTRUSION`）检查与可视化审图。
- 生成无需联网、可直接双击打开的单文件 `preview.html` 离线审图页。

不触发边界：
- 真人实拍图精修、人像抠图换背景、照片级 AI 绘图或云端文生图（本工具是确定性几何/排版卡片生成器，不是扩散模型）。
- 视频剪辑、3D 建模渲染、平台后台自动上架、店铺运营投放操作。
- 伪造平台官方审核结论：本工具给出的是基于本地规则包的工程合规预检，不替代平台最终审核。

## 2. 运行前提

- Python >= 3.10，已安装 Pillow >= 9.1（本地 Pillow，无云端依赖）。
- 无需 `pip install` 本仓库；脚本会自动定位内嵌或仓库根目录下的 `src/cli.py`。
- 中文渲染建议系统装有中文字体（如 Noto Sans CJK SC / 思源黑体 / 微软雅黑），或用 `--font PATH` 指定字体文件。

## 3. 标准调用方式

在 WorkBuddy 中，`${CODEBUDDY_SKILL_DIR}` 指向本技能根目录（含 `SKILL.md` 与 `scripts/run_forge.py` 的目录）：

```bash
python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" demo --out-dir out/demo
```

如果已知技能根目录绝对路径，也可跨平台直接传脚本路径（任意当前工作目录均可运行）：

```bash
python "<skill_root>/scripts/run_forge.py" <子命令> [flags...]
```

只有 4 个子命令：`demo`、`render`、`check`、`preview`。全局另有 `--help` 与 `--version`。**不要编造其他子命令或 flag**，完整参数表见 `references/cli-contract.md`。

## 4. 完整 SOP（标准作业流程）

1. **一次收齐输入**（用户没给齐时集中追问关键项；用户只想先看效果时用 `demo` 合成演示）：
   - 商品标题 `title`、副标题 `subtitle`、卖点列表 `selling_points`（最多 6 条）、核心关键词 `keywords`。
   - 颜色列表：每项含编号 `code`、名称 `name`、色值 `hex_color`（`#RRGGBB`），可附 `note`。
   - SKU 规格：每个 SKU 的 `sku_id`、`label`、规格参数 `attributes`（`key`/`value` 列表）及表头列 `spec_columns`；可选 `price_text`、`badge`。
   - 目标平台：内置 6 个 `generic`、`pinduoduo`、`taobao_tmall`、`douyin_shop`、`xiaohongshu`、`shopify_amazon_en`（支持常见别名），或自定义平台 slug 搭配 `--rules-dir DIR` 热插拔规则包（详见 `references/rule-packs.md`）。
   - 画幅与图种：比例 `--ratios`（`1:1`、`3:4` 或 `1:1,3:4`）与图种 `--kinds`（`selling_point`、`color_matrix`、`sku_compare`、`geometric_demo` 的逗号组合）。注意 `color_matrix` 至少需要 1 个颜色，`sku_compare` 至少需要 1 个 SKU。
2. **写符合 `ProductSpec` 的输入 JSON**：UTF-8 编码，字段严格遵循契约（未知字段会被拒绝；`schema_version` 为 `"1.0.0"`；可选字段有默认值）。字段说明与示例见 `references/workflow.md` 和仓库 `examples/`。
3. **执行渲染 `render`**（零配置体验可直接 `demo`）：

   ```bash
   python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" render --input product.json --out-dir out/render --platform generic --ratios 1:1,3:4 --kinds selling_point,color_matrix,sku_compare,geometric_demo
   ```

4. **执行合规体检 `check`**：
   - 单标题快速检查（stdout 直接输出完整 `report.json` 对应的报告 JSON 本体）：

     ```bash
     python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" check --title "待检查标题" --platform generic
     ```

   - 关联渲染清单做视觉+文案联合体检并落盘报告（写入 `report.json` 和 `report.md` 到 `--out-dir`）：

     ```bash
     python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" check --input product.json --manifest out/render/manifest.json --platform generic --out-dir out/render --format both
     ```

   - **字数锁与等长替换**：需要保持标题长度不变时加 `--original-title "<原标题>"`（按平台计数模式推导锁定长度）或 `--lock-title-length N`（两者互斥）。只有与命中词 `comparable_count` 相等且内容不同的候选替换词才会写入 `suggested_title`；因长度锁无法替换的词保持原样并通过报告 `issues` 提示，**绝不能把未替换说成已替换**。报告分数始终按用户原始输入计算，不会偷偷用 `suggested_title` 刷分。
5. **生成离线审图页 `preview`**：

   ```bash
   python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" preview --manifest out/render/manifest.json --report out/render/report.json --out out/render/preview.html
   ```

   `--report` 与 `--out` 可省略：默认自动探测 `manifest.json` 同目录的 `report.json`，默认输出到同目录 `preview.html`。
6. **读取真实产物并向用户交付**：
   - 读取 stdout 的 JSON（`render`/`demo`/`preview` 摘要，或无 `--out-dir` 的 `check` 报告本体/摘要）以及磁盘上的 `manifest.json`、`report.json`。
   - 核对 `manifest.json` 的 `artifacts[].png_rel_path`、`svg_rel_path`、`text_boxes` 和 `warnings`，确认文件真实存在后再给链接。
   - 向用户展示真实生成的 PNG、SVG（未加 `--no-svg` 时）、`preview.html`、`report.md` / `report.json` 的可点击文件链接，并如实汇报 `score`、`grade`、`passed`、门禁结果 `gate_passed` 和全部 `warnings`（特别是 `FONT_FALLBACK_ASCII`）。
   - 详细排错与字段含义按需查阅 `references/workflow.md`。

## 5. 铁律（诚实与质量红线）

- **退出码 70 / `NOT_IMPLEMENTED` 绝不能声称出图成功**：当前阶段部分领域模块可能仍在 feature 分支实现中；遇到退出码 70 或 stderr 中 `code == "NOT_IMPLEMENTED"`，明确告诉用户“该模块尚未实现、未产出图片”，附上原始错误码，绝不伪造文件链接或截图。
- **退出码 5 不是程序崩溃**：表示合规门禁未过（`score < --fail-under` 或 `--forbid-banned` 命中违禁词），但报告和正常 JSON 已生成。读取报告给出具体修改建议（含 `suggested_title` 和 `issues[].suggestions`），不要说“任务失败、什么都没生成”。
- **退出码非 0 一律先查 stderr 单行 JSON 的 `error.code` / `error.message` / `error.hint`**：如字体缺失（退出码 4，`FONT_NOT_FOUND` / `FONT_GLYPH_MISSING`）、输入文件或 schema 错误（退出码 3 / 2）等，按 `hint` 修正后重试，不盲目编造结果。
- **不得隐瞒视觉或字体问题**：文字溢出 `TEXT_OVERFLOW`、`fit_status == "overflow"` 或 `overflow_px > 0`、对比度未达标 `CONTRAST_BELOW_WCAG` / `wcag_pass == false`、安全区越界 `SAFE_AREA_INTRUSION` / `within_safe_area == false` 都必须如实说明位置与修复建议。出现 `FONT_FALLBACK_ASCII` 时必须告知用户“缺少覆盖中文字形的字体，已降级为确定性 ASCII 标签渲染”，并建议安装 CJK 字体或传 `--font`（或说明 `--strict-fonts` 会直接报错退出 4 而不会降级）。
- **不用分数冒充全部结论**：`score` 是扣分制预检分数，`passed` 只表示 `score >= pass_threshold`；即使 `score` 达标，仍需检查 `issues` 中的溢出、对比度和违禁词明细。

## 6. 按需加载的参考文档

- `references/cli-contract.md`：`demo`、`render`、`check`、`preview` 全部 flag、默认值、互斥组、退出码与 stdout 结构。
- `references/rule-packs.md`：6 个内置平台与别名、自定义 `--rules-dir` 热插拔规则包格式、字数/字节计数模式与安全区规则。
- `references/workflow.md`：`ProductSpec` 输入 JSON 字段约束、`manifest.json` / `report.json` 结构与端到端排错清单。
