"""模型派生产物：仓库产物与当前生成器输出一致，且隔离安装树携带同一产物。

ARCH-08 只校验 derived 源的 fingerprint；本用例补上产物本身的逐字节比对，
让派生产物落后于生成器时在 integration 套件暴露，而不是只靠 engine 包内单测。
"""
from __future__ import annotations

import hashlib
import json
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
EXPECTED_SOURCE_HASH = "294e38ec69c82c07a23d369bdcd3d6d851db8b86ae154ed747dd5a9ccd4217eb"


def artifact_drift(installed: Path) -> list[str]:
    return [name for name in ARTIFACTS
            if not (installed / name).is_file()
            or (installed / name).read_bytes() != (GENERATED / name).read_bytes()]


class OntologyGeneratedArtifactsTests(unittest.TestCase):
    def test_stream_parent_shacl(self):
        from pyshacl import validate
        from rdflib import Graph, Literal, Namespace
        from rdflib.namespace import RDF

        ak = Namespace("https://ai-knowledge.local/ontology#")
        shapes = Graph().parse(GENERATED / "shapes.ttl", format="turtle")
        data = Graph()
        data.add((ak.stream, RDF.type, ak.VS))
        data.add((ak.stream, ak.end_to_end_owner, Literal("履约组")))
        for chain in (ak.first, ak.second):
            data.add((chain, RDF.type, ak.VC))
            data.add((chain, ak.responsibility_org, Literal("交易中心")))
        data.add((ak.domain, RDF.type, ak.BD))
        for parents, expected in [([ak.first], True), ([], False), ([ak.first, ak.second], False),
                                  ([ak.domain], False)]:
            with self.subTest(parents=parents):
                data.remove((ak.stream, ak.parent, None))
                for parent in parents:
                    data.add((ak.stream, ak.parent, parent))
                conforms, _, report = validate(data, shacl_graph=shapes, inference="none")
                self.assertEqual(expected, conforms, report)

    def test_ec_owner_shacl(self):
        from pyshacl import validate
        from rdflib import Graph, Namespace, URIRef
        from rdflib.namespace import RDF, SH

        ak = Namespace("https://ai-knowledge.local/ontology#")
        shapes = Graph().parse(GENERATED / "shapes.ttl", format="turtle")
        domains = [ak.root] + [ak[f"sub{level}"] for level in range(1, 13)]
        data = Graph()
        data.add((ak.capability, RDF.type, ak.EC))
        data.add((ak.root, RDF.type, ak.BD))
        for level, node in enumerate(domains[1:], 1):
            data.add((node, RDF.type, ak[f"BSD-L{level}"]))
            data.add((node, ak.parent, domains[level - 1]))

        for level in (0, 1, 2, 3, 4, 12):
            with self.subTest(owner="BD" if not level else f"BSD-L{level}"):
                graph = data + Graph()
                graph.add((ak.capability, ak.maps_to, domains[level]))
                graph.add((domains[level], ak.mapped_by, ak.capability))
                conforms, _, report = validate(graph, shacl_graph=shapes, inference="none")
                self.assertTrue(conforms, report)

        for kind in ("missing", "multiple", "untyped", "BU", "BSD", "BSD-L0", "BSD-L01",
                     "BSD-L4x", "https://foreign.example/#BSD-L4"):
            with self.subTest(invalid=kind):
                graph = data + Graph()
                if kind == "multiple":
                    for domain in domains[:2]:
                        graph.add((ak.capability, ak.maps_to, domain))
                elif kind != "missing":
                    graph.add((ak.capability, ak.maps_to, ak.other))
                    if kind != "untyped":
                        graph.add((ak.other, RDF.type, URIRef(kind) if "://" in kind else ak[kind]))
                conforms, results, report = validate(graph, shacl_graph=shapes, inference="none")
                self.assertFalse(conforms, report)
                self.assertTrue(any(results.value(result, SH.resultPath) == ak.maps_to
                                    for result in results.subjects(SH.focusNode, ak.capability)), report)

    def test_solution_assignment_fields(self):
        contract = json.loads(SCHEMA.read_text())["constraints"]["enterprise_architecture"]
        self.assertEqual(["ec", "role", "organization", "scope", "service_users", "requirement"],
                         contract["ec_assignment_fields"])
        self.assertEqual(["vss"], contract["ec_assignment_optional_fields"])

    def test_context_relations(self):
        model = json.loads(SCHEMA.read_text())
        edges = model["relations"]["allowed_edges"]
        self.assertEqual([verb for verb, pairs in edges.items() if "PM→BC" in pairs], ["maps_to"])
        owner = {"source": "AGG", "verb": "implements_to", "target": "BC"}
        self.assertIn(owner, model["cardinality"]["many_to_one"])
        self.assertNotIn(owner, model["cardinality"]["one_to_one"])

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

    def test_settles_to_is_not_part_of_meta_relation_set(self):
        """settles_to 属领域关系，已从元本体 relations 与生成产物中移除。"""
        import json

        from rdflib import Graph, Namespace
        from rdflib.namespace import RDF

        declared = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["relations"]
        self.assertNotIn("settles_to", declared)
        self.assertNotIn("settled_by", declared)
        graph = Graph().parse(GENERATED / "vocabulary.ttl", format="turtle")
        ak = Namespace("https://ai-knowledge.local/ontology#")
        self.assertNotIn((ak.settles_to, RDF.type, RDF.Property), graph)
        axioms = list(graph.subjects(RDF.type, ak.Axiom))
        # 6 inverseOf + BSD 抽象类 levels 派生的 3 条 subClassOf 公理
        self.assertEqual(len(axioms), 6 + 3)
        self.assertFalse(any(str(graph.value(item, ak.axiomId) or "").startswith("ax-meta-subclassof-fixed")
                             for item in axioms))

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
