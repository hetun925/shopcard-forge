"""Unit tests for hot-plug loading, overrides, error wrapping, and determinism."""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.contracts import ErrorCode, ForgeError, RulePack, canonical_json_text
from src.rules.api import load_rule_pack, normalize_platform

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILTIN_PACKS_DIR = REPO_ROOT / "src" / "rules" / "packs"


def write_pack_file(directory: Path, name: str, data: dict) -> Path:
    target = directory / name
    target.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return target


def builtin_json_dict(platform_id: str = "generic") -> dict:
    path = BUILTIN_PACKS_DIR / f"{platform_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class HotPlugPackDirTests(unittest.TestCase):
    def test_external_builtin_override_takes_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            builtin_before = (BUILTIN_PACKS_DIR / "generic.json").read_bytes()
            data = builtin_json_dict("generic")
            data["display_name_zh"] = "外部热插拔通用包"
            data["version"] = "0.2.0"
            external_file = write_pack_file(tmp_path, "generic.json", data)

            pack = load_rule_pack("generic", pack_dir=tmp_path)
            self.assertEqual(pack.display_name_zh, "外部热插拔通用包")
            self.assertEqual(pack.version, "0.2.0")
            self.assertEqual(pack.platform_id, "generic")

            pack_via_alias = load_rule_pack("通用基线", pack_dir=str(tmp_path))
            self.assertEqual(pack_via_alias, pack)

            self.assertEqual(external_file.name, "generic.json")
            self.assertEqual((BUILTIN_PACKS_DIR / "generic.json").read_bytes(), builtin_before)

    def test_custom_slug_requires_existing_file_in_pack_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["platform_id"] = "my_custom_shop"
            data["pack_id"] = "my-custom-shop-core"
            write_pack_file(tmp_path, "my_custom_shop.json", data)

            with self.assertRaises(ForgeError) as no_dir_ctx:
                load_rule_pack("my_custom_shop")
            self.assertEqual(no_dir_ctx.exception.code, ErrorCode.UNKNOWN_PLATFORM)
            self.assertEqual(no_dir_ctx.exception.exit_code, 2)

            with self.assertRaises(ForgeError) as wrong_dir_ctx:
                load_rule_pack("other_shop", pack_dir=tmp_path)
            self.assertEqual(wrong_dir_ctx.exception.code, ErrorCode.UNKNOWN_PLATFORM)

            pack = load_rule_pack("my_custom_shop", pack_dir=tmp_path)
            self.assertEqual(pack.platform_id, "my_custom_shop")
            self.assertEqual(pack.pack_id, "my-custom-shop-core")

            upper_pack = load_rule_pack("My_Custom_Shop", pack_dir=tmp_path)
            self.assertEqual(upper_pack.platform_id, "my_custom_shop")

            # Custom slug still works through alias normalization first when applicable
            alias_pack = load_rule_pack("PDD", pack_dir=tmp_path)
            self.assertEqual(alias_pack.platform_id, "pinduoduo")

    def test_external_platform_id_mismatch_raises_rule_pack_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["platform_id"] = "pinduoduo"
            write_pack_file(tmp_path, "generic.json", data)

            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("generic", pack_dir=tmp_path)
            self.assertEqual(ctx.exception.code, ErrorCode.RULE_PACK_INVALID)
            self.assertEqual(ctx.exception.exit_code, 3)
            self.assertEqual(ctx.exception.details.get("filename"), "generic.json")

            custom_data = builtin_json_dict("generic")
            custom_data["platform_id"] = "generic"
            write_pack_file(tmp_path, "my_shop.json", custom_data)
            with self.assertRaises(ForgeError) as custom_ctx:
                load_rule_pack("my_shop", pack_dir=tmp_path)
            self.assertEqual(custom_ctx.exception.code, ErrorCode.RULE_PACK_INVALID)
            self.assertEqual(custom_ctx.exception.exit_code, 3)

    def test_nonexistent_pack_dir_fallback_and_unknown_custom_slug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_dir = Path(tmp) / "does_not_exist_subdir"
            builtin_pack = load_rule_pack("generic", pack_dir=missing_dir)
            self.assertEqual(builtin_pack, load_rule_pack("generic"))

            builtin_taobao = load_rule_pack("淘宝/天猫", pack_dir=missing_dir)
            self.assertEqual(builtin_taobao.platform_id, "taobao_tmall")

            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("custom_slug_only", pack_dir=missing_dir)
            self.assertEqual(ctx.exception.code, ErrorCode.UNKNOWN_PLATFORM)
            self.assertEqual(ctx.exception.exit_code, 2)

    def test_normalize_platform_does_not_require_filesystem(self) -> None:
        self.assertEqual(normalize_platform("nonexistent_slug_99"), "nonexistent_slug_99")
        with self.assertRaises(ForgeError) as ctx:
            load_rule_pack("nonexistent_slug_99")
        self.assertEqual(ctx.exception.code, ErrorCode.UNKNOWN_PLATFORM)


