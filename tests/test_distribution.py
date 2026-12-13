# SPDX-License-Identifier: AGPL-3.0-only
"""Guard the source launcher and the standalone Windows bundle against layout drift."""
import ast
from pathlib import Path
import runpy
from unittest import TestCase

from cuetrack import ROOT


class DistributionTests(TestCase):
    def test_checkout_root(self):
        self.assertEqual(ROOT, Path(__file__).resolve().parents[1])
        self.assertTrue((ROOT / "scripts/stream_env.sh").is_file())
        self.assertTrue((ROOT / "cuetrack_ui.py").is_file())

    def test_windows_manifest(self):
        manifest = runpy.run_path(str(ROOT / "packaging/windows/bundle.py"))["APP"]
        src = ROOT / "src/cuetrack"
        shipped = {Path("__init__.py")}
        for package, names in manifest.items():
            for name in ("__init__", *names):
                shipped.add(Path(package) / (name + ".py"))
        self.assertEqual(shipped, {p.relative_to(src) for p in src.rglob("*.py")})

    def test_runtime_does_not_require_development_tools(self):
        forbidden = {"benchmarks", "experiments", "tests", "scripts"}
        for path in (ROOT / "src/cuetrack").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    modules = [node.module]
                else:
                    continue
                for module in modules:
                    self.assertNotIn(module.split(".")[0], forbidden, f"{path}:{node.lineno}")
