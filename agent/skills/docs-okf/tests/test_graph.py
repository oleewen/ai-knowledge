"""Entity graph, federation and traversal tests for okf-index."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import IndexConfig  # noqa: E402
from okf_index.db import build_index  # noqa: E402
from okf_index.graph import (  # noqa: E402
    EntityRow,
    RelationRow,
    build_graph,
    find_path,
    load_world,
    neighbors,
)
from okf_index.scan import Document, scan_documents  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
AGENT_TREE = ROOT / "agent"

TYPE_BY_HIERARCHY = {
    "API": "API Endpoint",
    "APP": "Application",
    "FT": "Feature",
    "MS": "Microservice",
    "SYS": "System",
    "UC": "Use Case",
}


def _entity_text(
    eid: str,
    hierarchy: str,
    perspective: str,
    layer: str,
    *,
    relations: str = "",
    cross: str = "",
    details: str = "Test entity.",
) -> str:
    return (
        "---\n"
        "type: %s\n"
        "title: Example\n"
        "description: Test entity\n"
        "tags: [%s, %s]\n"
        'timestamp: "2026-11-07T00:00:00+08:00"\n'
        "id: %s\n"
        "perspective: %s\n"
        "hierarchy: %s\n"
        "layer_scope: %s\n"
        "---\n"
        "<!-- markdownlint-disable-next-line MD025 -->\n"
        "# Example\n\n"
        "## 关系\n"
        "%s\n"
        "## 跨视角\n"
        "%s\n"
        "## 详细说明\n"
        "%s\n"
        % (
            TYPE_BY_HIERARCHY[hierarchy],
            perspective,
            hierarchy,
            eid,
            perspective,
            hierarchy,
            layer,
            relations.rstrip(),
            cross.rstrip(),
            details.rstrip(),
        )
    )


def _dummy_document() -> Document:
    raw = "# README\n"
    return Document(
        path="README.md",
        layer="application",
        kind="nonconcept",
        type=None,
        title=None,
        description=None,
        tags=[],
        body=raw,
        raw=raw,
        content_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        mtime_ns=1,
        is_concept=False,
        is_entity=False,
    )


class GraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="okf-index-graph-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        (self.base / "agents").mkdir()
        (self.base / "agents/configs").write_text(
            "WORK_SPACE=%s\n" % self.base,
            encoding="utf-8",
        )
        self.repo = self.base / "app-repo"
        self.doc_root = self.repo / "docs"
        self.doc_root.mkdir(parents=True)
        self._write_config(self.repo, "app-repo", "docs", "application")
        self.config = IndexConfig(
            repo=self.repo,
            doc_root=self.doc_root,
            knowledge_root=self.doc_root / "knowledge",
            layer="application",
            knowledge_type="application",
            agent_tree=AGENT_TREE,
            index_dir=self.doc_root / ".knowledge-index",
            index_db=self.doc_root / ".knowledge-index/knowledge.sqlite3",
            config_path=self.repo / ".docsconfig",
        )
        (self.doc_root / "README.md").write_text("# README\n", encoding="utf-8")

    def _write_config(self, repo: Path, name: str, doc_dir: str, layer: str) -> None:
        repo.mkdir(parents=True, exist_ok=True)
        (repo / ".docsconfig").write_text(
            "AGENT_ROOT=%s\n"
            "AGENT_DIR=agents\n"
            "REPO_DIR=%s\n"
            "DOC_DIR=%s\n"
            "KNOWLEDGE_TYPE=%s\n"
            % (self.base, name, doc_dir, layer),
            encoding="utf-8",
        )

    def _repo(self, name: str, layer: str, doc_dir: str = "docs") -> Path:
        repo = self.base / name
        self._write_config(repo, name, doc_dir, layer)
        root = repo / doc_dir
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _put(
        self,
        root: Path,
        eid: str,
        hierarchy: str,
        perspective: str,
        layer: str,
        *,
        path_parent: str | None = None,
        relations: str = "",
        cross: str = "",
        details: str = "Test entity.",
    ) -> Path:
        parent = root / "knowledge" / perspective
        if path_parent:
            parent = parent / path_parent
        path = parent / (eid + ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            _entity_text(
                eid,
                hierarchy,
                perspective,
                layer,
                relations=relations,
                cross=cross,
                details=details,
            ),
            encoding="utf-8",
        )
        return path

    def _link(
        self,
        entry_type: str,
        name: str,
        *,
        target_layer: str | None = None,
        entity_ids: list[str] | None = None,
    ) -> str:
        lines = [
            "  - type: %s" % entry_type,
            "    repository: https://example.test/%s.git" % name,
            '    path: "${WORK_SPACE}/%s"' % name,
            "    dir: docs",
            "    name: %s" % name,
        ]
        if target_layer:
            lines.append("    target_layer: %s" % target_layer)
        if entity_ids:
            lines.append("    entity_ids: [%s]" % ", ".join(entity_ids))
        return "\n".join(lines) + "\n"

    def _register(self, *entries: str) -> None:
        (self.doc_root / "knowledge-links.yaml").write_text(
            "links:\n" + "".join(entries), encoding="utf-8"
        )

    def _config_for(self, repo: Path, doc_root: Path, layer: str) -> IndexConfig:
        return IndexConfig(
            repo=repo,
            doc_root=doc_root,
            knowledge_root=doc_root / "knowledge",
            layer=layer,
            knowledge_type=layer,
            agent_tree=AGENT_TREE,
            index_dir=doc_root / ".knowledge-index",
            index_db=doc_root / ".knowledge-index/knowledge.sqlite3",
            config_path=repo / ".docsconfig",
        )

    def _api_fixture(self):
        api_path = "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"
        self._put(
            self.doc_root,
            "API-EXAMPLE",
            "API",
            "application",
            "application",
            path_parent="MS-EXAMPLE",
            relations=(
                "- implements_to: MS-EXAMPLE\n"
                "- supports_to: FT-EXAMPLE"
            ),
            cross="- maps_to: UC-EXAMPLE",
            details="Ordinary link [ARCH-NOISE](./ARCH-NOISE.md).",
        )
        chapter = self.doc_root / "knowledge/application/chapters/chapter.md"
        chapter.parent.mkdir(parents=True, exist_ok=True)
        chapter.write_text(
            "---\n"
            "type: Architecture Chapter\n"
            "title: Chapter\n"
            "description: Narrative chapter.\n"
            "tags: [application, Chapter]\n"
            'timestamp: "2026-11-07T00:00:00+08:00"\n'
            "id: CHAP-EXAMPLE\n"
            "perspective: application\n"
            "hierarchy: CHAP\n"
            "layer_scope: application\n"
            "---\n"
            "# Chapter\n\n"
            "## 关系\n"
            "- implements_to: API-NOISE\n"
            "## 跨视角\n"
            "- maps_to: UC-NOISE\n"
            "## 详细说明\n"
            "- chapter text\n",
            encoding="utf-8",
        )
        overview = self.doc_root / "knowledge/application/overview/OVR-EXAMPLE.md"
        overview.parent.mkdir(parents=True, exist_ok=True)
        overview.write_text(
            "---\n"
            "type: Overview\n"
            "title: Overview\n"
            "description: Narrative overview.\n"
            "tags: [application, OVR]\n"
            'timestamp: "2026-11-07T00:00:00+08:00"\n'
            "id: OVR-EXAMPLE\n"
            "perspective: application\n"
            "hierarchy: OVR\n"
            "layer_scope: application\n"
            "---\n"
            "# Overview\n\n"
            "## 关系\n"
            "- implements_to: API-OVERVIEW-NOISE\n"
            "## 跨视角\n"
            "## 详细说明\n"
            "- overview text\n",
            encoding="utf-8",
        )
        documents = scan_documents(self.config)
        world = load_world(self.config)
        return api_path, build_graph(self.config, documents, world)

    def _persist(self, entities: list[EntityRow], relations: list[RelationRow]) -> None:
        build_index(self.config, [_dummy_document()])
        con = sqlite3.connect(str(self.config.index_db))
        try:
            con.execute("DELETE FROM entities")
            con.execute("DELETE FROM relations")
            con.execute("DELETE FROM federation")
            entity_columns = (
                "node_key", "id", "id", "path", "layer", "type",
                "perspective", "hierarchy", "layer_scope", "identity_status",
            )
            for row in entities:
                con.execute(
                    "INSERT INTO entities(%s) VALUES (%s)"
                    % (", ".join(entity_columns), ",".join("?" for _ in entity_columns)),
                    tuple(getattr(row, column) for column in entity_columns),
                )
            relation_columns = (
                "source_key", "verb", "target_key", "target_id", "section", "status", "origin",
            )
            for row in relations:
                con.execute(
                    "INSERT INTO relations(%s) VALUES (%s)"
                    % (", ".join(relation_columns), ",".join("?" for _ in relation_columns)),
                    tuple(getattr(row, column) for column in relation_columns),
                )
            con.commit()
        finally:
            con.close()

    def _direction_fixture(self) -> None:
        entities = [
            EntityRow("application:A", "API-A", "API-A", "a.md", "application", "API Endpoint", "application", "API", "application", "PASS"),
            EntityRow("application:B", "API-B", "API-B", "b.md", "application", "API Endpoint", "application", "API", "application", "PASS"),
            EntityRow("application:C", "API-C", "API-C", "c.md", "application", "API Endpoint", "application", "API", "application", "PASS"),
        ]
        relations = [
            RelationRow("application:A", "implements_to", "application:B", "API-B", "关系", "PASS", "explicit"),
            RelationRow("application:B", "map_to", "application:A", "API-A", "关系", "PASS", "explicit"),
            RelationRow("application:C", "supports_to", "application:A", "API-A", "跨视角", "PASS", "explicit"),
        ]
        self._persist(entities, relations)

    def test_api_example_is_visible_when_identity_unverified(self) -> None:
        api_path, graph = self._api_fixture()

        row = next(item for item in graph.entities if item.id == "API-EXAMPLE")

        self.assertEqual(row.node_key, "application:" + api_path)
        self.assertEqual(row.id, "API-EXAMPLE")
        self.assertEqual(row.identity_status, "UNVERIFIED")

    def test_api_example_explicit_relations_survive_unreadable_targets(self) -> None:
        api_path, graph = self._api_fixture()
        source_key = "application:" + api_path
        relations = [item for item in graph.relations if item.source_key == source_key]

        self.assertEqual(
            {(item.verb, item.target_id) for item in relations},
            {
                ("implements_to", "MS-EXAMPLE"),
                ("supports_to", "FT-EXAMPLE"),
                ("maps_to", "UC-EXAMPLE"),
            },
        )
        self.assertTrue(all(item.status == "UNVERIFIED" for item in relations))
        placeholders = {
            item.id: item for item in graph.entities
            if item.node_key.startswith("external:application:")
        }
        for target in ("MS-EXAMPLE", "FT-EXAMPLE", "UC-EXAMPLE"):
            self.assertIn(target, placeholders)
            self.assertEqual(placeholders[target].identity_status, "UNVERIFIED")

    def test_chapter_and_ordinary_links_do_not_enter_entity_relations(self) -> None:
        _api_path, graph = self._api_fixture()
        target_ids = {item.target_id for item in graph.relations}

        self.assertNotIn("ARCH-NOISE", target_ids)
        self.assertNotIn("API-NOISE", target_ids)
        self.assertNotIn("API-OVERVIEW-NOISE", target_ids)
        self.assertNotIn("UC-NOISE", target_ids)
        self.assertEqual(target_ids, {"MS-EXAMPLE", "FT-EXAMPLE", "UC-EXAMPLE"})
        self.assertFalse(
            any(item.id in {"CHAP-EXAMPLE", "OVR-EXAMPLE"} and item.path for item in graph.entities)
        )

    def test_non_nine_field_target_stays_an_external_placeholder(self) -> None:
        self._put(
            self.doc_root,
            "API-EXAMPLE",
            "API",
            "application",
            "application",
            path_parent="MS-EXAMPLE",
            cross="- uses_to: SVC-EXAMPLE",
        )
        incomplete = self.doc_root / "knowledge/application/SVC-EXAMPLE.md"
        incomplete.write_text(
            "---\n"
            "type: Service\n"
            "title: Incomplete\n"
            "description: Missing layer_scope.\n"
            "tags: [application, SVC]\n"
            'timestamp: "2026-11-07T00:00:00+08:00"\n'
            "id: SVC-EXAMPLE\n"
            "perspective: application\n"
            "hierarchy: SVC\n"
            "---\n"
            "# Incomplete\n",
            encoding="utf-8",
        )
        graph = build_graph(self.config, scan_documents(self.config), load_world(self.config))

        self.assertFalse(any(item.id == "SVC-EXAMPLE" and item.path for item in graph.entities))
        placeholder = next(item for item in graph.entities if item.node_key == "external:application:SVC-EXAMPLE")
        self.assertEqual(placeholder.identity_status, "UNVERIFIED")

    def test_depth_is_limited_to_three(self) -> None:
        self._direction_fixture()
        for depth in (0, 4):
            with self.subTest(depth=depth):
                with self.assertRaises(ValueError):
                    neighbors(self.config, "API-B", depth=depth)

    def test_neighbors_are_cycle_safe(self) -> None:
        self._direction_fixture()

        result = neighbors(self.config, "API-B", depth=3, direction="both")

        self.assertEqual({node.id for node in result.nodes}, {"API-A", "API-B", "API-C"})
        self.assertEqual(len(result.edges), 3)

    def test_neighbors_direction_filters(self) -> None:
        self._direction_fixture()

        outgoing = neighbors(self.config, "API-B", direction="out")
        incoming = neighbors(self.config, "API-B", direction="in")
        both = neighbors(self.config, "API-B", direction="both")

        self.assertEqual(
            {(edge.source_key, edge.target_key) for edge in outgoing.edges},
            {("application:B", "application:A")},
        )
        self.assertEqual(
            {(edge.source_key, edge.target_key) for edge in incoming.edges},
            {("application:A", "application:B")},
        )
        self.assertEqual(
            {(edge.source_key, edge.target_key) for edge in both.edges},
            {
                ("application:B", "application:A"),
                ("application:A", "application:B"),
            },
        )

    def test_find_path_returns_nodes_and_edges(self) -> None:
        self._direction_fixture()

        result = find_path(self.config, "API-A", "API-B", max_depth=1)

        self.assertTrue(result.found)
        self.assertEqual([node.id for node in result.nodes], ["API-A", "API-B"])
        self.assertEqual([(edge.source_key, edge.target_key) for edge in result.edges], [("application:A", "application:B")])

    def test_readable_parent_is_loaded_and_recorded(self) -> None:
        provider = self._repo("provider", "system")
        self._put(provider, "SYS-ROOT", "SYS", "application", "system")
        self._register(self._link("parent", "provider"))
        documents = scan_documents(self.config)

        world = load_world(self.config)
        graph = build_graph(self.config, documents, world)
        row = next(item for item in graph.federation if item.entry_type == "parent")

        self.assertIn(provider.resolve(), world.readable)
        self.assertEqual(row.target_layer, "system")
        self.assertEqual(row.status, "PASS")

    def test_unreadable_parent_is_preserved_as_unverified(self) -> None:
        self._register(self._link("parent", "offline-parent"))
        documents = scan_documents(self.config)

        world = load_world(self.config)
        graph = build_graph(self.config, documents, world)
        row = next(item for item in graph.federation if item.entry_type == "parent")
        offline = (self.base / "offline-parent/docs").resolve()

        self.assertEqual(row.status, "UNVERIFIED")
        self.assertTrue(any(str(offline) in warning for warning in graph.warnings))
        self.assertTrue(
            any(item["root"] == str(offline) and item["status"] == "UNVERIFIED" for item in world.coverage)
        )

    def test_load_world_does_not_require_caller_to_select_bash5(self) -> None:
        self._register(self._link("parent", "offline-parent"))
        old_validation = os.environ.pop("KNOWLEDGE_VALIDATION_BASH", None)
        old_bash = os.environ.pop("BASH", None)
        try:
            world = load_world(self.config)
        finally:
            if old_validation is not None:
                os.environ["KNOWLEDGE_VALIDATION_BASH"] = old_validation
            if old_bash is not None:
                os.environ["BASH"] = old_bash

        current = self.doc_root.resolve()
        self.assertIn(current, world.readable)
        self.assertTrue(any(item["root"] == str(current) and item["status"] == "PASS" for item in world.coverage))

    def test_readable_dependency_is_loaded_and_recorded(self) -> None:
        provider = self._repo("provider-system", "system")
        self._put(provider, "FT-ROOT", "FT", "product", "system")
        self._register(
            self._link(
                "dependency",
                "provider-system",
                target_layer="system",
                entity_ids=["FT-ROOT"],
            )
        )
        documents = scan_documents(self.config)

        world = load_world(self.config)
        graph = build_graph(self.config, documents, world)
        row = next(item for item in graph.federation if item.entry_type == "dependency")

        self.assertIn(provider.resolve(), world.readable)
        self.assertIn("FT-ROOT", {item["id"] for item in world.records})
        self.assertEqual(row.target_id, "FT-ROOT")
        self.assertEqual(row.status, "PASS")

    def test_dependency_identity_failure_is_not_rewritten_as_pass(self) -> None:
        provider = self._repo("provider-identity-fail", "system")
        self._put(provider, "MS-NOOWNER", "MS", "application", "system")
        self._register(
            self._link(
                "dependency",
                "provider-identity-fail",
                target_layer="system",
                entity_ids=["MS-NOOWNER"],
            )
        )

        graph = build_graph(self.config, scan_documents(self.config), load_world(self.config))
        row = next(item for item in graph.federation if item.entry_type == "dependency")

        self.assertEqual(row.status, "FAIL")

    def test_dependency_duplicate_identity_is_not_rewritten_as_pass(self) -> None:
        provider = self._repo("provider-identity-dup", "system")
        self._put(provider, "MS-DUP", "MS", "application", "system", path_parent="APP-A")
        self._put(provider, "MS-DUP", "MS", "application", "system", path_parent="APP-B")
        self._register(
            self._link(
                "dependency",
                "provider-identity-dup",
                target_layer="system",
                entity_ids=["MS-DUP"],
            )
        )

        graph = build_graph(self.config, scan_documents(self.config), load_world(self.config))
        row = next(item for item in graph.federation if item.entry_type == "dependency")

        self.assertEqual(row.status, "AMBIGUOUS")

    def test_child_is_not_read_by_default(self) -> None:
        current = self._repo("system-current", "system")
        current_repo = current.parent
        self._put(current, "SYS-CURRENT", "SYS", "application", "system")
        child = self._repo("child-app", "application")
        self._put(child, "API-CHILD", "API", "application", "application")
        (current / "knowledge-links.yaml").write_text(
            "links:\n" + self._link("child", "child-app"),
            encoding="utf-8",
        )
        config = self._config_for(current_repo, current, "system")
        documents = scan_documents(config)

        world = load_world(config)
        graph = build_graph(config, documents, world)
        row = next(item for item in graph.federation if item.entry_type == "child")

        self.assertNotIn(child.resolve(), world.readable)
        self.assertNotIn(str(child.resolve()), {item["root"] for item in world.coverage})
        self.assertEqual(row.status, "UNVERIFIED")

    def test_child_is_not_read_when_type_is_later_field(self) -> None:
        current = self._repo("system-current-later-type", "system")
        current_repo = current.parent
        self._put(current, "SYS-CURRENT", "SYS", "application", "system")
        child = self._repo("child-app-later-type", "application")
        self._put(child, "API-CHILD", "API", "application", "application")
        (current / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - name: child-app-later-type\n"
            "    repository: https://example.test/child-app-later-type.git\n"
            '    path: "${WORK_SPACE}/child-app-later-type"\n'
            "    dir: docs\n"
            "    type: child\n",
            encoding="utf-8",
        )
        config = self._config_for(current_repo, current, "system")

        world = load_world(config)
        graph = build_graph(config, scan_documents(config), world)
        row = next(item for item in graph.federation if item.entry_type == "child")

        self.assertNotIn(child.resolve(), world.readable)
        self.assertNotIn(str(child.resolve()), {item["root"] for item in world.coverage})
        self.assertEqual(row.status, "UNVERIFIED")

    def test_child_is_not_read_when_type_is_quoted(self) -> None:
        current = self._repo("system-current-quoted-type", "system")
        current_repo = current.parent
        self._put(current, "SYS-CURRENT", "SYS", "application", "system")
        child = self._repo("child-app-quoted-type", "application")
        self._put(child, "API-CHILD", "API", "application", "application")
        (current / "knowledge-links.yaml").write_text(
            "links:\n"
            '  - type: "child"\n'
            "    repository: https://example.test/child-app-quoted-type.git\n"
            '    path: "${WORK_SPACE}/child-app-quoted-type"\n'
            "    dir: docs\n"
            "    name: child-app-quoted-type\n",
            encoding="utf-8",
        )
        config = self._config_for(current_repo, current, "system")

        world = load_world(config)
        graph = build_graph(config, scan_documents(config), world)
        row = next(item for item in graph.federation if item.entry_type == "child")

        self.assertNotIn(child.resolve(), world.readable)
        self.assertNotIn(str(child.resolve()), {item["root"] for item in world.coverage})
        self.assertEqual(row.status, "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
