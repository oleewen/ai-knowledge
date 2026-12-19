"""docs-link package contract, read-only check and per-action authorization."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "link.py"


class KbLinkPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kb-link"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("检查不自动修复", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("federation_check.check", text)
        self.assertIn("legacy_plan", text)
        self.assertNotIn("docs-link.sh", text)
        self.assertNotIn("def check(", text)
        self.assertNotIn("str(plan)", text)

    def test_check_does_not_repair_and_write_needs_own_authorization(self):
        with tempfile.TemporaryDirectory(prefix="kb-link-") as tmp:
            root = Path(tmp).resolve()
            doc = root / "docs"
            child = root / "child" / "docs"
            doc.mkdir()
            child.mkdir(parents=True)
            (doc / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/child.git"\n'
                f'    path: "{root / "child"}"\n'
                '    dir: "docs"\n'
                '    name: "child"\n'
                '    label: "child"\n',
                encoding="utf-8",
            )
            slot = doc / "application-slots" / "application-child"
            checked = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "check", "--doc", str(doc)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(checked.returncode, 0)
            report = json.loads(checked.stdout)
            self.assertFalse(report["repaired"])
            self.assertFalse(report["writes"])
            self.assertFalse(slot.exists())
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "repair", "--doc", str(doc),
                 "--target-doc", str(child), "--slot", str(slot)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("单独授权", refused.stderr)
            self.assertFalse(slot.exists())
            viewed = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "view", "--doc", str(doc)],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(viewed["writes"])

    def _pair(self, root: Path) -> tuple[Path, Path, Path]:
        workspace = root / "ws"
        source = workspace / "sys-foo"
        target = workspace / "app-bar"
        agent = root / "agent"
        (agent / "configs").parent.mkdir(parents=True, exist_ok=True)
        (agent / "configs").write_text(f"WORK_SPACE={workspace}\n", encoding="utf-8")
        for repo, kind, remote in (
            (source, "system", "https://example.com/org/sys-foo.git"),
            (target, "application", "https://example.com/org/app-bar.git"),
        ):
            (repo / "docs" / "knowledge").mkdir(parents=True)
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(
                ["git", "-C", str(repo), "remote", "add", "origin", remote], check=True)
            (repo / "docs" / "knowledge-links.yaml").write_text("links: []\n", encoding="utf-8")
            (repo / ".docsconfig").write_text(
                f"REPO_DIR={repo.name}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={kind}\n"
                f"AGENT_ROOT={root}\nAGENT_DIR=agent\n",
                encoding="utf-8",
            )
        slot = source / "docs" / "application-slots" / "application-app-bar"
        return source / "docs", target / "docs", slot

    def _link_args(self, source_doc: Path, target_doc: Path, slot: Path) -> list[str]:
        return [
            "--doc", str(source_doc), "--target-doc", str(target_doc), "--slot", str(slot),
            "--source-entry", "child", "https://example.com/org/app-bar.git",
            "${WORK_SPACE}/app-bar", "docs", "app-bar", "app-bar",
            "--target-entry", "parent", "https://example.com/org/sys-foo.git",
            "${WORK_SPACE}/sys-foo", "docs", "sys-foo", "sys-foo",
        ]

    def test_link_preview_baseline_and_post_check(self):
        with tempfile.TemporaryDirectory(prefix="kb-link-write-") as tmp:
            root = Path(tmp).resolve()
            source_doc, target_doc, slot = self._pair(root)
            args = self._link_args(source_doc, target_doc, slot)
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "link", *args, "--authorize", "link", "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertFalse(payload.get("writes", True))
            self.assertIn("approval", payload)
            self.assertFalse(slot.exists())
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "link", *args, "--authorize", "link"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse(slot.exists())
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "link", *args, "--authorize", "link",
                 "--approve", payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            result = json.loads(applied.stdout)
            self.assertTrue(slot.is_symlink())
            self.assertTrue(result.get("checked"))
            self.assertIn("type: child", (source_doc / "knowledge-links.yaml").read_text(encoding="utf-8"))

    def test_reparent_and_rewrite_are_distinct_and_resume_rollback_need_auth(self):
        with tempfile.TemporaryDirectory(prefix="kb-link-reparent-") as tmp:
            root = Path(tmp).resolve()
            source_doc, target_doc, slot = self._pair(root)
            args = self._link_args(source_doc, target_doc, slot)
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "link", *args, "--authorize", "link", "--preview"],
                check=True, capture_output=True, text=True,
            ).stdout)
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "link", *args, "--authorize", "link",
                 "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            )
            missing_old = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "reparent", *args, "--authorize", "reparent",
                 "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(missing_old.returncode, 0)
            rewrite_preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rewrite", *args, "--authorize", "rewrite",
                 "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(rewrite_preview.returncode, 0, rewrite_preview.stderr)
            rewrite_payload = json.loads(rewrite_preview.stdout)
            self.assertEqual(rewrite_payload.get("action"), "rewrite")
            self.assertTrue(rewrite_payload.get("rewrite_http"))
            resume_refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "resume", "--doc", str(source_doc),
                 "--journal", str(root / "missing-journal.json")],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(resume_refused.returncode, 0)
            backup = root / "links-backup.yaml"
            backup.write_text((source_doc / "knowledge-links.yaml").read_text(encoding="utf-8"), encoding="utf-8")
            (source_doc / "knowledge-links.yaml").write_text("links: []\n", encoding="utf-8")
            rollback_preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rollback", "--doc", str(source_doc),
                 "--backup", str(backup), "--rollback-target", str(source_doc / "knowledge-links.yaml"),
                 "--authorize", "rollback", "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(rollback_preview.returncode, 0, rollback_preview.stderr)
            self.assertEqual(
                (source_doc / "knowledge-links.yaml").read_text(encoding="utf-8"), "links: []\n")
            rolled = json.loads(rollback_preview.stdout)
            restored = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rollback", "--doc", str(source_doc),
                 "--backup", str(backup), "--rollback-target", str(source_doc / "knowledge-links.yaml"),
                 "--authorize", "rollback", "--approve", rolled["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(restored.returncode, 0, restored.stderr)
            self.assertIn("type: child", (source_doc / "knowledge-links.yaml").read_text(encoding="utf-8"))

    def _entity(self, docs: Path, eid: str, hierarchy: str, perspective: str, layer: str) -> None:
        types = {"APP": "Application", "SYS": "System", "PD": "Product"}
        path = docs / "knowledge" / perspective / eid / f"{eid}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\ntype: {types.get(hierarchy, hierarchy)}\ntitle: T\ndescription: d\n"
            f"tags: [{perspective}, {hierarchy}]\ntimestamp: '2026-11-07T00:00:00+08:00'\n"
            f"id: {eid}\nperspective: {perspective}\nhierarchy: {hierarchy}\nlayer_scope: {layer}\n"
            f"---\n<!-- markdownlint-disable-next-line MD025 -->\n# T\n\n## 关系\n\n"
            "## 跨视角\n\n## 详细说明\n\nbody\n",
            encoding="utf-8",
        )

    def test_consume_add_and_remove_preview_then_apply(self):
        with tempfile.TemporaryDirectory(prefix="kb-link-consume-") as tmp:
            root = Path(tmp).resolve()
            (root / "agents").mkdir()
            (root / "agents" / "configs").write_text(f"WORK_SPACE={root}\n", encoding="utf-8")
            consumer_repo = root / "consumer"
            provider_repo = root / "provider"
            consumer = consumer_repo / "docs"
            provider = provider_repo / "docs"
            (consumer / "knowledge").mkdir(parents=True)
            (provider / "knowledge").mkdir(parents=True)
            (consumer_repo / ".docsconfig").write_text(
                f"AGENT_ROOT={root}\nAGENT_DIR=agents\nREPO_DIR=consumer\nDOC_DIR=docs\n"
                "KNOWLEDGE_TYPE=solution\n",
                encoding="utf-8",
            )
            (provider_repo / ".docsconfig").write_text(
                f"AGENT_ROOT={root}\nAGENT_DIR=agents\nREPO_DIR=provider\nDOC_DIR=docs\n"
                "KNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            (consumer / "knowledge-links.yaml").write_text("links: []\n", encoding="utf-8")
            (provider / "knowledge-links.yaml").write_text("links: []\n", encoding="utf-8")
            self._entity(provider, "SYS-A", "SYS", "application", "system")
            add_args = [
                "--doc", str(consumer), "--target-doc", str(provider),
                "--repository", "https://github.com/test/provider.git",
                "--entity-id", "SYS-A", "--consumer-root", str(consumer),
            ]
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume-add", *add_args,
                 "--authorize", "consume-add", "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertFalse(payload.get("writes", True))
            self.assertIn("approval", payload)
            self.assertIsInstance(payload.get("plan"), dict)
            self.assertNotIn("object at", json.dumps(payload))
            again = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume-add", *add_args,
                 "--authorize", "consume-add", "--preview"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual(again["approval"], payload["approval"])
            self.assertEqual(
                (consumer / "knowledge-links.yaml").read_text(encoding="utf-8"), "links: []\n")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume-add", *add_args,
                 "--authorize", "consume-add", "--approve", payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            added = (consumer / "knowledge-links.yaml").read_text(encoding="utf-8")
            self.assertIn("SYS-A", added)
            self.assertIn("type: dependency", added)
            remove_args = [
                "--doc", str(consumer), "--target-doc", str(provider),
                "--entity-id", "SYS-A", "--consumer-root", str(consumer),
            ]
            remove_preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume-remove", *remove_args,
                 "--authorize", "consume-remove", "--preview"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(remove_preview.returncode, 0, remove_preview.stderr)
            remove_payload = json.loads(remove_preview.stdout)
            self.assertFalse(remove_payload.get("writes", True))
            removed = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume-remove", *remove_args,
                 "--authorize", "consume-remove", "--approve", remove_payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(removed.returncode, 0, removed.stderr)
            leftover = (consumer / "knowledge-links.yaml").read_text(encoding="utf-8")
            self.assertNotIn("SYS-A", leftover)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-link" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-install" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
