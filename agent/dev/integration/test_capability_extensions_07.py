"""AC07 库存分配的标准能力与仓库策略。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance

federation = inheritance.federation


class CapabilityTests(unittest.TestCase):

    reports = inheritance.IdentityTests.reports
    declare = inheritance.IdentityTests.declare

    def setUp(self, extra_ec=()):
        inheritance.IdentityTests.setUp(self)
        self.root = self.fx.roots["business"] / "docs"
        capabilities = ("EC-STOCK", "EC-SALE", *extra_ec)
        self.fx.place([r for r in federation.SAMPLES if r[1] in ("BD-ORDER", "BSD-ORDER-L1")],
                      rels={"BSD-ORDER-L1": "- parent: BD-ORDER\n",
                            "BD-ORDER": "- children: BSD-ORDER-L1\n" +
                            "".join(f"- mapped_by: {key}\n" for key in capabilities)})
        self.fx.place([("EC", eid, "business", "enterprise", "BD-ORDER")
                       for eid in capabilities],
                      rels={key: "- maps_to: BD-ORDER\n" for key in capabilities})
        self.dc()

    def dc(self, extra="", **fields):
        self.fx.place([("DC", "DC-STOCK", "business", "business", None)],
                      rels={"DC-STOCK": "- maps_to: BD-ORDER\n- parent: EC-STOCK\n- supports_to: EC-SALE\n" + extra},
                      extras={"DC-STOCK": fields})

    def test_chain(self):
        self.dc("- children: DC-ALLOC\n")
        self.fx.place([("DC", "DC-ALLOC", "business", "business", None)],
                      rels={"DC-ALLOC": "- maps_to: BSD-ORDER-L1\n- parent: DC-STOCK\n"})
        for cli, result in self.fx.three_paths("business").items():
            with self.subTest(cli=cli):
                report = json.loads(result.stdout)
                errors = [r["evidence"] for r in report.get("checks", []) if r["status"] == "FAIL"]
                self.assertIn(result.returncode, (0, 2), errors or report.get("messages"))

    def test_trace(self):
        from modules.knowledge.federation.capability_extensions import trace
        self.assertEqual({"owner": "BD-ORDER", "chain": ["DC-STOCK", "EC-STOCK"],
                          "supports": ["EC-SALE"]}, trace(self.root, "DC-STOCK"))
        path = self.fx.paths["DC-STOCK"]
        duplicate = path.with_name("copy.md")
        duplicate.write_text(path.read_text())
        with self.assertRaisesRegex(ValueError, "DC-STOCK.*copy.md|copy.md.*DC-STOCK"):
            trace(self.root, "DC-STOCK")
        federation.ModelVersionTests.rejected(self, "business", duplicate, ("多个 SSOT", "duplicate_full_id"))

    def standard(self, *, dimensions=True, **changes):
        if dimensions:
            self.declare("BI-ORDER", [dict(id="warehouse", semantics="仓库类型", required=True,
                                       value_sources=["explicit"])])
        point = dict(id="allocate", identity_contract="BI-ORDER", inputs=["order"], outputs=["stock"],
                     immutable_constraints=["reserve"], variable=["strategy"], required=False,
                     default_behavior="nearby", allow_default=True, selection_mode="exclusive")
        self.dc(extension_points=[json.dumps({**point, **changes})])

    def bind(self, eid="BR-BONDED", **changes):
        row = dict(extension_host="DC-STOCK", extension_point="allocate",
                   identity_condition={"warehouse": "bonded"}, behavior_ref=eid,
                   inputs=["order"], outputs=["stock"], changes=["strategy"], order=2)
        self.fx.place([("BR", eid, "business", "business", None)],
                      extras={eid: {"extension_bindings": json.dumps([{**row, **changes}])}})

    def test_contract(self):
        # 合并校验范围没有治理父链，BI 赋值在独立逻辑库查询中验证。
        self.standard(dimensions=False)
        self.bind()
        for cli, result in self.fx.three_paths("business").items():
            self.assertIn(result.returncode, (0, 2), result.stdout[-700:])
        for field, wrong in (("inputs", ["invoice"]), ("outputs", ["price"]),
                             ("changes", ["reserve"]), ("extension_point", "missing"),
                             ("behavior_ref", "BR-MISSING"), ("identity_condition", {})):
            self.bind(**{field: wrong})
            for cli, result in self.fx.three_paths("business").items():
                code, report = result.returncode, result.stdout
                with self.subTest(cli=cli, field=field):
                    self.assertEqual(1, code)
                    self.assertIn("BR-BONDED", str(report))
                    self.assertIn("EP " + field, str(report))

    def choose(self, warehouse="local", **kwargs):
        from modules.knowledge.federation.capability_extensions import resolve
        return resolve(self.root, "DC-STOCK", "allocate",
                       values={"warehouse": warehouse} if warehouse else {},
                       sources={"warehouse": "explicit"} if warehouse else {}, **kwargs)

    def test_default(self):
        self.standard()
        self.bind()
        self.assertEqual("default", self.choose()["selected"])
        self.assertTrue(self.choose()["default_policy_used"])
        self.standard(allow_default=False)
        self.assertEqual("GAP", self.choose()["status"])
        self.standard(required=True)
        self.assertEqual("GAP", self.choose()["status"])
        self.standard()
        result = self.choose(None)
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertFalse(result["default_policy_used"])
        self.assertEqual(["warehouse"], result["missing"])

    def test_selection(self):
        self.standard()
        self.bind()
        self.assertEqual(["BR-BONDED"], self.choose("bonded")["selected"])
        self.bind("BR-CUSTOMS", order=1)
        conflict = self.choose("bonded")
        self.assertEqual("CONFLICT", conflict["status"])
        self.assertNotIn("selected", conflict)
        self.assertCountEqual(["BR-BONDED", "BR-CUSTOMS"], conflict["conflicts"][0])
        self.standard(selection_mode="composition")
        combined = self.choose("bonded")
        self.assertEqual("composition", combined["mode"])
        self.assertCountEqual(["BR-BONDED", "BR-CUSTOMS"], combined["selected"])
        self.standard(selection_mode="ordered")
        self.assertEqual(["BR-CUSTOMS", "BR-BONDED"], self.choose("bonded")["selected"])

    def test_reverse_after_archive(self):
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.standard()
        self.bind()
        peer = self.fx.base / "overseas" / "docs"
        source = self.fx.paths["BR-BONDED"]
        target = peer / source.relative_to(self.root)
        target.parent.mkdir(parents=True)
        source.rename(target)
        (peer.parent / ".docsconfig").write_text(
            (self.root.parent / ".docsconfig").read_text().replace("REPO_DIR=business", "REPO_DIR=overseas"))
        (peer / "knowledge-links.yaml").write_text((self.root / "knowledge-links.yaml").read_text())
        before = self.choose("bonded", providers=[peer])
        self.assertEqual({"BR-BONDED": str(target)}, before["reverse_lookup"])
        for path in (target, self.fx.paths["DC-STOCK"]):
            text = path.read_text()
            path.write_text(render_ontology_profile(parse_ontology_profile(text)) + text.split("---", 2)[2])
        self.assertEqual(before, self.choose("bonded", providers=[peer]))
        from modules.knowledge.federation.capability_extensions import declarations
        self.assertEqual({"BR-BONDED": str(target)},
                         declarations(self.root, "DC-STOCK", "allocate", providers=[peer]))

    def test_optional_dimension(self):
        self.standard()
        self.bind()
        self.declare("BI-ORDER", [dict(id="warehouse", semantics="仓库类型", required=False,
                                       value_sources=["explicit"])])
        self.assertEqual("UNVERIFIED", self.choose(None)["status"])
        self.bind(identity_condition={"unknown": "bonded"})
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.choose()

    def test_scope(self):
        self.dc("- children: DC-OTHER\n")
        self.fx.place([("BD", "BD-OTHER", "business", "enterprise", None),
                       ("DC", "DC-OTHER", "business", "business", None)],
                      rels={"DC-OTHER": "- maps_to: BD-OTHER\n- parent: DC-STOCK\n"})
        for cli, result in self.fx.three_paths("business").items():
            with self.subTest(cli=cli):
                self.assertEqual(1, result.returncode)
                self.assertIn("dc_parent_scope", result.stdout)

    def test_cycle(self):
        self.fx.place([("DC", eid, "business", "business", None) for eid in ("DC-STOCK", "DC-ALLOC")],
                      rels={eid: f"- maps_to: BD-ORDER\n- parent: {other}\n- children: {other}\n"
                            for eid, other in (("DC-STOCK", "DC-ALLOC"), ("DC-ALLOC", "DC-STOCK"))})
        for cli, result in self.fx.three_paths("business").items():
            with self.subTest(cli=cli):
                self.assertEqual(1, result.returncode)
                self.assertIn("分解链循环", result.stdout)
