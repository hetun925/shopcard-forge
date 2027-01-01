from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from src.contracts import (
    ErrorCode,
    ForgeError,
    atomic_write_bytes,
    atomic_write_text,
    canonical_json_text,
    normalize_rel_posix,
    read_json,
    safe_join,
    to_posix_rel,
    write_json_atomic,
)


class AtomicIoAndPathTests(unittest.TestCase):
    def test_atomic_write_and_overwrite_leave_no_temp_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "nested" / "out.txt"
            atomic_write_text(target, "第一行\r\n第二行\r第三行\n")
            self.assertEqual(target.read_bytes(), "第一行\n第二行\n第三行\n".encode("utf-8"))
            atomic_write_bytes(target, b"second-version")
            self.assertEqual(target.read_bytes(), b"second-version")
            files = list((root / "nested").iterdir())
            self.assertEqual(files, [target])
            self.assertFalse(any(p.name.endswith(".tmp") for p in root.rglob("*")))

    def test_canonical_json_and_read_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            write_json_atomic(path, {"b": 2, "a": "中文"})
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", raw)
            self.assertTrue(raw.endswith(b"\n"))
            self.assertEqual(read_json(path), {"b": 2, "a": "中文"})
            # BOM tolerated on external input
            (Path(tmp) / "bom.json").write_bytes(b"\xef\xbb\xbf" + canonical_json_text({"x": 1}).encode("utf-8"))
            self.assertEqual(read_json(Path(tmp) / "bom.json"), {"x": 1})

            with self.assertRaises(ForgeError) as ctx:
                read_json(Path(tmp) / "missing.json")
            self.assertEqual(ctx.exception.code, ErrorCode.INPUT_NOT_FOUND)

            bad = Path(tmp) / "bad.json"
            bad.write_bytes(b"{not-json")
            with self.assertRaises(ForgeError) as ctx2:
                read_json(bad)
            self.assertEqual(ctx2.exception.code, ErrorCode.SCHEMA_VALIDATION_FAILED)

    def test_path_normalization_accepts_and_rejects(self) -> None:
        self.assertEqual(normalize_rel_posix("images/main-1x1.png"), "images/main-1x1.png")
        bad_values = [
            "",
            "../secret",
            "a/../b",
            "./a",
            "a//b",
            "/abs/path",
            "C:" + "/" + "Users" + "/x",
            "C:" + chr(92) + "x",
            "a\\b",
            "a:stream",
            "http://example.invalid/x",
            "a/",
            "CON.txt",
            "lpt1.png",
            "trailing.",
            " lead.png",
            "trail.png ",
        ]
        for value in bad_values:
            with self.subTest(value=value):
                with self.assertRaises(ForgeError) as ctx:
                    normalize_rel_posix(value)
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_PATH)

    def test_safe_join_confinement_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            (root / "images").mkdir()
            img = root / "images" / "a.png"
            img.write_bytes(b"abc")
            self.assertEqual(safe_join(root, "images/a.png", must_exist=True), img.resolve())

            with self.assertRaises(ForgeError) as ctx:
                safe_join(root, "images/missing.png", must_exist=True)
            self.assertEqual(ctx.exception.code, ErrorCode.INPUT_NOT_FOUND)

            outside = Path(tmp) / "outside.txt"
            outside.write_bytes(b"outside")
            link = root / "link.txt"
            try:
                os.symlink(outside, link)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation not permitted on this platform")
            with self.assertRaises(ForgeError) as ctx2:
                safe_join(root, "link.txt")
            self.assertEqual(ctx2.exception.code, ErrorCode.INVALID_PATH)

    def test_to_posix_rel_rejects_paths_outside_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "sub").mkdir(parents=True)
            inside = root / "sub" / "a.png"
            inside.write_bytes(b"x")
            self.assertEqual(to_posix_rel(inside, root), "sub/a.png")
            outside = Path(tmp) / "outside.png"
            outside.write_bytes(b"x")
            with self.assertRaises(ForgeError):
                to_posix_rel(outside, root)


if __name__ == "__main__":
    unittest.main()
