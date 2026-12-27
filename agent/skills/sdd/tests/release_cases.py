"""用真实包目录比对发行计划、隔离复制安装和锁文件。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from release_support import REPO, _sha
from release import release_plan
from modules.platform.distribution.installation import (
    artifact_digest_of_dir, load_lock, validate_lock,
)
from modules.platform.distribution.installation.environment import apply, approval_digest, preview

SOURCE = REPO / "agent"
EXTERNAL = ("implement", "tdd", "code-review", "implement-spec", "to-spec", "to-tickets", "grilling")
COORDINATOR = "sdd"


class SddReleaseTests(unittest.TestCase):
    def test_full_release_matches_installed_copy(self):
        self.check_install([COORDINATOR], ["core/foundation/common/markdown"])

    def test_upgrade_coordinator_without_installing_stages(self):
        from shutil import copytree, ignore_patterns
        from datetime import datetime, timedelta
        import yaml

        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            source = Path(tmp) / "source"
            for unit in ("skills/sdd", "modules/core/foundation/common/markdown"):
                copytree(SOURCE / unit, source / unit, ignore=ignore_patterns("__pycache__"))
            manifest = source / "skills/sdd/manifest.yaml"
            current = yaml.safe_load(manifest.read_text())
            previous = (datetime.strptime(current["version"].rsplit(".", 1)[0], "%Y.%m.%d")
                        - timedelta(days=1)).strftime("%Y.%m.%d.1")
            manifest.write_text(yaml.safe_dump(dict(current, version=previous)))
            for operation, root in (("install", source), ("upgrade", SOURCE)):
                plan = preview(operation, root, store, [COORDINATOR])
                apply(operation, root, store, [COORDINATOR], approval_digest(plan))
                validate_lock(plan, load_lock(store / "manifest.lock"))
                self.assertEqual([p.name for p in (store / "skills").iterdir()], [COORDINATOR])
            self.assertEqual((store / "skills/sdd/manifest.yaml").read_bytes(),
                             (SOURCE / "skills/sdd/manifest.yaml").read_bytes())

    def test_existing_skills_without_sdd(self):
        self.check_install(["sdx-srs", "kn-tag"], [
            "sdx/shared", "core/foundation/scripts/lib", "sdx/srs",
            "knowledge/authoring/authoring/overview", "knowledge/ontology/model",
            "knowledge/authoring/authoring/governance", "knowledge/authoring/maintenance/tag",
        ])

    def check_install(self, roots, modules):
        with self.subTest(roots=roots), TemporaryDirectory() as tmp:
            store = Path(tmp) / "store"
            release = release_plan({"packages": {}}, {"roots": roots, "manifests": SOURCE})
            expected = roots + modules
            self.assertCountEqual(release["combination"], expected)
            plan = preview("install", SOURCE, store, roots)
            self.assertFalse(store.exists())
            self.assertCountEqual([p["name"] for p in plan["packages"]], expected)
            apply("install", SOURCE, store, roots, approval_digest(plan))
            validate_lock(plan, load_lock(store / "manifest.lock"))
            for name in EXTERNAL:
                self.assertFalse((store / "skills" / name).exists(), name)
            runtime = store / "skills" / COORDINATOR
            if COORDINATOR in roots:
                # Isolated mode prevents a missing runtime dependency resolving from source.
                feature = store.parent / "spec-smoke"
                (feature / "issues").mkdir(parents=True)
                ticket = runtime / "assets/ticket-template.md"
                (feature / "issues/01-smoke.md").write_bytes(ticket.read_bytes())
                output = subprocess.check_output(
                    [sys.executable, "-I", "-B", runtime / "scripts/sdd.py", "status",
                     feature, "--root", feature.parent], cwd=store.parent, text=True)
                self.assertEqual(json.loads(output)["ready"], ["01"])
            else:
                self.assertFalse(runtime.exists())
            published = {p["name"]: p for p in release["releases"]}
            for item in plan["packages"]:
                package = store / item["store_path"]
                manifest = package / "manifest.yaml"
                self.assertFalse(manifest.samefile(Path(item["source"]) / "manifest.yaml"))
                digest = _sha(manifest.read_bytes())
                record = published[item["name"]]
                self.assertEqual(record["version"], item["version"])
                self.assertEqual(record["digest"], digest)
                self.assertEqual(item["manifest_digest"], digest)
                self.assertEqual(artifact_digest_of_dir(package, digest), item["artifact_digest"])
                if item["name"] == COORDINATOR:
                    upstream = (Path(__file__).parent / "upstream/LICENSE").read_bytes()
                    self.assertEqual((Path(item["source"]) / "LICENSE").read_bytes(), upstream)
                    self.assertEqual((package / "LICENSE").read_bytes(), upstream)
                self.assertFalse((package / "tests").exists())
                self.assertFalse((package / "evals").exists())
