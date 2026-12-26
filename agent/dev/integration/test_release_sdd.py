"""用真实包目录比对发行计划、隔离复制安装和锁文件。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from release_support import REPO, _sha
from release import release_plan
from modules.platform.distribution.installation import (
    artifact_digest_of_dir, load_lock, validate_lock,
)
from modules.platform.distribution.installation.environment import apply, approval_digest, preview

SOURCE = REPO / "agent"
SDD = "core/engineering/sdd"
FULL = ["implement", "tdd", "code-review", "implement-spec", "grilling", "to-spec", "to-tickets"]


class SddReleaseTests(unittest.TestCase):
    def test_full_release_matches_installed_copy(self):
        self.check_install(FULL, [SDD])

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
                self.assertFalse((package / "tests").exists())
                self.assertFalse((package / "evals").exists())
