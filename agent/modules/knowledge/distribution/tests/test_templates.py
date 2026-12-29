"""Published layers consumed outside the source repository."""
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from modules.knowledge.distribution import installation as install, publishing
from modules.knowledge.distribution.publishing import library_approval_digest as digest
from test_protection import git


class Production(unittest.TestCase):
    def test_four_standalone_libraries_and_structure_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp).resolve()
            source = parent / "source"
            repo = Path(__file__).resolve().parents[5]
            for layer in publishing.LAYERS:
                shutil.copytree(repo / layer, source / layer, symlinks=True)
            schema = Path("agent/modules/knowledge/ontology/model/schemas/definitions.json")
            (source / schema).parent.mkdir(parents=True)
            shutil.copyfile(repo / schema, source / schema)
            (source / "enterprise/unknown").symlink_to("README.md")
            git(source, "init", "-q")
            git(source, "add", ".")
            git(source, "commit", "-qm", "fixture")
            opts = dict(version="2026.1229.1", source=source)
            plan = publishing.preview_publish_library(source, **opts)
            publishing.publish_library(source, **opts, approve=digest(plan))
            for layer in publishing.LAYERS:
                target = parent / layer
                args = dict(source=source, layer=layer, identity=layer, path_config=dict(
                    doc_dir="docs", repo_dir=layer, agent_dir=".agents", agent_root=str(parent)))
                plan = install.preview_initialize_library(target, **args)
                install.initialize_library(target, **args, approve=digest(plan))
                docs = target / "docs"
                expected = {"DESIGN.md", "README.md", "INDEX-GUIDE.md", "TODO-LIST.md",
                            "knowledge-links.yaml", "knowledge/README.md"}
                expected.update(f"knowledge/{view}/README.md" for view in
                                ("application", "business", "product", "technical", "data"))
                self.assertEqual({str(p.relative_to(docs)) for p in docs.rglob("*") if p.is_file()}, expected)
                self.assertFalse(any(p.is_symlink() for p in docs.rglob("*")))
                self.assertEqual((docs / "knowledge-links.yaml").read_text(), "links: []\n")
                seen, queue = set(), [docs / "README.md"]
                while queue:
                    path = queue.pop()
                    if path in seen:
                        continue
                    seen.add(path)
                    body = path.read_text()
                    self.assertNotIn("EXAMPLE", body)
                    for link in re.findall(r"\]\(([^)]+)\)", body):
                        queue.append((path.parent / link).resolve())
                self.assertEqual(seen, {docs / name for name in expected})
                path = docs / "knowledge/product/README.md"
                saved = path.read_bytes()
                path.rename(docs / "custom.md")
                reset = install.preview_reset_library(target, level="structure")
                self.assertEqual(reset["impact"], ["docs/knowledge/product/README.md"])
                install.reset_library(target, level="structure", approve=digest(reset))
                self.assertEqual(path.read_bytes(), saved)
