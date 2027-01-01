from __future__ import annotations

import copy
import dataclasses
import json
import unittest
from pathlib import Path

from src.contracts import (
    ErrorCode,
    ForgeError,
    RenderOptions,
    SingleCardRequest,
    SuiteRenderRequest,
    canonical_json_bytes,
    load_schema,
    validate_payload,
)
from src.contracts.schema_defs import SCHEMA_DEFINITIONS, SCHEMA_FILE_BY_CLASS, SCHEMA_DRAFT
from src.contracts.schemas import SCHEMA_FILES, _resolve_ref, validate_dataclass_instance
from tests.contracts._samples import (
    sample_bundle,
    sample_compliance_request,
    sample_manifest,
    sample_product,
    sample_report,
    sample_rule_pack,
)


REPO_ROOT = Path(__file__).resolve().parents[2]


def _walk_refs(node, root_schema: dict, seen: list) -> None:
    if isinstance(node, dict):
        if "$ref" in node:
            target, target_root = _resolve_ref(node["$ref"], root_schema)
            self_key = (id(target_root), id(target))
            if self_key not in seen:
                seen.append(self_key)
                _walk_refs(target, target_root, seen)
        for value in node.values():
            _walk_refs(value, root_schema, seen)
    elif isinstance(node, list):
        for item in node:
            _walk_refs(item, root_schema, seen)


