"""Frozen public API for the compliance checker. Owned by feat/compliance-checker."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Sequence

from src.contracts import (
    DEDUCTIONS,
    SEVERITY_BY_DEDUCTION_CODE,
    WCAG_LARGE_TEXT,
    WCAG_NORMAL_TEXT,
    ComplianceIssue,
    ComplianceReport,
    ComplianceRequest,
    ErrorCode,
    FitStatus,
    ForgeError,
    KeywordCount,
    KeywordReport,
    MatchMode,
    ReplacementCandidate,
    ReplacementResult,
    ReportFormat,
    RulePack,
    Severity,
    TextSpan,
    TitleCheckResult,
    TitleMetrics,
    atomic_write_text,
    compute_keyword_score,
    compute_score_from_issues,
    compute_title_metrics,
    grade_for_score,
    round_half_up,
    write_json_atomic,
)
from src.contracts.compliance import SCORING_POLICY_VERSION
from src.contracts.rules import BannedTermRule

_ASCII_WORD_LEFT = r"(?<![A-Za-z0-9_])"
_ASCII_WORD_RIGHT = r"(?![A-Za-z0-9_])"

_TERM_CATEGORY_ZH: dict[str, str] = {
    "extreme": "极限用语",
    "efficacy": "功效夸大宣传用语",
    "inducement": "诱导互动营销用语",
    "diversion": "站外导流用语",
    "platform": "平台限制用语",
}

_TERM_CATEGORY_EN: dict[str, str] = {
    "extreme": "extreme/superlative claim",
    "efficacy": "exaggerated efficacy claim",
    "inducement": "promotional inducement phrase",
    "diversion": "off-platform diversion phrase",
    "platform": "platform-restricted phrase",
}


def _clean_inline(value: object) -> str:
    text = "" if value is None else str(value)
    cleaned = "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)
    return " ".join(cleaned.split())


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 3)] + "..."


def _md_cell(value: object) -> str:
    if value is None:
        raw = "-"
    elif isinstance(value, bool):
        raw = "是" if value else "否"
    else:
        raw = str(value)
    raw = raw.replace("\r", " ").replace("\n", " ").replace("\t", " ").replace("`", "'")
    raw = "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in raw)
    return raw.replace("|", "\\|")


def _bool_zh(value: bool) -> str:
    return "是" if value else "否"


def _check_non_negative_int(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            f"{name} must be a non-negative integer",
            details={"field": name},
        )


def _term_regex(rule: BannedTermRule) -> re.Pattern[str]:
    mode = getattr(rule.match_mode, "value", rule.match_mode)
    escaped = re.escape(rule.term)
    if mode == MatchMode.WORD_BOUNDARY.value:
        return re.compile(_ASCII_WORD_LEFT + escaped + _ASCII_WORD_RIGHT, re.IGNORECASE)
    return re.compile(escaped, re.IGNORECASE)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _keyword_count_and_spans(text: str, keyword: str) -> tuple[int, tuple[TextSpan, ...]]:
    """Count keyword occurrences and return matching spans under the same occurrence semantics."""
    if not keyword or not text:
        return 0, ()
    if _has_cjk(keyword):
        folded_chars: list[str] = []
        index_map: list[int] = []
        for idx, ch in enumerate(text):
            piece = ch.casefold()
            folded_chars.append(piece)
            if piece:
                index_map.extend([idx] * len(piece))
        haystack = "".join(folded_chars)
        needle = keyword.casefold()
        if not needle:
            return 0, ()
        count = 0
        spans: list[TextSpan] = []
        pos = 0
        while True:
            found = haystack.find(needle, pos)
            if found < 0:
                break
            start = index_map[found]
            end = index_map[found + len(needle) - 1] + 1
            if end > start:
                count += 1
                spans.append(TextSpan(start=start, end=end))
            pos = found + len(needle)
        return count, tuple(spans)
    pattern = _ASCII_WORD_LEFT + re.escape(keyword) + _ASCII_WORD_RIGHT
    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    return len(matches), tuple(TextSpan(start=m.start(), end=m.end()) for m in matches)


def _keyword_spans(text: str, keyword: str) -> tuple[TextSpan, ...]:
    return _keyword_count_and_spans(text, keyword)[1]


def _make_deduction_issue(
    code: str,
    *,
    category: str,
    field: str,
    message_zh: str,
    message_en: str,
    spans: tuple[TextSpan, ...] = (),
    suggestions: tuple[str, ...] = (),
    related_artifact_id: str | None = None,
    related_element_id: str | None = None,
) -> ComplianceIssue:
    return ComplianceIssue(
        code=code,
        category=category,
        severity=SEVERITY_BY_DEDUCTION_CODE[code],
        field=field,
        message_zh=_truncate(message_zh, 500),
        message_en=_truncate(message_en, 500),
        deduction=DEDUCTIONS[code],
        spans=spans,
        suggestions=tuple(suggestions),
        related_artifact_id=related_artifact_id,
        related_element_id=related_element_id,
    )


def count_title(text: str, pack: RulePack) -> TitleMetrics:
    if not isinstance(text, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "text must be a string")
    limits = pack.title_limits
    return compute_title_metrics(
        text,
        byte_encoding=limits.byte_encoding,
        count_mode=limits.count_mode,
    )


def lock_length_from_original(original: str, pack: RulePack) -> int:
    return count_title(original, pack).comparable_count


def check_title(
    title: str,
    pack: RulePack,
    *,
    lock_length: int | None = None,
    field: str = "title",
) -> TitleCheckResult:
    if not isinstance(title, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "title must be a string", details={"field": field})
    limits = pack.title_limits
    metrics = count_title(title, pack)
    char_ok = limits.min_chars <= metrics.comparable_count <= limits.max_chars
    byte_ok = limits.max_bytes is None or metrics.byte_count <= limits.max_bytes
    if lock_length is not None:
        _check_non_negative_int(lock_length, "lock_length")
        lock_ok = metrics.comparable_count == lock_length
    else:
        lock_ok = True
    passed = char_ok and byte_ok and lock_ok
    return TitleCheckResult(
        metrics=metrics,
        min_chars=limits.min_chars,
        max_chars=limits.max_chars,
        max_bytes=limits.max_bytes,
        char_ok=char_ok,
        byte_ok=byte_ok,
        lock_length=lock_length,
        lock_ok=lock_ok,
        passed=passed,
    )


def scan_banned_terms(
    text: str,
    pack: RulePack,
    *,
    field: str = "title",
) -> tuple[ComplianceIssue, ...]:
    if not isinstance(text, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "text must be a string")
    if not text:
        return ()
    collected: list[tuple[int, int, ComplianceIssue]] = []
    for rule_index, rule in enumerate(pack.banned_terms):
        spans = tuple(
            TextSpan(start=match.start(), end=match.end())
            for match in _term_regex(rule).finditer(text)
        )
        if not spans:
            continue
        code = "BANNED_TERM_" + rule.severity.value.upper()
        sev = SEVERITY_BY_DEDUCTION_CODE[code]
        ded = DEDUCTIONS[code]
        cat_value = getattr(rule.category, "value", str(rule.category))
        kind_zh = _TERM_CATEGORY_ZH.get(cat_value, "风险词")
        kind_en = _TERM_CATEGORY_EN.get(cat_value, "restricted term")
        term_display = _clean_inline(rule.term)
        hits = len(spans)
        message_zh = _truncate(
            f"{field} 命中{kind_zh}「{term_display}」（{rule.severity.value} 风险，共 {hits} 处，{rule.category.value} 类）",
            480,
        )
        message_en = _truncate(
            f"Field '{field}' contains {kind_en} '{term_display}' ({rule.severity.value} severity, {hits} occurrence(s))",
            480,
        )
        if len(message_zh) < 1 or len(message_en) < 1 or sev is None:
            continue
        issue = ComplianceIssue(
            code=code,
            category="banned",
            severity=sev,
            field=field,
            message_zh=message_zh,
            message_en=message_en,
            deduction=ded,
            spans=spans,
            suggestions=tuple(rule.replacements),
            related_artifact_id=None,
            related_element_id=None,
        )
        collected.append((spans[0].start, rule_index, issue))
    collected.sort(key=lambda item: (item[0], item[1]))
    return tuple(item[2] for item in collected)


def suggest_replacement(
    text: str,
    pack: RulePack,
    *,
    lock_length: int | None = None,
) -> ReplacementResult:
    if not isinstance(text, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "text must be a string")
    if lock_length is not None:
        _check_non_negative_int(lock_length, "lock_length")

    matches: list[tuple[int, int, int, BannedTermRule]] = []
    for rule_index, rule in enumerate(pack.banned_terms):
        for match in _term_regex(rule).finditer(text):
            matches.append((match.start(), match.end(), rule_index, rule))
    matches.sort(key=lambda item: (item[0], -(item[1] - item[0]), item[2], item[3].term))

    accepted: list[tuple[int, int, int, BannedTermRule]] = []
    last_end = 0
    for start, end, rule_index, rule in matches:
        if start >= last_end:
            accepted.append((start, end, rule_index, rule))
            last_end = end

    applied: list[ReplacementCandidate] = []
    skipped: list[str] = []
    seen_skipped: set[str] = set()
    for start, end, _rule_index, rule in accepted:
        segment = text[start:end]
        segment_comparable = count_title(segment, pack).comparable_count
        chosen: str | None = None
        for rep in rule.replacements:
            if rep == segment:
                continue
            if lock_length is None or count_title(rep, pack).comparable_count == segment_comparable:
                chosen = rep
                break
        if chosen is not None:
            applied.append(ReplacementCandidate(start=start, end=end, original=segment, replacement=chosen))
        elif rule.term not in seen_skipped:
            seen_skipped.add(rule.term)
            skipped.append(rule.term)

    pieces: list[str] = []
    cursor = 0
    for item in applied:
        pieces.append(text[cursor:item.start])
        pieces.append(item.replacement)
        cursor = item.end
    pieces.append(text[cursor:])
    result_text = "".join(pieces)
    return ReplacementResult(
        original_text=text,
        text=result_text,
        applied=tuple(applied),
        skipped_due_to_lock=tuple(skipped),
    )


def score_keywords(
    text: str,
    keywords: Sequence[str],
    pack: RulePack,
) -> KeywordReport:
    if not isinstance(text, str):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "text must be a string")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in keywords:
        if not isinstance(item, str):
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, "each keyword must be a string")
        stripped = item.strip()
        if not stripped:
            continue
        folded = stripped.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        cleaned.append(stripped)

    if not cleaned:
        return KeywordReport(
            total_keywords=0,
            counts=(),
            covered_keywords=(),
            missing_keywords=(),
            coverage_ratio=1.0,
            max_single_count=0,
            keyword_score=100,
        )

    counts: list[KeywordCount] = []
    covered: list[str] = []
    missing: list[str] = []
    for kw in cleaned:
        n, _ = _keyword_count_and_spans(text, kw)
        counts.append(KeywordCount(keyword=kw, count=n))
        if n > 0:
            covered.append(kw)
        else:
            missing.append(kw)

    total = len(cleaned)
    coverage_ratio = round_half_up(10000.0 * len(covered) / total) / 10000
    counts_tuple = tuple(counts)
    keyword_score = compute_keyword_score(coverage_ratio, counts_tuple, pack.keyword_policy)
    return KeywordReport(
        total_keywords=total,
        counts=counts_tuple,
        covered_keywords=tuple(covered),
        missing_keywords=tuple(missing),
        coverage_ratio=coverage_ratio,
        max_single_count=max(item.count for item in counts_tuple),
        keyword_score=keyword_score,
    )


def evaluate_compliance(request: ComplianceRequest) -> ComplianceReport:
    pack = request.pack
    title = request.title
    title_check = check_title(title, pack, lock_length=request.lock_length, field="title")
    keyword_report = score_keywords(title, request.keywords, pack)

    issues: list[ComplianceIssue] = []
    limits = pack.title_limits
    metrics = title_check.metrics
    mode_label = metrics.count_mode.value
    enc_label = metrics.byte_encoding.value

    if metrics.comparable_count < limits.min_chars:
        issues.append(
            _make_deduction_issue(
                "TITLE_CHAR_MIN",
                category="title",
                field="title",
                message_zh=(
                    f"标题主口径字符数 {metrics.comparable_count}（{mode_label}）低于下限 {limits.min_chars}"
                ),
                message_en=(
                    f"Title comparable length {metrics.comparable_count} ({mode_label}) is below minimum {limits.min_chars}"
                ),
            )
        )
    if metrics.comparable_count > limits.max_chars:
        issues.append(
            _make_deduction_issue(
                "TITLE_CHAR_MAX",
                category="title",
                field="title",
                message_zh=(
                    f"标题主口径字符数 {metrics.comparable_count}（{mode_label}）超过上限 {limits.max_chars}"
                ),
                message_en=(
                    f"Title comparable length {metrics.comparable_count} ({mode_label}) exceeds maximum {limits.max_chars}"
                ),
            )
        )
    if not title_check.byte_ok and limits.max_bytes is not None:
        issues.append(
            _make_deduction_issue(
                "TITLE_BYTE_MAX",
                category="title",
                field="title",
                message_zh=(
                    f"标题字节数 {metrics.byte_count}（编码 {enc_label}）超过上限 {limits.max_bytes} 字节"
                ),
                message_en=(
                    f"Title byte length {metrics.byte_count} ({enc_label}) exceeds max_bytes {limits.max_bytes}"
                ),
            )
        )
    if request.lock_length is not None and not title_check.lock_ok:
        issues.append(
            _make_deduction_issue(
                "TITLE_LOCK_MISMATCH",
                category="title",
                field="title",
                message_zh=(
                    f"标题长度锁未对齐：实际主口径长度 {metrics.comparable_count}，目标 lock_length {request.lock_length}"
                ),
                message_en=(
                    f"Title length lock mismatch: comparable_count={metrics.comparable_count}, "
                    f"target lock_length={request.lock_length}"
                ),
            )
        )

    if title:
        issues.extend(scan_banned_terms(title, pack, field="title"))
    if request.subtitle:
        issues.extend(scan_banned_terms(request.subtitle, pack, field="subtitle"))
    for index, point in enumerate(request.selling_points):
        if point:
            issues.extend(scan_banned_terms(point, pack, field=f"selling_points[{index}]"))

    replacement = suggest_replacement(title, pack, lock_length=request.lock_length)
    if replacement.skipped_due_to_lock:
        terms_display = _truncate("、".join(_clean_inline(t) for t in replacement.skipped_due_to_lock), 200)
        issues.append(
            ComplianceIssue(
                code="REPLACE_SKIPPED_BY_LOCK",
                category="title",
                severity=Severity.INFO,
                field="title",
                message_zh=(
                    f"因长度锁 lock_length={request.lock_length} 限制，以下风险词未自动替换、已保留原文：{terms_display}"
                ),
                message_en=(
                    f"Skipped automatic replacement under lock_length={request.lock_length} for terms: {terms_display}"
                ),
                deduction=0,
                spans=(),
                suggestions=(),
            )
        )

    policy = pack.keyword_policy
    if keyword_report.coverage_ratio < policy.min_coverage_ratio:
        missing_display = _truncate("、".join(_clean_inline(k) for k in keyword_report.missing_keywords), 240)
        issues.append(
            _make_deduction_issue(
                "KEYWORD_COVERAGE_LOW",
                category="keyword",
                field="title",
                message_zh=(
                    f"标题关键词覆盖率 {keyword_report.coverage_ratio} 低于阈值 {policy.min_coverage_ratio}，"
                    f"未覆盖关键词：{missing_display}"
                ),
                message_en=(
                    f"Keyword coverage ratio {keyword_report.coverage_ratio} is below {policy.min_coverage_ratio}; "
                    f"missing keywords: {missing_display}"
                ),
            )
        )
    for item in keyword_report.counts:
        kw = item.keyword
        n = item.count
        kw_display = _clean_inline(kw)
        spans = _keyword_spans(title, kw) if n > 0 else ()
        if n > policy.max_repeat_count:
            issues.append(
                _make_deduction_issue(
                    "KEYWORD_OVER_REPEAT",
                    category="keyword",
                    field="title",
                    message_zh=f"关键词「{kw_display}」在标题出现 {n} 次，超过重复上限 {policy.max_repeat_count} 次",
                    message_en=(
                        f"Keyword '{kw_display}' repeats {n} times in title, above max_repeat_count "
                        f"{policy.max_repeat_count}"
                    ),
                    spans=spans,
                )
            )
        density = (n * max(1, len(kw))) / max(1, len(title))
        if n > 0 and density > policy.max_density_ratio:
            issues.append(
                _make_deduction_issue(
                    "KEYWORD_DENSITY_HIGH",
                    category="keyword",
                    field="title",
                    message_zh=(
                        f"关键词「{kw_display}」在标题密度 {density:.4f} 超过阈值 {policy.max_density_ratio}（出现 {n} 次）"
                    ),
                    message_en=(
                        f"Keyword '{kw_display}' density {density:.4f} in title exceeds max_density_ratio "
                        f"{policy.max_density_ratio} (count={n})"
                    ),
                    spans=spans,
                )
            )

    if request.manifest is not None:
        for art in request.manifest.artifacts:
            safe_rect = art.safe_area_px
            for box in art.text_boxes:
                if box.overflow_px > 0 or box.fit_status is FitStatus.OVERFLOW:
                    issues.append(
                        _make_deduction_issue(
                            "TEXT_OVERFLOW",
                            category="overflow",
                            field="manifest",
                            message_zh=(
                                f"图 {art.artifact_id} 文本框 {box.element_id} 溢出 {box.overflow_px}px"
                                f"（fit_status={box.fit_status.value}，框宽 {box.box.width}px）"
                            ),
                            message_en=(
                                f"Text box {box.element_id} on {art.artifact_id} overflows by {box.overflow_px}px "
                                f"(fit_status={box.fit_status.value}, box width={box.box.width}px)"
                            ),
                            related_artifact_id=art.artifact_id,
                            related_element_id=box.element_id,
                        )
                    )
                if not box.wcag_pass:
                    threshold = WCAG_LARGE_TEXT if box.is_large_text else WCAG_NORMAL_TEXT
                    issues.append(
                        _make_deduction_issue(
                            "CONTRAST_BELOW_WCAG",
                            category="contrast",
                            field="manifest",
                            message_zh=(
                                f"图 {art.artifact_id} 文本框 {box.element_id} 对比度 {box.contrast_ratio:.4f} "
                                f"低于 WCAG 阈值 {threshold:.1f}（前景 {box.fg_hex} / 背景 {box.bg_hex}）"
                            ),
                            message_en=(
                                f"Text box {box.element_id} on {art.artifact_id} contrast ratio {box.contrast_ratio:.4f} "
                                f"is below WCAG threshold {threshold:.1f} ({box.fg_hex} on {box.bg_hex})"
                            ),
                            related_artifact_id=art.artifact_id,
                            related_element_id=box.element_id,
                        )
                    )
                if not box.within_safe_area:
                    issues.append(
                        _make_deduction_issue(
                            "SAFE_AREA_INTRUSION",
                            category="safe_area",
                            field="manifest",
                            message_zh=(
                                f"图 {art.artifact_id} 文本框 {box.element_id} 越出安全区：ink_box 右下边界 "
                                f"({box.ink_box.right}, {box.ink_box.bottom})，安全区右下边界 "
                                f"({safe_rect.right}, {safe_rect.bottom})"
                            ),
                            message_en=(
                                f"Text box {box.element_id} on {art.artifact_id} intrudes outside safe area: "
                                f"ink bottom-right ({box.ink_box.right}, {box.ink_box.bottom}) vs safe area "
                                f"({safe_rect.right}, {safe_rect.bottom})"
                            ),
                            related_artifact_id=art.artifact_id,
                            related_element_id=box.element_id,
                        )
                    )

    issues.sort(
        key=lambda issue: (
            issue.category,
            -issue.deduction,
            issue.code,
            issue.field,
            issue.related_artifact_id or "",
            issue.related_element_id or "",
        )
    )
    issues_tuple = tuple(issues)
    score = compute_score_from_issues(issues_tuple)
    grade = grade_for_score(score)
    passed = score >= request.pass_threshold
    warnings = tuple(dict.fromkeys(request.manifest.warnings)) if request.manifest is not None else ()

    return ComplianceReport(
        platform=pack.platform_id,
        rule_pack_id=pack.pack_id,
        rule_pack_version=pack.version,
        score=score,
        grade=grade,
        passed=passed,
        pass_threshold=request.pass_threshold,
        title_check=title_check,
        keyword_report=keyword_report,
        issues=issues_tuple,
        suggested_title=replacement.text,
        warnings=warnings,
        scoring_policy_version=SCORING_POLICY_VERSION,
        schema_version="1.0.0",
    )


def render_markdown_report(report: ComplianceReport) -> str:
    tc = report.title_check
    m = tc.metrics
    kr = report.keyword_report
    mode_label = m.count_mode.value
    enc_label = m.byte_encoding.value
    max_bytes_label = "无上限" if tc.max_bytes is None else str(tc.max_bytes)
    lock_target_label = "未设置" if tc.lock_length is None else str(tc.lock_length)
    lock_status_label = "未启用" if tc.lock_length is None else ("通过" if tc.lock_ok else "未通过")

    lines: list[str] = [
        "# shopcard-forge 合规体检报告",
        "",
        "## 一、总览",
        "",
        "| 项目 | 值 |",
        "| --- | --- |",
        f"| 平台 | {_md_cell(report.platform)} |",
        f"| 规则包 ID | {_md_cell(report.rule_pack_id)} |",
        f"| 规则包版本 | {_md_cell(report.rule_pack_version)} |",
        f"| 合规分 | {_md_cell(f'{report.score} / 100')} |",
        f"| 等级 | {_md_cell(report.grade)} |",
        f"| 是否通过 | {_bool_zh(report.passed)} |",
        f"| 及格线 | {report.pass_threshold} |",
        f"| 评分策略版本 | {_md_cell(report.scoring_policy_version)} |",
        "",
        "## 二、标题硬约束",
        "",
        "| 项目 | 结果 |",
        "| --- | --- |",
        f"| Codepoint 字符数 | {m.codepoint_count} |",
        f"| UTF-16 码元数 | {m.utf16_units} |",
        f"| 主口径 comparable 字符数 | {m.comparable_count}（count_mode={_md_cell(mode_label)}，范围 {tc.min_chars}–{tc.max_chars}） |",
        f"| 字节数 | {m.byte_count} |",
        f"| 字节上限 | {_md_cell(max_bytes_label)} |",
        f"| 字节编码 | {_md_cell(enc_label)} |",
        f"| 字符数约束 | {_bool_zh(tc.char_ok)} |",
        f"| 字节数约束 | {_bool_zh(tc.byte_ok)} |",
        f"| 锁长目标 lock_length | {_md_cell(lock_target_label)} |",
        f"| 锁长实际（comparable） | {m.comparable_count} |",
        f"| 锁长检查 | {lock_status_label} |",
        f"| 标题硬约束结论 | {'通过' if tc.passed else '未通过'} |",
        "",
        "## 三、关键词覆盖",
        "",
        f"- 关键词总数：{kr.total_keywords}；已覆盖：{len(kr.covered_keywords)}；未覆盖：{len(kr.missing_keywords)}",
        f"- 覆盖率（coverage_ratio）：{kr.coverage_ratio}；关键词子分（keyword_score）：{kr.keyword_score} / 100；单词最高出现次数：{kr.max_single_count}",
        "",
        "| 关键词 | 次数 | 覆盖状态 |",
        "| --- | --- | --- |",
    ]
    if kr.counts:
        covered_set = set(kr.covered_keywords)
        for item in kr.counts:
            status = "已覆盖" if item.keyword in covered_set else "未覆盖"
            lines.append(f"| {_md_cell(item.keyword)} | {item.count} | {status} |")
    else:
        lines.append("未设置目标关键词。")

    lines.extend(
        [
            "",
            "## 四、问题清单",
            "",
        ]
    )
    if report.issues:
        lines.extend(
            [
                "| 序号 | Code | Category | Severity | Field | 扣分 | 问题说明 | 替换建议 | 关联图/元素 ID |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for index, issue in enumerate(report.issues, start=1):
            sev_label = issue.severity.value if isinstance(issue.severity, Severity) else str(issue.severity)
            suggestions_label = " / ".join(issue.suggestions) if issue.suggestions else "-"
            if issue.related_artifact_id is None and issue.related_element_id is None:
                related_label = "-"
            else:
                related_label = f"{issue.related_artifact_id or '-'} / {issue.related_element_id or '-'}"
            lines.append(
                "| "
                + " | ".join(
                    (
                        str(index),
                        _md_cell(issue.code),
                        _md_cell(issue.category),
                        _md_cell(sev_label),
                        _md_cell(issue.field),
                        str(issue.deduction),
                        _md_cell(issue.message_zh),
                        _md_cell(suggestions_label),
                        _md_cell(related_label),
                    )
                )
                + " |"
            )
    else:
        lines.append("未发现扣分问题")

    lines.extend(
        [
            "",
            "## 五、一键替换建议",
            "",
            (
                "> 以下为确定性替换建议，仅供修改参考；本报告分数与问题清单始终按原始输入标题计算，"
                "未将建议标题替换后再打分。替换后可用同一 `lock_length`"
                f"（当前为 {_md_cell(lock_target_label)}）重新运行合规体检，确认长度锁、字数与字节上限均满足。"
            ),
            "",
            "```text",
            str(report.suggested_title).replace("\r\n", "\n").replace("\r", "\n").replace("```", "'''"),
            "```",
        ]
    )
    if report.warnings:
        lines.extend(["", "## 六、渲染与检查警告", ""])
        for warning in report.warnings:
            lines.append(f"- {_md_cell(warning)}")

    text = "\n".join(lines).replace("\r", "")
    return text.rstrip("\n") + "\n"


def write_reports(
    report: ComplianceReport,
    output_dir: Path,
    *,
    formats: tuple[ReportFormat, ...] = (ReportFormat.JSON, ReportFormat.MARKDOWN),
) -> tuple[str, ...]:
    requested: set[ReportFormat] = set()
    for item in formats:
        if isinstance(item, ReportFormat):
            requested.add(item)
        else:
            try:
                requested.add(ReportFormat(item))
            except (ValueError, TypeError) as exc:
                raise ForgeError(
                    ErrorCode.INVALID_ARGUMENT,
                    f"Unsupported report format: {item!r}",
                    details={"formats": [str(x) for x in formats]},
                ) from exc

    base = Path(output_dir)
    written: list[str] = []
    if ReportFormat.JSON in requested:
        write_json_atomic(base / "report.json", report.to_dict())
        written.append("report.json")
    if ReportFormat.MARKDOWN in requested:
        atomic_write_text(base / "report.md", render_markdown_report(report))
        written.append("report.md")
    return tuple(written)