class OverridesTests(unittest.TestCase):
    def test_deep_merge_preserves_sibling_fields(self) -> None:
        base = load_rule_pack("generic")
        merged = load_rule_pack(
            "generic",
            overrides={
                "title_limits": {"max_chars": 32},
                "layout_policy": {"max_badges": 1},
            },
        )
        self.assertEqual(merged.title_limits.max_chars, 32)
        self.assertEqual(merged.title_limits.min_chars, base.title_limits.min_chars)
        self.assertEqual(merged.title_limits.max_bytes, base.title_limits.max_bytes)
        self.assertEqual(merged.title_limits.byte_encoding, base.title_limits.byte_encoding)
        self.assertEqual(merged.title_limits.count_mode, base.title_limits.count_mode)
        self.assertEqual(merged.layout_policy.max_badges, 1)
        self.assertEqual(merged.layout_policy.min_body_contrast, base.layout_policy.min_body_contrast)
        self.assertEqual(merged.banned_terms, base.banned_terms)

    def test_list_overrides_replace_wholesale_not_by_index(self) -> None:
        base = load_rule_pack("generic")
        self.assertGreater(len(base.banned_terms), 1)
        new_terms = [
            {
                "term": "定制禁用词",
                "category": "extreme",
                "severity": "medium",
                "replacements": ["定制优选"],
                "match_mode": "substring",
            }
        ]
        replaced = load_rule_pack("generic", overrides={"banned_terms": new_terms})
        self.assertEqual(len(replaced.banned_terms), 1)
        self.assertEqual(replaced.banned_terms[0].term, "定制禁用词")
        self.assertEqual(replaced.banned_terms[0].replacements, ("定制优选",))
        self.assertNotEqual(replaced.banned_terms[0].term, base.banned_terms[0].term)

        presets = [
            {"ratio": "3:4", "width": 1200, "height": 1600},
            {"ratio": "1:1", "width": 1200, "height": 1200},
        ]
        p_pack = load_rule_pack("generic", overrides={"canvas_presets": presets})
        self.assertEqual(p_pack.canvas_preset_for("1:1").width, 1200)
        self.assertEqual(p_pack.canvas_preset_for("3:4").height, 1600)

    def test_platform_id_cannot_be_overridden(self) -> None:
        pack = load_rule_pack("generic", overrides={"platform_id": "xiaohongshu"})
        self.assertEqual(pack.platform_id, "generic")
        pack2 = load_rule_pack("generic", overrides={"platform_id": 12345})
        self.assertEqual(pack2.platform_id, "generic")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["platform_id"] = "my_shop"
            write_pack_file(tmp_path, "my_shop.json", data)
            custom = load_rule_pack("my_shop", pack_dir=tmp_path, overrides={"platform_id": "pinduoduo"})
            self.assertEqual(custom.platform_id, "my_shop")

    def test_overrides_never_modify_disk_files(self) -> None:
        builtin_file = BUILTIN_PACKS_DIR / "generic.json"
        builtin_before = builtin_file.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            external_file = write_pack_file(tmp_path, "generic.json", data)
            external_before = external_file.read_bytes()

            load_rule_pack(
                "generic",
                pack_dir=tmp_path,
                overrides={"title_limits": {"max_chars": 28}, "banned_terms": []},
            )
            self.assertEqual(external_file.read_bytes(), external_before)
            self.assertEqual(builtin_file.read_bytes(), builtin_before)

    def test_invalid_overrides_raise_rule_pack_invalid(self) -> None:
        bad_overrides = [
            {"title_limits": {"max_chars": 0}},
            {"title_limits": {"min_chars": 80, "max_chars": 20}},
            {"schema_version": "9.9.9"},
            {"pack_id": "bad_pack_id"},
            {"language": "fr-FR"},
            {"unknown_top_key": True},
            {"title_limits": {"unknown_inner": 1}},
            {"banned_terms": [{"term": "重复词", "category": "extreme"}, {"term": "重复词", "category": "extreme"}]},
            {"banned_terms": "not-a-list"},
            {"canvas_presets": [{"ratio": "1:1", "width": 100, "height": 100}]},
            [],
            "invalid",
            42,
        ]
        for ov in bad_overrides:
            with self.subTest(overrides=ov):
                with self.assertRaises(ForgeError) as ctx:
                    load_rule_pack("generic", overrides=ov)
                self.assertEqual(ctx.exception.code, ErrorCode.RULE_PACK_INVALID)
                self.assertEqual(ctx.exception.exit_code, 3)


