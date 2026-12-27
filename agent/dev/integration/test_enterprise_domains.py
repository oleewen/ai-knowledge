"""Enterprise domain ownership through the public validator and identity API."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]
for folder in (HERE, AGENT, AGENT / "modules/knowledge/instance/cli/tests/knowledge-validation"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from validation_fixture import ValidationCase
from test_enterprise_capabilities_03 import ENTITY
from modules.knowledge.instance.document.identity_paths import expected_relpath, resolve_entity_identity
from modules.knowledge.ontology.model.profile import parse_ontology_profile


class EnterpriseDomains(ValidationCase):
    def test_nested_paths_round_trip(self):
        for level in (3, 4, 12):
            with self.subTest(level=level):
                eid = f"BSD-A-L{level}"
                profile = parse_ontology_profile({"ontology": {
                    "version": 1, "model_version": "v2", "type": "Business Subdomain",
                    "hierarchy": f"BSD-L{level}", "id": eid, "title": "子域",
                    "description": "业务子域", "timestamp": "2026-12-27T00:00:00Z",
                }})
                path = expected_relpath(profile, "enterprise", "BD-A")
                self.assertEqual(f"knowledge/business/BD/BD-A/{eid}.md", str(path))
                self.assertEqual("PASS", resolve_entity_identity(profile, "enterprise", path).status)

    def domain(self, eid, hierarchy, relations, host="BD-A", cross=""):
        code = eid.split("-")[0]
        name = {"BD": "Business Domain", "BSD": "Business Subdomain", "EC": "Enterprise Capability"}[code]
        folder = "EC" if code == "EC" else f"BD/{host}"
        text = ENTITY.format(eid=eid, type=name, tag=code, hierarchy=hierarchy, relations=relations + "\n")
        self.put(f"knowledge/business/{folder}/{eid}.md", text.replace("## 跨视角", "## 跨视角\n" + cross))

    def tree(self, *, bilateral=True):
        self.domain("BD-A", "BD", "- children: BSD-A")
        for n, (eid, parent) in enumerate((("BSD-A", "BD-A"), ("BSD-A-L2", "BSD-A"),
                                           ("BSD-A-L3", "BSD-A-L2")), 1):
            children = f"\n- children: BSD-A-L{n + 1}" if bilateral else ""
            self.domain(eid, f"BSD-L{n}", f"- parent: {parent}{children}")
        self.domain("BSD-A-L4", "BSD-L4", "- parent: BSD-A-L3")

    def failures(self):
        return [(x["rule"], x["evidence"]) for x in self.run_cli()["checks"] if x["status"] == "FAIL"]

    def test_each_subdomain_requires_reverse_children(self):
        from modules.knowledge.ontology.engine import graph, schema

        self.tree(bilateral=False)
        failures = self.failures()
        config = dict(repo_root=self.repo, doc_root=self.doc, knowledge_root=self.doc / "knowledge",
                      workspace=str(self.repo))
        model = schema.load_schema(schema.DEFAULT_SCHEMA_PATH)
        report = graph.build_graph_bundle(config, model).report
        self.assertEqual("FAIL", report.status)
        for parent, child in (("BSD-A", "BSD-A-L2"), ("BSD-A-L2", "BSD-A-L3"),
                              ("BSD-A-L3", "BSD-A-L4")):
            with self.subTest(child=child):
                self.assertIn(("relations.reverse", f"{parent}.children → {child}"), failures)
                self.assertIn(f"relations.reverse: 缺少 {parent}.children -> {child}", report.messages)
        self.tree()
        self.assertEqual("PASS", graph.build_graph_bundle(config, model).report.status)

    def test_domain_chain(self):
        self.tree()
        self.assertEqual([], self.failures())
        for parent in ("", "- parent: BSD-A", "- parent: BSD-X-L2", "- parent: BSD-A-L3"):
            with self.subTest(parent=parent):
                self.domain("BSD-A-L3", "BSD-L3", parent)
                self.assertIn("relations.bsd_parent", dict(self.failures()))

    def test_exactly_one_resolved_owner(self):
        self.tree()
        for n, (owner, parent) in enumerate((
            ("BD-A", "- children: BSD-A"), ("BSD-A", "- parent: BD-A\n- children: BSD-A-L2"),
            ("BSD-A-L2", "- parent: BSD-A\n- children: BSD-A-L3"),
            ("BSD-A-L3", "- parent: BSD-A-L2\n- children: BSD-A-L4"),
            ("BSD-A-L4", "- parent: BSD-A-L3"),
        )):
            self.domain(owner, f"BSD-L{n}" if n else "BD", f"{parent}\n- mapped_by: EC-D{n}")
            self.domain(f"EC-D{n}", "EC", f"- maps_to: {owner}")
        self.assertEqual([], self.failures())
        for owner in ("", "- maps_to: BD-A\n- maps_to: BSD-A", "- maps_to: BSD-X-L3"):
            with self.subTest(owner=owner):
                self.domain("EC-X", "EC", owner)
                self.assertIn("relations.ec_owner", dict(self.failures()))

    def test_decomposition_and_sibling_reuse(self):
        self.tree()
        self.domain("BSD-A", "BSD-L1", "- parent: BD-A\n- children: BSD-A-L2, BSD-B-L2")
        self.domain("BSD-A-L2", "BSD-L2", "- parent: BSD-A\n- children: BSD-A-L3\n- mapped_by: EC-P, EC-SAME")
        self.domain("BSD-A-L4", "BSD-L4", "- parent: BSD-A-L3\n- mapped_by: EC-DEEP")
        self.domain("BSD-B-L2", "BSD-L2", "- parent: BSD-A\n- mapped_by: EC-OTHER")
        self.domain("EC-P", "EC", "- maps_to: BSD-A-L2\n- children: EC-SAME, EC-DEEP",
                    cross="- used_by: EC-OTHER")
        self.domain("EC-SAME", "EC", "- maps_to: BSD-A-L2\n- parent: EC-P")
        self.domain("EC-DEEP", "EC", "- maps_to: BSD-A-L4\n- parent: EC-P")
        self.domain("EC-OTHER", "EC", "- maps_to: BSD-B-L2", cross="- uses_to: EC-P")
        self.assertEqual([], self.failures())
        self.domain("EC-P", "EC", "- maps_to: BSD-A-L2\n- children: EC-SAME, EC-DEEP, EC-OTHER")
        self.domain("EC-OTHER", "EC", "- maps_to: BSD-B-L2\n- parent: EC-P")
        self.assertEqual(["relations.ec_parent_scope"], [rule for rule, _ in self.failures()])

    def test_sibling_domain_uses_capability_without_owning_it(self):
        self.tree()
        self.domain("BSD-A", "BSD-L1", "- parent: BD-A\n- children: BSD-A-L2, BSD-B-L2")
        self.domain("BSD-A-L2", "BSD-L2", "- parent: BSD-A\n- children: BSD-A-L3\n- mapped_by: EC-A")
        self.domain("BSD-B-L2", "BSD-L2", "- parent: BSD-A", cross="- uses_to: EC-A")
        self.domain("EC-A", "EC", "- maps_to: BSD-A-L2", cross="- used_by: BSD-B-L2")
        checks = self.run_cli()["checks"]
        self.assertEqual([], [x for x in checks if x["status"] == "FAIL"])
        self.assertIn("BSD-A-L2 → BSD-A → BD-A", [x["evidence"] for x in checks if x["rule"] == "relations.ec_owner"])

    def test_enterprise_domain_examples(self):
        root = Path(__file__).resolve().parents[3] / "enterprise"
        base = "knowledge/business"
        for relative in ("VC/VC-EXAMPLE", "VS/VS-PURCHASE", "VS/VS-CANCEL",
                         "BD/BD-EXAMPLE/BD-EXAMPLE", "BD/BD-EXAMPLE/BSD-EXAMPLE",
                         "BD/BD-EXAMPLE/BSD-EXAMPLE-L2", "BD/BD-EXAMPLE/BSD-EXAMPLE-L3",
                         "EC/EC-EXAMPLE", "EC/EC-PLATFORM", "EC/EC-DELIVERY", "EC/EC-SIGN"):
            name = f"{base}/{relative}.md"
            self.put(name, (root / name).read_text())
        self.assertEqual([], self.failures())

    def test_ec_cycle_is_not_decomposition(self):
        self.domain("BD-A", "BD", "- mapped_by: EC-A, EC-B")
        self.domain("EC-A", "EC", "- maps_to: BD-A\n- parent: EC-B\n- children: EC-B")
        self.domain("EC-B", "EC", "- maps_to: BD-A\n- parent: EC-A\n- children: EC-A")
        self.assertIn("relations.ec_decomposition", dict(self.failures()))

    def test_parent_must_match_level_and_directory(self):
        self.tree()
        for parent in ("", "- parent: BD-A", "- parent: BSD-A\n- parent: BSD-B"):
            with self.subTest(parent=parent):
                self.domain("BSD-A-L2", "BSD-L2", parent)
                errors = self.run_cli()["checks"]
                self.assertTrue(any(x["object"].endswith("/BSD-A-L2.md") and
                                    x["rule"] == "relations.bsd_parent" and x["status"] == "FAIL"
                                    for x in errors))
        self.tree()
        self.domain("BSD-X-L3", "BSD-L3", "- parent: BSD-A-L2", host="BD-X")
        self.assertIn("relations.bsd_parent", dict(self.failures()))
