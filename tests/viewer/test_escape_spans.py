from __future__ import annotations

import json
import math
import random
import unittest

from src.contracts import TextSpan
from src.viewer.escape import escape_json_for_html, merge_highlight_spans


class EscapeJsonForHtmlTests(unittest.TestCase):
    def test_roundtrip_and_escapes_special_characters(self) -> None:
        obj = {
            "html": "</script><script>alert(1)</script><img src=x onerror=alert(1)>",
            "entities": "&lt;script&gt; & 'quotes' \"double\" \\backslash\\",
            "separators": "before\u2028middle\u2029after",
            "unicode": "中文标题 · 色卡矩阵 · 🥤🚀✨",
            "newlines": "line1\r\nline2\rline3\n",
            "nested": [1, -2.5, True, False, None, {"<k>": "<v>&"}],
        }
        out = escape_json_for_html(obj)
        self.assertEqual(json.loads(out), obj)
        self.assertNotIn("<", out)
        self.assertNotIn(">", out)
        self.assertNotIn("&", out)
        self.assertNotIn("\u2028", out)
        self.assertNotIn("\u2029", out)
        self.assertNotIn("\r", out)
        self.assertIn("\\u003c", out)
        self.assertIn("\\u003e", out)
        self.assertIn("\\u0026", out)
        self.assertIn("\\u2028", out)
        self.assertIn("\\u2029", out)
        self.assertIn("中文标题", out)
        self.assertIn("🥤", out)

    def test_non_finite_numbers_rejected(self) -> None:
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    escape_json_for_html({"x": value})


class MergeHighlightSpansTests(unittest.TestCase):
    def assert_exact_reconstruction(
        self,
        original: str,
        spans: object,
        expected: tuple[tuple[int, int], ...] | None = None,
    ) -> tuple[tuple[int, int], ...]:
        merged = merge_highlight_spans(spans, len(original))
        self.assertIsInstance(merged, tuple)
        for pair in merged:
            self.assertIsInstance(pair, tuple)
            self.assertEqual(len(pair), 2)
            self.assertIsInstance(pair[0], int)
            self.assertIsInstance(pair[1], int)
        if expected is not None:
            self.assertEqual(merged, expected)
        for prev, nxt in zip(merged, merged[1:]):
            self.assertLess(prev[0], prev[1])
            self.assertLess(prev[1], nxt[0], "merged intervals must be sorted, non-overlapping, non-adjacent")
        if merged:
            self.assertGreaterEqual(merged[0][0], 0)
            self.assertLessEqual(merged[-1][1], len(original))
            self.assertLess(merged[-1][0], merged[-1][1])

        cursor = 0
        rebuilt: list[str] = []
        marked_pieces: list[str] = []
        for s, e in merged:
            rebuilt.append(original[cursor:s])
            mark_piece = original[s:e]
            rebuilt.append(mark_piece)
            marked_pieces.append(mark_piece)
            cursor = e
        rebuilt.append(original[cursor:])
        self.assertEqual("".join(rebuilt), original)

        expected_indices: set[int] = set()
        for item in spans if isinstance(spans, (list, tuple)) else ():
            if isinstance(item, dict):
                s0, e0 = item["start"], item["end"]
            elif isinstance(item, TextSpan):
                s0, e0 = item.start, item.end
            else:
                s0, e0 = item
            s1 = max(0, int(s0))
            e1 = min(len(original), int(e0))
            if e1 > s1:
                expected_indices.update(range(s1, e1))
        actual_indices: set[int] = set()
        for s, e in merged:
            actual_indices.update(range(s, e))
        self.assertEqual(actual_indices, expected_indices)
        self.assertEqual("".join(marked_pieces), "".join(original[i] for i in sorted(actual_indices)))
        return merged

    def test_overlap_adjacent_nested_and_unsorted(self) -> None:
        text = "0123456789abcdefghijklmnopqrst"
        self.assert_exact_reconstruction(text, [(5, 10), (3, 7), (12, 15)], ((3, 10), (12, 15)))
        self.assert_exact_reconstruction(text, [(3, 5), (5, 9), (9, 10)], ((3, 10),))
        self.assert_exact_reconstruction(text, [(2, 25), (4, 8), (6, 10), (24, 28)], ((2, 28),))
        self.assert_exact_reconstruction(text, [(9, 12), (1, 4), (4, 9)], ((1, 12),))

    def test_clamping_to_bounds_and_empty_cases(self) -> None:
        text = "abcdefghij"
        self.assert_exact_reconstruction(text, [(-8, 3), (8, 40)], ((0, 3), (8, 10)))
        self.assert_exact_reconstruction(text, [(-20, -5), (25, 30), (4, 4), (8, 3)], ())
        self.assert_exact_reconstruction(text, [], ())
        self.assert_exact_reconstruction(text, None, ())
        self.assert_exact_reconstruction("", [(0, 5)], ())
        self.assertEqual(merge_highlight_spans([(0, 3)], 0), ())
        self.assertEqual(merge_highlight_spans([(0, 3)], -5), ())

    def test_accepts_textspan_dict_list_and_objects(self) -> None:
        spans = [TextSpan(1, 4), {"start": 3, "end": 6}, [5, 9], (8, 12)]
        self.assert_exact_reconstruction("0123456789abcdef", spans, ((1, 12),))
        self.assertEqual(merge_highlight_spans([{"start": "bad", "end": 4}, "oops", None], 10), ())

    def test_deterministic_randomized_union_property(self) -> None:
        rng = random.Random(20260101)
        text = "标题🥤abcdefg中文尾" * 3
        for _ in range(200):
            spans = []
            for _j in range(rng.randint(0, 30)):
                s = rng.randint(-12, len(text) + 8)
                e = s + rng.randint(-4, 18)
                spans.append((s, e))
            shuffled = list(spans)
            rng.shuffle(shuffled)
            first = self.assert_exact_reconstruction(text, spans)
            second = self.assert_exact_reconstruction(text, shuffled)
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
