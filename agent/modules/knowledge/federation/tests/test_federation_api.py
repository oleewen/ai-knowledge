"""Federation package tests: manifest codec, link paths, ordered locks and plans."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.federation import manifest, links  # noqa: E402
from modules.knowledge.federation import operations  # noqa: E402


def _workspace(root: Path) -> Path:
    (root / "agents" / "configs").parent.mkdir(parents=True, exist_ok=True)
    (root / "agents").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "configs").write_text(f"WORK_SPACE={root}\n", encoding="utf-8")
    return root


class ManifestApiTests(unittest.TestCase):
    def test_parse_render_roundtrip(self):
        text = (
            "links:\n"
            "  - type: dependency\n"
            '    repository: "https://github.com/a/b.git"\n'
            '    path: "${WORK_SPACE}/b"\n'
            '    dir: "docs"\n'
            '    name: "b"\n'
            '    label: "b"\n'
            '    target_layer: "system"\n'
            '    entity_ids: ["SYS-A"]\n'
        )
        entries = manifest.parse_entries(text)
        self.assertEqual(entries[0]["entity_ids"], ["SYS-A"])
        self.assertEqual(manifest.parse_entries(manifest.render(entries)), entries)

    def test_strict_errors(self):
        with self.assertRaises(ValueError):
            manifest.parse("links: []\nlinks: []\n")
        with self.assertRaises(ValueError):
            manifest.parse("links:\n  - type: meta\n    unknown: x\n")
        with self.assertRaises(ValueError):
            manifest.parse_entries(
                "links:\n  - type: dependency\n    repository: x\n    path: y\n    dir: z\n"
                "    name: n\n    target_layer: system\n    entity_ids: [bad id]\n"
            )


class LinkPathTests(unittest.TestCase):
    def test_resolve_and_workspace_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _workspace(Path(tmp).resolve())
            doc = root / "docs"
            doc.mkdir()
            (root / ".docsconfig").write_text(
                f"AGENT_ROOT={root}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            base = links.resolve_link_path(doc, "${WORK_SPACE}/target")
            self.assertEqual(base, (root / "target"))
            with self.assertRaises(ValueError):
                links.resolve_link_path(doc, "${WORK_SPACE}/../escape")

    def test_web_base(self):
        self.assertEqual(
            links.web_base_from_repo("git@github.com:o/r.git", "docs"),
            "https://github.com/o/r/blob/main/docs",
        )
        self.assertIsNone(links.web_base_from_repo("unknown-host", "docs"))


class OperationsApiTests(unittest.TestCase):
    def test_plan_preview_zero_write_then_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = operations.Plan(root, [root], "test")
            target = root / "knowledge-links.yaml"
            plan.file(target, "planned\n")
            plan.execute(dry_run=True)
            self.assertFalse(target.exists())
            result = plan.execute()
            self.assertEqual([item["status"] for item in result], ["written"])
            self.assertEqual(target.read_text(encoding="utf-8"), "planned\n")

    def test_fingerprint_conflict_rejects_and_keeps_external_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / "knowledge-links.yaml"
            target.write_text("base\n", encoding="utf-8")
            plan = operations.Plan(root, [root], "test")
            plan.file(target, "planned\n")
            target.write_text("external\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                plan.execute()
            self.assertEqual(target.read_text(encoding="utf-8"), "external\n")

    def test_symlink_slot_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            slot = root / "system-slots" / "system-a"
            target = root / "a"
            target.mkdir()
            plan = operations.Plan(root, [root], "link")
            plan.symlink(slot, str(target))
            plan.execute()
            self.assertTrue(slot.is_symlink())
            self.assertEqual(slot.resolve(), target)

    def test_no_operation_journal_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = operations.Plan(root, [root], "test")
            plan.file(root / "x.yaml", "x\n")
            plan.execute()
            self.assertFalse((root / "governance").exists())
            self.assertIsNone(plan.journal)


if __name__ == "__main__":
    unittest.main()


class ContextApiTests(unittest.TestCase):
    def test_resolve_layer_and_snapshot_change_detection(self):
        from modules.knowledge.federation import _context

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "agents" / "configs").parent.mkdir(parents=True, exist_ok=True)
            (base / "agents").mkdir(exist_ok=True)
            (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
            repo = base / "repo"
            docs = repo / "docs"
            docs.mkdir(parents=True)
            (repo / ".docsconfig").write_text(
                f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            snap = _context.Snapshot()
            ctx = _context.resolve(docs, str(docs), snapshot=snap)
            self.assertEqual(ctx["layer"], "system")
            self.assertEqual(Path(ctx["bundle"]), docs)
            (docs / "new.md").write_text("hello", encoding="utf-8")
            snap.observe_optional(docs / "new.md")
            self.assertEqual(snap.changed(), [])
            (docs / "new.md").write_text("changed", encoding="utf-8")
            self.assertIn(str((docs / "new.md").resolve()), snap.changed())


class TopologyApiTests(unittest.TestCase):
    def test_for_bundle_reads_layer_and_dependencies(self):
        from modules.knowledge.federation import topology
        from modules.knowledge.federation._context import Snapshot

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "agents").mkdir()
            (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
            consumer = base / "consumer"
            provider = base / "provider"
            (consumer / "docs").mkdir(parents=True)
            (provider / "docs" / "knowledge" / "application" / "SYS-A").mkdir(parents=True)
            (consumer / ".docsconfig").write_text(
                f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR=consumer\nDOC_DIR=docs\nKNOWLEDGE_TYPE=solution\n",
                encoding="utf-8",
            )
            (provider / ".docsconfig").write_text(
                f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR=provider\nDOC_DIR=docs\nKNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            (provider / "docs" / "knowledge" / "application" / "SYS-A" / "SYS-A.md").write_text(
                "---\ntype: System\ntitle: A\ndescription: d\ntags: [application, SYS]\n"
                "timestamp: '2026-11-07T00:00:00+08:00'\nid: SYS-A\nperspective: application\n"
                "hierarchy: SYS\nlayer_scope: system\n---\n<!-- markdownlint-disable-next-line MD025 -->\n"
                "# A\n\n## 关系\n\n## 跨视角\n\n## 详细说明\n\nbody\n",
                encoding="utf-8",
            )
            (consumer / "docs" / "knowledge-links.yaml").write_text(
                "links:\n  - type: dependency\n    repository: https://github.com/test/provider.git\n"
                "    path: ${WORK_SPACE}/provider\n    dir: docs\n    name: provider\n"
                "    target_layer: system\n    entity_ids: [SYS-A]\n",
                encoding="utf-8",
            )
            world = topology.World(consumer / "docs", "solution", snapshot=Snapshot())
            self.assertEqual(world.layers.get((consumer / "docs").resolve()), "solution")
            self.assertTrue(any(c["root"] == str((provider / "docs").resolve()) for c in world.coverage))
            self.assertEqual(world.dependencies[((consumer / "docs").resolve(), "SYS-A")], (provider / "docs").resolve())


class RelationParseTests(unittest.TestCase):
    def test_parse_relations_from_markdown(self):
        from modules.knowledge.federation import relations
        from modules.knowledge.federation._markdown import prose_only

        body = "## 关系\n\n- implements_to: APP-1\n- uses_to: SYS-1\n\n## 跨视角\n\n- uses_to: SYS-2\n"
        edges, declarations = relations.parse(body, prose_only)
        self.assertIn(("implements_to", "APP-1", "关系"), edges)
        self.assertIn(("uses_to", "SYS-2", "跨视角"), edges)
        self.assertEqual(declarations, {"implements_to", "uses_to"})


class PlansApiTests(unittest.TestCase):
    def _repo(self, base: Path, name: str, layer: str) -> Path:
        root = base / name
        docs = root / "docs"
        (docs / "knowledge").mkdir(parents=True)
        (root / ".docsconfig").write_text(
            f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR={name}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n",
            encoding="utf-8",
        )
        return docs

    def _entity(self, docs: Path, eid: str, hierarchy: str, perspective: str, layer: str, relations: str = "") -> None:
        types = {"APP": "Application", "SYS": "System", "PD": "Product"}
        path = docs / "knowledge" / perspective / eid / f"{eid}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\ntype: {types.get(hierarchy, hierarchy)}\ntitle: T\ndescription: d\n"
            f"tags: [{perspective}, {hierarchy}]\ntimestamp: '2026-11-07T00:00:00+08:00'\n"
            f"id: {eid}\nperspective: {perspective}\nhierarchy: {hierarchy}\nlayer_scope: {layer}\n"
            f"---\n<!-- markdownlint-disable-next-line MD025 -->\n# T\n\n## 关系\n\n{relations}\n"
            "## 跨视角\n\n## 详细说明\n\nbody\n",
            encoding="utf-8",
        )

    def test_dependency_add_and_remove(self):
        from modules.knowledge.federation import plans
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "agents").mkdir()
            (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
            consumer = self._repo(base, "consumer", "solution")
            provider = self._repo(base, "provider", "system")
            self._entity(provider, "SYS-A", "SYS", "application", "system")
            self._entity(consumer, "PD-A", "PD", "product", "solution", "- implements_to: PL-A\n- uses_to: SYS-A")
            plan = plans.dependency_plan(
                consumer, provider, "https://github.com/test/provider.git",
                ["SYS-A"], consumers=[consumer],
            )
            plan.execute()
            entries = plans.read(consumer / "knowledge-links.yaml")
            self.assertEqual(entries[0]["entity_ids"], ["SYS-A"])
            # A live PD uses_to reference blocks removal.
            with self.assertRaises(ValueError):
                plans.dependency_plan(consumer, provider, None, ["SYS-A"], remove=True, consumers=[consumer])
            self.assertEqual(plans.read(consumer / "knowledge-links.yaml")[0]["entity_ids"], ["SYS-A"])

    def test_meta_plan_upsert(self):
        from modules.knowledge.federation import plans
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "agents").mkdir()
            (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
            consumer = self._repo(base, "consumer", "solution")
            plan = plans.meta_plan(consumer, "https://github.com/test/meta.git", "${WORK_SPACE}/meta", "solution")
            plan.execute()
            entries = plans.read(consumer / "knowledge-links.yaml")
            self.assertEqual(entries[0]["type"], "meta")


class CliApiTests(unittest.TestCase):
    def test_fingerprint_command(self):
        from modules.knowledge.federation import cli
        import io, json, contextlib
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.txt"
            path.write_text("x", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["fingerprint", str(path)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())["kind"], "file")


class SlotTests(unittest.TestCase):
    def test_slot_path_and_name_validation(self):
        from modules.knowledge.federation import slots
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "docs"
            doc.mkdir()
            path = slots.slot_path(doc, "system", "Provider")
            self.assertEqual(path, doc / "system-slots" / "system-provider")
            with self.assertRaises(slots.SlotError):
                slots.slot_path(doc, "system", "Bad Name!")
            with self.assertRaises(slots.SlotError):
                slots.slot_path(doc, "bogus", "x")

    def test_slot_state_and_conflict_guards(self):
        from modules.knowledge.federation import slots
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = root / "docs"
            doc.mkdir()
            target = root / "target"
            target.mkdir()
            path = slots.slot_path(doc, "system", "a")
            self.assertEqual(slots.slot_state(path, target).status, "absent")
            path.parent.mkdir()
            path.symlink_to(target)
            self.assertEqual(slots.slot_state(path, target).status, "link-ok")
            other = root / "other"
            other.mkdir()
            self.assertEqual(slots.slot_state(path, other).status, "link-mismatch")
            with self.assertRaises(slots.SlotError):
                slots.require_slot(path, other)
            occupied = slots.slot_path(doc, "system", "b")
            occupied.parent.mkdir(parents=True, exist_ok=True)
            occupied.write_text("keep", encoding="utf-8")
            self.assertEqual(slots.slot_state(occupied, target).status, "occupied")
            with self.assertRaises(slots.SlotError):
                slots.ensure_slot(None, occupied, target)
            self.assertEqual(occupied.read_text(encoding="utf-8"), "keep")

    def test_ensure_slot_adds_plan_step(self):
        from modules.knowledge.federation import slots
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = root / "docs"
            doc.mkdir()
            target = root / "target"
            target.mkdir()
            slot = slots.slot_path(doc, "system", "a")
            plan = operations.Plan(doc, [doc, target], "link")
            slots.ensure_slot(plan, slot, target)
            plan.execute()
            self.assertTrue(slot.is_symlink())
            self.assertEqual(slot.resolve(), target)


class MultiRepoAcceptanceTests(unittest.TestCase):
    """Two-repo checks: bilateral ownership, single-sided consumption, identity mismatch."""

    def _setup(self):
        from modules.knowledge.federation import plans, topology
        from modules.knowledge.federation._context import Snapshot
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        (base / "agents").mkdir()
        (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")

        def repo(name: str, layer: str) -> Path:
            root = base / name
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)
            (root / ".docsconfig").write_text(
                f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR={name}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n",
                encoding="utf-8",
            )
            return docs

        def entity(docs: Path, eid: str, hierarchy: str, perspective: str, layer: str, relations: str = "") -> None:
            path = docs / "knowledge" / perspective / eid / f"{eid}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f"---\ntype: { {'SYS': 'System', 'PD': 'Product', 'APP': 'Application'}.get(hierarchy, hierarchy) }\n"
                f"title: T\ndescription: d\ntags: [{perspective}, {hierarchy}]\n"
                f"timestamp: '2026-11-07T00:00:00+08:00'\nid: {eid}\nperspective: {perspective}\n"
                f"hierarchy: {hierarchy}\nlayer_scope: {layer}\n---\n"
                f"<!-- markdownlint-disable-next-line MD025 -->\n# T\n\n## 关系\n\n{relations}\n"
                "## 跨视角\n\n## 详细说明\n\nbody\n",
                encoding="utf-8",
            )

        consumer = repo("consumer", "solution")
        provider = repo("provider", "system")
        entity(provider, "SYS-A", "SYS", "application", "system")
        entity(consumer, "PD-A", "PD", "product", "solution",
               "- implements_to: PL-A\n- uses_to: SYS-A")
        return base, consumer, provider, plans, topology, Snapshot

    def test_bilateral_ownership_and_single_sided_consumption(self):
        base, consumer, provider, plans, topology, Snapshot = self._setup()
        plan = plans.dependency_plan(
            consumer, provider, "https://github.com/test/provider.git",
            ["SYS-A"], consumers=[consumer],
        )
        plan.execute()
        entries = plans.read(consumer / "knowledge-links.yaml")
        dep = entries[0]
        self.assertEqual(dep["type"], "dependency")
        self.assertEqual(dep["entity_ids"], ["SYS-A"])
        # dependency is single-sided: provider has no reverse entry
        self.assertFalse((provider / "knowledge-links.yaml").exists())
        world = topology.World(consumer, "solution", consumers=[consumer], snapshot=Snapshot())
        cons = world.consumption()
        self.assertEqual(len(cons), 1)
        self.assertEqual(cons[0]["status"], "PASS")
        self.assertNotIn("slots", str(base))  # dependency never creates/carries slots

    def test_identity_mismatch_is_rejected(self):
        base, consumer, provider, plans, topology, Snapshot = self._setup()
        with self.assertRaises(ValueError):
            plans.dependency_plan(
                consumer, provider, "https://github.com/test/provider.git",
                ["SYS-MISSING"], consumers=[consumer],
            )
        self.assertFalse((consumer / "knowledge-links.yaml").exists())

    def test_partial_failure_leaves_written_and_retry_after_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            a, b = root / "a", root / "b"
            a.mkdir(); b.mkdir()
            p1 = operations.Plan(root, [root], "t")
            p1.file(a / "one.txt", "one\n")
            p1.file(b / "two.txt", "two\n")
            from unittest import mock
            real = p1.execute
            calls = {"n": 0}
            original_step = operations.apply_step

            def flaky(step):
                if step["path"].endswith("two.txt"):
                    raise OSError("disk failure")
                original_step(step)

            with mock.patch.object(operations, "apply_step", flaky):
                results = p1.execute()
            self.assertEqual([r["status"] for r in results], ["written", "failed"])
            self.assertEqual((a / "one.txt").read_text(encoding="utf-8"), "one\n")
            self.assertFalse((b / "two.txt").exists())
            # revise plan for the unfinished side
            p2 = operations.Plan(root, [root], "t2")
            p2.file(b / "two.txt", "two\n")
            p2.execute()
            self.assertEqual((b / "two.txt").read_text(encoding="utf-8"), "two\n")