class SchemaParityTests(unittest.TestCase):
    @staticmethod
    def _all_samples() -> list:
        return [
            sample_product(),
            sample_rule_pack(),
            RenderOptions(),
            SingleCardRequest(
                product=sample_product(),
                rule_pack=sample_rule_pack(),
                kind=sample_manifest().artifacts[0].kind,
                ratio=sample_manifest().artifacts[0].ratio,
            ),
            SuiteRenderRequest(product=sample_product(), rule_pack=sample_rule_pack()),
            sample_manifest().artifacts[0],
            sample_manifest(),
            sample_compliance_request(),
            sample_report(),
            sample_bundle(),
        ]

    def test_disk_schemas_match_canonical_definitions(self) -> None:
        self.assertEqual(len(SCHEMA_FILES), 10)
        for name in SCHEMA_FILES:
            with self.subTest(schema=name):
                raw = (REPO_ROOT / "src" / "contracts" / "schemas" / name).read_bytes()
                self.assertEqual(raw, canonical_json_bytes(SCHEMA_DEFINITIONS[name]))
                doc = json.loads(raw.decode("utf-8"))
                self.assertEqual(doc["$schema"], SCHEMA_DRAFT)
                self.assertEqual(load_schema(name), SCHEMA_DEFINITIONS[name])
        loaded = load_schema(SCHEMA_FILES[0])
        loaded["properties"]["mutated_test"] = {"type": "string"}
        self.assertNotIn("mutated_test", load_schema(SCHEMA_FILES[0])["properties"])

    def test_schema_fields_match_dataclass_fields(self) -> None:
        for cls, schema_name in SCHEMA_FILE_BY_CLASS.items():
            with self.subTest(cls=cls.__name__):
                schema = SCHEMA_DEFINITIONS[schema_name]
                self.assertEqual(schema["type"], "object")
                self.assertFalse(schema["additionalProperties"])
                non_transient = {
                    f.name for f in dataclasses.fields(cls) if not f.metadata.get("transient", False)
                }
                self.assertEqual(set(schema["properties"].keys()), non_transient)
                self.assertNotIn("font_path", schema["properties"])
                self.assertNotIn("asset_root", schema["properties"])
                self.assertTrue(set(schema["required"]).issubset(non_transient))
                if "schema_version" in schema["properties"]:
                    self.assertEqual(schema["properties"]["schema_version"]["const"], "1.0.0")
                    from src.contracts.schema_defs import _STRICT_REQUIRED_CLASSES

                    if cls in _STRICT_REQUIRED_CLASSES:
                        self.assertIn("schema_version", schema["required"])

    def test_all_refs_resolve_locally_and_across_files(self) -> None:
        for name in SCHEMA_FILES:
            with self.subTest(schema=name):
                disk = load_schema(name)
                _walk_refs(disk, disk, [])

    def test_roundtrip_all_ten_top_level_dataclasses(self) -> None:
        samples = self._all_samples()
        self.assertEqual(len({type(s) for s in samples}), 10)
        for obj in samples:
            with self.subTest(cls=type(obj).__name__):
                schema_name = SCHEMA_FILE_BY_CLASS[type(obj)]
                payload = obj.to_dict()
                validate_payload(payload, schema_name)
                restored = type(obj).from_dict(payload)
                self.assertEqual(restored, obj)
                self.assertEqual(restored.to_dict(), payload)
                validate_dataclass_instance(obj)

    def test_minimal_inputs_fill_defaults(self) -> None:
        product_cls = type(sample_product())
        p = product_cls.from_dict({"product_id": "p1", "title": "测试商品标题"})
        self.assertEqual(p.subtitle, "")
        self.assertEqual(p.schema_version, "1.0.0")
        opts = RenderOptions.from_dict({})
        self.assertEqual(opts.seed, 42)
        self.assertTrue(opts.emit_svg)
        pack_cls = type(sample_rule_pack())
        pack_dict = sample_rule_pack().to_dict()
        for optional_key in ("layout_policy", "keyword_policy", "banned_terms"):
            pack_dict.pop(optional_key)
        pack = pack_cls.from_dict(pack_dict)
        self.assertEqual(pack.banned_terms, ())
        self.assertEqual(pack.layout_policy.max_title_lines, 2)

    def test_additional_properties_and_schema_version_rejected(self) -> None:
        for obj in self._all_samples():
            with self.subTest(cls=type(obj).__name__):
                name = SCHEMA_FILE_BY_CLASS[type(obj)]
                bad = copy.deepcopy(obj.to_dict())
                bad["unexpected_extra"] = 1
                with self.assertRaises(ForgeError) as ctx:
                    validate_payload(bad, name)
                self.assertEqual(ctx.exception.code, ErrorCode.SCHEMA_VALIDATION_FAILED)
                with self.assertRaises(ForgeError):
                    type(obj).from_dict(bad)
                bad2 = copy.deepcopy(obj.to_dict())
                bad2["schema_version"] = "9.9.9"
                with self.assertRaises(ForgeError):
                    validate_payload(bad2, name)

    def test_bool_is_not_integer(self) -> None:
        bad = RenderOptions().to_dict()
        bad["seed"] = True
        with self.assertRaises(ForgeError):
            validate_payload(bad, "render_options.schema.json")

    def test_transient_fields_never_serialized_or_hydrated(self) -> None:
        personal_like = "C:" + chr(92) + "Users" + chr(92) + "someone" + chr(92) + "font.ttf"
        opts = RenderOptions(font_path=Path(personal_like))
        dumped = opts.to_dict()
        self.assertNotIn("font_path", dumped)
        self.assertNotIn("Users", json.dumps(dumped))

        req = SuiteRenderRequest(product=sample_product(), rule_pack=sample_rule_pack())
        req_with_root = dataclasses.replace(req, asset_root=Path(personal_like))
        self.assertNotIn("asset_root", req_with_root.to_dict())
        self.assertEqual(req_with_root.asset_root, Path(personal_like))

        raw = opts.to_dict()
        raw["font_path"] = personal_like
        self.assertIsNone(RenderOptions.from_dict(raw, validate=False).font_path)
        with self.assertRaises(ForgeError):
            RenderOptions.from_dict(raw, validate=True)

    def test_schema_documents_well_formed_and_no_unsupported_keywords(self) -> None:
        import re

        supported = {
            "$schema", "$id", "$defs", "title", "type", "properties", "required",
            "additionalProperties", "items", "minItems", "maxItems", "uniqueItems",
            "minLength", "maxLength", "pattern", "minimum", "maximum",
            "exclusiveMinimum", "exclusiveMaximum", "enum", "const", "anyOf", "$ref",
        }
        valid_types = {"object", "array", "string", "integer", "number", "boolean", "null"}

        def check_schema_node(node, root_doc):
            self.assertIsInstance(node, dict)
            unknown = set(node.keys()) - supported
            self.assertFalse(unknown, f"Unsupported schema keywords: {unknown}")
            if "type" in node:
                t = node["type"]
                for item in (t if isinstance(t, list) else [t]):
                    self.assertIn(item, valid_types)
            if "required" in node:
                self.assertIsInstance(node["required"], list)
                self.assertEqual(len(node["required"]), len(set(node["required"])))
                if "properties" in node:
                    self.assertTrue(set(node["required"]).issubset(node["properties"].keys()))
            if "enum" in node:
                self.assertIsInstance(node["enum"], list) and self.assertTrue(len(node["enum"]) > 0)
            if "pattern" in node:
                re.compile(node["pattern"])
            if "minLength" in node and "maxLength" in node:
                self.assertLessEqual(node["minLength"], node["maxLength"])
            if "minItems" in node and "maxItems" in node:
                self.assertLessEqual(node["minItems"], node["maxItems"])
            if "minimum" in node and "maximum" in node:
                self.assertLessEqual(node["minimum"], node["maximum"])
            for sub in node.get("anyOf", []):
                check_schema_node(sub, root_doc)
            if "items" in node and isinstance(node["items"], dict):
                check_schema_node(node["items"], root_doc)
            for extra in ("additionalProperties",):
                if isinstance(node.get(extra), dict):
                    check_schema_node(node[extra], root_doc)
            for prop_schema in node.get("properties", {}).values():
                check_schema_node(prop_schema, root_doc)
            for def_schema in node.get("$defs", {}).values():
                check_schema_node(def_schema, root_doc)

        for name in SCHEMA_FILES:
            with self.subTest(schema=name):
                check_schema_node(load_schema(name), load_schema(name))

    def test_schema_version_optional_on_input_strict_on_machine_documents(self) -> None:
        from src.contracts.schema_defs import _STRICT_REQUIRED_CLASSES

        for obj in self._all_samples():
            with self.subTest(cls=type(obj).__name__):
                payload = obj.to_dict()
                self.assertIn("schema_version", payload)
                payload.pop("schema_version")
                if type(obj) in _STRICT_REQUIRED_CLASSES:
                    with self.assertRaises(ForgeError):
                        type(obj).from_dict(payload)
                    restored = type(obj).from_dict(payload, validate=False)
                else:
                    restored = type(obj).from_dict(payload)
                self.assertEqual(restored.schema_version, "1.0.0")
                self.assertIn("schema_version", restored.to_dict())

    def test_unknown_schema_name_raises(self) -> None:
        with self.assertRaises(ForgeError):
            load_schema("does_not_exist.schema.json")
        with self.assertRaises(ForgeError):
            validate_payload({}, "does_not_exist.schema.json")


if __name__ == "__main__":
    unittest.main()
