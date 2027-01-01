# shopcard-forge Architecture & Frozen Contracts (Stage 0)

- Maintainer: `hetun925`
- Repository: `https://github.com/hetun925/shopcard-forge`
- License: MIT (see `LICENSE`)
- Runtime: Python >= 3.10, Pillow only for image work. Contracts, checker, viewer, and repository hygiene checker use only the Python standard library.

This file and `src/contracts/` are owned by `main`. All five feature branches must treat them as read-only.

## 1. Zero-install entry points

Run from the repository (or worktree) root. `src` is a regular Python package (`src/__init__.py`); always import with the `src.` prefix.

```bash
python -m src.cli --help
python -m src.cli --version
python -m src.cli demo --out-dir out/demo
python -m unittest discover -s tests -t . -v
python tools/check_repo_hygiene.py
```

`pyproject.toml` also declares console scripts (`shopcard-forge = src.cli:main`, `shopcard-package-validator = tools.package_validator.api:main`) for environments that choose to install the package.

## 2. Module boundaries and ownership

Dependency direction is one-way: domain modules depend on `src/contracts/` only. They never import each other's implementations.

| Branch | Allowed write paths | Notes |
|---|---|---|
| `feat/platform-rules` | `src/rules/**`, `tests/rules/**`, own section in `CONTRACTS_TODO.md` | Pure JSON rule packs in `src/rules/packs/`; hot-plug JSON loader. |
| `feat/card-renderer` | `src/renderer/**`, `tests/renderer/**`, own section in `CONTRACTS_TODO.md` | Pillow renderer; receives `RulePack` via arguments, never imports `src.rules`. |
| `feat/compliance-checker` | `src/checker/**`, `tests/checker/**`, own section in `CONTRACTS_TODO.md` | Pure text/manifest checks; no Pillow import; never imports `src.rules` or `src.renderer`. |
| `feat/offline-preview` | `src/viewer/**`, `tests/viewer/**`, own section in `CONTRACTS_TODO.md` | Pure stdlib HTML/CSS/JS builder; reads manifest, report, and PNG bytes. |
| `feat/skill-docs` | `skills/**`, `experts/**`, `examples/**`, `.github/**`, `tools/package_validator/**`, root `README.md`, root `README.zh-CN.md`, `tests/skill_docs/**`, own section in `CONTRACTS_TODO.md` | Skill, single expert, 4-member team, validator, deterministic ZIP builder, CI. |

Explicitly read-only for all five branches: `src/contracts/**`, `src/cli.py`, `src/pipeline.py`, `src/demo_data.py`, `src/__init__.py`, `src/__main__.py`, `pyproject.toml`, `.gitignore`, `.gitattributes`, `LICENSE`, `ARCHITECTURE.md`, `CONTRACTS_TODO.md` outside your own section, `tools/__init__.py`, `tools/check_repo_hygiene.py`, `tests/contracts/**`, `tests/fixtures/**`, and other branches' directories.

`tools/__init__.py` is main-owned; do not edit it. Branches never create commits on `main`, never merge sibling branches, never push, and never modify global git configuration.

## 3. Contract invariants (locked in code and schema)

- Contract version: `schema_version = "1.0.0"` and `CONTRACT_VERSION = "1.0.0"`.
- Top-level dataclasses carrying a standalone schema in `src/contracts/schemas/`:
  - `ProductSpec` -> `product_spec.schema.json`
  - `RulePack` -> `rule_pack.schema.json`
  - `RenderOptions` -> `render_options.schema.json`
  - `SingleCardRequest` -> `single_card_request.schema.json`
  - `SuiteRenderRequest` -> `suite_render_request.schema.json`
  - `RenderedArtifact` -> `rendered_artifact.schema.json`
  - `SuiteRenderResult` (content of `manifest.json`) -> `suite_render_result.schema.json`
  - `ComplianceRequest` -> `compliance_request.schema.json`
  - `ComplianceReport` (content of `report.json`) -> `compliance_report.schema.json`
  - `PreviewBundle` (JSON embedded in `preview.html`) -> `preview_bundle.schema.json`
- `to_dict()` / `from_dict()` are provided by `ContractSerializable`. `from_dict(..., validate=True)` validates the JSON Schema first and rejects unknown fields. Fields with dataclass defaults are optional on input JSON; machine-produced documents require all fields.
- Transient runtime fields carry `metadata={"transient": True}`:
  - `RenderOptions.font_path`
  - `SingleCardRequest.asset_root` and `SuiteRenderRequest.asset_root`
  These are never emitted by `to_dict()` and never hydrated from untrusted JSON. `asset_root` tells the renderer which local directory an `image_rel_path` is relative to (defaults to cwd when `None`); resolved via `src.contracts.paths.safe_join` so paths cannot escape it. Personal image metadata (EXIF/GPS) is stripped by re-encoding through Pillow.
- `TextBoxLayout` hard invariants:
  - Lossless text: `normalize_layout_text("".join(lines)) == normalize_layout_text(text)` where `normalize_layout_text` strips whitespace. Wrapping and shrinking never silently drop characters or append ellipsis truncation.
  - `fit_status == FitStatus.OVERFLOW` if and only if `overflow_px > 0`.
  - `contrast_ratio` is reported rounded to 4 decimals; `wcag_pass` is computed from the unrounded ratio against 4.5 (normal) or 3.0 (large text).
  - Large text uses WCAG sizing (`src.contracts.color.is_large_text(size_px, bold, scale)`): >=24 CSS px regular or >=18.66 CSS px bold, scaled by `scale`.
  - Text is drawn over a known solid backdrop so `bg_hex` is the actual background pixel color behind the text.
