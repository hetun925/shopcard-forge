from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RENDERER_DIR = REPO_ROOT / "src" / "renderer"

FORBIDDEN_SRC_PREFIXES = (
    "src.rules",
    "src.checker",
    "src.viewer",
    "src.pipeline",
    "src.cli",
    "src.demo_data",
)


class RendererDependencyIsolationTests(unittest.TestCase):
    def test_all_renderer_imports_are_stdlib_pil_or_contracts_or_renderer(self) -> None:
        files = sorted(RENDERER_DIR.rglob("*.py"), key=lambda p: p.as_posix())
        self.assertGreaterEqual(len(files), 6)
        stdlib = set(sys.stdlib_module_names)
        violations: list[str] = []

        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            rel = path.relative_to(REPO_ROOT).as_posix()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        full = alias.name
                        if root in stdlib or root == "PIL":
                            continue
                        if full == "src.contracts" or full.startswith("src.contracts.") or full == "src.renderer" or full.startswith("src.renderer."):
                            continue
                        violations.append(f"{rel}:{node.lineno} import {full}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        if node.level > 1:
                            violations.append(f"{rel}:{node.lineno} relative import escapes renderer package")
                        mod = node.module or ""
                        if mod.split(".")[0] in ("rules", "checker", "viewer"):
                            violations.append(f"{rel}:{node.lineno} relative sibling import {mod}")
                        continue
                    mod = node.module or ""
                    root = mod.split(".")[0]
                    if root in stdlib or root == "PIL":
                        continue
                    if mod == "src.contracts" or mod.startswith("src.contracts.") or mod == "src.renderer" or mod.startswith("src.renderer."):
                        continue
                    violations.append(f"{rel}:{node.lineno} from {mod} import ...")
                    for bad in FORBIDDEN_SRC_PREFIXES:
                        if mod == bad or mod.startswith(bad + "."):
                            violations.append(f"{rel}:{node.lineno} forbidden {bad}")

        self.assertEqual(violations, [])

    def test_renderer_never_calls_global_random_seed_or_loads_rule_packs(self) -> None:
        for path in sorted(RENDERER_DIR.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    attr = node.func.attr
                    self.assertNotIn(attr, ("seed", "load_rule_pack"), f"{path.name}:{node.lineno} calls {attr}")


if __name__ == "__main__":
    unittest.main()
