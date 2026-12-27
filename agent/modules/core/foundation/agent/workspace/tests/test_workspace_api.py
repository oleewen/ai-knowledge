import tempfile
import unittest
from pathlib import Path
from modules.core.foundation.agent import workspace as api


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_roots(self):
        repo = self.root / "repo"
        repo.mkdir()
        (repo / "docs").mkdir()
        (repo / ".docsconfig").write_text("REPO_DIR=repo\nDOC_DIR=docs\n")
        ctx = api.discover(self.root, "repo", runtime="run")
        self.assertEqual(ctx.docs, repo / "docs")
        self.assertFalse(ctx.runtime.exists())
        (repo / "other").symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "PATH_ESCAPE"):
            api.discover(self.root, "repo", docs="other")
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS"):
            api.discover(self.root, "repo", docs=["docs", "other"])

    def test_install_layout(self):
        with self.assertRaisesRegex(ValueError, "RUNTIME_NOT_FOUND"):
            api.runtime_scripts(self.root)
        legacy = self.root / "scripts"
        legacy.mkdir()
        (legacy / "docs-core.sh").touch()
        with self.assertRaisesRegex(ValueError, "RUNTIME_NOT_FOUND"):
            api.runtime_scripts(self.root)
        path = self.root / "modules/core/foundation/scripts/lib"
        path.mkdir(parents=True)
        (path / "docs-core.sh").touch()
        self.assertEqual(api.runtime_scripts(self.root), path)
