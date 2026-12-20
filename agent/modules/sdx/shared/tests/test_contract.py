from hashlib import sha256
import sys
from pathlib import Path
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx import shared  # noqa: E402


class SharedContractTest(unittest.TestCase):
    def test_identity_and_number(self):
        self.assertEqual(shared.parse_idea_id("241229-a"), ("241229", "a"))
        self.assertEqual(
            shared.parse_function_filename("FUNCTION-241229-order-2-sync-3-app-api.md")["n"],
            3,
        )
        with self.assertRaises(shared.SharedContractError):
            shared.parse_idea_id("251229-")

    def test_approval_and_baseline_are_independent(self):
        self.assertEqual(shared.validate_approval_transition("review", "approved"), "approved")
        with self.assertRaises(shared.SharedContractError):
            shared.validate_approval_transition("draft", "approved")
        self.assertEqual(shared.baseline_after_change("valid", changed_scope=["AC-001"]), "stale")
        self.assertEqual(shared.baseline_after_change("unverified", changed_scope=["AC-001"]), "unverified")

    def test_traceability(self):
        self.assertEqual(shared.reverse_impact({"FR-001": ["AC-001", "AC-001"]}), {"AC-001": ["FR-001"]})
        self.assertEqual(shared.coverage_matrix(["AC-001"], ["AC-001", "AC-002"])["gaps"], ["AC-002"])


    def test_direct_reference_checks_identity_version_and_content(self):
        content = b"approved artifact"
        reference = shared.ArtifactReference("FR-001", "1.0", sha256(content).hexdigest())
        reference.verify(identity="FR-001", version="1.0", content=content)
        for fields, message in [
            ({"identity": "FR-002"}, "身份"),
            ({"version": "1.1"}, "版本"),
            ({"content": b"modified"}, "摘要"),
        ]:
            inputs = {"identity": "FR-001", "version": "1.0", "content": content}
            inputs.update(fields)
            with self.assertRaisesRegex(shared.SharedContractError, message):
                reference.verify(**inputs)