- Overflow never pretends success: if minimum font size cannot fit `box` and `max_lines`, keep all lines in `lines`, set `fit_status=OVERFLOW`, set `overflow_px > 0`, compute `ink_box` from real `ImageDraw.textbbox` measurements, and return warning code `TEXT_OVERFLOW`. Checker and viewer penalize/highlight it.
- `RenderedArtifact` locked conventions:
  - `artifact_id == artifact_id_for(kind, ratio)` (e.g. `selling_point-1x1`, `color_matrix-3x4`).
  - `png_rel_path == "images/<artifact_id>.png"` and optional `svg_rel_path == "images/<artifact_id>.svg"`.
  - `svg_rel_path` and `sha256_svg` are both non-null or both null.
- Manifest ordering: `artifacts` are ordered by `KIND_ORDER` then `RATIO_ORDER`, and `artifact_id` values are unique. `render_suite` loops kinds outer, ratios inner. `render_card` writes one artifact's files into `<output_dir>/images/` and returns `RenderedArtifact` (it does not write `manifest.json`); `render_suite` atomically writes `<output_dir>/manifest.json` via `write_json_atomic`.
- Input completeness for rendering: `color_matrix` requires `len(product.colors) >= 1`; `sku_compare` requires `len(product.skus) >= 1`. Missing prerequisites raise `INVALID_ARGUMENT` rather than emitting blank placeholders.
- `RulePack` methods: `safe_area_for(ratio)` and `canvas_preset_for(ratio)`. `SafeAreaRatios.to_px_rect(width, height)` converts margins with round-half-up and computes inner width/height by subtraction so margins never sum past canvas bounds. Decorative backgrounds may bleed to canvas edges; essential text and swatch labels must stay inside safe area (`within_safe_area` checks `ink_box.is_inside(safe_area_px)`).

## 4. Determinism and atomic writes

1. Never use wall-clock timestamps (`datetime.now`, `time.time`, UUIDs) in manifests, reports, SVG, or HTML. Canonical output bytes must be reproducible.
2. Never call global `random.seed()`. Use `random.Random(derive_seed(options.seed, namespace, index))` with a local `random.Random` instance. Derivation is SHA-256 based so item N is independent of whether items 0..N-1 were skipped.
3. Never iterate over Python `set` when emitting ordered output; sort deterministically. Set `PYTHONHASHSEED` independence in tests.
4. JSON: use `src.contracts.io.canonical_json_text` / `write_json_atomic` (UTF-8 without BOM, `sort_keys=True`, `indent=2`, `allow_nan=False`, LF, trailing newline).
5. PNG: RGB/RGBA mode, `img.save(..., format="PNG", optimize=False, compress_level=6)` with clean metadata (no `tIME`, no EXIF, no embedded source ICC profile).
6. SVG: pure XML with `xml.sax.saxutils.escape` for text and attribute values, fixed float formatting (strip trailing zeros), explicit `viewBox`, fixed element order, LF line endings. Geometric demo SVG also works without raster images; if a user photo is included in SVG, embed it as a PNG base64 `data:` URI.
7. File writes: always go through `src.contracts.io.atomic_write_bytes`, `atomic_write_text`, or `write_json_atomic` (same-directory temp file, `flush` + `os.fsync`, `os.replace`, bounded retries on Windows `PermissionError`, temp cleanup on failure). Never write half-files directly to final paths.

## 5. Fonts and graceful fallback

Resolution order: explicit `font_path` -> environment variable `SHOPCARD_FORGE_FONT` -> OS system font candidates located via `WINDIR` or standard OS font directories -> Pillow default font.

- Pillow version compatibility: try `ImageFont.load_default(size=size)` and catch `TypeError` for older Pillow; use `Image.Resampling.LANCZOS` (available since Pillow 9.1).
- Explicit `font_path` given by user but missing/unloadable: always raise `ForgeError(ErrorCode.FONT_NOT_FOUND, ...)` (exit 4), even when `strict_fonts=False`.
- Glyph coverage: detect missing glyphs (compare rendered glyph bitmap/mask against the `.notdef` glyph for noncharacters, skip whitespace). When required CJK characters lack coverage:
  - `strict_fonts=False` (default): substitute deterministic ASCII functional labels (such as `POINT 01`, `C01 #A3B8CC`) and append warning code `FONT_FALLBACK_ASCII` to artifact/manifest `warnings`. Never render silent tofu boxes or claim full CJK fidelity.
  - `strict_fonts=True`: raise `FONT_GLYPH_MISSING` (exit 4) with a hint to install a CJK font (e.g. Noto Sans CJK SC) or pass `--font`.
- Pure geometric art itself must render without any font.

## 6. Compliance and scoring (constants live in `src/contracts/compliance.py`)

B3 (`src/checker/`) must import and use the contract constants and pure functions rather than redefining numbers:

- `compute_title_metrics(text, byte_encoding=..., count_mode=...)`: `codepoint_count = len(text)`; `utf16_units = len(text.encode("utf-16-le")) // 2`; `comparable_count` follows `pack.title_limits.count_mode` (`codepoint` or `utf16_unit`). `byte_length` counts bytes in `pack.title_limits.byte_encoding` (`utf-8` or `gbk`; unencodable chars conservatively counted as 1 UTF-8 replacement or 2 GBK bytes).
- `TitleCheckResult.passed == (char_ok and byte_ok and lock_ok)`.
- Length lock: `lock_length` is an exact target `comparable_count`. Replacement candidates only qualify if `compute_title_metrics(rep, ...).comparable_count == compute_title_metrics(matched_segment, ...).comparable_count` (and `rep != matched_segment`). If no equal-length candidate exists, leave text unchanged and list the term in `skipped_due_to_lock` (plus an informational/warning issue in `evaluate_compliance` so it is never silent).
- Matching:
  - `substring`: `re.escape(term)` with `re.IGNORECASE` (safe for Chinese and Latin substrings). Avoid bare single-character generic words in packs to prevent false positives; phrase-level entries take precedence by length.
  - `word_boundary`: `(?<![A-Za-z0-9_])` + `re.escape(term)` + `(?![A-Za-z0-9_])` with `re.IGNORECASE` so `best` never matches inside `bestow` or `ambient`.
