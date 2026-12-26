"""公开领域校验和产品反查。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_four_layer_federation import FourLayerFixture, SAMPLES, UNIFIED_CLI, _bash5


class DomainModelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        subprocess.run(["git", "init", "-q", tmp.name], check=True)
        self.fixture = FourLayerFixture(tmp.name, samples=())

    def validate(self, layer, failure=None):
        root = self.fixture.roots[layer]
        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        run = self.fixture.run([_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(root)])
        self.assertEqual(before, {p: p.read_bytes() for p in root.rglob("*") if p.is_file()})
        errors = [c for c in json.loads(run.stdout)["checks"] if c["status"] == "FAIL"]
        self.assertEqual(run.returncode, 1 if failure else 2, errors or run.stderr)
        if failure:
            self.assertIn(failure, {c["rule"] for c in errors}, errors)
        else:
            self.assertFalse(errors)

    def system(self, owner):
        self.fixture.place([(*s[:4], "BSD-ORDER-L1/BSD-ORDER-L2/BC-SHIPPING/AGG-PARCEL")
                            if s[0] == "AB" else s for s in SAMPLES
                            if s[0] in {"BC", "AGG", "AB", "EVT"}], rels={
            "BC-SHIPPING": "- implemented_by: AGG-PARCEL\n- children: EVT-SCHEDULED\n",
            "AB-SCHEDULE": owner,
            "AGG-PARCEL": "- implements_to: BC-SHIPPING\n- implemented_by: AB-SCHEDULE\n",
            "EVT-SCHEDULED": "- parent: BC-SHIPPING\n",
        })

    def test_aggregate_behavior_and_event_without_service(self):
        self.system("- implements_to: AGG-PARCEL\n")
        self.validate("system")

    def test_two_services_and_shared_value_across_aggregates(self):
        rows = [s for s in SAMPLES if s[0] in {"DE", "DMS", "VO"}]
        rows.extend([("DMS", "DMS-CHECK", "business", "application", None),
                     ("DE", "DE-ORDER", "business", "application", None)])
        self.fixture.place(rows, rels={
            "DMS-SCHEDULE": "- parent: AGG-PARCEL\n",
            "DMS-CHECK": "- parent: AGG-PARCEL\n",
            "DE-PARCEL": "- parent: AGG-PARCEL\n",
            "DE-ORDER": "- parent: AGG-ORDER\n",
        })
        for key, links in {
            "DE-PARCEL": "- uses_to: VO-ETA",
            "DE-ORDER": "- uses_to: VO-ETA",
            "DMS-CHECK": "- uses_to: VO-ETA",
            "VO-ETA": "- used_by: DE-PARCEL\n- used_by: DE-ORDER\n- used_by: DMS-CHECK",
        }.items():
            path = self.fixture.paths[key]
            path.write_text(path.read_text().replace("## 跨视角", f"## 跨视角\n\n{links}"))
        self.validate("application")

    def test_role_trace_does_not_inherit_permissions_from_shared_operation(self):
        from modules.knowledge.ontology.query.business_solution import system_traceability_view

        host = "APP-ORDER/MS-ORDER/"
        shared = dict(use_case="UC-CANCEL", operation=host + "AS-CANCEL")
        buyer = dict(shared, role="RR-BUYER", entry=host + "API-CANCEL",
                     channel="client", permission="own", check_location="cancel.verifyOwner")
        support = dict(shared, role="RR-SUPPORT", entry=host + "API-FORCE",
                       channel="console", permission="force", check_location="force.verifyAgent")
        batch = dict(shared, role="RR-BUYER", entry=host + "API-IMPORT", channel="client")
        view = system_traceability_view(
            product={"id": "PD-ORDER"}, systems=[{"product": "PD-ORDER"}],
            activities=[{"id": "ACT-CANCEL"}], step="S1", role="RR-BUYER",
            identity={"region": "cn"}, channel="client",
            use_cases=[dict(id="UC-CANCEL", activity="ACT-CANCEL", step="S1",
                            role="RR-BUYER", identity={"region": "cn"})],
            entry_paths=[buyer, support, batch, dict(buyer, channel="console"),
                         dict(buyer, use_case="UC-OTHER"), dict(buyer, role=None),
                         dict(buyer, identity={"region": "us"}), dict(buyer, step="S2"),
                         dict(support, channel="client")])
        self.assertEqual([buyer], view["checked_paths"])
        self.assertEqual([batch], view["possible_bypasses"])
        self.assertEqual("UNVERIFIED", view["status"])

    def test_missing_or_multiple_aggregate_owners_fail(self):
        for links in ("", "- implements_to: AGG-PARCEL\n- parent: AGG-ORDER\n"):
            with self.subTest(links=links):
                self.fixture.place([s for s in SAMPLES if s[0] == "AB"],
                                   rels={"AB-SCHEDULE": links})
                self.validate("system", "relations.domain")

    def test_legacy_system_service_still_fails_profile(self):
        self.fixture.place([s for s in SAMPLES if s[0] == "DMS"])
        old = self.fixture.roots["system"] / "docs/knowledge/business/DMS-SCHEDULE.md"
        old.parent.mkdir(parents=True)
        old.write_bytes(self.fixture.paths["DMS-SCHEDULE"].read_bytes())
        self.validate("system", "structure.profile")