class ErrorWrappingTests(unittest.TestCase):
    def assert_rule_pack_invalid_error(self, tmp_path: Path, exc: ForgeError) -> None:
        self.assertEqual(exc.code, ErrorCode.RULE_PACK_INVALID)
        self.assertEqual(exc.exit_code, 3)
        serialized = json.dumps(exc.to_dict(), ensure_ascii=False)
        self.assertNotIn(str(tmp_path), serialized)

    def test_malformed_empty_nondict_and_non_utf8_files(self) -> None:
        cases = {
            "malformed": b"{not valid json",
            "truncated": b'{"platform_id": "generic",',
            "empty": b"",
            "blank": b"   \n  \t",
            "bad_utf8": b"\xff\xfe\x00\x80",
            "array": b"[1, 2, 3]",
            "string": b'"just a string"',
            "number": b"12345",
            "null": b"null",
            "nan_literal": b'{"platform_id": NaN}',
        }
        for label, content in cases.items():
            with self.subTest(case=label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    (tmp_path / "generic.json").write_bytes(content)
                    with self.assertRaises(ForgeError) as ctx:
                        load_rule_pack("generic", pack_dir=tmp_path)
                    self.assert_rule_pack_invalid_error(tmp_path, ctx.exception)
                    self.assertEqual(ctx.exception.details.get("filename"), "generic.json")

    def test_duplicate_terms_bad_schema_version_and_pack_id(self) -> None:
        # Duplicate term
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["banned_terms"] = list(data["banned_terms"]) + [dict(data["banned_terms"][0])]
            write_pack_file(tmp_path, "generic.json", data)
            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("generic", pack_dir=tmp_path)
            self.assert_rule_pack_invalid_error(tmp_path, ctx.exception)
            self.assertIn("duplicate_terms", ctx.exception.details)

        # Wrong schema_version
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["schema_version"] = "2.0.0"
            write_pack_file(tmp_path, "generic.json", data)
            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("generic", pack_dir=tmp_path)
            self.assert_rule_pack_invalid_error(tmp_path, ctx.exception)

        # pack_id with underscore
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["pack_id"] = "hetun_generic_core"
            write_pack_file(tmp_path, "generic.json", data)
            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("generic", pack_dir=tmp_path)
            self.assert_rule_pack_invalid_error(tmp_path, ctx.exception)

        # Extra unexpected key rejected by additionalProperties=false
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data = builtin_json_dict("generic")
            data["aliases"] = ["g"]
            write_pack_file(tmp_path, "generic.json", data)
            with self.assertRaises(ForgeError) as ctx:
                load_rule_pack("generic", pack_dir=tmp_path)
            self.assert_rule_pack_invalid_error(tmp_path, ctx.exception)

    def test_non_finite_number_via_overrides_wrapped(self) -> None:
        with self.assertRaises(ForgeError) as ctx:
            load_rule_pack("generic", overrides={"safe_area_1x1": {"top": float("nan")}})
        self.assertEqual(ctx.exception.code, ErrorCode.RULE_PACK_INVALID)
        self.assertEqual(ctx.exception.exit_code, 3)


class DeterminismAndSignatureTests(unittest.TestCase):
    def test_subprocess_hashseed_determinism(self) -> None:
        script = (
            "import hashlib, json\n"
            "from src.contracts import canonical_json_text\n"
            "from src.rules.api import list_platforms, load_rule_pack\n"
            "out = {}\n"
            "for pid in list_platforms():\n"
            "    pack = load_rule_pack(pid)\n"
            "    text = canonical_json_text(pack.to_dict())\n"
            "    out[pid] = hashlib.sha256(text.encode('utf-8')).hexdigest()\n"
            "over = load_rule_pack('generic', overrides={'title_limits': {'max_chars': 33}, 'layout_policy': {'max_badges': 1}})\n"
            "out['override'] = hashlib.sha256(canonical_json_text(over.to_dict()).encode('utf-8')).hexdigest()\n"
            "print(json.dumps(out, sort_keys=True))\n"
        )
        results = []
        for seed in ("1", "2"):
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = seed
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 0, f"subprocess failed (seed={seed}): {proc.stderr}")
            results.append(json.loads(proc.stdout.strip()))
        self.assertEqual(results[0], results[1])
        self.assertEqual(len(results[0]), 7)

    def test_public_signatures_match_frozen_contract(self) -> None:
        from src.rules import api

        norm_sig = inspect.signature(api.normalize_platform)
        self.assertEqual(list(norm_sig.parameters), ["value"])
        self.assertEqual(norm_sig.parameters["value"].kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        self.assertEqual(norm_sig.parameters["value"].annotation, "str")
        self.assertEqual(norm_sig.return_annotation, "str")

        list_sig = inspect.signature(api.list_platforms)
        self.assertEqual(list(list_sig.parameters), [])
        self.assertEqual(list_sig.return_annotation, "tuple[str, ...]")

        load_sig = inspect.signature(api.load_rule_pack)
        self.assertEqual(list(load_sig.parameters), ["platform", "pack_dir", "overrides"])
        p0, p1, p2 = load_sig.parameters.values()
        self.assertEqual(p0.kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        self.assertEqual(p0.default, inspect.Parameter.empty)
        self.assertEqual(p0.annotation, "str")
        self.assertEqual(p1.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(p1.default)
        self.assertEqual(p1.annotation, "Path | None")
        self.assertEqual(p2.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(p2.default)
        self.assertEqual(p2.annotation, "Mapping[str, Any] | None")
        self.assertEqual(load_sig.return_annotation, "RulePack")


if __name__ == "__main__":
    unittest.main()
