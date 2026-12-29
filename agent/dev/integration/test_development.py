"""用现有安装计划和公开运行资源验证 Development 三个独立包。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

AGENT = Path(__file__).resolve().parents[2]
SRC = AGENT / "modules/core/development"
sys.path[:0] = [str(AGENT), str(AGENT / "dev/tooling")]
from architecture import audit_graph
from modules.platform.distribution.installation import Install
from modules.core.development.packaging import closure, load_v2 as load
from modules.core.development.modules import check_module

PACKAGES = ("packaging", "modules", "skills")


class DevelopmentTests(unittest.TestCase):
    def test_sources(self):
        for package in PACKAGES:
            with self.subTest(package=package):
                self.assertEqual(check_module(SRC / package),
                                 ("module", "core/development/" + package))
        self.assertEqual(audit_graph(SRC), [])

    def test_runtime_only(self):
        manifests = [load(SRC / package) for package in PACKAGES]
        for package in PACKAGES:
            with self.subTest(package=package), tempfile.TemporaryDirectory() as tmp:
                key = ("module", "core/development/" + package)
                order = closure(manifests, [key])
                self.assertEqual(len(order), 1 if package == "packaging" else 2)
                request = Install(Path(tmp).resolve(), packages=(key[1],))
                preview = request.preview()
                plan = preview["lock"]
                request.apply(preview["approval"], gate=lambda repo: repo == AGENT.parent)
                self.assertEqual([p["name"] for p in plan["packages"]], [k[1] for k in order])
                for record in plan["packages"]:
                    src = AGENT / "modules" / record["name"]
                    dest = Path(tmp) / ".agents/modules" / record["name"]
                    self.assertEqual(load(dest), load(src))
                    self.assertFalse((dest / "tests").exists())
                subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, package],
                               check=True, cwd=Path(tmp) / ".agents")


PROBE = """
import importlib
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
name = sys.argv[1]
api = importlib.import_module("modules.core.development." + name)
assert Path(api.__file__).is_relative_to(Path.cwd())
if name == "packaging":
    assert api.satisfies("1.0.0", "[1.0.0, 2.0.0)")
else:
    check = api.check_module if name == "modules" else api.check_skill
    try:
        check(Path("absent"))
    except ValueError as exc:
        assert "missing manifest" in str(exc)
    else:
        raise AssertionError("accepted missing package")
"""
