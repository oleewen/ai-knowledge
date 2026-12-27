"""四层知识库公开验收：模型、样例、五视角与非法输入。"""
from __future__ import annotations
import hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
UNIFIED_CLI = AGENT / "modules/knowledge/instance/cli/scripts/validate-knowledge.sh"
ONTOLOGY_CLI = AGENT / "modules/knowledge/ontology/cli/scripts/validate.py"
ENGINE_MODULE = "modules.knowledge.ontology.engine.cli.main"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))
from modules.knowledge.instance.document import markdown as document  # noqa: E402
OLD_TYPES = {"CAP", "BL", "FR", "SLN"}
EXPECTED_TYPES = {"VC","VS","BD","BSD","EC","BU","BS","BI","TC","DC","SCN","BP","ACT","RR","BO","BR","BE","PD","BC","AGG","DE","VO","DMS","AB","EVT","PM","FT","PL","AS","UC","SR","SYS","SC","APP","MS","DD","DS","ENT","AC","API","TBL","PDS","MW","CMP"}
LAYERS = ("enterprise", "business", "system", "application")
PERSPECTIVES = {"business", "product", "application", "data", "technical"}
SAMPLES = (
 ("VC","VC-ORDER","business","enterprise",None),
 ("VS","VS-ORDER","business","enterprise",None),
 ("BD","BD-ORDER","business","enterprise",None),
 ("BSD","BSD-ORDER-L1","business","enterprise","BD-ORDER"),
 ("EC","EC-SETTLE","business","enterprise",None),
 ("BU","BU-RETAIL","business","enterprise",None),
 ("BS","BS-LOGISTICS","business","enterprise",None),
 ("BI","BI-ORDER","business","enterprise",None),
 ("TC","TC-MQ","technical","enterprise",None),
 ("DC","DC-ETA","business","business",None),
 ("SCN","SCN-VIEW-ETA","business","business",None),
 ("BP","BP-ORDER","business","business",None),
 ("ACT","ACT-STEP","business","business",None),
 ("RR","RR-BUYER","business","business",None),
 ("BO","BO-ORDER","business","business",None),
 ("BR","BR-NOTIFY","business","business",None),
 ("BE","BE-ORDER-DONE","business","business",None),
 ("PL","PL-ORDER","product","business",None),
 ("BC","BC-SHIPPING","business","system","BSD-ORDER-L1/BSD-ORDER-L2"),
 ("AGG","AGG-PARCEL","business","system","BC-SHIPPING/AGG-PARCEL/AGG-PARCEL"),
 ("DE","DE-PARCEL","business","application",None),
 ("VO","VO-ETA","business","application",None),
 ("DMS","DMS-SCHEDULE","business","application",None),
 ("AB","AB-SCHEDULE","business","system","BC-SHIPPING/AGG-PARCEL/AB-SCHEDULE/AB-SCHEDULE"),
 ("EVT","EVT-SCHEDULED","business","system","BC-SHIPPING"),
 ("PM","PM-ORDER","product","system","PD-ORDER"),
 ("FT","FT-ETA","product","system",None),
 ("PD","PD-ORDER","product","system",None),
 ("UC","UC-ETA","product","system",None),
 ("SR","SR-RULE","product","system",None),
 ("SYS","SYS-FF","application","system",None),
 ("SC","SC-ETA","application","system",None),
 ("APP","APP-FF","application","system","SYS-FF"),
 ("MS","APP-FF/MS-PARCEL","application","system","SYS-FF/APP-FF"),
 ("DD","DD-ORDER","data","system",None),
 ("DS","DS-ORDER","data","system","DD-ORDER"),
 ("ENT","ENT-PARCEL","data","system","DD-ORDER/DS-ORDER"),
 ("AC","AC-ETA","application","system","APP-FF/MS-PARCEL"),
 ("AS","APP-FF/MS-PARCEL/AS-ETA","application","application","APP-FF/MS-PARCEL"),
 ("API","APP-FF/MS-PARCEL/API-ETA","application","application","APP-FF/MS-PARCEL"),
 ("TBL","TBL-PARCEL","data","application","ENT-PARCEL"),
 ("PDS","PDS-PARCEL","data","application","ENT-PARCEL"),
 ("MW","MW-KAFKA","technical","application",None),
 ("CMP","CMP-CONSUMER","technical","application","MW-KAFKA"),
)
_ENTITY = """---
ontology:
  version: 1
  model_version: v2
  id: "{eid}"
  type: "{typ}"
  title: "{eid}"
  description: "已核实。"
  tags: ["{pers}", "{base}"]
  timestamp: "2026-12-10T00:00:00+08:00"
  hierarchy: "{hier}"
{extra}---
<!-- markdownlint-disable-next-line MD025 -->
# {eid}

## 关系

{rels}
## 跨视角

## 详细说明

已核实正文。
"""
def _hierarchy(hier, eid):
    if hier not in document.HIERARCHY_LEVELS: return hier
    for level, layer in document.HIERARCHY_LEVELS[hier].items():
        if eid.endswith(f"-L{level}"): return f"{hier}-L{level}"
    return f"{hier}-L{min(document.HIERARCHY_LEVELS[hier])}"
