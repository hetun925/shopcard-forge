from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools.check_repo_hygiene import REPO_ROOT, main, scan_repository


class RepoHygieneTests(unittest.TestCase):
    def test_current_repository_passes_hygiene(self) -> None:
        violations = scan_repository(REPO_ROOT)
        self.assertEqual(violations, (), [v.to_dict() for v in violations[:20]])

    def test_dirty_tree_rules_and_clean_url_non_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "crlf.txt").write_bytes(b"hello\r\n")
            (root / "mail.txt").write_bytes(("contact " + "alice" + chr(64) + "example" + ".org" + "\n").encode("utf-8"))
            (root / "win.txt").write_bytes(("C:" + chr(92) + "Users" + chr(92) + "bob" + chr(92) + "f.txt\n").encode("utf-8"))
            (root / "mac.txt").write_bytes(("/" + "Users" + "/" + "bob/file\n").encode("utf-8"))
            (root / "lin.txt").write_bytes(("/" + "home" + "/" + "bob/file\n").encode("utf-8"))
            (root / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
            (root / "nofinal.txt").write_bytes(b"no newline")
            (root / "trail.txt").write_bytes(b"trailing space \n")
            (root / "clean.md").write_bytes(
                "Repository: https://github.com/hetun925/shopcard-forge\nratio: 1:1\nport: 8080\n".encode("utf-8")
            )
            (root / "pixel.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\r\n")
            (root / "out").mkdir()
            (root / "out" / "ignored.txt").write_bytes(("a" + chr(64) + "b.org\n").encode("utf-8"))

            violations = scan_repository(root)
            rules = {(v.rel_path, v.rule) for v in violations}
            self.assertIn(("crlf.txt", "CR_LINE_ENDING_FORBIDDEN"), rules)
            self.assertIn(("mail.txt", "EMAIL_LITERAL_FORBIDDEN"), rules)
            self.assertIn(("win.txt", "ABSOLUTE_DRIVE_PATH_FORBIDDEN"), rules)
            self.assertIn(("mac.txt", "PERSONAL_HOME_PATH_FORBIDDEN"), rules)
            self.assertIn(("lin.txt", "PERSONAL_HOME_PATH_FORBIDDEN"), rules)
            self.assertIn(("bom.txt", "UTF8_BOM_FORBIDDEN"), rules)
            self.assertIn(("nofinal.txt", "MISSING_FINAL_NEWLINE"), rules)
            self.assertIn(("trail.txt", "TRAILING_WHITESPACE"), rules)
            self.assertFalse(any(v.rel_path == "clean.md" for v in violations))
            self.assertFalse(any(v.rel_path == "pixel.png" for v in violations))
            self.assertFalse(any(v.rel_path.startswith("out/") for v in violations))

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--root", str(root)])
            self.assertEqual(code, 2)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["ok"])

    def test_worktree_gitfile_dotgit_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gitdir_pointer = "gitdir: " + "D:" + "/" + "repos" + "/" + "demo" + "/" + ".git" + "/" + "worktrees" + "/" + "wt\n"
            (root / ".git").write_bytes(gitdir_pointer.encode("utf-8"))
            (root / "module.py").write_bytes(b"VALUE = 1\n")
            self.assertEqual(scan_repository(root), ())

    def test_clean_tree_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok.py").write_bytes(b"VALUE = 1\n")
            self.assertEqual(scan_repository(root), ())
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--root", str(root)])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
