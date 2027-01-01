"""Compliance check, replacement, scoring, and report contracts."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.contracts.checks import check_int, check_number, check_str
from src.contracts.enums import ByteEncoding, CountMode, Severity
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.geometry import round_half_up
from src.contracts.render import SuiteRenderResult
from src.contracts.rules import KeywordPolicy, RulePack
from src.contracts.serialization import ContractSerializable, coerce_fields

SCORING_POLICY_VERSION = "1.0.0"
DEFAULT_PASS_THRESHOLD = 80

ISSUE_CATEGORIES = ("title", "banned", "keyword", "overflow", "contrast", "safe_area")

DEDUCTIONS: dict[str, int] = {
    "TITLE_CHAR_MIN": 20,
    "TITLE_CHAR_MAX": 20,
    "TITLE_BYTE_MAX": 20,
    "TITLE_LOCK_MISMATCH": 20,
    "BANNED_TERM_HIGH": 15,
    "BANNED_TERM_MEDIUM": 8,
    "BANNED_TERM_LOW": 4,
    "KEYWORD_COVERAGE_LOW": 8,
    "KEYWORD_OVER_REPEAT": 6,
    "KEYWORD_DENSITY_HIGH": 6,
    "TEXT_OVERFLOW": 10,
    "CONTRAST_BELOW_WCAG": 10,
    "SAFE_AREA_INTRUSION": 8,
}

CATEGORY_CAPS: dict[str, int] = {
    "title": 40,
    "banned": 60,
    "keyword": 24,
    "overflow": 30,
    "contrast": 30,
    "safe_area": 24,
}

SEVERITY_BY_DEDUCTION_CODE: dict[str, Severity] = {
    "TITLE_CHAR_MIN": Severity.ERROR,
    "TITLE_CHAR_MAX": Severity.ERROR,
    "TITLE_BYTE_MAX": Severity.ERROR,
    "TITLE_LOCK_MISMATCH": Severity.ERROR,
    "BANNED_TERM_HIGH": Severity.ERROR,
    "BANNED_TERM_MEDIUM": Severity.WARNING,
    "BANNED_TERM_LOW": Severity.WARNING,
    "KEYWORD_COVERAGE_LOW": Severity.WARNING,
    "KEYWORD_OVER_REPEAT": Severity.WARNING,
    "KEYWORD_DENSITY_HIGH": Severity.WARNING,
    "TEXT_OVERFLOW": Severity.ERROR,
    "CONTRAST_BELOW_WCAG": Severity.WARNING,
    "SAFE_AREA_INTRUSION": Severity.WARNING,
}


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def byte_length(text: str, encoding: ByteEncoding | str) -> int:
    enc = encoding.value if isinstance(encoding, ByteEncoding) else str(encoding)
    try:
        return len(text.encode(enc))
    except UnicodeEncodeError:
        total = 0
        for ch in text:
            try:
                total += len(ch.encode(enc))
            except UnicodeEncodeError:
                total += 2 if enc.lower() == "gbk" else 3
        return total


def compute_title_metrics(
    text: str,
    *,
    byte_encoding: ByteEncoding | str = ByteEncoding.UTF_8,
    count_mode: CountMode | str = CountMode.CODEPOINT,
) -> TitleMetrics:
    enc = byte_encoding if isinstance(byte_encoding, ByteEncoding) else ByteEncoding(byte_encoding)
    mode = count_mode if isinstance(count_mode, CountMode) else CountMode(count_mode)
    codepoints = len(text)
    utf16_units = utf16_length(text)
    comparable = utf16_units if mode is CountMode.UTF16_UNIT else codepoints
    return TitleMetrics(
        codepoint_count=codepoints,
        utf16_units=utf16_units,
        byte_count=byte_length(text, enc),
        byte_encoding=enc,
        count_mode=mode,
        comparable_count=comparable,
    )


def grade_for_score(score: int) -> str:
    check_int(score, "score", min_value=0, max_value=100)
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def compute_score_from_issues(issues: tuple[ComplianceIssue, ...] | list[ComplianceIssue]) -> int:
    total_deduction = 0
    for category, cap in CATEGORY_CAPS.items():
        subtotal = sum(issue.deduction for issue in issues if issue.category == category)
        total_deduction += min(subtotal, cap)
    return max(0, min(100, 100 - total_deduction))


def compute_keyword_score(
    coverage_ratio: float,
    counts: tuple[KeywordCount, ...] | list[KeywordCount],
    policy: KeywordPolicy,
) -> int:
    penalty = sum(5 * max(0, item.count - policy.max_repeat_count) for item in counts)
    raw = round_half_up(100.0 * coverage_ratio) - penalty
    return max(0, min(100, raw))


@dataclass(frozen=True, slots=True)
class TextSpan(ContractSerializable):
    start: int
    end: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.start, "start", min_value=0)
        check_int(self.end, "end", min_value=0)
        if self.end <= self.start:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "TextSpan requires end > start")


@dataclass(frozen=True, slots=True)
class TitleMetrics(ContractSerializable):
    codepoint_count: int
    utf16_units: int
    byte_count: int
    byte_encoding: ByteEncoding
    count_mode: CountMode
    comparable_count: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        for name in ("codepoint_count", "utf16_units", "byte_count", "comparable_count"):
            check_int(getattr(self, name), name, min_value=0)


@dataclass(frozen=True, slots=True)
class TitleCheckResult(ContractSerializable):
    metrics: TitleMetrics
    min_chars: int
    max_chars: int
    max_bytes: int | None
    char_ok: bool
    byte_ok: bool
    lock_length: int | None
    lock_ok: bool
    passed: bool

    def __post_init__(self) -> None:
        coerce_fields(self)
        if self.passed != (self.char_ok and self.byte_ok and self.lock_ok):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "TitleCheckResult.passed invariant violated")


@dataclass(frozen=True, slots=True)
class ReplacementCandidate(ContractSerializable):
    start: int
    end: int
    original: str
    replacement: str

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.start, "start", min_value=0)
        check_int(self.end, "end", min_value=1)
        if self.end <= self.start or self.end - self.start != len(self.original):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Replacement span length must equal len(original)")
        if not isinstance(self.replacement, str):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "replacement must be a string")


@dataclass(frozen=True, slots=True)
class ReplacementResult(ContractSerializable):
    original_text: str
    text: str
    applied: tuple[ReplacementCandidate, ...]
    skipped_due_to_lock: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        coerce_fields(self)
        cursor = 0
        pieces: list[str] = []
        for item in self.applied:
            if item.start < cursor or item.end > len(self.original_text):
                raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Replacement intervals overlap or exceed text")
            if self.original_text[item.start:item.end] != item.original:
                raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Replacement original slice does not match offsets")
            pieces.append(self.original_text[cursor:item.start])
            pieces.append(item.replacement)
            cursor = item.end
        pieces.append(self.original_text[cursor:])
        if "".join(pieces) != self.text:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "ReplacementResult.text is inconsistent with applied spans")


@dataclass(frozen=True, slots=True)
class KeywordCount(ContractSerializable):
    keyword: str
    count: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.keyword, "keyword", min_len=1, max_len=60)
        check_int(self.count, "count", min_value=0)


@dataclass(frozen=True, slots=True)
class KeywordReport(ContractSerializable):
    total_keywords: int
    counts: tuple[KeywordCount, ...]
    covered_keywords: tuple[str, ...]
    missing_keywords: tuple[str, ...]
    coverage_ratio: float
    max_single_count: int
    keyword_score: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.total_keywords, "total_keywords", min_value=0)
        check_number(self.coverage_ratio, "coverage_ratio", min_value=0.0, max_value=1.0)
        check_int(self.max_single_count, "max_single_count", min_value=0)
        check_int(self.keyword_score, "keyword_score", min_value=0, max_value=100)


@dataclass(frozen=True, slots=True)
class ComplianceIssue(ContractSerializable):
    code: str
    category: str
    severity: Severity
    field: str
    message_zh: str
    message_en: str
    deduction: int
    spans: tuple[TextSpan, ...] = ()
    suggestions: tuple[str, ...] = ()
    related_artifact_id: str | None = None
    related_element_id: str | None = None

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.code, "code", min_len=1, max_len=64)
        if self.category not in ISSUE_CATEGORIES:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Unknown issue category: {self.category}")
        check_str(self.field, "field", min_len=1, max_len=80)
        check_str(self.message_zh, "message_zh", min_len=1, max_len=500)
        check_str(self.message_en, "message_en", min_len=1, max_len=500)
        check_int(self.deduction, "deduction", min_value=0, max_value=100)


@dataclass(frozen=True, slots=True)
class ComplianceRequest(ContractSerializable):
    title: str
    pack: RulePack
    selling_points: tuple[str, ...] = ()
    subtitle: str = ""
    keywords: tuple[str, ...] = ()
    lock_length: int | None = None
    manifest: SuiteRenderResult | None = None
    pass_threshold: int = DEFAULT_PASS_THRESHOLD
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.title, "title", min_len=0, max_len=1000)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        if self.lock_length is not None:
            check_int(self.lock_length, "lock_length", min_value=0, max_value=2000)
        check_int(self.pass_threshold, "pass_threshold", min_value=0, max_value=100)


@dataclass(frozen=True, slots=True)
class ComplianceReport(ContractSerializable):
    platform: str
    rule_pack_id: str
    rule_pack_version: str
    score: int
    grade: str
    passed: bool
    pass_threshold: int
    title_check: TitleCheckResult
    keyword_report: KeywordReport
    issues: tuple[ComplianceIssue, ...]
    suggested_title: str
    warnings: tuple[str, ...] = ()
    scoring_policy_version: str = SCORING_POLICY_VERSION
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.score, "score", min_value=0, max_value=100)
        if self.grade not in ("A", "B", "C", "D", "F"):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "grade must be A, B, C, D, or F")
        if self.passed != (self.score >= self.pass_threshold):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "ComplianceReport.passed must equal score >= pass_threshold")
        if self.scoring_policy_version != SCORING_POLICY_VERSION or self.schema_version != "1.0.0":
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Unsupported scoring_policy_version or schema_version")
