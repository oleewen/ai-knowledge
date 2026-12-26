import tempfile
import unittest
from pathlib import Path

from tools.workspace import WorkspaceError, resolve_feature


def snapshot(base):
    return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in base.rglob("*")}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = Path(tmp.name).resolve()
        self.root = self.main / ".sdd"
        self.first = self.root / "feature-one"
        self.first.mkdir(parents=True)

    def test_unique_active_with_archived_namesake(self):
        (self.root / "archive" / self.first.name).mkdir(parents=True)
        before = snapshot(self.main)
        self.assertEqual(resolve_feature(self.main), self.first)
        self.assertEqual(snapshot(self.main), before)

    def test_ambiguous_or_conflicting_references_require_clarification(self):
        other = self.root / "feature-two"
        other.mkdir()
        before = snapshot(self.main)
        for source in ("explicit", "context", "associated"):
            self.assertEqual(resolve_feature(self.main, **{source: other.name}), other)
        for refs in ({}, {"explicit": self.first, "context": other},
                     {"associated": other, "context": self.first},
                     {"explicit": "feature-missing"}):
            with self.assertRaises(WorkspaceError):
                resolve_feature(self.main, **refs)
        self.assertEqual(snapshot(self.main), before)

    def test_delegate_reads_original_ticket_without_local_root(self):
        from tools.workspace import resolve_issue

        tree = self.main / "linked"
        tree.mkdir()
        ticket = self.first / "issues" / "02-read.md"
        ticket.parent.mkdir()
        ticket.write_text("original")
        before = snapshot(self.main)
        with self.assertRaises(WorkspaceError):
            resolve_feature(tree)
        feature = resolve_feature(tree, context=ticket)
        self.assertEqual(feature, self.first)
        self.assertEqual(resolve_feature(tree, root=self.root), feature)
        for ref in (ticket, "02", "feature-one#02", "issues/02-read.md"):
            path = resolve_issue(feature, ref)
            self.assertEqual(path, ticket)
            self.assertEqual(path.read_text(), "original")
        self.assertEqual(snapshot(self.main), before)

    def test_reject_archive_duplicate_ids_and_outside_paths(self):
        from tools.workspace import resolve_issue

        archived = self.root / "archive" / self.first.name
        archived.mkdir(parents=True)
        issues = self.first / "issues"
        issues.mkdir()
        for name in ("02-a.md", "02-b.md"):
            (issues / name).touch()
        outside = self.main / "outside.md"
        outside.touch()
        (issues / "03-link.md").symlink_to(outside)
        before = snapshot(self.main)
        for options in ({"explicit": archived}, {"root": archived.parent},
                        {"root": self.main, "context": self.first}):
            with self.assertRaises(WorkspaceError):
                resolve_feature(self.main, **options)
        for ref in ("02", "03", "feature-other#02", outside, "missing.md"):
            with self.assertRaises(WorkspaceError):
                resolve_issue(self.first, ref)
        self.assertEqual(snapshot(self.main), before)

    def test_custom_root_and_selective_export(self):
        from tools.workspace import export_materials

        custom = self.main / "local" / "feature-demo"
        custom.mkdir(parents=True)
        spec = custom / "spec.md"
        spec.write_text("scope")
        (custom / "private.md").touch()
        before = snapshot(self.main)
        feature = resolve_feature(self.main, root="local", explicit="feature-demo")
        self.assertEqual(export_materials(feature, ["spec.md"]), {"spec.md": b"scope"})
        for invalid in ("../feature-demo/spec.md", spec, "missing.md"):
            with self.assertRaises(WorkspaceError):
                export_materials(feature, [invalid])
        self.assertEqual(snapshot(self.main), before)


class ModuleTests(unittest.TestCase):
    def test_public_resources_are_present_and_exclude_development_files(self):
        import yaml

        module = Path(__file__).resolve().parents[1]
        manifest = yaml.safe_load((module / "manifest.yaml").read_text())
        self.assertEqual(manifest["name"], "sdd")
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["kind"], "skill")
        self.assertRegex(manifest["version"], r"^[0-9]{4}[.][0-9]{2}[.][0-9]{2}[.][0-9]+$")
        self.assertNotIn("contract_version", manifest)
        self.assertEqual(manifest["dependencies"], {
            "core/foundation/common/markdown": ">=2026.12.19.1,<2027.01.01.1",
        })
        exports = manifest["exports"]
        self.assertEqual(exports["workspace"], "contracts/workspace.md")
        self.assertEqual(exports["api"], "tools/workspace.py")
        distribution = manifest["distribution"]
        included = set(distribution["include"])
        self.assertEqual(set(exports), {
            "entry", "sdd", "publish", "dispatch", "workspace", "api", "execution",
            "spec", "ticket", "ticket_template", "acceptance", "acceptance_template",
        })
        for tool in (module / "tools").glob("*.py"):
            self.assertIn("tools/" + tool.name, included)
        self.assertTrue({"manifest.yaml", *exports.values()} <= included)
        self.assertIn("tests", distribution["dev"])
        for resource in included:
            self.assertNotIn(Path(resource).parts[0], distribution["dev"])
            self.assertTrue((module / resource).exists())
