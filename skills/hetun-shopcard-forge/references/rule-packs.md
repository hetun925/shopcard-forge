# 平台规则包与热插拔说明（RulePack）

规则包是纯 JSON 数据，对应契约 `RulePack`（`rule_pack.schema.json`），用于标题字数/字节上限、极限词与敏感词扫描、关键词策略、安全区比例和画布尺寸。所有阈值是工程侧保守启发式配置，不是抓取的私有平台官方文档；各包 `source_note` 中也明确说明了这一点。

## 1. 6 个内置平台与别名

内置 `platform_id`（`BUILTIN_PLATFORMS` 顺序）：
1. `generic`：通用中文电商规则（别名：`generic`、`通用`、`default`）。
2. `pinduoduo`：拼多多（别名：`pinduoduo`、`pdd`、`拼多多`）。
3. `taobao_tmall`：淘宝/天猫（别名：`taobao_tmall`、`taobao`、`tmall`、`淘宝`、`天猫`、`淘宝/天猫`、`淘宝天猫`）。
4. `douyin_shop`：抖音小店（别名：`douyin_shop`、`douyin`、`抖店`、`抖音`、`抖音小店`）。
5. `xiaohongshu`：小红书（别名：`xiaohongshu`、`xhs`、`小红书`）。
6. `shopify_amazon_en`：英文站（Shopify / Amazon 英文通用启发式；别名：`shopify_amazon_en`、`shopify`、`amazon`、`英文站`、`shopify/amazon`）。

