from __future__ import annotations

import dataclasses
import json
import re
import unittest

from src.contracts import PreviewBundle, normalize_layout_text, validate_payload
from src.viewer.api import build_preview_html
from tests.viewer._helpers import load_xss_payloads, make_rich_bundle

DATA_BLOCK_RE = re.compile(r'<script id="scf-data" type="application/json">(.*?)</script>', re.DOTALL)
CSP_META = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
FORBIDDEN_JS = (
    "innerHTML",
    "outerHTML",
    "document.write",
    "insertAdjacentHTML",
    "eval(",
    "new Function",
    "fetch(",
    "XMLHttpRequest",
)

PAYLOADS = load_xss_payloads()


def assert_bundle_safe(test: unittest.TestCase, bundle: PreviewBundle) -> str:
    html = build_preview_html(bundle)
    lower = html.lower()

    test.assertEqual(lower.count("<script"), 2)
    test.assertEqual(lower.count("</script>"), 2)

    match = DATA_BLOCK_RE.search(html)
    test.assertIsNotNone(match)
    assert match is not None
    block = match.group(1)
    test.assertNotIn("<", block)
    decoded = json.loads(block)
    test.assertEqual(decoded, bundle.to_dict())
    validate_payload(decoded, "preview_bundle.schema.json")

    test.assertNotIn("\r", html)
    test.assertNotIn("http://", html)
    test.assertNotIn("https://", html)
    test.assertIn(CSP_META, html)
    for token in FORBIDDEN_JS:
        test.assertNotIn(token.lower(), lower)
    return html


def _inject(bundle: PreviewBundle, vector: str, payload: str) -> PreviewBundle:
    if vector == "page_title":
        return dataclasses.replace(bundle, page_title=payload)

    if vector in ("text", "role"):
        manifest = bundle.manifest
        art0 = manifest.artifacts[0]
        box0 = art0.text_boxes[0]
        if vector == "text":
            self_check = payload if payload.strip() else "x"
            assert normalize_layout_text(self_check) != ""
            new_box = dataclasses.replace(box0, text=payload, lines=(payload,))
        else:
            new_box = dataclasses.replace(box0, role=payload[:40])
        new_art = dataclasses.replace(art0, text_boxes=(new_box,) + art0.text_boxes[1:])
        new_manifest = dataclasses.replace(
            manifest,
            artifacts=(new_art,) + manifest.artifacts[1:],
        )
        return dataclasses.replace(bundle, manifest=new_manifest)

    if vector in ("message_zh", "suggestions"):
        assert bundle.report is not None
        report = bundle.report
        issue0 = report.issues[0]
        new_issue = (
            dataclasses.replace(issue0, message_zh=payload)
            if vector == "message_zh"
            else dataclasses.replace(issue0, suggestions=(payload,))
        )
        new_report = dataclasses.replace(
            report,
            issues=(new_issue,) + report.issues[1:],
        )
        return dataclasses.replace(bundle, report=new_report)

    if vector == "suggested_title":
        assert bundle.report is not None
        new_report = dataclasses.replace(bundle.report, suggested_title=payload)
        return dataclasses.replace(bundle, report=new_report)

    if vector == "warnings":
        manifest = dataclasses.replace(bundle.manifest, warnings=(payload,))
        report = (
            dataclasses.replace(bundle.report, warnings=(payload,))
            if bundle.report is not None
            else None
        )
        return dataclasses.replace(bundle, manifest=manifest, report=report)

    raise AssertionError(f"unknown vector: {vector}")


class XssFixtureTests(unittest.TestCase):
    def test_fixture_loaded_and_non_whitespace(self) -> None:
        self.assertGreaterEqual(len(PAYLOADS), 10)
        for payload in PAYLOADS:
            self.assertTrue(payload.strip())
            self.assertLessEqual(len(payload), 120)
            self.assertLessEqual(len(payload), 40)


def _make_case(vector: str, index: int) -> object:
    def _test(self: unittest.TestCase) -> None:
        payload = PAYLOADS[index]
        bundle = _inject(make_rich_bundle(), vector, payload)
        assert_bundle_safe(self, bundle)

    _test.__name__ = f"test_xss_{vector}_{index:02d}"
    return _test


for _vector in ("page_title", "text", "role", "message_zh", "suggestions", "suggested_title", "warnings"):
    for _index in range(len(PAYLOADS)):
        _name = f"test_xss_{_vector}_{_index:02d}"
        setattr(XssFixtureTests, _name, _make_case(_vector, _index))


class XssCombinedTests(unittest.TestCase):
    def test_all_payloads_simultaneously_across_all_text_boxes_and_issues(self) -> None:
        bundle = make_rich_bundle()
        manifest = bundle.manifest
        new_arts = []
        for idx, art in enumerate(manifest.artifacts):
            boxes = []
            for b_idx, box in enumerate(art.text_boxes):
                p = PAYLOADS[(idx + b_idx) % len(PAYLOADS)]
                boxes.append(dataclasses.replace(box, text=p, lines=(p,)))
            new_arts.append(dataclasses.replace(art, text_boxes=tuple(boxes)))
        new_manifest = dataclasses.replace(
            manifest,
            warnings=tuple(PAYLOADS),
            artifacts=tuple(new_arts),
        )
        assert bundle.report is not None
        new_issues = []
        for idx, issue in enumerate(bundle.report.issues):
            p1 = PAYLOADS[idx % len(PAYLOADS)]
            p2 = PAYLOADS[(idx + 3) % len(PAYLOADS)]
            new_issues.append(
                dataclasses.replace(
                    issue,
                    message_zh=p1,
                    message_en=p2,
                    suggestions=tuple(PAYLOADS),
                )
            )
        new_report = dataclasses.replace(
            bundle.report,
            issues=tuple(new_issues),
            suggested_title=PAYLOADS[0],
            warnings=tuple(reversed(PAYLOADS)),
        )
        mega_title = PAYLOADS[0]  # keep page_title within 120 chars
        combined = dataclasses.replace(
            bundle,
            page_title=mega_title,
            manifest=new_manifest,
            report=new_report,
        )
        assert_bundle_safe(self, combined)

    def test_without_report_still_safe(self) -> None:
        for p in PAYLOADS:
            with self.subTest(payload=p):
                bundle = _inject(make_rich_bundle(with_report=False), "text", p)
                bundle = dataclasses.replace(bundle, page_title=p)
                html = assert_bundle_safe(self, bundle)
                self.assertIn("No compliance report attached", html)

    def test_crlf_and_control_sequences_never_emit_literal_cr(self) -> None:
        nasty = ["a\r\nb\rc\nd", "</script\r\n><script>alert(1)</script>", "<!--\r-->", "\"\r\n'\\</ScRiPt\t>"]
        for value in nasty:
            with self.subTest(value=value):
                bundle = dataclasses.replace(make_rich_bundle(), page_title=value)
                html = assert_bundle_safe(self, bundle)
                match = DATA_BLOCK_RE.search(html)
                assert match is not None
                self.assertEqual(json.loads(match.group(1))["page_title"], value)


if __name__ == "__main__":
    unittest.main()