def _technical(meta):
    return "".join(f"  {key}: {json.dumps(value, ensure_ascii=False)}\n" for key, value in meta.items())


def _domain_schema():
    raw = SCHEMA.read_bytes(); meta = json.loads(raw)
    return {"version":"2.0.0","ontology_id":"ai-knowledge/domain/four-layer-fixture","namespace":"urn:ai-knowledge:domain:four-layer-fixture:","extends":{"id":meta["ontology_id"],"version":meta["version"],"sha256":hashlib.sha256(raw).hexdigest()},"classes":{},"properties":{"meta":{},"data":{},"relations":{}},"relations":{},"constraints":{},"cardinality":{},"profiles":{},"behaviors":{},"axioms":{},"build":{}}
class FourLayerFixture:
    def __init__(self, tmp, *, samples=SAMPLES, domain=True):
        self.base = Path(tmp).resolve(); agent = self.base / "agent"; agent.mkdir(parents=True)
        (agent/"configs").write_text(f"WORK_SPACE={self.base}\n", encoding="utf-8")
        self.roots = {}; self.paths = {}
        for layer in LAYERS:
            root = self.base/layer; docs = root/"docs"; (docs/"knowledge").mkdir(parents=True)
            (root/".docsconfig").write_text(f"AGENT_ROOT={self.base}\nAGENT_DIR=agent\nREPO_DIR={layer}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n", encoding="utf-8")
            if domain:
                (docs/"ontology").mkdir(); (docs/"ontology"/"schema.json").write_text(json.dumps(_domain_schema(), ensure_ascii=False), encoding="utf-8")
            self.roots[layer] = root
        product_edges = {
            "AGG-PARCEL": "- implemented_by: AB-SCHEDULE\n",
            "AB-SCHEDULE": "- implements_to: AGG-PARCEL\n",
            "APP-FF": "- implemented_by: APP-FF/MS-PARCEL\n",
            "APP-FF/MS-PARCEL": "- implements_to: APP-FF\n- maps_to: BC-SHIPPING\n- implemented_by: AC-ETA\n",
            "BC-SHIPPING": "- mapped_by: APP-FF/MS-PARCEL\n",
            "SC-ETA": "- implemented_by: AC-ETA\n- implements_to: DC-ETA\n",
            "AC-ETA": "- implements_to: APP-FF/MS-PARCEL\n- implements_to: SC-ETA\n",
            "APP-FF/MS-PARCEL/AS-ETA": "- implements_to: APP-FF/MS-PARCEL\n- implements_to: AC-ETA\n- implemented_by: APP-FF/MS-PARCEL/API-ETA\n",
            "APP-FF/MS-PARCEL/API-ETA": "- implements_to: APP-FF/MS-PARCEL\n- implements_to: APP-FF/MS-PARCEL/AS-ETA\n",
            "PL-ORDER": "- parent: BS-LOGISTICS\n",
            "PD-ORDER": "- parent: PL-ORDER\n- children: SR-RULE\n",
            "SYS-FF": "- implements_to: PD-ORDER\n",
            "PM-ORDER": "- parent: PD-ORDER\n- children: FT-ETA\n",
            "FT-ETA": "- parent: PM-ORDER\n- children: UC-ETA\n",
            "UC-ETA": "- parent: FT-ETA\n",
            "SR-RULE": "- parent: PD-ORDER\n",
        } if samples is SAMPLES else {}
        self.place(samples, rels=product_edges, extras={
            "VC-ORDER": {"responsibility_org": "交易中心"},
            "VS-ORDER": {"end_to_end_owner": "国内组"},
            "SCN-VIEW-ETA": {"main_bp": "BP-ORDER", "steps": "[{\"id\": \"S1\", \"name\": \"查看时效\", \"dc\": \"DC-ETA\", \"actor\": \"buyer\", \"mode\": \"auto\"}]"},
            "RR-BUYER": {"authority": "查单", "operation_scope": "查看时效", "data_scope": "本人订单"},
            "ACT-STEP": {"responsible_role": "RR-BUYER", "principal_dc": "DC-ETA"},
        })
    def relpath(self, typ, eid, pers, layer, parent): return document.entity_relpath(pers,eid.rsplit("/",1)[-1],path_parent=parent,bundle=layer)
    def place(self, samples, *, rels=None, extras=None):
        rels = dict(rels or {})
        rels.setdefault("DC-ETA", "- parent: EC-SETTLE\n- maps_to: BSD-ORDER-L2\n")
        rels.setdefault("BD-ORDER", "- children: BSD-ORDER-L1\n")
        rels.setdefault("BSD-ORDER-L1", "- parent: BD-ORDER\n- mapped_by: EC-SETTLE\n")
        rels.setdefault("EC-SETTLE", "- maps_to: BSD-ORDER-L1\n- children: DC-ETA\n")
        rels.setdefault("BSD-ORDER-L2", "- parent: BSD-ORDER-L1\n- mapped_by: DC-ETA\n")
        rels.setdefault("VC-ORDER", "- children: VS-ORDER\n")
        rels.setdefault("VS-ORDER", "- parent: VC-ORDER\n")
        extras = dict(extras or {})
        for typ,eid,pers,layer,parent in samples:
            if eid == "BO-ORDER" and eid not in extras:
                extras[eid] = {"main_definition_bs": "BS-LOGISTICS"}
            hier = _hierarchy(typ,eid); rel = self.relpath(typ,eid,pers,layer,parent)
            path = self.roots[layer]/"docs"/rel; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_ENTITY.format(eid=eid, typ=document.hierarchy_to_type(hier), pers=pers, base=typ, hier=hier, rels=rels.get(eid,""), extra=_technical(extras.get(eid, {}))), encoding="utf-8")
            self.paths[eid] = path
        return self.paths
    def run(self, cmd, *, cwd=None):
        return subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True, env={**os.environ,"PYTHONPATH":str(AGENT),"PYTHONDONTWRITEBYTECODE":"1"})
    def three_paths(self, layer):
        docs = self.roots[layer]/"docs"
        scope = self.base/"_scope"/layer/"docs"
        if scope.exists():
            import shutil
            shutil.rmtree(scope)
        (scope/"ontology").mkdir(parents=True)
        (scope/"ontology"/"schema.json").write_text((docs/"ontology"/"schema.json").read_text(encoding="utf-8"), encoding="utf-8")
        for source_layer in LAYERS:
            src_root = self.roots[source_layer]/"docs"/"knowledge"
            if src_root.is_dir():
                for src in src_root.rglob("*.md"):
                    dest = scope/"knowledge"/src.relative_to(src_root)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        return {"unified":self.run([_bash5(),str(UNIFIED_CLI),"--json","--repo",str(self.roots[layer])]),
                "ontology":self.run([sys.executable,str(ONTOLOGY_CLI),"--json","--docs-dir",str(scope)]),
                "engine":self.run([sys.executable,"-m",ENGINE_MODULE,"validate","--json","--docs-dir",str(scope)])}
