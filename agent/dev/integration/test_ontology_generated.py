"""模型派生产物：仓库产物与当前生成器输出一致，且隔离安装树携带同一产物。

ARCH-08 只校验 derived 源的 fingerprint；本用例补上产物本身的逐字节比对，
让派生产物落后于生成器时在 integration 套件暴露，而不是只靠 engine 包内单测。
"""
from __future__ import annotations

import hashlib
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

from modules.knowledge.ontology.engine import schema as engine_schema  # noqa: E402

SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
GENERATED = AGENT / "modules/knowledge/ontology/model/generated"
ARTIFACTS = ("vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json")
EXPECTED_SOURCE_HASH = "f7382a4f3d7418e3114d9489586cf15dc4a61ea328e5debdb5ad54c007c642b3"


class OntologyGeneratedArtifactsTests(unittest.TestCase):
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

    def test_every_relation_defers_domain_range_or_declares_known_endpoints(self):
        """关系要么声明 domain/range，要么显式 deferral；端点必须是已登记类。"""
        import json

        data = json.loads(SCHEMA.read_text(encoding="utf-8"))
        classes = set()
        for item in data["classes"]["types"]:
            classes.add(item["hierarchy"])
            classes.update(n for n in (item.get("type"),) if n)
            for level in item.get("levels") or []:
                classes.add(f"{item['hierarchy']}-L{level['level']}")
        for pid, spec in data["properties"]["relations"].items():
            with self.subTest(relation=pid):
                domain, rng = spec.get("domain"), spec.get("range")
                if domain and rng:
                    self.assertIn(domain, classes, f"{pid}.domain 未登记")
                    self.assertIn(rng, classes, f"{pid}.range 未登记")
                else:
                    self.assertIsNone(domain)
                    self.assertIsNone(rng)
                    self.assertEqual(spec.get("deferral", {}).get("scope"), "domain_range")

    def test_settles_to_domain_range_is_deferred_not_derived(self):
        """settles_to 的端点属领域类，不再从元本体派生出 domain/range 公理。"""
        from rdflib import Graph, Namespace
        from rdflib.namespace import RDF, RDFS

        graph = Graph().parse(GENERATED / "vocabulary.ttl", format="turtle")
        ak = Namespace("https://ai-knowledge.local/ontology#")
        self.assertIn((ak.settles_to, RDF.type, RDF.Property), graph)
        self.assertNotIn((ak.settles_to, RDFS.domain, None), graph)
        self.assertNotIn((ak.settles_to, RDFS.range, None), graph)
        axioms = list(graph.subjects(RDF.type, ak.Axiom))
        self.assertEqual(len(axioms), 10)
        self.assertFalse(any(str(graph.value(a, ak.object) or "").split("#")[-1] in {"ChargeBill", "Settlement"} for a in axioms))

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
