"""用真实包目录比对发行计划、隔离复制安装和锁文件。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from hashlib import sha256
from shutil import copytree, ignore_patterns

from modules.platform.distribution.installation import Install, artifacts, read
from modules.platform.distribution.publishing import stable
from modules.platform.distribution.resolution import dump_lock

SOURCE = Path(__file__).resolve().parents[3]
EXTERNAL = ("implement", "tdd", "code-review", "implement-spec", "to-spec", "to-tickets", "grilling")
COORDINATOR = "sdd"


COMMON = [f"core/foundation/common/{name}" for name in ("markdown", "filesystem", "git", "yaml", "runtime")]


class SddReleaseTests(unittest.TestCase):
    def test_full_release_matches_installed_copy(self):
        self.check_install([COORDINATOR], COMMON)

    def test_upgrade_coordinator_without_installing_stages(self):
        from datetime import datetime, timedelta
        import yaml

        with TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            source = Path(tmp) / "source/agent"
            for unit in ["skills/sdd", *("modules/" + name for name in COMMON)]:
                copytree(SOURCE / unit, source / unit, ignore=ignore_patterns("__pycache__"))
            manifest = source / "skills/sdd/manifest.yaml"
            current = yaml.safe_load(manifest.read_text())
            previous = (datetime.strptime(current["version"].rsplit(".", 1)[0], "%Y.%m%d")
                        - timedelta(days=1)).strftime("%Y.%m%d.1")
            manifest.write_text(yaml.safe_dump(dict(current, version=previous)))
            store = home / ".agents"
            for root in (source, SOURCE):
                install = Install(home, meta=root.parent, packages=(COORDINATOR,))
                plan = install.preview()
                install.apply(plan["approval"], gate=lambda _: "isolated")
                self.assertEqual(read(home)["lock"], plan["lock"])
                self.assertEqual([p.name for p in (store / "skills").iterdir()], [COORDINATOR])
            self.assertEqual((store / "skills/sdd/manifest.yaml").read_bytes(),
                             (SOURCE / "skills/sdd/manifest.yaml").read_bytes())

            runtime = store / "skills/sdd"
            pages = runtime / "references/frameworks"
            (pages / "demo.md").write_text("---\nid: demo\nname: Demo\n---\n")
            (pages / "broken.md").write_text("---\nid: [\n---\n")
            subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from scripts.lib import config, frameworks
assert set(frameworks.list_frameworks()[1]) == {"broken.md"}
config.save_preferences(".", {"framework": "demo"}, confirmed=True)
assert config.select_framework(".") == "demo"
assert config.select_framework(".", requested="openspec") == "openspec"
assert config.select_framework(".", current="speckit") == "speckit"
""", runtime], cwd=home, check=True)

    def test_existing_skills_without_sdd(self):
        self.check_install(["sdx-srs", "kn-tag"], [
            "sdx/shared", "core/foundation/scripts/lib", "sdx/srs",
            "knowledge/authoring/authoring/overview", "knowledge/ontology/model",
            "knowledge/authoring/maintenance/tag",
        ])

    def check_install(self, roots, modules):
        with self.subTest(roots=roots), TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            store = home / ".agents"
            install = Install(home, packages=tuple(roots))
            plan = install.preview()
            self.assertFalse(store.exists())
            packages = plan["lock"]["packages"]
            self.assertCountEqual([p["name"] for p in packages], roots + modules)
            install.apply(plan["approval"], gate=lambda _: "isolated")
            self.assertEqual((store / "manifest.lock").read_bytes(), dump_lock(plan["lock"]))
            for name in EXTERNAL:
                self.assertFalse((store / "skills" / name).exists(), name)
            runtime = store / "skills" / COORDINATOR
            if COORDINATOR in roots:
                subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from scripts.lib import config, frameworks
names, errors = frameworks.list_frameworks()
assert not errors, errors
assert names == {"tospec": "ToSpec", "speckit": "Spec Kit", "openspec": "OpenSpec"}, names
for key in names:
    assert config.select_framework(".", requested=key) == key
""", runtime], cwd=home, check=True)
                # Isolated mode prevents a missing runtime dependency resolving from source.
                feature = store.parent / "spec-smoke"
                (feature / "issues").mkdir(parents=True)
                ticket = runtime / "assets/ticket-template.md"
                (feature / "issues/01-smoke.md").write_bytes(ticket.read_bytes())
                output = subprocess.check_output(
                    [sys.executable, "-I", "-B", runtime / "scripts/sdd.py", "status",
                     feature, "--root", feature.parent], cwd=store.parent, text=True)
                result = json.loads(output)
                self.assertEqual(result["ready"], ["01"])
                self.assertEqual(result["stage"], "development")
                query = subprocess.check_output(
                    [sys.executable, "-I", "-B", "-c",
                     "import json, sys; sys.path.insert(0, sys.argv[1]); "
                     "from scripts.api import status; "
                     "print(json.dumps(status('.', root='.', explicit=sys.argv[2])))",
                     runtime, feature], cwd=store.parent, text=True)
                self.assertEqual(json.loads(query), result)
            else:
                self.assertFalse(runtime.exists())
            repo = home / "release"
            for item in packages:
                rel = item["kind"] + "s/" + item["name"]
                copytree(SOURCE / rel, repo / "agent" / rel,
                         ignore=ignore_patterns("__pycache__", "*.pyc"))
            for args in (("init", "-q"), ("add", "."), ("commit", "-qm", "fixture")):
                subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                                *args], cwd=repo, check=True)
            for item in packages:
                rel = item["kind"] + "s/" + item["name"]
                package = store / rel
                manifest = package / "manifest.yaml"
                self.assertFalse(manifest.samefile(SOURCE / rel / "manifest.yaml"))
                self.assertEqual(sha256(manifest.read_bytes()).hexdigest(), item["manifest_sha256"])
                files = {p.relative_to(package).as_posix(): (p.read_bytes(), bool(p.stat().st_mode & 0o111))
                         for p in package.rglob("*") if p.is_file()}
                self.assertEqual(sha256(artifacts.encode(files)).hexdigest(), item["artifact_sha256"])
                release = stable.build(repo, (item["kind"], item["name"]))
                self.assertEqual(release.manifest["version"], item["version"])
                runtime_files = artifacts.decode(release.raw)
                # 发布清单规范化，源码安装保留原始字节。
                self.assertEqual(set(runtime_files), set(files))
                for path in files.keys() - {"manifest.yaml"}:
                    self.assertEqual(runtime_files[path].data, files[path][0])
                if item["name"] == COORDINATOR:
                    upstream = (Path(__file__).parent / "upstream/LICENSE").read_bytes()
                    self.assertEqual((SOURCE / rel / "LICENSE").read_bytes(), upstream)
                    self.assertEqual((package / "LICENSE").read_bytes(), upstream)
                self.assertFalse((package / "tests").exists())
                self.assertFalse((package / "evals").exists())
