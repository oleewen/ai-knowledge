"""Configuration and layer resolution tests for okf-index."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import ConfigError, IndexConfig, resolve_config  # noqa: E402


def _write_config(repo: Path, lines: list[str]) -> Path:
    config_path = repo / ".docsconfig"
    config_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return config_path


def _base_config(repo: Path, knowledge_type: str = "application", doc_dir: str = "application") -> list[str]:
    return [
        "AGENT_ROOT=/tmp/okf-index-agents",
        "AGENT_DIR=.agents",
        "REPO_DIR=%s" % repo.name,
        "DOC_DIR=%s" % doc_dir,
        "KNOWLEDGE_TYPE=%s" % knowledge_type,
    ]


class ConfigResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()

    def test_missing_docsconfig_raises(self) -> None:
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_missing_required_keys_raise(self) -> None:
        # AGENT_DIR is missing.
        _write_config(self.repo, [
            "AGENT_ROOT=/tmp/okf-index-agents",
            "REPO_DIR=%s" % self.repo.name,
            "DOC_DIR=application",
            "KNOWLEDGE_TYPE=application",
        ])
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_meta_infers_layer_from_knowledge_without_layer(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "meta", "company"))
        cfg = resolve_config(self.repo, knowledge="company/company")
        self.assertEqual(cfg.knowledge_type, "meta")
        self.assertEqual(cfg.layer, "company")
        cfg = resolve_config(self.repo, knowledge="application")
        self.assertEqual(cfg.layer, "application")

    def test_default_knowledge_root_is_doc_dir_knowledge(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "docs"))
        cfg = resolve_config(self.repo)
        self.assertEqual(cfg.doc_root, (self.repo / "docs").resolve())
        self.assertEqual(cfg.knowledge_root, (self.repo / "docs" / "knowledge").resolve())
        self.assertEqual(cfg.index_dir, (self.repo / "docs" / ".knowledge-index").resolve())

    def test_installed_target_defaults_layer(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "system", "system"))
        cfg = resolve_config(self.repo)
        self.assertIsInstance(cfg, IndexConfig)
        self.assertEqual(cfg.knowledge_type, "system")
        self.assertEqual(cfg.layer, "system")
        self.assertEqual(cfg.doc_root, (self.repo / "system").resolve())
        self.assertEqual(cfg.knowledge_root, (self.repo / "system" / "knowledge").resolve())

    def test_meta_sublayer_resolves_without_layer(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "meta", "company"))
        cfg = resolve_config(self.repo, knowledge="application")
        self.assertEqual(cfg.knowledge_type, "meta")
        self.assertEqual(cfg.layer, "application")
        self.assertEqual(cfg.knowledge_root, (self.repo / "application").resolve())

    def test_nonmeta_layer_conflict_raises(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "application"))
        with self.assertRaises(ConfigError):
            resolve_config(self.repo, layer="system")

    def test_nonlayer_meta_knowledge_raises(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "meta", "company"))
        with self.assertRaises(ConfigError):
            resolve_config(self.repo, knowledge="docs/archive")

    def test_doc_dir_escape_raises(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "../outside"))
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_doc_dir_absolute_raises(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "/absolute"))
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_agent_dir_absolute_raises(self) -> None:
        _write_config(self.repo, [
            "AGENT_ROOT=/tmp/okf-index-agents",
            "AGENT_DIR=/absolute",
            "REPO_DIR=%s" % self.repo.name,
            "DOC_DIR=application",
            "KNOWLEDGE_TYPE=application",
        ])
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_agent_dir_parent_raises(self) -> None:
        _write_config(self.repo, [
            "AGENT_ROOT=/tmp/okf-index-agents",
            "AGENT_DIR=..",
            "REPO_DIR=%s" % self.repo.name,
            "DOC_DIR=application",
            "KNOWLEDGE_TYPE=application",
        ])
        with self.assertRaises(ConfigError):
            resolve_config(self.repo)

    def test_index_config_fields(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "application"))
        cfg = resolve_config(self.repo)
        self.assertEqual(cfg.repo, self.repo.resolve())
        self.assertEqual(cfg.agent_tree, (Path("/tmp/okf-index-agents") / ".agents").resolve())
        self.assertEqual(cfg.config_path, (self.repo / ".docsconfig").resolve())
        self.assertEqual(cfg.knowledge_root, (self.repo / "application" / "knowledge").resolve())
        self.assertEqual(cfg.index_dir, (self.repo / "application" / ".knowledge-index").resolve())
        self.assertEqual(cfg.index_db, cfg.index_dir / "knowledge.sqlite3")

    def test_index_dir_hidden_and_not_created(self) -> None:
        _write_config(self.repo, _base_config(self.repo, "application", "application"))
        cfg = resolve_config(self.repo)
        self.assertEqual(cfg.index_dir.name, ".knowledge-index")
        # index_dir is inside doc_root, not a sibling scan target.
        self.assertIn(cfg.doc_root, cfg.index_dir.parents)
        # config resolution must not create the index directory.
        self.assertFalse(cfg.index_dir.exists())


if __name__ == "__main__":
    unittest.main()
