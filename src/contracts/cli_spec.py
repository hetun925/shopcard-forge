"""Declarative, frozen CLI interface specification used to build argparse."""

from __future__ import annotations

from src.contracts.compliance import DEFAULT_PASS_THRESHOLD
from src.contracts.determinism import MAX_SEED, MIN_SEED
from src.contracts.enums import BUILTIN_PLATFORMS, KIND_ORDER, RATIO_ORDER

PROGRAM_NAME = "shopcard-forge"
PROGRAM_VERSION = "0.1.0"
DEFAULT_PREVIEW_TITLE = "shopcard-forge 离线审图台"
DEFAULT_RATIOS_CSV = ",".join(r.value for r in RATIO_ORDER)
DEFAULT_KINDS_CSV = ",".join(k.value for k in KIND_ORDER)
BUILTIN_PLATFORM_VALUES = BUILTIN_PLATFORMS


def _arg(
    flag: str,
    dest: str,
    value_type: str = "str",
    *,
    default=None,
    required: bool = False,
    choices=None,
    store_true: bool = False,
    metavar: str | None = None,
    help_text: str = "",
    mutex_group: str | None = None,
) -> dict:
    return {
        "flag": flag,
        "dest": dest,
        "type": "bool" if store_true else value_type,
        "default": False if store_true else default,
        "required": required,
        "choices": list(choices) if choices is not None else None,
        "metavar": metavar,
        "help": help_text,
        "mutex_group": mutex_group,
    }


CLI_SPEC: dict = {
    "prog": PROGRAM_NAME,
    "version": PROGRAM_VERSION,
    "description": "Deterministic offline e-commerce card generator and compliance checker (Pillow only).",
    "subcommands": [
        {
            "name": "demo",
            "help": "Run the zero-config synthetic demo (pure geometric art, 21 swatches by default).",
            "mutex_groups": [],
            "arguments": [
                _arg("--out-dir", "out_dir", "path", default="out/demo", metavar="PATH"),
                _arg("--platform", "platform", default="generic"),
                _arg("--seed", "seed", "int", default=42),
                _arg("--scale", "scale", "float", default=1.0),
                _arg("--color-count", "color_count", "int", default=21),
                _arg("--locale", "locale", choices=("zh-CN", "en-US"), default=None),
                _arg("--font", "font", "path", default=None, metavar="PATH"),
                _arg("--strict-fonts", "strict_fonts", store_true=True),
                _arg("--clean-demo", "clean_demo", store_true=True),
                _arg("--no-svg", "no_svg", store_true=True),
                _arg("--fail-under", "fail_under", "int", default=None, metavar="N"),
                _arg("--forbid-banned", "forbid_banned", store_true=True),
            ],
        },
        {
            "name": "render",
            "help": "Render product JSON into PNG/SVG cards and manifest.json.",
            "mutex_groups": [],
            "arguments": [
                _arg("--input", "input_path", "path", required=True, metavar="PATH"),
                _arg("--out-dir", "out_dir", "path", default="out/render", metavar="PATH"),
                _arg("--platform", "platform", default="generic"),
                _arg("--rules-dir", "rules_dir", "path", default=None, metavar="DIR"),
                _arg("--ratios", "ratios", default=DEFAULT_RATIOS_CSV),
                _arg("--kinds", "kinds", default=DEFAULT_KINDS_CSV),
                _arg("--seed", "seed", "int", default=42),
                _arg("--scale", "scale", "float", default=1.0),
                _arg("--font", "font", "path", default=None, metavar="PATH"),
                _arg("--strict-fonts", "strict_fonts", store_true=True),
                _arg("--no-svg", "no_svg", store_true=True),
            ],
        },
        {
            "name": "check",
            "help": "Check title character/byte limits, banned terms, keywords, and optional render metrics.",
            "mutex_groups": [
                {"name": "title_source", "required": True, "flags": ("--title", "--input")},
                {"name": "length_lock", "required": False, "flags": ("--original-title", "--lock-title-length")},
            ],
            "arguments": [
                _arg("--title", "title", default=None, metavar="TEXT", mutex_group="title_source"),
                _arg("--input", "input_path", "path", default=None, metavar="PATH", mutex_group="title_source"),
                _arg("--platform", "platform", default="generic"),
                _arg("--rules-dir", "rules_dir", "path", default=None, metavar="DIR"),
                _arg("--original-title", "original_title", default=None, metavar="TEXT", mutex_group="length_lock"),
                _arg("--lock-title-length", "lock_title_length", "int", default=None, metavar="N", mutex_group="length_lock"),
                _arg("--keywords", "keywords", default=None, metavar="CSV"),
                _arg("--manifest", "manifest_path", "path", default=None, metavar="PATH"),
                _arg("--pass-threshold", "pass_threshold", "int", default=DEFAULT_PASS_THRESHOLD),
                _arg("--fail-under", "fail_under", "int", default=None, metavar="N"),
                _arg("--forbid-banned", "forbid_banned", store_true=True),
                _arg("--out-dir", "out_dir", "path", default=None, metavar="DIR"),
                _arg("--format", "format", choices=("json", "markdown", "both"), default=None),
            ],
        },
        {
            "name": "preview",
            "help": "Build a self-contained offline preview.html with embedded PNGs and overlays.",
            "mutex_groups": [],
            "arguments": [
                _arg("--manifest", "manifest_path", "path", required=True, metavar="PATH"),
                _arg("--out", "out_path", "path", default=None, metavar="PATH"),
                _arg("--report", "report_path", "path", default=None, metavar="PATH"),
                _arg("--title", "title", default=None, metavar="TEXT"),
            ],
        },
    ],
}
