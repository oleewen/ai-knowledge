"""Ticket 12. Exercise the same chapters before, during and after cutover."""
import os
import stat
import unittest

from verify_lightweight import rehearsal


class Lightweight(unittest.TestCase):
    def test_installed_candidate(self):
        with rehearsal() as run:
            self.assertEqual(run.actions, ["list", "preview", "apply", "accept"])
            self.assertEqual(run.internal, [])
            run.initialize()
            self.assertEqual(len(run.types), 43)
            self.assertEqual(run.versions, ["2026.1229.2", "2026.1229.1"])
            repos = [docs.parent for docs in run.docs.values()]
            originals = [(repo / ".git").stat() for repo in repos]
            phases = []

            def verify_in_place(phase):
                phases.append(phase)
                for repo, original in zip(repos, originals, strict=True):
                    with self.subTest(layer=repo.name, phase=phase):
                        self.assertTrue(os.path.samestat((repo / ".git").lstat(), original))
                        self.assertEqual(stat.S_IMODE((repo / ".docsconfig").lstat().st_mode), 0o600)

            verify_in_place("installed")
            run.write_chapters()
            self.assertIn("交易仅订阅通知", run.query("enterprise", "BS-EXAMPLE")["body"])
            graph = run.rebuild()
            self.assertEqual({item["type"] for item in graph.values()}, run.types)
            self.assertEqual(graph["DS-ORDER"]["type"], "DB")
            self.assertEqual(graph["DS-ROW"]["declaration"]["attributes"]["subtype"], "TBL")
            self.assertEqual(graph["DS-CACHE"]["type"], "DS")
            self.check_relationships(graph)
            run.switch(verify_in_place)
            self.assertEqual(phases, ["installed", "interrupted", "restored", "accepted"])
            self.assertIn("交易仅订阅通知", run.query("enterprise", "BS-EXAMPLE")["body"])

    def check_relationships(self, graph):
        # Direction matters. In particular DB carries ENT only through the DS.
        matrix = {
            "VS": "chain:VC requires:EC", "BI": "participants:BS", "EC": "domain:BD",
            "BS": "participants:BU capability:EC primary:EC collaborator:EC",
            "BSD": "domain:BD", "DC": "domain:BSD supports:EC",
            "BP": "scenario:SCN handles:BE activity:ACT", "ACT": "primary_domain:DC roles:RR rules:BR",
            "BC": "maps_to:BSD", "PD": "line:PL", "FT": "supports:SC", "UC": "uses:AC",
            "SR": "cases:UC", "MS": "context:BC", "AC": "supports:SC behaviors:AB",
            "AGG": "object:BO", "EVT": "direct:BE", "DD": "objects:BO",
            "ENT": "aggregate:AGG domain:DD", "DB": "carries:ENT",
            "API": "implements_to:AS maps_to:UC", "AS": "implements_to:AC writes:DS",
            "DS": "store_ref:DB carries:ENT", "DE": "parent:AGG", "VO": "context:BC",
            "DMS": "context:BC behaviors:AB", "MW": "stores:DB", "CMP": "bindings:MW",
        }
        hosts = {"BS": "BSD DC SCN BP ACT RR BO BR BE PL SYS", "SYS": "BC PD SC APP DD DB ENT EVT",
                 "PD": "PM FT SR", "FT": "UC", "BC": "AGG", "AGG": "AB", "MS": "AC AS API",
                 "APP": "MS DE VO DMS DS MW CMP"}
        expected = {(kind, edge) for kind, edges in matrix.items() for edge in edges.split()}
        expected.update((kind, "belongs_to:" + host)
                        for host, kinds in hosts.items() for kind in kinds.split())
        self.assertEqual({(item["type"], verb + ":" + graph[target]["type"])
                          for item in graph.values() for verb, target in item["edges"]}, expected)
        self.assertIn(["implements_to", "APP-ORDER/MS-ORDER/AS-CANCEL"],
                      graph["APP-ORDER/MS-ORDER/API-CANCEL"]["edges"])
        self.assertNotIn(["consumer", "EC-DELIVERY"], graph["BS-EXAMPLE"]["edges"])
