"""用现有安装计划和公开运行资源验证 Development 四个独立包。"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

AGENT = Path(__file__).resolve().parents[2]
SRC = AGENT / "modules/core/development"
sys.path[:0] = [str(AGENT), str(AGENT / "modules/platform/distribution/src"),
                str(AGENT / "dev/tooling")]
from architecture import audit_graph
from install_plan import build_install_plan
from modules.core.development.packaging import closure, load
from modules.core.development.modules import check_module

PACKAGES = ("packaging", "modules", "skills", "evaluation")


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
                plan = build_install_plan(SRC, [key[1]])
                self.assertEqual([p["name"] for p in plan["packages"]], [k[1] for k in order])
                for record in plan["packages"]:
                    src = Path(record["source"])
                    dest = Path(tmp) / "modules" / record["name"]
                    dest.mkdir(parents=True)
                    for item in load(src)["distribution"]["include"]:
                        shutil.copyfile(src / item, dest / item)
                    self.assertEqual(load(dest), load(src))
                    self.assertFalse((dest / "tests").exists())
                subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, package],
                               check=True, cwd=tmp)


PROBE = """
import importlib
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
name = sys.argv[1]
api = importlib.import_module("modules.core.development." + name)
assert Path(api.__file__).is_relative_to(Path.cwd())
if name == "packaging":
    assert api.matches("2026.12.19.1", ">=2026.12.19.1")
elif name == "evaluation":
    assert api.evaluate("demo", "2026.12.19.1", [{"status": "NOT_RUN"}])["status"] == "not-run"
else:
    check = api.check_module if name == "modules" else api.check_skill
    try:
        check(Path("absent"))
    except ValueError as exc:
        assert "missing manifest" in str(exc)
    else:
        raise AssertionError("accepted missing package")
"""
