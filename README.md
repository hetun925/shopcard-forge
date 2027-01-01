# shopcard-forge

**[中文说明](./README.zh-CN.md)** | [Repository](https://github.com/hetun925/shopcard-forge)

- **Maintainer**: `hetun925`
- **Repository**: `https://github.com/hetun925/shopcard-forge`
- **License**: MIT (see [LICENSE](LICENSE))
- **Runtime**: Python >= 3.10 + Pillow (`Pillow>=9.1`). Contracts, compliance checker, offline viewer, and repository hygiene checker use only the Python standard library.
- **Positioning**: Deterministic, local/offline e-commerce main image suite, color matrix, SKU comparison, compliance pre-check, and offline review page toolkit. **Zero cloud image-generation API calls**: your product data and images never leave the machine, and no diffusion API is involved (artwork is deterministic geometry and typography rendered locally by Pillow).

> **Current release: [v0.1.1](https://github.com/hetun925/shopcard-forge/releases/tag/v0.1.1).** Rules, rendering, compliance checks, offline previews, and WorkBuddy packaging are implemented and merged into `main`. This patch fixes RAQM layout crashes and Linux CJK font compatibility. The frozen Python metadata, CLI version, and WorkBuddy manifests still report `0.1.0`; identify this patch by the Git tag, not by `--version` alone. `CONTRACT_VERSION` and `schema_version` remain `1.0.0`.

## Copy to your AI for automatic installation

Copy the entire prompt below into Codex, Claude Code, Cursor, or another coding assistant with terminal access. It installs the pinned source release, verifies a local demo, and downloads the three published WorkBuddy ZIPs for manual import. No PyPI publication of `shopcard-forge` is required.

```text
Install and verify shopcard-forge v0.1.1 from https://github.com/hetun925/shopcard-forge. Complete the steps and report actual results.

1. Check the OS, shell, Git, Python >=3.10, pip/venv, and GitHub/PyPI connectivity. Install missing prerequisites with an available package manager where permitted. Use a new installation directory; preserve existing projects. If a step is blocked, report the reason and the exact next command.
2. Obtain the pinned source:
   git clone --branch v0.1.1 --depth 1 https://github.com/hetun925/shopcard-forge.git shopcard-forge-v0.1.1
   cd shopcard-forge-v0.1.1
   git describe --tags --exact-match
   git rev-parse HEAD
   Expect tag v0.1.1. Create a virtual environment with python -m venv .venv, using python3 or py -3 if needed. All following python commands must use that environment's interpreter: .venv/Scripts/python.exe on Windows or .venv/bin/python on macOS/Linux.
3. Install the real rendering dependency and run the source CLI from the repository root:
   python -m pip install "Pillow>=9.1"
   python -m src.cli --version
   python -m src.cli demo --out-dir out/demo
   Do not try pip install shopcard-forge: the project is used from source. This v0.1.1 patch intentionally retains metadata/CLI version 0.1.0.
4. Require exit code 0, stdout JSON with ok=true and artifact_count>0, and nonempty out/demo/manifest.json, report.json, report.md, preview.html, and images containing PNG and SVG files. The default demo deliberately includes a risk term; compliance findings are expected, so passed=false alone is not an installation failure. Report any FONT_FALLBACK_ASCII warning. If Debian/Ubuntu needs Chinese fonts, use sudo apt-get update followed by sudo apt-get install -y fonts-noto-cjk where permitted, then rerun the demo; alternatively use an installed CJK font with --font.
5. Download and keep these original ZIPs in downloads/workbuddy-v0.1.1 for the user to import manually. Verify their SHA-256 values before reporting success:
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-forge.zip
   SHA-256: da2fc3a580d49049463692f1629683a729e6afcc79247d5b7a0424293b050ad9
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-maker.zip
   SHA-256: 1222333fcd9a728685c043726a7a94434a8371ef63c91ad9e188c862ed5366e5
   https://github.com/hetun925/shopcard-forge/releases/download/v0.1.1/hetun-shopcard-team.zip
   SHA-256: f6e6966ec503db9038487595b30e6ff2e551250517a5f09e2b0c92b010cf559e
   Explain that forge is a standalone Skill imported through WorkBuddy skill management, maker is the solo expert 电商主图制作, and team is the four-member 电商主图专家团 imported through expert/plugin management. Each expert already embeds the Skill; importing all three is optional. The ZIPs include Python source, not a Python interpreter or Pillow. Do not automate WorkBuddy UI import.
6. Report the environment and installation directory, Git tag/commit and actual CLI version, commands and exit codes, demo artifacts and warnings, all three ZIP locations/checksums, the manual import steps, and a reusable local demo command. Never claim success for an unfinished step.
```

## Release category recommendations (WorkBuddy publishing)

Market display category (市场展示分类) and service category (服务类目, 一级 → 二级) are separate fields when publishing. Both expert packages use official `categoryId: "07-SalesCommerce"` (`07-SalesCommerce` is in the 12 official category IDs).

| Package | Kind / categoryId | 市场展示分类 (Market display category) | 服务类目 (Service category: 一级 → 二级) |
|---|---|---|---|
| `hetun-shopcard-forge` | Skill | `效率工具 / 电商运营` (alternative: `设计创意 → 电商视觉`) | `电商服务 → 商品主图与视觉制作` |
| `hetun-shopcard-maker` | Solo expert (`expertType: "agent"`, `categoryId: 07-SalesCommerce`) | `销售与电商 / 电商运营工具` | `商务服务 → 电商视觉设计` |
| `hetun-shopcard-team` | 4-member team (`expertType: "team"`, `categoryId: 07-SalesCommerce`) | `销售与电商 / 电商增长与合规` | `商务服务 → 电商全案视觉与合规` |

Consumer-facing names use plain functional wording: solo `电商主图制作` (E-commerce Main Image Maker), team `电商主图专家团` (E-commerce Main Image Studio). Author/maintainer in all packages is `hetun925` (no email key), license `MIT`, homepage `https://github.com/hetun925/shopcard-forge`.

## Core features

- **4 artifact kinds × 2 aspect ratios**: `selling_point`, `color_matrix`, `sku_compare`, `geometric_demo` in `1:1` (default preset 1080x1080) and `3:4` (default preset 1080x1440), exported as clean PNG plus vector SVG unless `--no-svg` is set.
- **Structured product & swatch contracts**: `ProductSpec` with 0..64 swatches (`code`, `name`, `hex_color`), 0..24 SKUs with `AttributeKV` rows, and `spec_columns` for comparison tables. Lossless text wrapping: wrapping/shrinking never drops non-whitespace characters or appends ellipsis truncation.
- **Compliance & scoring**: 6 builtin rule packs (plus aliases and custom `--rules-dir` hot-plug packs); extreme/efficacy/inducement/diversion term scanning (`substring` and `word_boundary`), character/UTF-16-unit and UTF-8/GBK byte limits, keyword coverage/repetition/density, and manifest-linked visual checks (`TEXT_OVERFLOW`, `CONTRAST_BELOW_WCAG`, `SAFE_AREA_INTRUSION`). Score `0..100` with category caps, grades `A/B/C/D/F`, `passed = (score >= pass_threshold)` (default threshold 80).
- **Equal-length title lock**: `--original-title` or `--lock-title-length N` produces deterministic `suggested_title` where replacements must match `comparable_count` of the matched segment, while scoring always evaluates the original input.
- **Deterministic & atomic**: SHA-256-derived local random instances, no wall-clock timestamps, canonical JSON, clean PNG metadata, fixed XML formatting, and temp-file + fsync + `os.replace` atomic writes. Identical inputs produce byte-identical outputs (proven in CI by running `demo` twice).
- **Self-contained offline viewer**: single-file `preview.html` with base64 PNGs, report embedding, safe-area/grid/text-box overlays, `<mark>` issue highlighting, and strict anti-XSS defenses (no network calls).
- **WorkBuddy deliverables**: one standalone Skill (`hetun-shopcard-forge`) and two self-contained expert package forms — solo expert (`hetun-shopcard-maker`) and 4-member expert team (`hetun-shopcard-team`) — plus `tools/package_validator` and deterministic reproducible ZIP builds.

## Zero-install Quick Start

Use Python >= 3.10. Obtain the pinned release below, then run from the repository root. There is nothing to build or `pip install` for `shopcard-forge` itself; only Pillow is needed for image rendering. A virtual environment is recommended; use its Python interpreter for the commands.

```bash
git clone --branch v0.1.1 --depth 1 https://github.com/hetun925/shopcard-forge.git shopcard-forge-v0.1.1
cd shopcard-forge-v0.1.1
python -m pip install "Pillow>=9.1"
python -m src.cli --version
python -m src.cli --help

# Zero-config synthetic demo (21 swatches, default includes a demo risk term to show detection)
python -m src.cli demo --out-dir out/demo

# Clean demo title without the injected risk term
python -m src.cli demo --out-dir out/demo-clean --clean-demo

# Render from an example ProductSpec JSON
python -m src.cli render --input examples/product.zh-CN.json --out-dir out/render --platform generic

# Compliance check with manifest metrics, writing report.json and report.md
python -m src.cli check --input examples/product.zh-CN.json --manifest out/render/manifest.json --out-dir out/render --platform generic

# Offline review HTML (auto-detects sibling report.json when --report is omitted)
python -m src.cli preview --manifest out/render/manifest.json --out out/render/preview.html

# Unit tests and repository hygiene gate
python -m unittest discover -s tests -t . -v
python tools/check_repo_hygiene.py
```

`pyproject.toml` also declares optional installed entry points `shopcard-forge = src.cli:main` and `shopcard-package-validator = tools.package_validator.api:main` for environments that choose to install the package. `src` is a regular Python package: always import with the `src.` prefix (for example `from src.contracts import ProductSpec`), or run `python -m src.cli`.

## Input JSON (`ProductSpec`) field reference

`ProductSpec.from_dict(data, validate=True)` validates `product_spec.schema.json` and rejects **unknown fields**. Defaults are optional on input; machine-emitted documents include all fields. See `examples/product.zh-CN.json`, `examples/product.en.json`, and `examples/README.md` (all synthetic fictional data).

| Field | Type & default | Constraints / notes |
|---|---|---|
| `schema_version` | string, `"1.0.0"` | Fixed `"1.0.0"`. |
| `product_id` | string (required) | Pattern `^[A-Za-z0-9_-]{1,64}$`. |
| `title` | string (required) | 1..500 chars, non-blank. |
| `subtitle` | string, `""` | 0..200 chars. Scanned by `check --input`. |
| `selling_points` | string[], `[]` | Max 6 items, each 1..120 non-blank chars. Scanned by `check --input`. |
| `keywords` | string[], `[]` | Max 32 items, each 1..60 non-blank chars. Default keywords for `check --input` unless `--keywords` overrides. |
| `category_label` | string, `""` | 0..80 chars. |
| `price_text` | string, `""` | 0..40 chars display label (not a payment field). |
| `badge_text` | string, `""` | 0..24 chars. |
| `colors` | object[], `[]` | 0..64 items: `code` (`^[A-Za-z0-9_-]{1,16}$`), `name` (1..60 non-blank), `hex_color` (hex normalized to `#RRGGBB`), `note` (0..200). `color_matrix` requires at least 1 color. |
| `skus` | object[], `[]` | 0..24 items: `sku_id` (`^[A-Za-z0-9_-]{1,64}$`), `label` (1..80 non-blank), `attributes` (0..24 `{key: 1..64 non-blank, value: 0..500}` items), `price_text` (0..40), `badge` (0..24). `sku_compare` requires at least 1 SKU. |
| `spec_columns` | string[], `[]` | Max 16 items, each 1..32 chars; align with `attributes` keys. |
| `image_rel_path` | string or null, `null` | Safe relative POSIX path (no absolute paths, `..`, backslashes, or colons). Resolved against `asset_root` (for `render --input`, the input JSON's parent directory) via `safe_join`, re-encoded by Pillow to strip EXIF/GPS metadata. |
| `demo_art` | object, default style | `motif` in `orb` / `arch` / `stack` / `wave` (default `arch`), plus `primary_hex` (`#264653`), `secondary_hex` (`#2A9D8F`), `accent_hex` (`#E9C46A`). Pure geometric art renders without any font. |

**Transient fields are never accepted from untrusted JSON**: `RenderOptions.font_path` and `SingleCardRequest.asset_root` / `SuiteRenderRequest.asset_root` carry `metadata={"transient": True}` and are excluded from `to_dict()` and `from_dict()`. Pass fonts via CLI `--font` and assets via file placement relative to `--input`.

## CLI reference (frozen in `src/contracts/cli_spec.py`)

Global flags: `--help`, `--version` (prints `shopcard-forge 0.1.0`). Exactly **4 subcommands**: `demo`, `render`, `check`, `preview` (required subcommand, `allow_abbrev=False` so abbreviated flags are rejected with exit 2). Boolean switches are `store_true`.

### 1. `demo` — synthetic zero-config demo

| Flag | Type / choices | Default | Required |
|---|---|---|---|
| `--out-dir` | PATH | `out/demo` | no |
| `--platform` | str (builtin platform or alias) | `generic` | no |
| `--seed` | int (`0 .. 2**63-1`) | `42` | no |
| `--scale` | float (`0.25 .. 2.0`) | `1.0` | no |
| `--color-count` | int (`1 .. 64`) | `21` | no |
| `--locale` | `zh-CN` / `en-US` | `None` (auto from rule pack language) | no |
| `--font` | PATH | `None` | no |
| `--strict-fonts` | flag | `False` | no |
| `--clean-demo` | flag | `False` | no |
| `--no-svg` | flag | `False` | no |
| `--fail-under` | N (int `0..100`) | `None` | no |
| `--forbid-banned` | flag | `False` | no |

`demo` does **not** accept `--input` or `--rules-dir`. It writes `manifest.json`, `input/product.synthetic.json`, `report.json`, `report.md`, `preview.html`, and `images/*.{png,svg}`, and prints a summary JSON on stdout (`ok`, `command`, `platform`, `score`, `grade`, `passed`, `gate_passed`, `artifact_count`, `warnings`, `files`).

### 2. `render` — render `ProductSpec` into cards

| Flag | Type | Default | Required |
|---|---|---|---|
| `--input` | PATH | none | **yes** |
| `--out-dir` | PATH | `out/render` | no |
| `--platform` | str | `generic` | no |
| `--rules-dir` | DIR | `None` | no |
| `--ratios` | CSV (`1:1`, `3:4`) | `"1:1,3:4"` | no |
| `--kinds` | CSV (`selling_point`, `color_matrix`, `sku_compare`, `geometric_demo`) | `"selling_point,color_matrix,sku_compare,geometric_demo"` | no |
| `--seed` | int | `42` | no |
| `--scale` | float | `1.0` | no |
| `--font` | PATH | `None` | no |
| `--strict-fonts` | flag | `False` | no |
| `--no-svg` | flag | `False` | no |

`render` writes `manifest.json` and `images/<artifact_id>.png` (+ `.svg` when enabled). `artifact_id` follows `<kind>-1x1` or `<kind>-3x4`, and `artifacts` are ordered by `KIND_ORDER` then `RATIO_ORDER`. `render` does **not** write `report.json` or `preview.html` by itself — follow with `check` and `preview`. Stdout is a summary JSON (`files` paths are POSIX relative paths under `out_dir`, never absolute personal paths).

### 3. `check` — compliance check

Mutually exclusive groups enforced by argparse (violation exits **2**):
- **Required `title_source`**: `--title TEXT` **XOR** `--input PATH` (one must be given).
- **Optional `length_lock`**: `--original-title TEXT` **XOR** `--lock-title-length N` (at most one).

| Flag | Type / choices | Default | Notes |
|---|---|---|---|
| `--title` | TEXT | `None` | Mutually exclusive with `--input`. |
| `--input` | PATH | `None` | Reads `ProductSpec` JSON (title, subtitle, selling_points, default keywords). Mutually exclusive with `--title`. |
| `--platform` | str | `generic` | Builtin alias or custom slug (with `--rules-dir`). |
| `--rules-dir` | DIR | `None` | External rule pack directory. |
| `--original-title` | TEXT | `None` | Derives `lock_length` from this original text. Mutex with `--lock-title-length`. |
| `--lock-title-length` | int (`0..2000`) | `None` | Explicit comparable length lock. Mutex with `--original-title`. |
| `--keywords` | CSV | `None` | Overrides keywords (from `--input` if omitted, else empty). |
| `--manifest` | PATH | `None` | Adds visual issues from manifest `text_boxes` and merges manifest `warnings`. |
| `--pass-threshold` | int (`0..100`) | `80` | `passed = (score >= pass_threshold)`. |
| `--fail-under` | N (int `0..100`) | `None` | Gate: `score < N` fails gate. |
| `--forbid-banned` | flag | `False` | Gate: any `category == "banned"` issue fails gate. |
| `--out-dir` | DIR | `None` | When set, writes reports to this directory. |
| `--format` | `json` / `markdown` / `both` | `None` (defaults to `both` with `--out-dir`, else `json`) | Format selector. |

**Exact stdout difference (with vs without `--out-dir`)**:
- **Without `--out-dir`**: no report files are written. `--format markdown` prints the Markdown report body to stdout; otherwise (`json`, `both`, or omitted) stdout is the **canonical `ComplianceReport` JSON body itself** (`score`, `grade`, `passed`, `title_check`, `keyword_report`, `issues`, `suggested_title`, `warnings`, etc.) — not a summary envelope.
- **With `--out-dir DIR`**: reports are written via `write_reports` (`report.json` and/or `report.md`; when both are written, `report.json` comes first in `files`). Stdout is a **summary JSON** (`ok`, `command: "check"`, `platform`, `score`, `grade`, `passed`, `gate_passed`, `files`).

### 4. `preview` — offline review page

| Flag | Type | Default | Required |
|---|---|---|---|
| `--manifest` | PATH | none | **yes** |
| `--out` | PATH | `None` -> `<manifest dir>/preview.html` | no |
| `--report` | PATH | `None` -> sibling `report.json` if it exists, otherwise no report embedded | no |
| `--title` | TEXT | `None` (viewer default `shopcard-forge 离线审图台`) | no |

Writes `preview.html` via `atomic_write_text` and prints summary JSON (`ok`, `command: "preview"`, `html_rel_path`, `artifact_count`, `embedded_report`, `sha256_html`). Explicit `--report` pointing to a missing file raises `INPUT_NOT_FOUND` (exit 3).

## Exit codes and error envelopes

`ForgeError` carries `.code` (`ErrorCode`), `.exit_code`, `.message`, `.details`, `.hint`, and `.to_dict()` (`{"ok": false, "error": {"code", "message", "details", "hint"}}`).

| Exit code | Meaning / ErrorCodes | Stdout / stderr contract |
|---|---|---|
| `0` | Success, including a low `score` when no failure gate failed (`gate_passed` true). | Normal stdout; stderr empty. |
| `1` | `INTERNAL_ERROR` (unexpected exception). | Stdout empty; one-line compact JSON on stderr (traceback only printed locally when env `SHOPCARD_FORGE_DEBUG=1`). |
| `2` | `INVALID_ARGUMENT`, `SCHEMA_VALIDATION_FAILED`, `UNKNOWN_PLATFORM`, `UNKNOWN_ASPECT_RATIO`, `INVALID_COLOR`, `INVALID_SEED` (and argparse usage errors). | Stdout empty; single-line compact JSON error envelope on stderr. |
| `3` | `INPUT_NOT_FOUND`, `INVALID_PATH`, `IO_READ_FAILED`, `IO_WRITE_FAILED`, `ATOMIC_WRITE_FAILED`, `MANIFEST_INVALID`, `RULE_PACK_INVALID`, `REPORT_SERIALIZATION_FAILED`. (Skill `run_forge.py` also exits 3 if runtime `src/cli.py` is missing.) | Stdout empty; single-line JSON error envelope on stderr. |
| `4` | `FONT_NOT_FOUND`, `FONT_GLYPH_MISSING`, `RENDER_FAILED`. | Stdout empty; single-line JSON error envelope on stderr. |
| `5` | Compliance gate failure: `--fail-under N` with `score < N`, or `--forbid-banned` with any `category == "banned"` issue. | **Normal stdout is printed and report files are already written** (`gate_passed: false` in summary); stderr gets **no** error envelope. Read the report and propose edits. |
| `6` | `PACKAGE_VALIDATION_FAILED` (emitted by `tools/package_validator`, not `src.cli`). | Validator prints full findings canonical JSON to stdout first, then returns 6. |
| `70` | `NOT_IMPLEMENTED` (`NotImplementedFeatureError` is both `ForgeError` and `NotImplementedError`). | Stdout empty; single-line JSON with `error.code == "NOT_IMPLEMENTED"` on stderr. Never claim output images were produced. |

## Hot-pluggable rule packs

Six builtin JSON packs live in `src/rules/packs/`: `generic`, `pinduoduo`, `taobao_tmall`, `douyin_shop`, `xiaohongshu`, and `shopify_amazon_en`. `platform_id` inside each JSON equals its filename stem; `list_platforms()` returns `BUILTIN_PLATFORMS` in enum declaration order. Common aliases are accepted case-insensitively after `.strip()` (for example `pdd`/`拼多多` -> `pinduoduo`, `taobao`/`tmall`/`天猫` -> `taobao_tmall`, `douyin`/`抖音小店` -> `douyin_shop`, `xhs`/`小红书` -> `xiaohongshu`, `shopify`/`amazon` -> `shopify_amazon_en`).

Custom platform rules:
- Custom slug pattern: `^[a-z][a-z0-9_]{0,31}$`. Path traversal (`..`, `/`, `\`, empty strings, non-strings) is rejected with `UNKNOWN_PLATFORM` (exit 2). A custom slug is recognized only when `<pack_dir>/<slug>.json` exists.
- Pass `--platform <slug> --rules-dir <DIR>` to `render` or `check`. External file `<DIR>/<platform_id>.json` is loaded when present (builtins fall back to `src/rules/packs/<platform_id>.json` if that external file is absent); external `platform_id` must equal the requested resolved `platform_id`, otherwise `RULE_PACK_INVALID` (exit 3).
- Each pack's `banned_terms` must have distinct `term` values (duplicates raise `RULE_PACK_INVALID`). `pack_id` uses kebab-case `^[a-z0-9][a-z0-9-]{1,63}$` (no underscores), and `version` is semver `x.y.z`.
- Canvas presets must contain exact `1:1` (square) and `3:4` (`width*4 == height*3`) presets (e.g. 1080x1080 and 1080x1440). Safe-area ratios for `1x1` and `3x4` convert to pixel margins with round-half-up so essential text stays inside platform UI overlays.
- Example: copy `examples/custom_rule_pack.example.json` (`platform_id: "my_shop_custom"`) to `<rules_dir>/my_shop_custom.json`, then run `python -m src.cli render --input examples/product.zh-CN.json --platform my_shop_custom --rules-dir <rules_dir> --out-dir out/custom`. All rule thresholds are documented as conservative engineering heuristics in `source_note`, not proprietary scraped rules.

## Title length lock and equal-length replacement

- Metrics (`compute_title_metrics`): `codepoint_count = len(text)`, `utf16_units = len(text.encode("utf-16-le")) // 2`; `comparable_count` follows the pack's `title_limits.count_mode` (`codepoint` or `utf16_unit`); `byte_length` counts bytes in `byte_encoding` (`utf-8` or `gbk`).
- `TitleCheckResult.passed == (char_ok and byte_ok and lock_ok)` where `lock_ok` requires `comparable_count == lock_length` when `lock_length is not None`.
- `check --original-title "<text>"` computes `lock_length` from that original text via the checker (mutex with `--lock-title-length N`).
- Replacement candidate qualification: `compute_title_metrics(rep).comparable_count == compute_title_metrics(matched_segment).comparable_count` and `rep != matched_segment`. Without an equal-length candidate the text is left unchanged, the term is recorded in `skipped_due_to_lock` on the underlying `ReplacementResult`, and `evaluate_compliance` surfaces an issue so it is never silent.
- Matching uses `re.escape(term)` with `re.IGNORECASE` for `substring`, and `(?<![A-Za-z0-9_])` ... `(?![A-Za-z0-9_])` for `word_boundary` (so `best` does not match inside `bestow` or `ambient`). Overlapping candidates are sorted by `(start asc, span length desc, rule_index asc, term asc)` and greedily chosen non-overlapping left-to-right.
- `evaluate_compliance` scores the **original** title/copy; `suggested_title` is only a deterministic suggestion. Default Chinese demo term `顶级` (`replacements=("优选",)`) and English demo term `best` (`replacements=("fine",)`) are both exact 2- and 4-codepoint pairs respectively, so `--lock-title-length` succeeds cleanly. Every pack maintains the invariant that no high/medium banned term matches inside its own replacement strings.

## Fonts and graceful fallback

Resolution order: explicit `--font` (`font_path`) -> environment variable `SHOPCARD_FORGE_FONT` -> OS font candidates (`WINDIR` on Windows or standard OS font directories) -> Pillow default font (`ImageFont.load_default(size=...)`, with fallback for older Pillow; LANCZOS resampling since Pillow 9.1).

- Explicit `--font` that is missing or unloadable **always** raises `FONT_NOT_FOUND` (exit 4), even when `strict_fonts=False`.
- Missing glyph detection compares rendered glyph masks against `.notdef` for noncharacters (skipping whitespace). When required CJK characters lack coverage:
  - Default (`strict_fonts=False`): substitutes deterministic ASCII functional labels (such as `POINT 01` and `C01 #A3B8CC`) and appends warning code `FONT_FALLBACK_ASCII` to artifact/manifest `warnings` and report `warnings` (deduped in first-seen order). It never renders silent tofu boxes or claims full CJK fidelity. Always disclose `FONT_FALLBACK_ASCII` to users and suggest `--font` with a CJK font (e.g. Noto Sans CJK SC) or installing one (on Debian/Ubuntu Linux: `sudo apt-get install -y fonts-noto-cjk`). Font measurement uses FreeType `BASIC` layout for deterministic cross-platform widths and immunity to RAQM separator crashes (U+2028/U+2029).
  - `strict_fonts=True` (`--strict-fonts`): raises `FONT_GLYPH_MISSING` (exit 4) instead of substituting.
- Pure geometric art renders without fonts.

## Determinism and atomic writes

1. **No wall-clock timestamps** (`datetime.now`, `time.time`, UUIDs) in manifests, reports, SVG, HTML, or package metadata.
2. **Local seeded RNG**: never calls global `random.seed()`; uses `random.Random(derive_seed(options.seed, namespace, index))` where seed derivation is SHA-256 based, so item N is independent of skipped items. Ordered output never iterates over Python `set` (canonical ordering plus `PYTHONHASHSEED` independence tested).
3. **Canonical JSON** (`canonical_json_text` / `write_json_atomic`): UTF-8 without BOM, `sort_keys=True`, `indent=2`, `allow_nan=False`, LF line endings, single trailing newline.
4. **PNG**: RGB/RGBA, `img.save(..., format="PNG", optimize=False, compress_level=6)`, no `tIME`, EXIF, or embedded source ICC profile. SVG is pure XML with escaped text/attributes (`xml.sax.saxutils.escape`), fixed float formatting, explicit `viewBox`, fixed element order, and LF endings; raster photos embedded in SVG are base64 PNG `data:` URIs.
5. **Atomic writes**: `atomic_write_bytes`, `atomic_write_text`, `write_json_atomic` write to a sibling temp file, `flush` + `os.fsync`, `os.replace` with bounded Windows `PermissionError` retries, and temp cleanup on failure — never half-written final files.

## Offline viewer: features and triple anti-XSS defense

`preview` builds one self-contained HTML file (PNG files verified and embedded; works from `file://` with no network):

- **Features**: four kind tabs (卖点主图 / 色卡矩阵 / SKU 对比 / 几何演示) plus `1:1` / `3:4` sub-switch handling missing combinations gracefully; safe-area border and thirds grid toggle (`G` key); text-box overlay toggle (`B` key) color-coded by status (green OK, red overflow, amber low contrast, purple dashed outside safe area); issue panel with score/grade/passed and title `<mark>` highlights using merged non-overlapping span intervals clamped to `[0, len(text)]`; original vs `suggested_title` preview toggle (pure local state, no clipboard dependency on `file://`); clicking an issue with `related_artifact_id` switches to that artifact and highlights `related_element_id`; always-visible warnings banner (including `FONT_FALLBACK_ASCII`); clean empty state when `report is None`; overlay boxes positioned in percentage coordinates (`x/width*100`) derived from numeric `art.width`/`art.height` so they scale at any viewport. `build_preview_html` is byte-deterministic and always LF.

**Triple anti-XSS / offline safety layers** (contract section 10):
1. **Safe asset loading and integrity confinement**: embedded PNGs are resolved via `safe_join(manifest_path.parent, art.png_rel_path, must_exist=True)` (no path escape), checked against PNG magic bytes `b"\x89PNG\r\n\x1a\n"` and `art.sha256_png` (mismatch raises `MANIFEST_INVALID`), and embedded only as `data:image/png;base64,...` data URIs — no external image URLs, no active SVG payloads, and manifest/report inputs are validated against their schemas (`from_dict(..., validate=True)`).
2. **Inert JSON payload encoding + strict CSP**: the bundle JSON is serialized with `json.dumps(..., ensure_ascii=False)` and then escapes `<` -> `\u003c`, `>` -> `\u003e`, `&` -> `\u0026`, U+2028 -> `\u2028`, U+2029 -> `\u2029` inside `<script id="scf-data" type="application/json">...</script>`. That block contains zero literal `<` characters and cannot break out into markup, while `json.loads` round-trips exactly to `bundle.to_dict()`. A restrictive CSP meta is included: `default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`. The HTML contains no `http://` or `https://` strings anywhere (no SVG `xmlns` strings) and exactly two script blocks (data block + one static app script).
3. **Text-only DOM construction in static JS**: front-end JavaScript never uses `innerHTML`, `outerHTML`, `document.write`, `insertAdjacentHTML`, `eval`, `new Function`, `fetch(`, or `XMLHttpRequest`. All user/content strings are placed into DOM nodes created with `document.createElement` and assigned via `.textContent` (including `<mark>` highlights and issue messages).

## Repository layout, contract freeze, and `CONTRACTS_TODO.md`

```text
shopcard-forge/
├── src/
│   ├── contracts/          # Frozen schemas, dataclasses, CLI_SPEC, IO/paths/compliance helpers (main-owned)
│   ├── contracts/schemas/  # 11 standalone JSON Schema Draft 2020-12 subset files
│   ├── cli.py              # Frozen argparse parser + dispatcher (main-owned)
│   ├── pipeline.py         # Frozen orchestration for demo/render/check/preview (main-owned)
│   ├── demo_data.py        # Frozen synthetic demo product and demo risk constants (main-owned)
│   ├── rules/              # B1: rule packs JSON + hot-plug loader (feat/platform-rules)
│   ├── renderer/           # B2: Pillow renderer (feat/card-renderer)
│   ├── checker/            # B3: pure text/manifest compliance checker, no Pillow (feat/compliance-checker)
│   └── viewer/             # B4: pure stdlib offline HTML builder (feat/offline-preview)
├── tools/
│   ├── package_validator/  # B5: Skill/expert validator, strict frontmatter parser, avatar generator, deterministic ZIP builder
│   ├── __init__.py         # main-owned (do not edit on branches)
│   └── check_repo_hygiene.py # main-owned hygiene scanner (do not edit on branches)
├── skills/hetun-shopcard-forge/     # Skill source: SKILL.md, scripts/run_forge.py, references/
├── experts/
│   ├── hetun-shopcard-maker/        # Solo expert source (.workbuddy-plugin/plugin.json, agents/, avatars/)
│   └── hetun-shopcard-team/         # Team source (.workbuddy-plugin/plugin.json, settings.json, agents/, avatars/)
├── examples/                        # Synthetic ProductSpec JSONs, custom RulePack JSON, examples README
├── tests/                           # tests/contracts (main), branch test dirs (tests/skill_docs for B5), fixtures
├── ARCHITECTURE.md                  # Frozen architecture & contracts (main-owned)
├── CONTRACTS_TODO.md                # Per-branch suggestion sections separated by HTML comment anchors
└── pyproject.toml                   # Project metadata & entry points (main-owned)
```

**Dependency direction**: domain modules (`src/rules`, `src/renderer`, `src/checker`, `src/viewer`) depend on `src/contracts/` only. They never import each other's implementations (`renderer` receives `RulePack` via arguments and never imports `src.rules`; `checker` never imports `src.rules` or `src.renderer` and never imports Pillow).

**Frozen / read-only on feature branches**: `src/contracts/**`, `src/cli.py`, `src/pipeline.py`, `src/demo_data.py`, `src/__init__.py`, `src/__main__.py`, `pyproject.toml`, `.gitignore`, `.gitattributes`, `LICENSE`, `ARCHITECTURE.md`, `tools/__init__.py`, `tools/check_repo_hygiene.py`, `tests/contracts/**`, `tests/fixtures/**`, and sibling branch directories.

**`CONTRACTS_TODO.md` change-request protocol**:
1. Never modify `src/contracts/` or `ARCHITECTURE.md` directly on a feature branch; first derive internally using existing fields where possible.
2. Put contract change proposals **only inside your own branch's anchors** (`<!-- SECTION:feat/<name> -->` ... `<!-- END SECTION:feat/<name> -->`), keeping anchor lines themselves unchanged and leaving other sections untouched (prevents 5-way merge conflicts).
3. Each appended record uses the format: `日期(UTC+8) | 提议人分支 | 目标文件/类型 | 建议新增或修改字段与类型 | 默认值 | 原因与兼容性影响`. Never include emails or personal absolute paths.

**Repository hygiene & branch tests**: all text files are UTF-8 without BOM and LF with a final newline and no trailing spaces; no email literals or personal absolute paths appear in source/docs/JSON. The repository root intentionally has **no** `SKILL.md` (the skill's `SKILL.md` lives in `skills/hetun-shopcard-forge/SKILL.md` and inside built ZIPs). Tests on any single branch must pass without sibling domain branches implemented (`tests/contracts/` mocks `src.pipeline.*` when testing exit 70; branch tests avoid calling unimplemented sibling APIs). CI runs on Ubuntu, Windows, and macOS across Python 3.10 and 3.12 plus 3.13 on Ubuntu.

## WorkBuddy Skill and dual-form expert packages

### Package forms and layout

WorkBuddy registrar recognizes `.workbuddy-plugin/plugin.json` (default for this project) and optionally `.codebuddy-plugin/plugin.json` (`codebuddy_compat=True` mirrors it **only inside staged build directories / ZIPs**, never committed in `experts/` source).

1. **Skill `hetun-shopcard-forge`** (`skills/hetun-shopcard-forge/`):
   - Root `SKILL.md` with strict frontmatter (`name` = dir name = `hetun-shopcard-forge`, double-quoted `description` without `<`/`>`, semver `version: "0.1.0"`, `license: "MIT"`, `author: "hetun925"`, required `examples` list of 0..3 unique non-empty strings — this skill provides 3 bilingual prompts).
   - `scripts/run_forge.py` bootstrap: checks `Path(__file__).resolve().parents[1]` (assembled skill root containing `src/cli.py`) then `parents[3]` (repository root when run from `skills/hetun-shopcard-forge/scripts/`), prepends the first match to `sys.path` and runs `src.cli.main(sys.argv[1:])`. Works from any cwd without installation; exits 3 with a clear stderr message if neither runtime root is found.
   - `references/cli-contract.md`, `references/rule-packs.md`, `references/workflow.md` loaded on demand.
   - Standalone skill ZIP embeds `src/` alongside `SKILL.md` and `scripts/`, so it runs offline without needing a repo checkout.
2. **Solo expert `hetun-shopcard-maker`** (`experts/hetun-shopcard-maker/`):
   - `name = plugin = agentName = "hetun-shopcard-maker"`, `expertType: "agent"`, `agents/hetun-shopcard-maker.md` (`maxTurns: 80`), `avatar: "avatars/expert.png"`, `categoryId: "07-SalesCommerce"`, `displayName` `{"en": "E-commerce Main Image Maker", "zh": "电商主图制作"}`.
   - Built expert package embeds `skills/hetun-shopcard-forge/` (complete skill + embedded `src/`), so one expert ZIP is self-sufficient offline.
3. **4-member team `hetun-shopcard-team`** (`experts/hetun-shopcard-team/`):
   - `name = plugin = "hetun-shopcard-team"`, `agentName = "hetun-shopcard-team-lead"`, `expertType: "team"`, `settings.json` = `{"agent": "hetun-shopcard-team-lead"}`, `avatar: "avatars/team.png"`, `profession == displayName` (`{"en": "E-commerce Main Image Studio", "zh": "电商主图专家团"}`).
   - Members in fixed order (`maxTurns` and roles):
     - `hetun-shopcard-team-lead` (`role: "lead"`, `maxTurns: 160`, display `操盘团长`, profession `电商主图操盘`) — lead of `teamInfo.leadAgent`, **not** in `teamInfo.memberAgents`.
     - `hetun-shopcard-copywriter` (`role: "member"`, `maxTurns: 50`, display `文案`, profession `卖点文案策划`).
     - `hetun-shopcard-compliance` (`role: "member"`, `maxTurns: 50`, display `合规风控`, profession `平台合规风控`).
     - `hetun-shopcard-visual` (`role: "member"`, `maxTurns: 50`, display `视觉策划`, profession `电商视觉策划`).
   - 5 distinct avatars (`avatars/team.png` plus 4 member PNGs). Lead prompt instructs real WorkBuddy orchestration (`TeamCreate` by lead, `Agent` spawn with `name` and `subagent_type` both set to member Agent IDs, cross-member routing via lead `SendMessage`, parallel and serial preset Workflows A/B, direct single-agent routing table, never ghost-writing member outputs or spawning self); member prompts require `SendMessage` reporting back to `hetun-shopcard-team-lead` and real CLI data acquisition. No agent MD frontmatter contains a `tools` key.
4. **Shared `plugin.json` & asset rules**:
   - `version: "0.1.0"`, English one-line `description`, `author: {"name": "hetun925"}` (no `email`), `license: "MIT"`, `homepage`, `agents` list of `./agents/<id>.md`, `skills: ["./skills/hetun-shopcard-forge"]`.
   - `displayDescription.zh` length **40..50 characters** including punctuation and containing Chinese characters (solo is 45 chars, team is 44 chars); `displayDescription.en` non-empty.
   - `tags`: exactly 3 `{en, zh}` dicts with unique non-empty `zh`. `quickPrompts`: exactly 3 non-empty `{en, zh}` dicts; `defaultInitPrompt` equals `quickPrompts[0]` as a whole dict.
   - Avatars: real PNG (`img.format == "PNG"`, JPEG renamed to `.png` fails), exactly `512x512`, file size `<= 500 * 1024` (512000) bytes, generated deterministically by `tools/package_validator/avatars.py` at 1024x1024 -> LANCZOS 512x512 with pure geometric icons and no font dependency.
   - Forbidden inside packages: `hooks/`, `commands/`, `.lsp.json`, `.git`, `.gitkeep`, `__pycache__`, `*.pyc`, `.DS_Store`, `Thumbs.db`; `agents`, `skills`, `avatars`, `bin` must not sit inside `.workbuddy-plugin/`.
   - Source trees in `experts/` intentionally do **not** commit embedded `skills/` or `src/`. Running `validate_expert` directly on an unassembled `experts/<name>` directory fails with `EXPERT_SKILL_MISSING` by design; use `build_packages` to produce complete packages.

### Building and installing in WorkBuddy

Build all deliverables locally (no cloud API, no domain code execution — only file copying, validation, and deterministic ZIP writing):

```bash
python -m tools.package_validator build --repo-root . --out-dir out/packages
# Optional CodeBuddy mirror manifest inside staged ZIPs only:
python -m tools.package_validator build --repo-root . --out-dir out/packages-cb --codebuddy-compat
```

`build_packages` writes three deterministic ZIP files (each with one top-level directory `<package>/` and fixed timestamps `1980-01-01T00:00:00`):
- `hetun-shopcard-forge.zip` -> Skill. Install/import the ZIP in WorkBuddy's Skill management (or place the unpacked `hetun-shopcard-forge` folder containing `SKILL.md` into WorkBuddy's skills directory so its directory name is `hetun-shopcard-forge`). Once loaded, `${CODEBUDDY_SKILL_DIR}` points to that skill root and prompts invoke `python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" ...`.
- `hetun-shopcard-maker.zip` -> Solo expert. Import the expert ZIP in WorkBuddy's expert/plugin manager (or register the unpacked `hetun-shopcard-maker` directory with your local WorkBuddy registrar). Its bundled skill is inside the package at `skills/hetun-shopcard-forge`.
- `hetun-shopcard-team.zip` -> 4-member expert team. Import the team ZIP the same way (or register the unpacked team directory). Each expert package includes the complete Skill and Python source; Python >= 3.10 and Pillow must be installed separately. When distributing to end users, pick the market and service categories from the release category table above (both experts use `categoryId: 07-SalesCommerce`).

## `package_validator` usage and check coverage

CLI (run from repository root; `python -m tools.package_validator` delegates to `tools.package_validator.api:main` with `allow_abbrev=False`):

```bash
python -m tools.package_validator skill --path DIR [--zip ZIP]
python -m tools.package_validator expert --path DIR [--zip ZIP]
python -m tools.package_validator zip --zip ZIP --source DIR
python -m tools.package_validator build --repo-root DIR --out-dir DIR [--codebuddy-compat]
python -m tools.package_validator.avatars   # regenerate the 6 deterministic avatar PNGs
```

- On success, prints canonical JSON (`report.to_dict()`, or `BuildResult.to_dict()` for `build`) to stdout and exits `0`.
- On ordinary validation failure, prints the complete findings JSON to stdout first and exits `6` (`EXIT_PACKAGE_VALIDATION`) — never raises away the details. Internal `ForgeError` (e.g. wrong API argument types or missing repo build inputs) is caught and its JSON error envelope is written to stderr with `err.exit_code`.
- Public API (`tools/package_validator/api.py`): `validate_skill(skill_dir, *, zip_path=None) -> ValidationReport`, `validate_expert(expert_dir, *, zip_path=None) -> ValidationReport`, `validate_zip(zip_path, *, source_dir) -> ValidationReport`, `build_packages(repo_root, output_dir, *, codebuddy_compat=False) -> BuildResult`, `main(argv=None) -> int`, plus frozen dataclasses `ValidationFinding(code, message, path="", severity="error")`, `ValidationReport` (`valid == (len(errors) == 0)`; warnings never invalidate a package), `BuiltPackage`, and `BuildResult` (`ok == (bool(packages) and all(p.valid for p in packages))`, `output_dir_name = Path(output_dir).name`).
- All findings use `path` values that are package-relative POSIX paths (never local absolute paths), and report `target` is a package name or ZIP stem. Ordinary invalid packages return `valid=False` reports rather than throwing.

**Validation check list**:
1. **`SKILL.md` & frontmatter subset** (custom zero-PyYAML parser in `frontmatter.py`): line 1 exactly `---`, closing `---`, no BOM/CR/Tab, no blank lines inside frontmatter, `key: value` with exactly one space and non-empty value, 2/4-space one- or two-level maps, block lists of double-quoted strings (`  - "..."`), inline JSON string lists, `true`/`false`, integers, JSON `json.loads` double-quoted strings (strict escapes), unquoted strings forbidden to contain `:` or `#` or start with special characters, block scalars `|`/`>` rejected, duplicate keys rejected. Errors report line, column, and key name without echoing raw values or absolute paths.
2. **Skill rules**: directory name is `hetun-` kebab-case and equals `name`, `description` non-empty without `<`/`>`, `version` required semver, `license == "MIT"`, `author == "hetun925"`, `examples` present and 0..3 unique non-empty strings, `scripts/run_forge.py` exists, and if an embedded `src/` directory exists then `src/cli.py` exists (bare source skill is allowed without `src/`).
3. **Expert `plugin.json` rules**: required field types and constants, official `categoryId` in the 12 IDs, `author == {"name": "hetun925"}` and no email anywhere in JSON, `displayDescription` length/Chinese/en checks, 3 unique-zh tags, 3 quickPrompts and exact `defaultInitPrompt == quickPrompts[0]`, team `profession == displayName`, and `skills` declaration + real `skills/hetun-shopcard-forge/SKILL.md`.
4. **Avatars**: safe relative `avatars/*.png` paths, files exist, Pillow decodes, format `PNG`, size `(512, 512)`, bytes `<= 512000`, and 5 distinct avatar paths for teams (`avatars/team.png` + 4 unique member avatars).
5. **Team & agent alignment**: exactly one `role == "lead"`, `lead.id == teamInfo.leadAgent == plugin.agentName == settings.json["agent"] == settings agent value` and `settings.json` exactly `{"agent": ...}`, `agentName` never bare `"team-lead"`, `lead.id not in memberAgents`, `Counter(memberAgents) == Counter(non-lead member ids)` (no omissions/extras/duplicates), `{members[].id} == {agents/*.md stems} == {normalized plugin.agents stems}`, member `displayName`/`profession` matching MD frontmatter, `maxTurns` values (80 solo / 160 lead / 50 member). Agent MD frontmatter has `name == stem`, non-empty `description`, `{en, zh}` maps, and **no `tools` key/line**.
6. **Four-way naming (`NAME_4WAY_MISMATCH`)**: package level (`dir.name` [and `zip_path.stem` when supplied] == `plugin["name"]` == `plugin["plugin"]`); main agent chain (`plugin["agentName"]` == main MD stem == MD frontmatter `name` == team `settings.json["agent"]`, or for solo the declared `plugin["agents"]` stem); team member chains (`members[].id` == MD stem == frontmatter `name` == `teamInfo` lead/member reference).
7. **Collaboration prompt static checks**: lead MD contains `TeamCreate`, `Agent`, `subagent_type`, `SendMessage`, and all member IDs; every non-lead member MD mentions `SendMessage`. If `.codebuddy-plugin/plugin.json` is present in a package, its parsed JSON must equal `.workbuddy-plugin/plugin.json` exactly (its absence is normal and valid).
8. **Tree hygiene & forbidden entries**: forbidden files/directories and misplaced `.workbuddy-plugin` subdirectories rejected; text files checked for valid UTF-8 without BOM, no CR bytes, no email literals, and no drive or personal home absolute paths.
9. **Deterministic ZIP & integrity (`validate_zip`)**: ZIP exists (`ZIP_NOT_FOUND`) and source dir exists (`SOURCE_NOT_FOUND`), valid zip structure (`ZIP_INVALID` on `BadZipFile`), no duplicate names, leading `/`, backslashes, `:`, `..`/`.` segments, or directory entries, every entry under `<source_dir.name>/` top-level prefix (`ZIP_TOP_LEVEL_MISMATCH`), exact file-set equality with the packager's filtered source file list (`ZIP_FILE_SET_MISMATCH` — packager excludes `.git`, `__pycache__`, `*.pyc`, `.DS_Store`, `Thumbs.db`, `.gitkeep`, `.pytest_cache`, `*.tmp`, `.workbuddy-build` while explicitly including `.workbuddy-plugin` and optional `.codebuddy-plugin`).
10. **CRC + byte-for-byte verification**: `zf.read(info)` exceptions (`BadZipFile`, `RuntimeError`, `EOFError`, `OSError`, `zlib.error`, `ValueError`) become `ZIP_CRC_MISMATCH` findings without crashing. Successfully read entries also explicitly verify `len(data) == info.file_size` and `zlib.crc32(data) & 0xffffffff == info.CRC`, then compare `data == (source_dir / rel).read_bytes()` byte-for-byte (mismatch -> `ZIP_BYTES_DIFFER`), and check text entries (`.py`, `.json`, `.md`, `.yml`, `.yaml`, `.txt`, `.html`, `.css`, `.js`, `.toml`) contain no `b"\r"`. Thus a tampered entry with bad CRC and a rebuilt entry with recomputed valid CRC but different content are caught independently.
11. **Deterministic ZIP format & staging**: `arcname = f"{staged_dir.name}/{rel_posix}"`, sorted by `arcname`, `ZipInfo.date_time = (1980, 1, 1, 0, 0, 0)`, `create_system = 3`, `external_attr = (0o100644 << 16)`, `ZIP_DEFLATED` with `compresslevel=9` into `BytesIO`, written via `atomic_write_bytes`. Staging lives in a `TemporaryDirectory` cleaned up automatically (no staging leftovers in `output_dir`), and only the 3 `<name>.zip` deliverables are written by this tool (unrelated user files in `output_dir` are not deleted). Each `BuiltPackage.valid` is the conjunction of its staged directory report and its ZIP-inclusive report.
