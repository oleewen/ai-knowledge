"""10 产品供给与承接只核实可见设计，不能证明实际执行。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_delivery import entity, system
from modules.knowledge.ontology.model.tests.test_domains import check


def validate(rows, **options):
    cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
    snapshot = dict(model="definitions-2", validation="full", definitions=rows, **options)
    result = subprocess.run([sys.executable, "-B", str(cli), "--definitions", "--json"],
                            input=json.dumps(snapshot), capture_output=True, text=True)
    return result.returncode, json.loads(result.stdout)


def catalog():
    rows = system() + [row("DC-CANCEL", "BS-A"), row("DC-TRACK", "BS-A")]
    entity(rows, "PL-A")["attributes"] = dict(services=[
        dict(local_id="SVC-CANCEL", supplies=["DC-CANCEL"])])
    return rows


class Products(unittest.TestCase):
    def test_planning_and_service_supply_differ_even_before_a_product_exists(self):
        service = dict(local_id="SVC-CANCEL", supplies=["DC-CANCEL", "DC-VERIFY"])
        line = row("PL-ORDER", "BS-A", dict(services=[service]), plans=["DC-VERIFY", "DC-TRACK"])
        rows = [solution(), line, row("DC-TRACK", "BS-A"), row("DC-VERIFY", "BS-A"),
                row("DC-CANCEL", "BS-A"), solution("BS-B"),
                row("DC-REMOTE", "BS-B", open_to=["BS-A"])]
        graph = check(*rows)
        self.assertNotIn("PL-ORDER#SVC-CANCEL", graph)
        self.assertEqual(["DC-CANCEL", "DC-VERIFY"], graph["PL-ORDER"]["services"]["SVC-CANCEL"]["supplies"])
        self.assertEqual(["DC-TRACK"], graph["PL-ORDER"]["planned_only"])
        self.assertEqual(["DC-CANCEL"], graph["PL-ORDER"]["supplied_only"])
        self.assertEqual([("plans", "PL-ORDER")], graph["DC-TRACK"]["incoming"])
        self.assertEqual([("supplies", "PL-ORDER")], graph["DC-CANCEL"]["incoming"])
        for invalid in ([service, service], [dict(service, supplies=[])],
                        [dict(service, supplies=["DC-REMOTE"])], [dict(local_id="SVC-EMPTY")]):
            line["attributes"]["services"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "PL-ORDER"):
                check(*rows)
        line["attributes"]["services"] = []
        line["relations"]["plans"] = ["DC-REMOTE"]
        with self.assertRaisesRegex(ValueError, "PL-ORDER.*plans"):
            check(*rows)

    def test_consumption_respects_every_dc_grant_and_service_restriction(self):
        remote = dict(local_id="SVC-QUERY", supplies=["DC-PROGRESS", "DC-DETAIL"])
        provider = row("PL-FULFILL", "BS-B", dict(services=[remote]))
        ref = "PL-FULFILL#SVC-QUERY"
        rows = catalog() + [solution("BS-B"), solution("BS-C"), provider,
                            row("DC-PROGRESS", "BS-B", open_to=["BS-A", "BS-C"]),
                            row("DC-DETAIL", "BS-B", open_to=["BS-A"])]
        line = entity(rows, "PL-A")
        service = line["attributes"]["services"][0]
        line["relations"]["consumes"] = [ref]
        service["consumes"] = [ref]
        graph = check(*reversed(rows))
        self.assertEqual([ref], graph["PL-A"]["consumes"])
        self.assertEqual([ref], graph["PL-A"]["services"]["SVC-CANCEL"]["consumes"])
        self.assertEqual([("consumes", "PL-A")], graph["PL-FULFILL"]["incoming"])
        self.assertEqual(["DC-CANCEL"], graph["PL-A"]["supplied_only"])
        self.assertEqual([("belongs_to", "BS-A")], graph["DC-CANCEL"]["edges"])
        partial = check(*rows, visible=["PL-A", "DC-CANCEL"])
        self.assertNotIn("SVC-QUERY", str(partial))
        remote["open_to"] = ["BS-A"]
        check(*rows)
        for grants in (["BS-A", "BS-C"], []):
            remote["open_to"] = grants
            with self.assertRaisesRegex(ValueError, "SVC-QUERY.*开放"):
                check(*rows)
        del remote["open_to"]
        entity(rows, "DC-DETAIL")["relations"]["open_to"] = []
        with self.assertRaisesRegex(ValueError, "SVC-QUERY.*开放"):
            check(*rows)
        del line["relations"]["consumes"]
        for invalid in (ref, "PL-A#SVC-CANCEL", "PL-FULFILL/SVC-QUERY", "PL-FULFILL#MISSING"):
            service["consumes"] = [invalid]
            with self.subTest(ref=invalid), self.assertRaises(ValueError):
                check(*rows)

    def test_b15_other_lines_service_is_consumed_but_cannot_be_undertaken(self):
        rows = catalog() + [row("PL-B", "BS-A", dict(services=[
            dict(local_id="SVC-CANCEL", supplies=["DC-TRACK"])]))]
        own, other = "PL-A#SVC-CANCEL", "PL-B#SVC-CANCEL"
        entity(rows, "PL-A")["relations"]["consumes"] = [other]
        case = entity(rows, "UC-A")["relations"]
        case["undertakes"] = [own]
        graph = check(*rows)
        self.assertEqual([own], graph["UC-A"]["undertakes"])
        self.assertIn(("undertakes", "UC-A"), graph["PL-A"]["incoming"])
        self.assertEqual([("consumes", "PL-A")], graph["PL-B"]["incoming"])
        self.assertEqual(["DC-CANCEL"], graph["PL-A"]["supplied_only"])
        self.assertEqual("UNVERIFIED", graph["UC-A"]["execution"])
        self.assertEqual(0, validate(rows)[0])
        for hidden in ("PL-A", "FT-A", "PD-A"):
            partial = check(*rows, visible=list(graph.keys() - {hidden}))
            self.assertNotIn(hidden, str(partial))
            self.assertFalse(partial["UC-A"].get("undertakes"))
            self.assertNotIn(("undertakes", "PL-A"), partial["UC-A"]["edges"])
        case["undertakes"] = [own, other]
        code, report = validate(rows)
        self.assertEqual(1, code)
        self.assertRegex(report["checks"][0]["evidence"], "UC-A.*PL-B#SVC-CANCEL.*承接")
        for invalid in (other, "PL-A#MISSING", "SVC-CANCEL", "PL-A/SVC-CANCEL"):
            case["undertakes"] = [invalid]
            with self.subTest(ref=invalid), self.assertRaises(ValueError):
                check(*rows)

    def test_dc_paths_explain_matches_ancestry_and_directed_dependencies(self):
        rows = catalog() + [row("DC-ORDER", "BS-A"), row("DC-VERIFY", "BS-A", uses=["DC-TRACK"]),
                            row("ACT-CANCEL", "BS-A", primary_domain=["DC-CANCEL"],
                                auxiliary_domains=["DC-TRACK"])]
        entity(rows, "DC-CANCEL")["relations"] = dict(parent=["DC-ORDER"], uses=["DC-VERIFY"])
        entity(rows, "DC-TRACK")["relations"]["uses"] = ["DC-VERIFY"]
        entity(rows, "PL-A")["attributes"]["services"].append(
            dict(local_id="SVC-ORDER", supplies=["DC-ORDER"]))
        entity(rows, "UC-A")["relations"].update(activities=["ACT-CANCEL"],
                                                  undertakes=["PL-A#SVC-CANCEL", "PL-A#SVC-ORDER"])
        graph = check(*reversed(rows))
        case = graph["UC-A"]
        self.assertEqual({"ACT-CANCEL": ["DC-CANCEL", "DC-TRACK"]}, case["activity_dcs"])
        self.assertEqual({"PL-A#SVC-CANCEL": ["DC-CANCEL"], "PL-A#SVC-ORDER": ["DC-ORDER"]},
                         case["service_dcs"])
        self.assertCountEqual([dict(kind="same", path=["DC-CANCEL"]),
                               dict(kind="parent", path=["DC-CANCEL", "DC-ORDER"]),
                               dict(kind="uses", path=["DC-CANCEL", "DC-VERIFY", "DC-TRACK"])],
                              case["dc_paths"])
        self.assertFalse(case.get("warnings"))
        partial = check(*rows, visible=list(graph.keys() - {"DC-VERIFY"}))
        self.assertNotIn("DC-VERIFY", str(partial))
        self.assertNotIn("uses", str(partial["UC-A"]["dc_paths"]))

    def test_unexplained_dc_difference_warns_without_completing_either_path(self):
        rows = catalog() + [row("ACT-CHECK", "BS-A", primary_domain=["DC-TRACK"])]
        entity(rows, "UC-A")["relations"].update(activities=["ACT-CHECK"], undertakes=["PL-A#SVC-CANCEL"])
        before = deepcopy(rows)
        case = check(*rows)["UC-A"]
        self.assertEqual([], case["dc_paths"])
        self.assertEqual(before, rows)
        code, report = validate(rows)
        self.assertEqual(0, code)
        self.assertEqual(["UC-A", "UC-A"], [w["object"] for w in report["warnings"]])
        self.assertRegex(str(report["warnings"]), "ACT.*DC-TRACK")
        self.assertRegex(str(report["warnings"]), "PL.*DC-CANCEL")
        self.assertNotIn("DC-TRACK", str(validate(rows, visible=["UC-A", "ACT-CHECK"])))


class Digitalization(unittest.TestCase):
    def test_b16_manual_position_needs_no_case_and_control_is_not_an_activity(self):
        requirement = dict(process="BP-CANCEL", position="POS-DESK", mode="manual")
        positions = [dict(local_id="POS-DESK", activity="ACT-CHECK", service_mode="proxy"),
                     dict(local_id="POS-WAIT", control="wait")]
        rows = [solution(digitalization=[requirement]), row("ACT-CHECK", "BS-A"),
                row("BP-CANCEL", "BS-A", dict(activities=positions))]
        graph = check(*rows)
        self.assertEqual([requirement], graph["BS-A"]["digitalization"])
        self.assertEqual("proxy", graph["BP-CANCEL"]["positions"]["POS-DESK"]["service_mode"])
        self.assertFalse(any(item["type"] == "UC" for item in graph.values()))
        self.assertEqual(0, validate(rows)[0])
        self.assertNotIn("POS-DESK", str(check(*rows, visible=["BS-A"])))
        for patch in (dict(position="POS-WAIT"), dict(position="POS-LOST"), dict(mode="unknown"),
                      dict(coverage_rate="100%"), dict(coverage_status="complete")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                check(solution(digitalization=[requirement | patch]), *rows[1:])

    def test_scheduled_and_assisted_work_need_matching_positions_without_inventing_human_entry(self):
        positions = [dict(local_id="POS-TIMER", activity="ACT-CHECK"),
                     dict(local_id="POS-DESK", activity="ACT-CHECK", executing_role="RR-AGENT")]
        rows = catalog() + [row("ACT-CHECK", "BS-A", primary_domain=["DC-CANCEL"]),
                            row("RR-AGENT", "BS-A"), row("SCN-TIMEOUT", "BS-A"),
                            row("BP-CANCEL", "BS-A", dict(activities=positions), scenario=["SCN-TIMEOUT"])]
        timer = dict(process="BP-CANCEL", position="POS-TIMER", scenario="SCN-TIMEOUT")
        desk = dict(process="BP-CANCEL", position="POS-DESK")
        ref = "PL-A#SVC-CANCEL"
        requirements = [dict(timer, mode="automatic", trigger="scheduled", line="PL-A", service=ref),
                        dict(desk, mode="assisted", collaboration="人工复核", takeover="转客服")]
        entity(rows, "BS-A")["attributes"]["digitalization"] = requirements
        scopes = [dict(timer, activity="ACT-CHECK"), dict(desk, activity="ACT-CHECK", role="RR-AGENT")]
        case = entity(rows, "UC-A")
        case["relations"]["undertakes"] = [ref]
        case["attributes"] = dict(activity_scopes=scopes)
        graph = check(*reversed(rows))
        self.assertEqual(scopes, graph["UC-A"]["activity_scopes"])
        self.assertEqual([], graph["UC-A"]["authorized_roles"])
        self.assertEqual(requirements, graph["BS-A"]["digitalization"])
        self.assertEqual([("activities", "UC-A"), ("activity", "BP-CANCEL")],
                         sorted(graph["ACT-CHECK"]["incoming"]))
        self.assertEqual("UNVERIFIED", graph["UC-A"]["execution"])
        partial = check(*rows, visible=list(graph.keys() - {"SCN-TIMEOUT"}))
        self.assertNotIn("SCN-TIMEOUT", str(partial))
        self.assertNotIn("scheduled", str(partial))
        case["relations"]["activities"] = ["ACT-CHECK"]
        for incomplete in ([], scopes[:1], scopes[1:], [dict(scopes[0], position="POS-DESK"), scopes[1]]):
            case["attributes"]["activity_scopes"] = incomplete
            with self.subTest(scopes=incomplete), self.assertRaisesRegex(ValueError, "BP-CANCEL.*POS-"):
                check(*rows)
        case["attributes"]["activity_scopes"] = scopes
        case["relations"]["undertakes"] = []
        self.assertEqual(1, validate(rows)[0])
