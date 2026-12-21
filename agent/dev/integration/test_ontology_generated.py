"""模型派生产物：仓库产物与当前生成器输出一致，且隔离安装树携带同一产物。

ARCH-08 只校验 derived 源的 fingerprint；本用例补上产物本身的逐字节比对，
让派生产物落后于生成器时在 integration 套件暴露，而不是只靠 engine 包内单测。
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
AGENT = REPO / "agent"
for path in (str(AGENT), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

from support import bash5  # noqa: E402
from modules.knowledge.ontology.engine import schema as engine_schema  # noqa: E402

SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
GENERATED = AGENT / "modules/knowledge/ontology/model/generated"
ARTIFACTS = ("vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json")
EXPECTED_SOURCE_HASH = "c230932cd1346646012439ce1d5fbe0af336e665f836ceb4ec32a39c32d69cb3"


def artifact_drift(installed: Path) -> list[str]:
    return [name for name in ARTIFACTS
            if not (installed / name).is_file()
            or (installed / name).read_bytes() != (GENERATED / name).read_bytes()]


class OntologyGeneratedArtifactsTests(unittest.TestCase):
    def test_isolated_install_detects_byte_drift(self):
        with tempfile.TemporaryDirectory(prefix="ontology-install-") as tmp:
            home = Path(tmp)
            workspace = home / "workspaces"
            workspace.mkdir()
            subprocess.run(
                [bash5(), AGENT / "skills/agent-install/scripts/agent-install.sh",
                 "--meta", REPO, "--scope=s", "--agents=cursor",
                 "--workspace", workspace, "--target", home],
                env=dict(os.environ, HOME=tmp, AGENT_INSTALL_PACKAGES="knowledge/ontology/model",
                         AGENT_INSTALL_RESOLVE_PACKAGES="0"), check=True,
            )
            installed = home / ".agents" / GENERATED.relative_to(AGENT)
            self.assertTrue(installed.resolve().is_relative_to(home.resolve()))
            self.assertEqual(artifact_drift(installed), [])
            changed = installed / ARTIFACTS[0]
            self.assertFalse(changed.is_symlink())
            self.assertEqual(changed.stat().st_nlink, 1)
            changed.write_bytes(changed.read_bytes() + b"\n")
            self.assertEqual(artifact_drift(installed), [changed.name])

    def test_committed_artifacts_match_fresh_generation(self):
        self.assertEqual(hashlib.sha256(SCHEMA.read_bytes()).hexdigest(), EXPECTED_SOURCE_HASH)
        with tempfile.TemporaryDirectory(prefix="ontology-generated-") as tmp:
            result = engine_schema.generate_artifacts(SCHEMA, Path(tmp))
            self.assertEqual(result.source_hash, EXPECTED_SOURCE_HASH)
            for name in ARTIFACTS:
                with self.subTest(artifact=name):
                    committed = GENERATED / name
                    self.assertTrue(committed.is_file(), committed)
                    self.assertEqual(result.files[name].read_bytes(), committed.read_bytes())

    def test_artifacts_are_self_consistent_with_schema_capabilities(self):
        import json

        data = json.loads(SCHEMA.read_text(encoding="utf-8"))
        declared = data["capabilities"]["sparql"]
        generated = json.loads((GENERATED / "capabilities.json").read_text(encoding="utf-8"))["sparql"]
        self.assertEqual(generated["supported"], declared["supported"])
        self.assertEqual(generated["unsupported"], declared["unsupported"])
        self.assertEqual(generated["limits"], declared["limits"])

        vocabulary = (GENERATED / "vocabulary.ttl").read_text(encoding="utf-8")
        self.assertIn(f"# source-hash: {EXPECTED_SOURCE_HASH}", vocabulary)
        shapes = (GENERATED / "shapes.ttl").read_text(encoding="utf-8")
        self.assertIn(f"# source-hash: {EXPECTED_SOURCE_HASH}", shapes)
        profile = json.loads((GENERATED / "profile.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(profile["metadata"]["source_hash"], EXPECTED_SOURCE_HASH)

    def test_manifest_derived_entries_match_current_schema_digest(self):
        """模型清单若声明 derived，fingerprint 必须与 schema 源字节一致。"""
        import yaml

        data = yaml.safe_load((AGENT / "modules/knowledge/ontology/model/manifest.yaml").read_text(encoding="utf-8"))
        entries = data.get("derived") or []
        self.assertIsInstance(entries, list)
        for item in entries:
            with self.subTest(artifact=item.get("artifact")):
                source = GENERATED.parent / str(item.get("source"))
                self.assertTrue(source.is_file(), source)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), item.get("fingerprint"))


if __name__ == "__main__":
    unittest.main()
