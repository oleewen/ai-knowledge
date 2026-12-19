"""Upgrade tests: assessment classes, selective plan, stop-write on external failure."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import upgrade as u  # noqa: E402


def _manifest(name: str, version: str, deps: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"']
    if deps:
        lines.append("dependencies:")
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += ["distribution:", "  include: [manifest.yaml]"]
    return "\n".join(lines) + "\n"


class UpgradeApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="upgrade-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, directory: str, body: str) -> Path:
        path = self.root / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def test_publish_marker_is_preserved(self):
        self.write("a", _manifest("a", "2026.12.19.1"))
        plan = u.upgrade_plan(
            {"packages": {}, "publish_marker": "docs-publish: version 2026.12.19", "manifests": self.root},
            ["a"],
        )
        self.assertEqual(plan["publish_marker"], "docs-publish: version 2026.12.19")
        self.assertEqual(plan["packages"], ["a"])

    def test_assessment_classifies_separately_from_risk(self):
        self.write("a", _manifest("a", "2026.12.19.1"))
        self.write("b", _manifest("b", "2026.12.19.1"))
        selected = [{"name": "a", "version": "2026.12.19.1", "digest": "d"},
                    {"name": "b", "version": "2026.12.19.1", "digest": "d"},
                    {"name": "c", "version": "2026.12.19.1", "digest": "d"}]
        installed = {"packages": {"a": {"version": "2026.12.19.1", "digest": "d"}}}
        results = {item.name: item.compatibility for item in
                   u.assess(installed, selected, migrations={"b": "m1"}, incompatible=["c"])}
        self.assertEqual(results["a"], "direct")
        self.assertEqual(results["b"], "migration")
        self.assertEqual(results["c"], "incompatible")
        unknown = u.assess({"packages": {}}, [{"name": "z", "version": "2026.12.19.1", "digest": "d"}])
        self.assertEqual(unknown[0].compatibility, "unverified")

    def test_selective_upgrade_keeps_unrelated_versions(self):
        low = self.write("b-low", _manifest("b", "2026.12.19.1"))
        self.write("b-high", _manifest("b", "2026.12.19.2"))
        self.write("a", _manifest("a", "2026.12.19.1", {"b": ">=2026.12.01.1,<2027.01.01.1"}))
        installed = {
            "packages": {"b": {"version": "2026.12.19.1", "digest": "x" * 64}},
            "publish_marker": "docs-publish: version 2026.12.19",
            "manifests": self.root,
        }
        plan = u.selective_plan(installed, ["a"], targets=[])
        pinned = {item["name"]: item["version"] for item in plan["selected"]}
        self.assertEqual(pinned["b"], "2026.12.19.1")  # unrelated version preserved
        self.assertEqual(plan["packages"], ["b", "a"])

    def test_external_delegation_failure_stops_write_and_keeps_lock(self):
        state = {"lock": {"packages": [{"name": "a", "version": "2026.12.19.1"}]}}

        def failing(payload):
            raise RuntimeError("remote refused")

        result = u.delegate_external(failing, state=state)
        self.assertEqual(result["status"], "stopped")
        self.assertFalse(result["written"])
        self.assertEqual(result["lock"], state["lock"])
        self.assertEqual(result["retry"], "manual")
        self.assertEqual(result["rollback"], "manual")

        ok = u.delegate_external(lambda payload: {"lock": {"packages": []}}, state=state)
        self.assertEqual(ok["status"], "completed")
        self.assertTrue(ok["written"])


if __name__ == "__main__":
    unittest.main()
