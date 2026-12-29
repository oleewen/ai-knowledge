"""Model package standalone tests: no rdflib, no engine/storage/query/cli."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.ontology.model import terms  # noqa: E402
from modules.knowledge.ontology.model import source as model_source  # noqa: E402
from modules.knowledge.ontology.model import frontmatter  # noqa: E402
from modules.knowledge.ontology.model import status  # noqa: E402
from modules.knowledge.ontology.model.src import loader  # noqa: E402


class ModelApiTests(unittest.TestCase):
    def test_terms_are_pure_python(self):
        self.assertNotIn("rdflib", sys.modules)
        a = terms.Source("s1", "a.md", "A", 1, 1, "f" * 64, "b" * 64, "c" * 64)
        b = terms.Source("s1", "a.md", "A", 1, 1, "f" * 64, "b" * 64, "c" * 64)
        self.assertEqual(terms.unique_sources([a, b]), (a,))
        self.assertEqual(terms.GraphIRI.ASSERTED.value, "urn:ai-knowledge:graph:asserted")

    def test_scan_and_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "enterprise"
            path = doc / "knowledge" / "VC-A" / "VC-A.md"
            path.parent.mkdir(parents=True)
            path.write_text(
                "---\nontology:\n  version: 1\n  id: VC-A\n  hierarchy: VC\n---\n# A\n\nbody\n",
                encoding="utf-8",
            )
            config = {"repo_root": root, "doc_root": doc, "knowledge_root": doc / "knowledge"}
            sections = model_source.scan_sections(config)
            self.assertEqual(len(sections), 1)
            self.assertEqual(sections[0].id, "VC-A")
            self.assertEqual(model_source.default_db_path(config), (doc / ".knowledge-index" / "knowledge.sqlite3").resolve())
            data = frontmatter.parse("ontology:\n  id: VC-A\n  tags: [a, b]\n")
            self.assertEqual(data["ontology"]["tags"], ["a", "b"])

    def test_default_model_is_fresh_and_matches_verified_bytes(self):
        path = _AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
        self.assertEqual(loader.V2_SCHEMA_PATH, path)
        verified = loader.load_model(path, hashlib.sha256(path.read_bytes()).hexdigest())
        loader.default_schema_data().clear()
        self.assertEqual(loader.default_schema_data(), verified)

    def test_status_and_loader(self):
        report = status.ValidationReport(status.aggregate_status([status.ValidationStatus.PASS]), ())
        self.assertEqual(report.exit_code, 0)
        bad = status.ValidationReport(status.ValidationStatus.NOT_RUN, ("x",))
        self.assertEqual(bad.exit_code, 2)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "schema.json"
            raw = b'{"version": "2.0.0"}'
            p.write_bytes(raw)
            ok = hashlib.sha256(raw).hexdigest()
            self.assertEqual(loader.load_model(p, ok), {"version": "2.0.0"})
            with self.assertRaises(loader.ModelIntegrityError):
                loader.load_model(p, "0" * 64)


if __name__ == "__main__":
    unittest.main()
