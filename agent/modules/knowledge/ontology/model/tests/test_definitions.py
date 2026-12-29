"""候选主定义通过校验入口生成身份索引，现行库继续按 v2 读取。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[2] / "cli/scripts/validate.py"


def service(app):
    return [
        {"type": "AS", "local_id": "AS-CANCEL", "host": f"{app}/MS-ORDER"},
        {"type": "MS", "local_id": "MS-ORDER", "host": app},
        {"type": "APP", "local_id": app},
    ]


class Definitions(unittest.TestCase):
    def preview(self, rows, **options):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "definitions"],
            input=json.dumps(dict(model="definitions-1", definitions=rows, **options)),
            text=True, capture_output=True,
        )
        if result.returncode == 1:
            raise ValueError(result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_order_independent_scoped_index(self):
        rows = service("APP-ORDER") + service("APP-PAY")
        index = self.preview(rows)
        self.assertEqual(index, self.preview(rows[::-1]))
        for app in ("APP-ORDER", "APP-PAY"):
            key = f"{app}/MS-ORDER/AS-CANCEL"
            self.assertEqual(index[key]["path"], f"application/knowledge/application/AS/{key}.md")
            self.assertEqual(index[key]["edges"], [["belongs_to", f"{app}/MS-ORDER"]])
        with self.assertRaisesRegex(ValueError, "重复"):
            self.preview(rows + rows[:1])
        with self.assertRaisesRegex(ValueError, "宿主"):
            self.preview([dict(rows[0], host="MS-ORDER"), *rows[1:]])

    def test_schema_cardinality_and_visible_incoming(self):
        agg = {"type": "AGG", "local_id": "AGG-X"}
        de = {"type": "DE", "local_id": "DE-X"}
        for targets in ([], ["AGG-X", "AGG-X"], ["AGG-X", "AGG-Y"]):
            with self.assertRaisesRegex(ValueError, "parent"):
                self.preview([agg, dict(agg, local_id="AGG-Y"), dict(de, relations={"parent": targets})])
        rows = [agg, dict(de, relations={"parent": ["AGG-X"]})]
        self.assertEqual(self.preview(rows)["AGG-X"]["incoming"], [["parent", "DE-X"]])
        self.assertEqual(self.preview(rows, visible=["AGG-X"])["AGG-X"]["incoming"], [])
        api = dict(type="API", local_id="API-X", host="APP-A/MS-ORDER")
        for target in ("AS-CANCEL", "APP-A/MS-ORDER", "APP-Z/MS-ORDER/AS-CANCEL"):
            with self.assertRaisesRegex(ValueError, "implements_to"):
                self.preview([*service("APP-A"), dict(api, relations={"implements_to": [target]})])
        api["relations"] = {"implements_to": ["APP-A/MS-ORDER/AS-CANCEL"]}
        index = self.preview([*service("APP-A"), api])
        self.assertEqual(index["APP-A/MS-ORDER/AS-CANCEL"]["incoming"],
                         [["implements_to", "APP-A/MS-ORDER/API-X"]])

    def test_move_checks_hidden_and_dropped_references_before_filtering(self):
        old = "APP-A/MS-ORDER/AS-CANCEL"
        new = "APP-B/MS-ORDER/AS-CANCEL"
        api = dict(type="API", local_id="API-X", host="APP-A/MS-ORDER",
                   relations={"implements_to": [old]})
        shared = service("APP-A")[1:] + service("APP-B")[1:]
        before = shared + [service("APP-A")[0], api]
        after = shared + [service("APP-B")[0]]
        api = dict(api, host="APP-B/MS-ORDER")
        options = dict(previous=before, moves={
            old: new, "APP-A/MS-ORDER/API-X": "APP-B/MS-ORDER/API-X",
        }, visible=["APP-A"])
        for bad in (api, dict(api, relations={})):
            with self.assertRaisesRegex(ValueError, "引用"):
                self.preview(after + [bad], **options)
        fixed = after + [dict(api, relations={"implements_to": [new]})]
        self.assertIn("APP-A", self.preview(fixed, **options))
        with self.assertRaisesRegex(ValueError, "迁移"):
            self.preview(fixed, previous=before)
        with self.assertRaisesRegex(ValueError, "退役"):
            self.preview(before, retired=[old])

    def test_no_host_override_or_cross_service_implementation(self):
        rows = service("APP-A") + service("APP-B")
        for patch in ({"host": ["APP-A/MS-ORDER"]}, {"host": None},
                      {"id": "APP-B/MS-ORDER/AS-CANCEL"}, {"edges": []},
                      {"relations": {"belongs_to": ["APP-B/MS-ORDER"]}}):
            with self.assertRaises(ValueError):
                self.preview([dict(rows[0], **patch), *rows[1:]])
        with self.assertRaisesRegex(ValueError, "跨宿主"):
            self.preview(rows + [dict(type="API", local_id="API-X", host="APP-A/MS-ORDER",
                                      relations={"implements_to": ["APP-B/MS-ORDER/AS-CANCEL"]})])
        key = "APP-A/MS-ORDER/AS-CANCEL"
        rows[0]["relations"] = {"implements_to": ["AC-SECRET"]}
        index = self.preview(rows + [dict(type="AC", local_id="AC-SECRET", host="APP-A/MS-ORDER")], visible=[key])
        self.assertEqual(index[key]["edges"], [])
        self.assertNotIn("SECRET", str(index))

    def test_standard_entry_migrates_only_explicit_legacy_profiles(self):
        sample = Path(__file__).resolve().parents[6] / "system/knowledge/data/DD-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md"
        text = sample.read_text()
        cmd = [sys.executable, "-B", str(CLI.with_name("knowledge_ontology.py")), "schema", "definitions"]
        result = subprocess.run(cmd + ["--migrate-v2"], input=text, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        db = json.loads(result.stdout)
        self.assertEqual(db, {"type": "DB", "local_id": "DS-EXAMPLE"})
        index = self.preview([db, dict(type="DS", local_id="DS-CACHE",
                                       relations={"store_ref": ["DS-EXAMPLE"]})])
        self.assertEqual(index["DS-EXAMPLE"]["path"], "system/knowledge/data/DB/DS-EXAMPLE.md")
        self.assertEqual(index["DS-CACHE"]["layer"], "application")
        for payload in [text, '{"model":"v2","definitions":[]}',
                        '{"model":"definitions-1","definitions":[],"legacy":true}',
                        '{"model":"definitions-1","definitions":[],"definitions":[]}']:
            result = subprocess.run(cmd, input=payload, text=True, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(result.stdout)

    def test_old_writers_and_catalog_reject_candidate_before_prefix_fallback(self):
        from tempfile import TemporaryDirectory
        from modules.knowledge.instance.exchange import BatchError, build_batch, write_batch
        from modules.knowledge.instance.identity import Catalog
        from modules.knowledge.ontology.model.profile import parse_ontology_profile

        row = dict(id="DS-EXAMPLE", hierarchy="DS", type="Data Store", title="旧库",
                   description="旧库", tags=[], timestamp="2026-06-21T00:00:00+08:00",
                   perspective="data", layer_scope="system", model_version="definitions-1")
        with self.assertRaises(ValueError):
            parse_ontology_profile(row, allow_legacy=True)
        with self.assertRaises(ValueError):
            Catalog([{"path": "DS-EXAMPLE.md", "meta": row}])
        with TemporaryDirectory() as folder:
            target = Path(folder) / "batch"
            for models, entities in [([{"version": "definitions-1"}], []),
                                     ([], [dict(id="DS-A", extensions={"model_version": "definitions-1"})])]:
                batch = build_batch(entities, models=models, coverage={"scope": "system"})
                with self.assertRaises(BatchError):
                    write_batch(batch, target)
                self.assertFalse(target.exists())
            schema = CLI.parents[2] / "model/schemas/definitions.json"
            result = subprocess.run([sys.executable, "-B", str(CLI.with_name("knowledge_ontology.py")),
                                     "build", "--schema", str(schema), "--db-path", str(target), "--json"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())
            self.assertIn("模型版本", result.stderr + result.stdout)

    def test_instance_apply_and_create_fail_before_write(self):
        from tempfile import TemporaryDirectory
        from modules.knowledge.instance import cli, document

        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "DS-X.md"
            for fields in ("model_version: definitions-1\n  id: DS-X", "type: DS\n  local_id: DS-X"):
                text = f"---\nontology:\n  {fields}\n  title: sample\n---\n# sample\n"
                path.write_text(text)
                before = path.stat().st_mtime_ns
                self.assertNotEqual(cli.main(["apply", str(path), "--field", "title=changed"]), 0)
                self.assertEqual((path.read_text(), path.stat().st_mtime_ns), (text, before))
                with self.assertRaises(document.DocumentError):
                    document.create(root, "new/DS-Y.md", text.encode())
                self.assertFalse((root / "new").exists())

    def test_global_capability_still_requires_matching_service(self):
        rows = service("APP-A") + service("APP-B")
        rows[0]["relations"] = {"implements_to": ["AC-X"]}
        ac = dict(type="AC", local_id="AC-X")
        with self.assertRaisesRegex(ValueError, "宿主"):
            self.preview(rows + [ac])
        with self.assertRaisesRegex(ValueError, "跨宿主"):
            self.preview(rows + [dict(ac, host="APP-B/MS-ORDER")])
        index = self.preview(rows + [dict(ac, host="APP-A/MS-ORDER")])
        self.assertEqual(index["AC-X"]["edges"], [["belongs_to", "APP-A/MS-ORDER"]])
        with self.assertRaisesRegex(ValueError, "迁移"):
            self.preview([*rows[1:], dict(ac, host="APP-B/MS-ORDER")],
                         previous=[*rows[1:], dict(ac, host="APP-A/MS-ORDER")])

    def test_candidate_output_cannot_fall_back_to_legacy_catalog(self):
        from modules.knowledge.instance.identity import Catalog

        row = self.preview([dict(type="DB", local_id="DS-X")])["DS-X"]
        with self.assertRaises(ValueError):
            Catalog([row])
        with self.assertRaises(ValueError):
            self.preview([dict(type="DB", local_id="DS-X")], retired="DS-X")
        with self.assertRaises(ValueError) as error:
            self.preview([dict(type="DE", local_id="DE-HIDDEN", relations={"parent": ["AGG-SECRET"]})],
                         visible=[])
        self.assertNotIn("SECRET", str(error.exception))
        self.assertNotIn("HIDDEN", str(error.exception))

    def test_batch_conversion_cannot_strip_incompatible_version(self):
        from tempfile import TemporaryDirectory
        from modules.knowledge.instance.exchange import BatchError, build_batch, write_batch

        row = self.preview([dict(type="DB", local_id="DS-X")])["DS-X"]
        with TemporaryDirectory() as folder:
            out = Path(folder) / "batch"
            with self.assertRaises(BatchError):
                batch = build_batch([dict(row, id="DS-X")], coverage={"scope": "system"})
                write_batch(batch, out)
            self.assertFalse(out.exists())