- `scan_banned_terms` returns one `ComplianceIssue` per distinct `(field, rule)` with all matched `TextSpan`s in `spans` and `suggestions` from `rule.replacements`; `code` is `"BANNED_TERM_" + rule.severity.value.upper()` (i.e. `BANNED_TERM_HIGH`/`MEDIUM`/`LOW`), `category="banned"`, `deduction=DEDUCTIONS[code]`, `severity=SEVERITY_BY_DEDUCTION_CODE[code]`.
- `suggest_replacement` selection algorithm: collect all candidate `(start, end, rule_index, term, replacements)` matches across rules; sort by `(start ascending, span_length descending, rule_index ascending, term ascending)`; greedily accept non-overlapping spans left-to-right (`start >= last_end`). For each accepted span pick the first replacement satisfying length lock and differing from original; otherwise record `skipped_due_to_lock`. `ReplacementResult.__post_init__` verifies non-overlap and exact reconstruction of `text` from `original_text` and `applied`.
- `evaluate_compliance` scores the **original** input title/copy (never silently substitutes `suggested_title` before scoring). `suggested_title` is the deterministic one-click result from `suggest_replacement(title, pack, lock_length=lock_length).text`.
  - Banned scan scope: `title` (if non-empty), `subtitle` (if non-empty, field `"subtitle"`), and each `selling_points[i]` (field `"selling_points[i]"`).
  - Title limit issue codes: `TITLE_CHAR_MIN`, `TITLE_CHAR_MAX` (based on `comparable_count` vs `min_chars`/`max_chars`), `TITLE_BYTE_MAX`, `TITLE_LOCK_MISMATCH` (only when `lock_length is not None and not lock_ok`).
  - Keyword analysis runs on `title` with `score_keywords(title, keywords, pack)`:
    - Strip and dedupe keywords case-insensitively preserving first-seen spelling and order; empty keyword list gives `coverage_ratio=1.0`, `keyword_score=100`, no keyword issues.
    - Keywords containing CJK characters (`U+4E00..U+9FFF`) use casefolded substring count (`haystack.casefold().count(kw.casefold())`); other keywords use word-boundary regex count.
    - `coverage_ratio = round_half_up(10000 * covered / total) / 10000` (4-decimal exact half-up); `keyword_score = compute_keyword_score(coverage_ratio, counts, pack.keyword_policy)`.
    - Issue `KEYWORD_COVERAGE_LOW` (once when `coverage_ratio < policy.min_coverage_ratio`, category `keyword`); `KEYWORD_OVER_REPEAT` (per keyword with `count > policy.max_repeat_count`, `field="title"`); `KEYWORD_DENSITY_HIGH` when `count > 0` and `(count * max(1, len(kw))) / max(1, len(title)) > policy.max_density_ratio`. Set `spans` for repeat/density issues from keyword occurrences.
  - Visual findings when `request.manifest is not None`: for every artifact and `TextBoxLayout`:
    - overflow (`fit_status == OVERFLOW or overflow_px > 0`): code `TEXT_OVERFLOW`, category `overflow`, `field="manifest"`, set `related_artifact_id` and `related_element_id`.
    - low contrast (`not wcag_pass`): code `CONTRAST_BELOW_WCAG`, category `contrast`, same links.
    - outside safe area (`not within_safe_area`): code `SAFE_AREA_INTRUSION`, category `safe_area`, same links.
  - Issue ordering in report: sort deterministically by `(category, -deduction, code, field, related_artifact_id or "", related_element_id or "")` using stable sort.
  - `score = compute_score_from_issues(issues)` (0-100 integer with category caps), `grade = grade_for_score(score)`, `passed = score >= pass_threshold`.
  - `warnings`: merge `manifest.warnings` (when present) with any checker warnings, deduped in first-seen order (so `FONT_FALLBACK_ASCII` appears in the report too).
- Deduction table (`DEDUCTIONS`) and caps (`CATEGORY_CAPS`):

| Code | Category | Deduction | Severity | Category cap |
|---|---|---|---|---|
| `TITLE_CHAR_MIN`, `TITLE_CHAR_MAX`, `TITLE_BYTE_MAX`, `TITLE_LOCK_MISMATCH` | `title` | 20 each | `error` | 40 |
| `BANNED_TERM_HIGH` / `BANNED_TERM_MEDIUM` / `BANNED_TERM_LOW` | `banned` | 15 / 8 / 4 | `error` / `warning` / `warning` | 60 |
| `KEYWORD_COVERAGE_LOW` / `KEYWORD_OVER_REPEAT` / `KEYWORD_DENSITY_HIGH` | `keyword` | 8 / 6 / 6 | `warning` | 24 |
| `TEXT_OVERFLOW` | `overflow` | 10 | `error` | 30 |
| `CONTRAST_BELOW_WCAG` | `contrast` | 10 | `warning` | 30 |
| `SAFE_AREA_INTRUSION` | `safe_area` | 8 | `warning` | 24 |

Grades: `>=90 A`, `>=80 B`, `>=70 C`, `>=60 D`, `<60 F`.
- `render_markdown_report(report)`: deterministic Chinese Markdown report (no timestamps, LF, trailing single `\n`, ends with newline, no absolute paths or emails). Escape `|` as `\|` and replace newlines with spaces inside table cells. Include summary score/grade/passed, title metrics, keyword table, sorted issues with `message_zh` (and code, field, deduction, suggestions), and `suggested_title`.
- `write_reports(report, output_dir, formats=...)`: writes `report.json` (`write_json_atomic` of `report.to_dict()`) and/or `report.md` (`atomic_write_text`) and returns relative filenames in canonical order `("report.json", ...)` then `"report.md"` filtered by requested formats (independent of `formats` tuple order).

## 7. Demo contract alignment across branches

