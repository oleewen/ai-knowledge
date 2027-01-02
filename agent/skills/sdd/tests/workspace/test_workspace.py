import tempfile
import unittest
from pathlib import Path

from scripts.api import WorkspaceError, resolve_feature


def snapshot(base):
    return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in base.rglob("*")}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = Path(tmp.name).resolve()
        self.root = self.main / ".sdd"
        self.first = self.root / "spec-one"
        self.first.mkdir(parents=True)

    def test_only_spec_directories_with_nonempty_slug_are_active(self):
        for name in ("feature-one", "spec-"):
            (self.root / name).mkdir()
            with self.assertRaises(WorkspaceError):
                resolve_feature(self.main, explicit=name)
        self.assertEqual(resolve_feature(self.main), self.first)

    def test_consensus_is_never_an_active_spec(self):
        for folder in ("consensus", "decision-consensus"):
            for sub in ("", "topic"):
                root = self.main / folder / sub
                fake = root / "spec-hidden"
                fake.mkdir(parents=True)
                for options in ({"explicit": fake}, {"root": root}, {"context": fake},
                                {"associated": fake}):
                    with self.subTest(fake=fake, options=options), self.assertRaises(WorkspaceError):
                        resolve_feature(self.main, **options)

        root = self.main / "custom"
        consensus = root / "consensus"
        consensus.mkdir(parents=True)
        (consensus / "topic.md").write_text("shared")
        nested = consensus / "spec-hidden"
        nested.mkdir()
        for options in ({"root": root}, {"explicit": nested}, {"root": consensus}):
            with self.assertRaises(WorkspaceError):
                resolve_feature(self.main, **options)
        spec = root / "spec-live"
        spec.mkdir()
        self.assertEqual(resolve_feature(self.main, root=root), spec)

    def test_consensus_archive_is_not_a_status_source(self):
        from scripts.api import status

        root = self.root / "consensus"
        fake = root / "archive/spec-hidden"
        fake.mkdir(parents=True)
        with self.assertRaises(WorkspaceError):
            status(self.main, root=root, explicit=fake)

    def test_unique_active_with_archived_namesake(self):
        (self.root / "archive" / self.first.name).mkdir(parents=True)
        before = snapshot(self.main)
        self.assertEqual(resolve_feature(self.main), self.first)
        self.assertEqual(snapshot(self.main), before)

    def test_ambiguous_or_conflicting_references_require_clarification(self):
        other = self.root / "spec-two"
        other.mkdir()
        before = snapshot(self.main)
        for source in ("explicit", "context", "associated"):
            self.assertEqual(resolve_feature(self.main, **{source: other.name}), other)
        for refs in ({}, {"explicit": self.first, "context": other},
                     {"associated": other, "context": self.first},
                     {"explicit": "spec-missing"}):
            with self.assertRaises(WorkspaceError):
                resolve_feature(self.main, **refs)
        self.assertEqual(snapshot(self.main), before)

    def test_delegate_reads_original_ticket_without_local_root(self):
        from scripts.api import resolve_issue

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
        for ref in (ticket, "02", "spec-one#02", "issues/02-read.md"):
            path = resolve_issue(feature, ref)
            self.assertEqual(path, ticket)
            self.assertEqual(path.read_text(), "original")
        self.assertEqual(snapshot(self.main), before)

    def test_reject_archive_duplicate_ids_and_outside_paths(self):
        from scripts.api import resolve_issue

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
        for ref in ("02", "03", "spec-other#02", outside, "missing.md"):
            with self.assertRaises(WorkspaceError):
                resolve_issue(self.first, ref)
        self.assertEqual(snapshot(self.main), before)

    def test_custom_root_and_selective_export(self):
        from scripts.api import export_materials

        custom = self.main / "local" / "spec-demo"
        custom.mkdir(parents=True)
        spec = custom / "spec.md"
        spec.write_text("scope")
        (custom / "private.md").touch()
        before = snapshot(self.main)
        feature = resolve_feature(self.main, root="local", explicit="spec-demo")
        self.assertEqual(export_materials(feature, ["spec.md"]), {"spec.md": b"scope"})
        for invalid in ("../spec-demo/spec.md", spec, "missing.md"):
            with self.assertRaises(WorkspaceError):
                export_materials(feature, [invalid])
        self.assertEqual(snapshot(self.main), before)


class ModuleTests(unittest.TestCase):
    def test_public_resources_are_present_and_exclude_development_files(self):
        import yaml

        module = Path(__file__).resolve().parents[2]
        manifest = yaml.safe_load((module / "manifest.yaml").read_text())
        self.assertEqual(manifest["name"], "sdd")
        self.assertEqual(manifest["schema"], 2)
        self.assertEqual(manifest["kind"], "skill")
        self.assertRegex(manifest["version"], r"^[0-9]{4}[.][0-9]{4}[.][1-9][0-9]*$")
        self.assertNotIn("contract_version", manifest)
        self.assertEqual(manifest["contract"], "2.0.0")
        self.assertEqual(manifest["dependencies"], {
            "core/foundation/common/filesystem": "[1.3.0, 2.0.0)",
            "core/foundation/common/runtime": "[1.0.0, 2.0.0)",
            "core/foundation/common/git": "[1.1.0, 2.0.0)",
            "core/foundation/common/yaml": "[1.0.0, 2.0.0)",
            "core/foundation/common/markdown": "[1.1.0, 2.0.0)",
        })
        exports = manifest["exports"]
        self.assertEqual(exports["workspace"], "references/contracts/workspace.md")
        self.assertEqual(exports["api"], "scripts/api.py")
        distribution = manifest["distribution"]
        included = set(distribution["include"])
        self.assertEqual(set(exports), {
            "entry", "sdd", "workspace", "api", "execution",
            "spec", "design_template", "ticket", "ticket_template", "acceptance", "acceptance_template",
        })
        for tool in (module / "scripts/lib").glob("*.py"):
            self.assertIn("scripts/lib/" + tool.name, included)
        for resource in {"manifest.yaml", *exports.values()}:
            self.assertTrue(any(Path(resource).is_relative_to(path) for path in included), resource)
        self.assertIn("tests", distribution["dev"])
        for resource in included:
            self.assertNotIn(Path(resource).parts[0], distribution["dev"])
            self.assertTrue((module / resource).exists())
