"""Query package standalone tests: query via Storage public read interface."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.ontology.query import api as query_api  # noqa: E402
from modules.knowledge.ontology.query import formatting  # noqa: E402
from modules.knowledge.ontology.query import trust  # noqa: E402


class QueryApiTests(unittest.TestCase):
    def test_trust_and_formatting(self):
        self.assertEqual(trust.aggregate_status(["PASS"]), "PASS")
        self.assertEqual(formatting.exit_code_for_status("PASS"), 0)
        self.assertEqual(formatting.exit_code_for_status("NOT_FOUND"), 1)

    def test_missing_db_reports_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)
            from modules.knowledge.ontology.query.api import stats
            with self.assertRaises(FileNotFoundError):
                stats({"repo_root": root, "doc_root": docs, "knowledge_root": docs / "knowledge"})

    def test_query_modules_do_not_import_engine(self):
        self.assertNotIn("modules.knowledge.ontology.engine", sys.modules)
        self.assertNotIn("modules.knowledge.ontology.engine.inference", sys.modules)


if __name__ == "__main__":
    unittest.main()