别名规范化（`normalize_platform`）：忽略大小写并去除首尾空白后匹配上述别名；非法类型、空串、`..`、包含 `/` 或 `\` 的输入一律报 `UNKNOWN_PLATFORM`（退出码 2），绝不把路径穿越当成平台名。

注意：`demo` 子命令只接受上述内置平台（`demo` 没有 `--rules-dir` flag，内部调用 `load_rule_pack(platform_id)` 加载内置包）；`render` 和 `check` 支持 `--platform` 与 `--rules-dir DIR` 一起使用。

## 2. 自定义规则包热插拔

自定义平台 slug 规则：`^[a-z][a-z0-9_]{0,31}$`（小写字母开头，仅小写字母、数字、下划线，最长 32 字符；**slug 可含下划线**）。

步骤：
1. 编写合法 `RulePack` JSON，其中 `platform_id` 字段必须与文件名 stem 完全一致。例如文件名为 `my_shop_custom.json`，则 JSON 内 `"platform_id": "my_shop_custom"`。
2. 把该文件放到自定义目录 `<rules_dir>/my_shop_custom.json`。
3. 在 `render` 或 `check` 中传入：

   ```bash
   python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" render --input product.json --platform my_shop_custom --rules-dir ./my_rules --out-dir out/render
   python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" check --input product.json --platform my_shop_custom --rules-dir ./my_rules --out-dir out/render
   ```

加载与覆盖语义（`load_rule_pack`）：
- 请求内置别名时先归一化为内置 `platform_id`；请求自定义 slug 时要求 `<pack_dir>/<slug>.json` 存在，否则报 `UNKNOWN_PLATFORM`（退出码 2）。
- 候选外部文件路径为 `<pack_dir>/<platform_id>.json`：若 `--rules-dir` 提供且该文件存在则加载它；不存在则回退内置 `<src/rules/packs>/<platform_id>.json`（仅对内置 platform_id 有内置回退）。
- 外部 JSON 的 `platform_id` 必须与请求解析后的 `platform_id` 相等，否则报 `RULE_PACK_INVALID`（退出码 3）。
- 每个规则包内 `banned_terms` 的 `term` 不得重复；同一包内重复 `term` 报 `RULE_PACK_INVALID`（退出码 3）。
- 若 API 层传入 `overrides` 字典：字典递归深合并，列表和标量整体替换，合并后重新按 `RulePack.from_dict(..., validate=True)` 校验，失败包装为 `RULE_PACK_INVALID`；`platform_id` 强制保持请求的平台 ID。（CLI 只暴露 `--rules-dir`，没有 overrides flag。）

仓库根目录提供可直接使用的示例 `examples/custom_rule_pack.example.json`（`platform_id` 为 `my_shop_custom`，`pack_id` 为无下划线的 kebab-case `my-shop-custom-example`）。使用时把它复制或重命名为 `<rules_dir>/my_shop_custom.json`，不要直接把 `custom_rule_pack.example.json` 原文件名塞进规则目录后期待按 `my_shop_custom` 找到。

## 3. RulePack JSON 结构

顶层必填字段（`additionalProperties: false`，不能写未知字段）：
- `schema_version`：`"1.0.0"`（可选输入默认，但建议显式写 `"1.0.0"`）。
- `platform_id`：匹配 `^[a-z][a-z0-9_]{0,31}$`。
- `pack_id`：匹配 `^[a-z0-9][a-z0-9-]{1,63}$`（**kebab-case，不能含下划线**，与 `platform_id` 的下划线规则不同）。
- `version`：语义化版本 `x.y.z`（如 `"0.1.0"`）。
- `display_name_zh`（1..60 字符）、`display_name_en`（1..120 字符）。
- `language`：`"zh-CN"` 或 `"en-US"`。
- `source_note`：非空说明字符串（1..500 字符），写明工程启发式来源性质。
- `title_limits`：
  - `min_chars`（0..1000，必填）、`max_chars`（1..2000，必填，且 `min_chars <= max_chars`）。
  - `max_bytes`：正整数或 `null`（建议显式设置，如 UTF-8 保守字节上限，以实际触发字节检查）。
  - `byte_encoding`：`"utf-8"` 或 `"gbk"`。
  - `count_mode`：`"codepoint"`（Unicode 码点计数）或 `"utf16_unit"`（UTF-16 code unit 计数）。
- `safe_area_1x1`、`safe_area_3x4`：各含 `top`、`right`、`bottom`、`left` 四个比例（各在 `0.0..0.45` 之间，且 `top+bottom < 0.9`、`left+right < 0.9`）。像素矩形用 round-half-up 计算边距，再由 `width - left_px - right_px` 得出内宽，保证内区不越界。装饰背景可以满版出血，关键文字与色卡标签的 `ink_box` 必须落在安全区内。
- `canvas_presets`：恰好 2 项，分别对应 `"1:1"`（如 `1080x1080`，宽必须等于高）和 `"3:4"`（如 `1080x1440`，严格 `width*4 == height*3`），宽高范围 `64..8192`。
- 可选 `layout_policy`：`max_title_lines`（1..8，默认 2）、`min_body_contrast`（默认 4.5）、`min_large_contrast`（默认 3.0）、`max_badges`（0..8，默认 3）。
- 可选 `keyword_policy`：`min_coverage_ratio`（0..1，默认 0.6）、`max_repeat_count`（默认 2）、`max_density_ratio`（0.001..1，默认 0.2）。
- 可选 `banned_terms`：列表，每项：
  - `term`（1..80 字符，首尾无空白）、`category`（必填，`extreme` / `efficacy` / `inducement` / `diversion` / `platform`）。
  - `severity`：`high` / `medium` / `low`（默认 `medium`）。
  - `match_mode`：`substring`（默认）或 `word_boundary`（英文单词建议默认 `word_boundary`）。
  - `replacements`：最多 8 个非空字符串，替换词不得等于原 `term`。
  - `note`：说明（0..200 字符）。

## 4. 内容安全与计分要点

- 高危/中危扣分对应 `BANNED_TERM_HIGH`（扣 15，error）、`BANNED_TERM_MEDIUM`（扣 8）、`BANNED_TERM_LOW`（扣 4），违禁类扣分上限 60；标题长度/字节/字数锁问题各扣 20（title 类上限 40）；关键词问题扣 6–8（上限 24）；文字溢出扣 10（上限 30）、对比度不足扣 10（上限 30）、安全区越界扣 8（上限 24）。总分 `max(0, 100 - 各类封顶扣分之和)`。等级：`>=90 A`、`>=80 B`、`>=70 C`、`>=60 D`、其余 `F`。
- **替换词安全不变量**：任何一个 high/medium 违禁词单独扫描都不能命中某条 `replacements` 替换词本身（避免按下葫芦浮起瓢）。设计自定义词库时务必逐条自检。
- 避免裸的单字泛词（如单独 `"最"`、`"一"`）造成大量误伤（例如误中“最近”“一次”）；优先使用短语级词条。
- 大字判定遵循 WCAG：常规字 >= 24 CSS px 或粗体 >= 18.66 CSS px（乘以 `scale`），对比度阈值分别为 3.0 和 4.5。