`src/demo_data.py` exposes constants that B1, B2, and B3 must honor so `python -m src.cli demo` demonstrates visible risk detection and length-preserving replacement:

- Chinese packs (`generic`, `pinduoduo`, `taobao_tmall`, `douyin_shop`, `xiaohongshu`) must contain a banned rule with `term="顶级"` (`DEMO_RISK_TERM_ZH`), `category="extreme"`, `severity="high"`, `match_mode="substring"`, `replacements=("优选",)` (`DEMO_RISK_REPLACEMENT_ZH`). Both are 2 codepoints so `--original-title` / `--lock-title-length` succeeds.
- Chinese packs must also include a rule `term="赠"` with `"享"` present in `replacements` (satisfies the user's `"赠" -> "享"` example; longer phrases like `"赠送"` can have their own entries because longest-span-first matching resolves overlap).
- English pack (`shopify_amazon_en`) must contain `term="best"` (`DEMO_RISK_TERM_EN`), `category="extreme"`, `severity="high"`, `match_mode="word_boundary"`, `replacements=("fine",)` (`DEMO_RISK_REPLACEMENT_EN`) — both 4 codepoints.
- Replacement safety invariant: no high or medium banned term may be matched inside any single replacement string when scanned alone. Test this over every `RulePack` entry.
- Default demo (`include_demo_risk=True`) prepends `顶级` (or `best ` in English) to a clean title so the default report flags one high banned term; `suggested_title` removes the risk cleanly. `--clean-demo` produces a clean title from the start.

## 8. Error codes and process exit codes

`ForgeError(code, message, details=..., hint=...)` carries `.code` (`ErrorCode`), `.exit_code`, and `.to_dict()` -> `{"ok": false, "error": {"code", "message", "details", "hint"}}`.

`NotImplementedFeatureError` inherits both `ForgeError` and `NotImplementedError`, with `.code == ErrorCode.NOT_IMPLEMENTED` (`"NOT_IMPLEMENTED"`). Skeleton domain functions raise `not_implemented("<module>.<func>")`. Never return `None`, empty files, or dummy JSON to simulate success.

| Exit code | Meaning / ErrorCodes |
|---|---|
| 0 | Success (including low `score` when no failure gate was requested). |
| 2 | `INVALID_ARGUMENT`, `SCHEMA_VALIDATION_FAILED`, `UNKNOWN_PLATFORM`, `UNKNOWN_ASPECT_RATIO`, `INVALID_COLOR`, `INVALID_SEED` (and argparse usage errors). |
| 3 | `INPUT_NOT_FOUND`, `INVALID_PATH`, `IO_READ_FAILED`, `IO_WRITE_FAILED`, `ATOMIC_WRITE_FAILED`, `MANIFEST_INVALID`, `RULE_PACK_INVALID`, `REPORT_SERIALIZATION_FAILED`. |
| 4 | `FONT_NOT_FOUND`, `FONT_GLYPH_MISSING`, `RENDER_FAILED`. |
| 5 | Compliance gate failure (`--fail-under N` with `score < N`, or `--forbid-banned` with any `category == "banned"` issue). Pipeline returns summary with `gate_passed: false`; `src/cli.py` prints normal summary JSON to stdout and exits 5 (report files already written). Do not print an error envelope to stderr for gate exit 5. |
| 6 | `PACKAGE_VALIDATION_FAILED` (used by `tools/package_validator` when validation fails; it prints findings first). |
| 70 | `NOT_IMPLEMENTED`. |
| 1 | `INTERNAL_ERROR` (unexpected exception; stderr one-line JSON; full traceback only when env `SHOPCARD_FORGE_DEBUG=1`). |

On errors, stdout is empty and stderr receives one single-line compact JSON object produced by `src/cli.py`. Errors raised from schema validation on `manifest.json` in preview loading should use `ErrorCode.MANIFEST_INVALID` (exit 3); explicit `--report` path that does not exist raises `INPUT_NOT_FOUND` (exit 3).

## 9. Frozen CLI summary (`src/contracts/cli_spec.py` is the single source)

- `demo`: `--out-dir` (`out/demo`), `--platform` (`generic`), `--seed` (`42`), `--scale` (`1.0`), `--color-count` (`21`), `--locale` (`None` -> auto by pack language), `--font`, `--strict-fonts`, `--clean-demo`, `--no-svg`, `--fail-under`, `--forbid-banned`.
- `render`: `--input` (required), `--out-dir` (`out/render`), `--platform` (`generic`), `--rules-dir`, `--ratios` (`"1:1,3:4"`), `--kinds` (`"selling_point,color_matrix,sku_compare,geometric_demo"`), `--seed` (`42`), `--scale` (`1.0`), `--font`, `--strict-fonts`, `--no-svg`.
- `check`: required mutex group `--title` or `--input`; optional mutex group `--original-title` or `--lock-title-length`; `--platform`, `--rules-dir`, `--keywords` (CSV), `--manifest`, `--pass-threshold` (`80`), `--fail-under`, `--forbid-banned`, `--out-dir` (default `None`), `--format` (`json`/`markdown`/`both`; default `both` when `--out-dir` is set, else `json`). Without `--out-dir`, stdout is the report body itself (not a summary envelope); with `--out-dir`, reports are written via `write_reports` and stdout is a summary JSON.
- `preview`: `--manifest` (required), `--out` (default `<manifest dir>/preview.html`), `--report` (default auto-detect sibling `report.json` if it exists), `--title` (default `shopcard-forge 离线审图台`).
- Summary `files` paths are POSIX relative paths under `out_dir` (e.g. `images/selling_point-1x1.png`), never absolute personal paths.

## 10. Viewer offline and anti-XSS contract

1. Self-contained single HTML file: PNGs read from `safe_join(manifest_path.parent, art.png_rel_path, must_exist=True)` and verified against both PNG magic bytes `b"\x89PNG\r\n\x1a\n"` and `art.sha256_png` (mismatch raises `MANIFEST_INVALID`). Embed as `data:image/png;base64,...`.
2. JSON payload: `json.dumps(bundle.to_dict(), ensure_ascii=False)` (or canonical text) then replace `<` -> `\u003c`, `>` -> `\u003e`, `&` -> `\u0026`, U+2028 -> `\u2028`, U+2029 -> `\u2029`. Put it in `<script id="scf-data" type="application/json">...</script>`. The data block contains zero literal `<` characters. Extracting with non-greedy regex `<script id="scf-data" type="application/json">(.*?)</script>` and `json.loads` must return exactly `bundle.to_dict()`.
3. Static app script is the second and last script block: case-insensitive `html.lower().count("<script") == 2` and `html.lower().count("</script>") == 2`. Output contains no `http://` or `https://` strings anywhere (do not include `xmlns` SVG namespaces in HTML; draw icons with CSS shapes or plain Unicode symbols). Include CSP meta: `default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`.
4. Front-end JavaScript must not contain `innerHTML`, `outerHTML`, `document.write`, `insertAdjacentHTML`, `eval`, `new Function`, `fetch(`, or `XMLHttpRequest`. Build all user-content DOM with `document.createElement` and `.textContent`. Position overlay boxes in percentage coordinates derived from numeric `art.width`/`art.height` (`x/width*100`) so overlays scale at any viewport size.
5. Features: 4 kind tabs (卖点主图 / 色卡矩阵 / SKU 对比 / 几何演示) plus `1:1`/`3:4` sub-switch (handle missing kind/ratio combos gracefully); safe-area border + thirds grid toggle (`G` key); text box overlay toggle (`B` key) colored by status (green OK, red overflow, amber low contrast, purple dashed outside safe area); issue panel with score/grade/passed, title `<mark>` highlights using merged non-overlapping span intervals (merge overlapping/adjacent intervals deterministically after clamping to `[0, len(text)]`), original vs `suggested_title` preview toggle (pure local state, no clipboard dependency on `file://`), clicking issues with `related_artifact_id` switches to that artifact and highlights `related_element_id` box; warnings banner (including `FONT_FALLBACK_ASCII`) always visible. Clean empty state when `report is None`.
6. `build_preview_html(bundle)` is pure and byte-deterministic for the same `bundle`, always LF (`"\r" not in html` even if user strings contain `\r\n`). `write_preview` writes via `atomic_write_text` and returns `PreviewWriteResult(html_rel_path=output_path.name (normalized relative), artifact_count=len(bundle.manifest.artifacts), embedded_report=bundle.report is not None, sha256_html=sha256 of written file bytes)`.

## 11. Rule pack hot-plug semantics (B1)

- Six builtin JSON files in `src/rules/packs/`: `generic.json`, `pinduoduo.json`, `taobao_tmall.json`, `douyin_shop.json`, `xiaohongshu.json`, `shopify_amazon_en.json`. Pure JSON only, validated by `RulePack.from_dict(data, validate=True)`; wrap pack format/duplicate-term/merge errors in `ForgeError(ErrorCode.RULE_PACK_INVALID, ...)` (exit 3). Duplicate `term` within one pack raises `RULE_PACK_INVALID`.
- `platform_id` inside each JSON must equal its filename stem. Canonical builtin IDs come from `BUILTIN_PLATFORMS` in enum declaration order; `list_platforms()` returns that tuple.
- `normalize_platform(value)` aliases (case-insensitive after `.strip()`): `generic`/`通用`/`default` -> `generic`; `pinduoduo`/`pdd`/`拼多多` -> `pinduoduo`; `taobao_tmall`/`taobao`/`tmall`/`淘宝`/`天猫`/`淘宝/天猫`/`淘宝天猫` -> `taobao_tmall`; `douyin_shop`/`douyin`/`抖店`/`抖音`/`抖音小店` -> `douyin_shop`; `xiaohongshu`/`xhs`/`小红书` -> `xiaohongshu`; `shopify_amazon_en`/`shopify`/`amazon`/`英文站`/`shopify/amazon` -> `shopify_amazon_en`. Custom slug matching `^[a-z][a-z0-9_]{0,31}$` is returned as-is only when `load_rule_pack(..., pack_dir=...)` has `pack_dir/<slug>.json` (otherwise `UNKNOWN_PLATFORM`). Reject path traversal (`..`, `/`, `\`, empty, non-string) with `UNKNOWN_PLATFORM`.
- `load_rule_pack(platform, pack_dir=None, overrides=None)`: resolve builtin `platform_id` via `normalize_platform` if builtin alias, or custom slug if `pack_dir/<slug>.json` exists. Candidate external file: `<pack_dir>/<platform_id>.json`; if `pack_dir` is given and that file exists, load it (must still be valid `RulePack`; allow its `platform_id` to equal requested `platform_id`, reject mismatched `platform_id` inside external file as `RULE_PACK_INVALID`); otherwise fall back to builtin `<src/rules/packs>/<platform_id>.json`. If `overrides` is given, deep-merge: dicts merge recursively, lists and scalars replace wholesale; re-validate merged dict through `RulePack.from_dict(merged, validate=True)` wrapped in `RULE_PACK_INVALID` on failure. Keep `platform_id` matching the requested platform (if `overrides` tries to change `platform_id` to another invalid value reject, or force back to requested platform before validation — choose forcing `platform_id` to requested resolved `platform_id` for deterministic per-platform override behavior).
- Pack content requirements:
  - All 5 Chinese-language packs (`generic` + 4 Chinese platforms) have non-empty `extreme`, `efficacy`, `inducement`, `diversion` categories (at least 50 distinct terms for platform packs, at least 40 for `generic`), original curated phrases with sensible replacements; `platform` category optional. Avoid bare `"最"` or `"一"` single-character triggers that flag innocent words like `"最近"` or `"一次"`.
  - `shopify_amazon_en` has non-empty English terms across those four categories (at least 30 distinct terms); single-word ASCII terms use `word_boundary` by default.
  - `title_limits` sets explicit `min_chars`, `max_chars`, `max_bytes` (non-null on packs to exercise byte checks, e.g. UTF-8 byte cap derived conservatively from chars), `byte_encoding`, `count_mode` (`codepoint` for Chinese packs, `utf16_unit` or `codepoint` documented for English). Values are original conservative engineering heuristics, not scraped proprietary documents; say so in `source_note`.
  - `safe_area_1x1` and `safe_area_3x4` use platform-appropriate conservative ratios (e.g. extra bottom margin where shopping overlays sit); `canvas_presets` gives exact 1080x1080 and 1080x1440 (or other exact ratio dimensions) for both ratios.

## 12. WorkBuddy Skill, expert packages, and package_validator (B5)

Verified local WorkBuddy interface facts (re-implemented from scratch, never copied code):

- Expert manifest lives at `<pkg>/.workbuddy-plugin/plugin.json`. Local `register_expert.py` accepts both `.workbuddy-plugin` and `.codebuddy-plugin`; our default uses `.workbuddy-plugin`. Optional `codebuddy_compat=True` in `build_packages` mirrors `.workbuddy-plugin/plugin.json` to `.codebuddy-plugin/plugin.json` **inside staged build directories only** (never committed to `experts/` source).
- Fields in `plugin.json`:
  - `name` and `plugin` both equal kebab-case package name starting with `hetun-`; `version` semver; `description` non-empty English one-liner; `author`: `{"name": "hetun925"}` (**no `email` key**); `license`: `"MIT"`; `homepage`: `"https://github.com/hetun925/shopcard-forge"`.
  - `expertType`: `"agent"` or `"team"`; `agentName` (non-generic, never bare `"team-lead"`); `agents`: `["./agents/<agentName>.md", ...]`; `skills`: `["./skills/hetun-shopcard-forge"]`.
  - `displayName` `{en, zh}`, `profession` `{en, zh}`, `displayDescription` `{en, zh}` with `40 <= len(zh) <= 50` and Chinese characters present; for team `profession == displayName` (both zh and en).
  - `avatar`: relative path like `"avatars/expert.png"` (agent) or `"avatars/team.png"` (team); every referenced avatar (including `members[].avatar`) must exist in the package, decode via Pillow as format `PNG`, be exactly 512x512 px, and be at most `500 * 1024` (512000) bytes. Team has 5 distinct avatar files (`team.png` + 4 member avatars); agent has `avatars/expert.png`.
  - `categoryId`: `"07-SalesCommerce"` (valid official category ID).
  - `tags`: exactly 3 dicts `{"en": ..., "zh": ...}`, all non-empty, unique `zh`.
  - `quickPrompts`: exactly 3 dicts `{"en": ..., "zh": ...}`, all non-empty; `defaultInitPrompt` dict `{en, zh}` equals `quickPrompts[0]` as a whole dict (`==` in Python / JSON value equality for both languages).
- Consumer-facing `displayName` values use plain functional wording (大白话): solo `电商主图制作`; team `电商主图专家团`; team member display names use the functional roles `操盘团长`, `文案`, `合规风控`, `视觉策划` (with non-generic `profession` strings such as `电商主图操盘`, `卖点文案策划`, `平台合规风控`, `电商视觉策划` — not identical to displayName).
- Identifiers (locked):
  - Skill: `hetun-shopcard-forge` at `skills/hetun-shopcard-forge/` (`SKILL.md` at skill root).
  - Solo expert directory `experts/hetun-shopcard-maker/`: `name=plugin=hetun-shopcard-maker`, `agentName=hetun-shopcard-maker`, `agents/hetun-shopcard-maker.md`.
  - Team directory `experts/hetun-shopcard-team/`: `name=plugin=hetun-shopcard-team`, `agentName=teamInfo.leadAgent=settings.agent=hetun-shopcard-team-lead`; member IDs:
    - lead `hetun-shopcard-team-lead` (`role="lead"`, in `members`, `teamInfo.leadAgent`, **not** in `teamInfo.memberAgents`)
    - `hetun-shopcard-copywriter` (`role="member"`, 文案)
    - `hetun-shopcard-compliance` (`role="member"`, 合规风控)
    - `hetun-shopcard-visual` (`role="member"`, 视觉策划)
  - Team double alignment: exactly 1 `role=="lead"` in `members`; `lead.id == teamInfo.leadAgent == plugin.agentName == settings.json["agent"]`; `lead.id not in teamInfo.memberAgents`; `Counter(teamInfo.memberAgents) == Counter(m.id for m in members if m.role == "member")` (no duplicates or omissions); set of `{m.id for m in members}` equals set of agent MD filename stems equals set of `./agents/<id>.md` paths declared in `plugin.agents` (relative normalized). Team `settings.json` is exactly `{"agent": "hetun-shopcard-team-lead"}`. Each `members[]` entry has `id`, `displayName` `{en,zh}`, `profession` `{en,zh}`, `avatar`, `role`.
  - `experts/` source trees intentionally do **not** commit duplicate copies of `skills/` or `src/`; `assemble.py` copies them into staged package directories during `build_packages`. Validator `validate_expert` expects a complete (assembled) package directory and flags missing `skills/.../SKILL.md` when run on unassembled source.

- Agent MD files (`agents/<id>.md`):
  - Frontmatter delimited by `---` on line 1 and closing `---`; `name` equal to filename stem; non-empty `description` (English description is fine and matches official spec; must be double-quoted); `displayName` and `profession` nested `{en, zh}` maps; `maxTurns` integer (lead 160, members 50, solo 80); optional `skills: ["hetun-shopcard-forge"]`; **must not contain `tools`** (forbidden by official validator).
  - Frontmatter syntax strict subset (zero PyYAML dependency): UTF-8 LF, no tabs, `key: value` with exactly one space after colon, double-quoted strings parsed via JSON string decoding (`json.loads`), single-level or two-level nested maps with 2-space indentation, block sequences (`  - "..."`) and inline string lists (`["a", "b"]`), booleans `true`/`false`, plain integers. Any string value containing `:` or `#` must be double-quoted. Do not use block scalars `|` or `>`.
  - Team prompts (original wording written by B5) must instruct real WorkBuddy collaboration: lead creates team via `TeamCreate`, spawns members via `Agent` with `name` and `subagent_type` set to exact member Agent ID (MD stem), routes cross-member messages through lead via `SendMessage`, never simulates or ghost-writes member professional outputs, never spawns self, uses member conclusion from corresponding member, waits for required parallel members before proceeding; member MDs explicitly require returning results to lead via `SendMessage`. Include capability tables, preset workflows with parallel/serial phases, and a single-agent direct routing table.

- `SKILL.md` frontmatter:
  - Required `name: "hetun-shopcard-forge"` (or `name: "..."` kebab-case starting `hetun-`), `description` double-quoted non-empty without `<` or `>`, `version: "0.1.0"` (required semver string), plus `license: "MIT"`, `author: "hetun925"`, `examples` list of at most 3 double-quoted strings (and at most 3 items — can be 3, not omitted only if you choose, validator checks `examples` present with `0..3` items — **make `examples` required and length <= 3** for this repo). Same strict colon-space/quoting/tab/LF rules. Do not create a second `SKILL.md` at repository root.
  - Body: original Chinese (with concise English pointers) instructions for running `python "${CODEBUDDY_SKILL_DIR}/scripts/run_forge.py" ...` or direct script path cross-platform (`python <skill_dir>/scripts/run_forge.py ...`), collecting product inputs, running `demo`, `render`, `check` (including `--original-title` lock), `preview`, reading `manifest.json`/`report.json`, reporting font warnings honestly, linking generated PNG/SVG/HTML to the user, and never claiming `NOT_IMPLEMENTED` output is a finished image.

- `run_forge.py` bootstrap (in `skills/hetun-shopcard-forge/scripts/`):
  - Resolve `here = Path(__file__).resolve()`. Check candidate roots `here.parents[1]` (assembled skill root containing `src/cli.py`) and `here.parents[3]` (repo root for `skills/<skill>/scripts/run_forge.py`). Pick the first candidate where `candidate / "src" / "cli.py"` is a file, insert `str(candidate)` at `sys.path[0]`, import `src.cli`, run `raise SystemExit(src.cli.main(sys.argv[1:]))`. If none found, print clear error to stderr and exit 3. Works from any current working directory without installation.

- Four-way naming consistency (lock as validator rule `NAME_4WAY_MISMATCH`):
  - Package level: `Path(dir).name` (or single ZIP top-level directory name) == `zip_path.stem` when checking a ZIP == `plugin["name"]` == `plugin["plugin"]`. In directory mode (without ZIP) enforce `Path(dir).name == plugin["name"] == plugin["plugin"]`; when `zip_path` is passed also enforce `zip_path.stem` equals that same value.
  - Main agent chain: `plugin["agentName"]` == `Path` stem of the corresponding `agents/<agentName>.md` == that MD's frontmatter `name` == `settings.json["agent"]` for team (for agent type use 4th anchor `plugin["agents"]` entry stem or declared path basename without `.md`, which is `agentName` itself).
  - Team member chain: `members[].id` == member MD stem == member MD frontmatter `name` == `teamInfo.leadAgent` (for lead) or membership in `teamInfo.memberAgents` (for non-lead).

- Deterministic ZIP and byte verification:
  - Staged source trees exclude `.git`, `__pycache__`, `*.pyc`, `.DS_Store`, `Thumbs.db`, `.gitkeep`, `.pytest_cache`, `.workbuddy-build`. Everything else inside the staged package directory is included, including `.workbuddy-plugin/` (whitelist dot-directories explicitly rather than skipping all dot names).
  - Archive names are `<package_name>/<relative posix path>` (single top-level directory `<package_name>/`, forward slashes, no absolute paths, no `..`). For skill ZIP: `<skill_name>/SKILL.md` at top of the package folder.
  - Deterministic `ZipInfo`: `date_time=(1980, 1, 1, 0, 0, 0)`, `create_system=3`, `external_attr=(0o100644 << 16)`, `compress_type=zipfile.ZIP_DEFLATED`, `compresslevel=9` (pass `compresslevel=9` to `ZipFile(..., "w", compression=..., compresslevel=9)`), entries sorted by `arcname`. Two builds produce identical ZIP SHA-256.
  - `validate_zip(zip_path, source_dir)` checks: expected top-level prefix `<source_dir.name>/`; no duplicate names, backslashes, leading `/`, drive letters, or `..`; exact set equality of ZIP file entries vs source files (no missing, no extra); catch `zipfile.BadZipFile` into `ZIP_CRC_MISMATCH` finding instead of crashing; for each entry `zf.read(info)` then verify `len(data) == info.file_size`, `(zlib.crc32(data) & 0xffffffff) == info.CRC`, and `data == (source_dir / rel).read_bytes()` byte-for-byte. Report findings with relative paths only.

- Frozen dataclasses in `tools/package_validator/api.py` (do not change their fields or signatures):
  - `ValidationFinding(code: str, message: str, path: str = "", severity: str = "error")` with `to_dict()`.
  - `ValidationReport(package_kind: str, target: str, valid: bool, errors: tuple[ValidationFinding, ...] = (), warnings: tuple[ValidationFinding, ...] = (), checked_files: int = 0)` with `from_findings(...)` classmethod and `to_dict()`. `valid` must equal `len(errors) == 0` (warnings are allowed while `valid=True`).
  - `BuiltPackage(kind: str, name: str, zip_rel_path: str, sha256: str, size_bytes: int, valid: bool)` (`zip_rel_path` relative to `output_dir`, e.g. `"hetun-shopcard-forge.zip"`).
  - `BuildResult(output_dir_name: str, packages: tuple[BuiltPackage, ...] = (), reports: tuple[ValidationReport, ...] = (), ok: bool = False)` (`output_dir_name` is `Path(output_dir).name`, not an absolute path; `ok` must equal `bool(packages) and all(p.valid for p in packages)`).
- `package_validator` findings & exit behavior:
  - Use `ValidationReport.from_findings(package_kind, target, findings, checked_files=...)` where `target` is package name or ZIP filename stem (never absolute path) and finding `path` fields are package-relative.
  - Each function (`validate_skill`, `validate_expert`, `validate_zip`) **returns** a `ValidationReport` (does not raise on ordinary validation failures); only invalid API arguments raise `ForgeError`.
  - `build_packages(repo_root, output_dir, *, codebuddy_compat=False)` assembles skill + solo expert + team into clean staging under a temp directory (or temp subdir of `output_dir` removed afterwards), runs full validation on each staged directory and each built ZIP against its staged source dir, writes the 3 deterministic ZIPs into `output_dir` using atomic file writes (`atomic_write_bytes` of the built zip bytes), and returns `BuildResult`. `output_dir` final content contains the 3 `.zip` deliverables.
  - `main(argv)` subcommands (`argparse`, `allow_abbrev=False`): `skill --path DIR [--zip ZIP]`, `expert --path DIR [--zip ZIP]`, `zip --zip ZIP --source DIR`, `build --repo-root PATH --out-dir DIR [--codebuddy-compat]`. Print canonical JSON summary to stdout (reports serialized with `to_dict()`). Return 0 only when all validation reports `valid=True` and build `ok=True`; on validation failure return `EXIT_PACKAGE_VALIDATION` (6) (do not raise for ordinary invalid packages); catch `ForgeError` in `main` or let `__main__.py` handle it with `err.exit_code` (return int from `main`, never swallow errors into exit 0).

- Avatars (`tools/package_validator/avatars.py`): pure offline Pillow script generating 512x512 PNG avatars (draw at 1024x1024 and downsample with LANCZOS for smooth edges, flat vector-like geometric composition, role-specific symbols: layered main-image card for solo, central hub + 4 quadrants for team, distinct iconography for copy/compliance shield/visual palette). Fixed colors, no text font dependency required (use geometric glyphs/shapes only so avatars never depend on fonts!), no timestamps, deterministic bytes, well under 500 KiB. Commit the generated PNG files into `experts/**/avatars/` so they exist as real files in git.

## 13. READMEs, examples, CI (B5)

- `README.md` (English primary) and `README.zh-CN.md` (Chinese): cross-link each other, both link `https://github.com/hetun925/shopcard-forge`, maintainer `hetun925`, MIT, Python >=3.10 + Pillow. Document zero-install commands, input JSON schema fields, rule hot-plug, length lock, font fallback, determinism, atomic writes, viewer features/security, Skill and dual expert forms, `package_validator` usage, and the architecture/contract freeze rule. Include honest project status (contracts locked in Stage 0; feature completion tracked by branches). Include the release category table with **market display category** and **service category (一级 → 二级)** listed separately for each of Skill, solo expert, and team:
  - Skill `hetun-shopcard-forge`: market `效率工具 / 电商运营` (alternative `设计创意 → 电商视觉`), service `电商服务 → 商品主图与视觉制作`.
  - Solo `hetun-shopcard-maker` (`categoryId: 07-SalesCommerce`): market `销售与电商 / 电商运营工具`, service `商务服务 → 电商视觉设计`.
  - Team `hetun-shopcard-team` (`categoryId: 07-SalesCommerce`): market `销售与电商 / 电商增长与合规`, service `商务服务 → 电商全案视觉与合规`.
- `examples/`: `product.zh-CN.json`, `product.en.json`, `custom_rule_pack.example.json` (all pass their JSON Schemas; use `ProductSpec.from_dict`/`RulePack.from_dict` and write via `write_json_atomic`), plus `examples/README.md` explaining synthetic fictional data and commands. No generated demo output committed.
- `.github/workflows/ci.yml`: `permissions: contents: read`, triggers on `push`, `pull_request`, `workflow_dispatch`, `actions/checkout@v4` with `persist-credentials: false`, `actions/setup-python@v5`, matrix `os: [ubuntu-latest, windows-latest, macos-latest]` × `python-version: ["3.10", "3.12"]` plus a Python `3.13` job (or include `"3.13"` on ubuntu via `include:`). Install only Pillow (`python -m pip install "Pillow>=9.1"`), run `shell: bash` steps:
  - `python tools/check_repo_hygiene.py`
  - `python -m unittest discover -s tests -t . -v`
  - `python -m src.cli demo --out-dir "$RUNNER_TEMP/demo-a"` and `demo-b`, then a Python script comparing relative file sets and SHA-256 of every file between `demo-a` and `demo-b` (byte-identical proof in CI)
  - `python -m tools.package_validator build --repo-root . --out-dir "$RUNNER_TEMP/packages"`

## 14. Test isolation rules (prevent parallel branch failures)

- Main contract tests in `tests/contracts/` never assert that domain functions remain unimplemented; they mock `src.pipeline.*` handlers to raise `not_implemented(...)` when testing exit code 70.
- Branch tests in `tests/rules/`, `tests/renderer/`, `tests/checker/`, `tests/viewer/`, `tests/skill_docs/` must pass without sibling branches implemented. Do not call sibling domain APIs expecting them to work; use `src.demo_data.make_demo_product`, local fixtures, `src/contracts/` types, and `unittest.mock.patch` on sibling boundaries when needed.
- Every branch must run `python -m unittest discover -s tests -t . -v` and `python tools/check_repo_hygiene.py` inside its own worktree before committing.