def _bash5():
    for candidate in ("/opt/homebrew/bin/bash","/usr/local/bin/bash"):
        if Path(candidate).is_file():
            probe = subprocess.run([candidate,"-c","(( BASH_VERSINFO[0] >= 5 ))"],capture_output=True)
            if probe.returncode == 0: return candidate
    raise unittest.SkipTest("需要 Bash 5+")
def _json(result):
    try: return json.loads(result.stdout)
    except json.JSONDecodeError as exc: raise AssertionError(f"路径未输出 JSON：rc={result.returncode} stderr={result.stderr[-400:]}") from exc
def _relations(payload):
    return [x for x in payload.get("checks",[]) if str(x.get("rule","")).startswith("relations.") and x.get("status")=="FAIL"]
def _messages(payload):
    return [str(x) for x in payload.get("messages",[]) if "不允许" in str(x) or "缺少" in str(x)]


class FourLayerFederationModelTests(unittest.TestCase):
    def test_schema_registers_the_44_entity_types(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        types = schema["classes"]["types"]
        hierarchies = {item["hierarchy"] for item in types}
        self.assertEqual(EXPECTED_TYPES, hierarchies)
        self.assertFalse(OLD_TYPES & hierarchies)
        self.assertEqual(44, len(hierarchies))
        self.assertNotIn("MDG", hierarchies)
        self.assertEqual({"enterprise", "business", "system", "application"},
                         set(schema["classes"]["layers"]))
        self.assertEqual(PERSPECTIVES, {item["perspective"] for item in types})
        layer_counts = {layer: 0 for layer in LAYERS}
        for item in types:
            # Every hierarchy has one first-definition layer. BSD has multiple concrete
            # instance levels, but it is still one of the nine enterprise types.
            if item.get("layer"):
                layer_counts[item["layer"]] += 1
            else:
                layer_counts[(item.get("levels") or [{"layer": item.get("layer")}])[0]["layer"]] += 1
        self.assertEqual({"enterprise": 9, "business": 9, "system": 17, "application": 9}, layer_counts)
        by_hierarchy = {item["hierarchy"]: item for item in types}
        self.assertEqual("Business Solution", by_hierarchy["BS"]["type"])
        self.assertEqual("Business Scenario", by_hierarchy["SCN"]["type"])
        self.assertEqual("Business Object", by_hierarchy["BO"]["type"])
        self.assertNotIn("levels", by_hierarchy["BO"])
        self.assertEqual("business", by_hierarchy["BO"]["layer"])
        self.assertNotIn("levels", by_hierarchy["TC"])
        self.assertEqual("enterprise", by_hierarchy["TC"]["layer"])
        self.assertNotIn("TS", by_hierarchy)
        self.assertEqual("enterprise", by_hierarchy["BS"]["layer"])
        self.assertEqual("business", by_hierarchy["SCN"]["layer"])
        self.assertEqual([{"level": 1, "layer": "enterprise"}, {"level": 2, "layer": "enterprise"},
                          {"level": 3, "layer": "enterprise"}], by_hierarchy["BSD"]["levels"])
        self.assertEqual("Data Domain", by_hierarchy["DD"]["type"])
        self.assertEqual("Domain Entity", by_hierarchy["DE"]["type"])
        self.assertEqual("Value Object", by_hierarchy["VO"]["type"])
        self.assertEqual("Domain Service", by_hierarchy["DMS"]["type"])
        self.assertEqual("Domain Event", by_hierarchy["EVT"]["type"])
        self.assertEqual("Physical Data Structure", by_hierarchy["PDS"]["type"])


class FourLayerFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="four-layer-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = FourLayerFixture(self.temp.name)

    def test_rejects_retired_aliases_and_cross_layer_identity_shapes(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        by = {item["hierarchy"]: item for item in schema["classes"]["types"]}
        for retired in ("CAP", "BL", "FR", "SLN", "MDG", "TS", "BSP", "ROLE", "TPL"):
            self.assertNotIn(retired, by)
        for retired in ("BO-L1", "BO-L2", "TC-L1", "TC-L2", "TC-L3", "TC-L4"):
            self.assertNotIn(retired, schema["properties"]["meta"]["hierarchy"]["concrete_values_include"])
        self.assertEqual("Business Solution", by["BS"]["type"])
        self.assertEqual("Business Scenario", by["SCN"]["type"])
        self.assertEqual("business", by["BO"]["layer"])
        self.assertEqual("enterprise", by["TC"]["layer"])
        self.assertNotIn("levels", by["BO"])
        self.assertNotIn("levels", by["TC"])
        # 旧 BS=Business Scenario 必须被统一校验以 structure FAIL 拒绝。
        path = self.fixture.paths["VC-ORDER"]
        old = (path.read_text(encoding="utf-8")
               .replace('id: "VC-ORDER"', 'id: "BS-OLD-ORDER"')
               .replace('hierarchy: "VC"', 'hierarchy: "BS"')
               .replace('type: "Value Chain"', 'type: "Business Scenario"'))
        old_path = path.parent / "BS-OLD-ORDER.md"
        old_path.write_text(old, encoding="utf-8")
        result = self.fixture.run(
            [_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(self.fixture.roots["enterprise"])])
        payload = _json(result)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] == "structure"
                            for x in payload["checks"]), payload["checks"])

    def test_all_44_types_land_in_four_layers_and_five_perspectives(self):
        by_type = {}
        for typ, eid, pers, layer, parent in SAMPLES:
            by_type.setdefault(typ, []).append((eid, pers, layer, parent))
        self.assertEqual(EXPECTED_TYPES, set(by_type))
        for typ, rows in by_type.items():
            for eid, pers, layer, parent in rows:
                with self.subTest(type=typ, entity=eid):
                    rel = self.fixture.relpath(typ, eid, pers, layer, parent)
                    self.assertTrue(rel.startswith(f"knowledge/{pers}/"), rel)
                    path = self.fixture.paths[eid]
                    self.assertTrue(path.is_file(), path)
                    self.assertEqual(path.relative_to(self.fixture.roots[layer] / "docs").as_posix(), rel)
        for layer in LAYERS:
            docs = self.fixture.roots[layer] / "docs"
            self.assertTrue(any(docs.glob("knowledge/**/*.md")))

    def test_stable_ids_and_embedded_identifiers_are_readable(self):
        for typ, eid, pers, layer, parent in SAMPLES:
            with self.subTest(entity=eid):
                text = self.fixture.paths[eid].read_text(encoding="utf-8")
                self.assertIn(f'id: "{eid}"', text)
                self.assertIn(f'  hierarchy: "{_hierarchy(typ, eid)}"', text)
                self.assertEqual(self.fixture.paths[eid].stem, eid.rsplit("/", 1)[-1])
        for path in self.fixture.roots["enterprise"].rglob("*.md"):
            self.assertNotIn("CAP-", path.read_text(encoding="utf-8"))

    def test_three_public_validators_accept_the_four_layer_samples(self):
        for layer in LAYERS:
            with self.subTest(layer=layer):
                results = self.fixture.three_paths(layer)
                for name, result in results.items():
                    payload = _json(result)
                    with self.subTest(path=name):
                        if name == "unified":
                            self.assertFalse(_relations(payload), _relations(payload))
                            self.assertNotIn("FAIL", payload.get("status", ""))
                            self.assertEqual(payload["context"]["layer"], layer)
                        else:
                            # Single-bundle validators do not read the federated parent;
                            # they must still resolve the governed entities and report
                            # no #03 DC finding failures.
                            self.assertNotIn("dc_owner: FAIL", str(payload))
                            self.assertNotIn("dc_decomposition: FAIL", str(payload))



class FourLayerConflictTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="four-layer-conflict-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = FourLayerFixture(self.temp.name)

    def _unified(self, layer):
        result = self.fixture.run([_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(self.fixture.roots[layer])])
        return result, _json(result)

    def test_duplicate_main_definition_is_reported(self):
        path = self.fixture.paths["VC-ORDER"]
        twin = path.with_name("VC-DUPLICATE.md")
        twin.write_text(path.read_text(encoding="utf-8").replace("VC-ORDER", "VC-ORDER"), encoding="utf-8")
        _result, payload = self._unified("enterprise")
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] == "identity"
                            for x in payload["checks"]), payload["checks"])

    def test_bsp_cycle_is_reported(self):
        cycle = (
            ("ACT", "ACT-SHIP", "business", "business", None),
            ("ACT", "ACT-SHIP-2", "business", "business", None),
        )
        self.fixture.place(cycle, rels={
            "ACT-SHIP": "- parent: ACT-SHIP-2\n",
            "ACT-SHIP-2": "- parent: ACT-SHIP\n",
        })
        _result, payload = self._unified("business")
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] in ("relations", "identity")
                            for x in payload["checks"]), payload["checks"])

    def test_dangling_rule_reference_is_reported(self):
        self.fixture.place([row for row in SAMPLES if row[1] == "SR-RULE"],
                           rels={"SR-RULE": "- uses_to: BR-GONE\n"})
        _result, payload = self._unified("system")
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] == "relations"
                            for x in payload["checks"]), payload["checks"])

    def test_old_business_service_identifier_is_rejected(self):
        path = self.fixture.paths["VC-ORDER"]
        path.write_text(path.read_text(encoding="utf-8")
                        .replace('  hierarchy: "VC"', '  hierarchy: "CAP"')
                        .replace('  type: "Value Chain"', '  type: "Business Capability"'), encoding="utf-8")
        result, payload = self._unified("enterprise")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] == "structure"
                            for x in payload["checks"]), payload["checks"])
        for name in ("ontology", "engine"):
            other, report = (lambda r: (r, _json(r)))(self.fixture.three_paths("enterprise")[name])
            self.assertNotEqual(other.returncode, 0, name)
            self.assertIn("FAIL", report["status"], name)


class FourLayerAcceptanceA2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="four-layer-a2-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = FourLayerFixture(self.temp.name)

    def _verdicts(self, layer):
        results = self.fixture.three_paths(layer)
        return results, {name: _json(result) for name, result in results.items()}

    def test_schema_declares_allowed_many_to_many_and_distinct_ownership(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        allowed = set(schema["relations"]["allowed_edges"]["implements_to"])
        # 多对多实现与单主归属分别登记，不统一限制单宿主。
        self.assertIn("SC→DC", allowed)
        self.assertIn("AC→SC", allowed)
        self.assertIn("DC→SC", set(schema["relations"]["allowed_edges"]["uses_to"]))
        one_to_one = {(x["source"], x["verb"], x["target"]) for x in schema["cardinality"]["one_to_one"]}
        many_to_one = {(x["source"], x["verb"], x["target"]) for x in schema["cardinality"]["many_to_one"]}
        self.assertNotIn(("AC", "implements_to", "SC"), one_to_one)
        self.assertIn(("DC", "implements_to", "SC"), many_to_one)
        for source, target in (("SC", "DC"), ("SC", "TC"), ("UC", "ACT")):
            self.assertIn(f"{source}→{target}", allowed)
            self.assertNotIn((source, "implements_to", target), many_to_one)
        self.assertIn(("FT", "implements_to", "SC"), many_to_one)
        forbidden = {(x["source"], x["verb"], x["target"]) for x in schema["relations"]["forbidden_edges"]}
        self.assertIn(("DD", "implemented_by", "DS"), forbidden)

    def test_shared_br_and_display_ac_do_not_require_an_ab(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        fields = schema["profiles"]["entity"]["hierarchy_fields"]
        self.assertEqual(fields["BR"]["required"], [])
        self.assertIn("supports_to→AC", fields["AB"]["optional"])
        # 展示类 AC 不要求 AB；行为型 AC 才由 AB 支撑。
        self.assertNotIn("implemented_by→AB", fields["AC"]["optional"])
        self.assertNotIn("implemented_by→AB", fields["AC"]["required"])
        self.assertIn("supports_to→AC", fields["AB"]["optional"])
        for edges in schema["relations"]["allowed_edges"].values():
            for edge in edges:
                self.assertNotIn("FR", edge.split("→"), edge)

    def test_execution_boundary_three_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = FourLayerFixture(tmp, samples=[])
            ms = "APP-FF/MS-PARCEL"
            api, service = ms + "/API-ETA", ms + "/AS-ETA"
            fx.place([r for r in SAMPLES if r[0] in {"APP", "MS", "AC", "AS", "API", "SC", "BC"}],
                     rels={"APP-FF": f"- implemented_by: {ms}\n",
                           ms: "- implements_to: APP-FF\n- maps_to: BC-SHIPPING\n- implemented_by: AC-ETA\n",
                           "BC-SHIPPING": f"- mapped_by: {ms}\n",
                           "SC-ETA": "- implemented_by: AC-ETA\n",
                           "AC-ETA": f"- implements_to: {ms}\n- implements_to: SC-ETA\n",
                           service: f"- implements_to: {ms}\n- implements_to: AC-ETA\n- implemented_by: {api}\n",
                           api: f"- implements_to: {ms}\n- implements_to: {service}\n"})
            for layer in ("system", "application"):
                for name, run in fx.three_paths(layer).items():
                    with self.subTest(layer=layer, entry=name):
                        self.assertIn(run.returncode, (0, 2), run.stdout[-800:])
                        self.assertIn("relations.capability", run.stdout)
            fx.place([r for r in SAMPLES if r[0] == "API"],
                     rels={api: f"- implements_to: {ms}\n"})
            for name, run in fx.three_paths("application").items():
                with self.subTest(entry=name):
                    self.assertEqual(1, run.returncode)
                    self.assertIn("唯一关联主要 AS", run.stdout)

    def test_ac_reuse_and_unique_primary_service(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        one_to_one = {(x["source"], x["verb"], x["target"]) for x in schema["cardinality"]["one_to_one"]}
        self.assertNotIn(("AC", "implements_to", "SC"), one_to_one)
        self.assertNotIn({"source": "API", "verb": "implements_to", "target": "AS"}, schema["cardinality"]["many_to_one"])
        # 同一个 AC 可支撑多个 SC。
        self.fixture.place([next(row for row in SAMPLES if row[1] == "AC-ETA"),
                            ("SC", "SC-EXTRA", "application", "system", None)],
                           rels={"AC-ETA": "- implements_to: APP-FF/MS-PARCEL\n- implements_to: SC-ETA\n- implements_to: SC-EXTRA\n",
                                 "SC-EXTRA": "- implemented_by: AC-ETA\n"})
        _results, reports = self._verdicts("system")
        self.assertFalse(_relations(reports["unified"]), _relations(reports["unified"]))

    def test_behavior_ac_without_ab_and_tc_is_enterprise_single_layer(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertIn("AB→AC", schema["relations"]["allowed_edges"]["supports_to"])
        tc = next(x for x in schema["classes"]["types"] if x["hierarchy"] == "TC")
        self.assertNotIn("levels", tc)
        self.assertEqual("enterprise", tc["layer"])
        # TC 仅企业层；写成旧的 TC-L2 必须被结构、本体与图校验拒绝。
        path = self.fixture.paths["TC-MQ"]
        path.write_text(path.read_text(encoding="utf-8").replace('hierarchy: "TC"', 'hierarchy: "TC-L2"'), encoding="utf-8")
        results, reports = self._verdicts("enterprise")
        self.assertTrue(any(x["status"] == "FAIL" and x["domain"] == "structure"
                            for x in reports["unified"]["checks"]), reports["unified"]["checks"])
        for name in ("ontology", "engine"):
            self.assertNotEqual(results[name].returncode, 0, name)


class FourLayerAcceptanceTechnologyTests(unittest.TestCase):
    def setUp(self):
        from test_model_version_01 import ModelVersionTests
        ModelVersionTests.setUp(self)
        self.fixture = self.fx

    def _verdicts(self, layer):
        results = self.fixture.three_paths(layer)
        return results, {name: _json(result) for name, result in results.items()}

    def test_schema_declares_technology_fields_and_both_tc_paths(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        meta = schema["properties"]["meta"]
        for name in ("runtime_version", "configuration_source", "deployment",
                     "quality_requirements", "monitoring", "alerting", "diagnosis",
                     "rollback", "recovery", "credential_ref", "evidence_status"):
            self.assertIn(name, meta)
        allowed = schema["relations"]["allowed_edges"]
        edges = {edge for values in allowed.values() for edge in values if "→" in edge}
        for edge in ("CMP→MW", "MW→APP", "CMP→APP", "SYS→TC", "APP→TC"):
            self.assertIn(edge, edges)
        self.assertNotIn("TS→TPL", edges)
        self.assertNotIn("MW→TS", edges)
        constraints = schema["constraints"]
        self.assertEqual(["MW", "CMP"], constraints["runtime_evidence"]["applies_to"])
        self.assertEqual("UNVERIFIED", constraints["runtime_evidence"]["missing_status"])
        self.assertTrue(constraints["credential_safety"]["forbid_inline_secret"])
        self.assertEqual("MW", constraints["technology_traceability"]["external_mw"][0])
        self.assertEqual("CMP", constraints["technology_traceability"]["internal_cmp"][0])

    def test_complete_runtime_binding_and_safe_credential_reference_pass(self):
        complete = {
            "runtime_version": "1.2.3",
            "configuration_source": "config/MW-KAFKA",
            "deployment": "APP-FF/MS-PARCEL",
            "quality_requirements": "NFR-AVAIL-99",
            "monitoring": "metric/kafka-lag",
            "alerting": "alert/kafka-lag",
            "diagnosis": "runbook/kafka-lag",
            "rollback": "release/previous",
            "recovery": "backup/restore",
            "credential_ref": "ref:secret/kafka-client",
            "evidence_status": "VERIFIED",
        }
        self.fixture.place(
            [row for row in SAMPLES if row[1] in ("MW-KAFKA", "CMP-CONSUMER")],
            rels={
                "MW-KAFKA": "- implements_to: APP-FF\n- implements_to: TC-MQ\n- implemented_by: CMP-CONSUMER\n",
                "CMP-CONSUMER": "- implements_to: APP-FF\n- implements_to: MW-KAFKA\n",
            },
            extras={"MW-KAFKA": complete, "CMP-CONSUMER": complete},
        )
        results, reports = self._verdicts("application")
        for result in results.values():
            self.assertIn(result.returncode, (0, 2), result.stdout[-800:])
        self.assertTrue(any(x["rule"] == "technology.runtime_evidence" and x["status"] == "PASS"
                            for x in reports["unified"]["checks"]), reports["unified"]["checks"])
        self.assertTrue(any(x["rule"] == "technology.credential_safety" and x["status"] == "PASS"
                            for x in reports["unified"]["checks"]), reports["unified"]["checks"])

    def test_missing_runtime_evidence_is_unverified_and_inline_secret_fails(self):
        self.fixture.place(
            [row for row in SAMPLES if row[1] in ("MW-KAFKA", "CMP-CONSUMER")],
            rels={
                "MW-KAFKA": "- implements_to: TC-MQ\n",
                "CMP-CONSUMER": "- implements_to: MW-KAFKA\n",
            },
            extras={"MW-KAFKA": {"evidence_status": "UNVERIFIED", "credential_ref": "password=hunter2"},
                    "CMP-CONSUMER": {"evidence_status": "UNVERIFIED"}},
        )
        results, reports = self._verdicts("application")
        report = reports["unified"]
        self.assertTrue(any(x["rule"] == "technology.runtime_evidence" and x["status"] == "UNVERIFIED"
                            for x in report["checks"]), report["checks"])
        self.assertTrue(any(x["rule"] == "technology.credential_safety" and x["status"] == "FAIL"
                            and "凭据" in x["evidence"] for x in report["checks"]), report["checks"])
        self.assertNotEqual(results["unified"].returncode, 0)

    def test_direct_tc_selection_is_accepted_and_traceable(self):
        # Direct selection: an APP in system references an enterprise TC instance
        # available in the same read scope.
        app = self.fixture.paths["APP-FF"]
        app.write_text(app.read_text().replace("## 跨视角", "## 跨视角\n\n- uses_to: TC-MQ"))
        results, reports = self._verdicts("system")
        for name in ("unified", "ontology", "engine"):
            self.assertIn(results[name].returncode, (0, 2), results[name].stdout[-800:])
        self.assertTrue(any("TC-MQ" in str(x.get("evidence", "")) and x.get("status") == "PASS"
                            for x in reports["unified"].get("checks", []) if x.get("rule") == "relations.allowed"),
                        reports["unified"].get("checks"))
        self.assertFalse(any(x.get("rule") == "relations.allowed" and x.get("status") == "FAIL"
                             and "TC-MQ" in str(x.get("evidence", ""))
                             for x in reports["unified"].get("checks", [])))

    def test_credential_value_in_body_is_not_accepted_as_safe_reference(self):
        self.fixture.place(
            [row for row in SAMPLES if row[1] == "MW-KAFKA"],
            extras={"MW-KAFKA": {}},
        )
        path = self.fixture.paths["MW-KAFKA"]
        path.write_text(path.read_text(encoding="utf-8").replace(
            "已核实正文。", "password=hunter2\n\n已核实正文。"
        ), encoding="utf-8")
        result, payload = self._verdicts("application")
        self.assertEqual(result["unified"].returncode, 1)
        self.assertTrue(any(x["rule"] == "technology.credential_safety" and x["status"] == "FAIL"
                            for x in payload["unified"]["checks"]), payload["unified"]["checks"])




if __name__ == "__main__":
    unittest.main()
