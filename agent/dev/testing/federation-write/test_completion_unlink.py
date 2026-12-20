import subprocess
import unittest
from entry_fixture import ENTRY, EntrypointFixture


class CompletionUnlinkTests(EntrypointFixture, unittest.TestCase):
    def test_unlink_blocks_live_consumer_and_evidence(self):
        from fixtures import entity
        r = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(r.returncode, 0, r.stderr)
        pd = self.source / 'knowledge/product/PD-A.md'
        pd.parent.mkdir(parents=True)
        pd.write_text(entity('PD-A', 'PD', 'product', 'solution', '- implements_to: PL-A', '- uses_to: SYS-A'))
        before = (self.source / 'knowledge-links.yaml').read_bytes()
        r = self.run_link('--unlink', '--target', str(self.target.parent))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('有效', r.stderr)
        self.assertEqual((self.source / 'knowledge-links.yaml').read_bytes(), before)

    def test_reparent_requires_revised_plan_after_old_owner_cleanup(self):
        first = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(first.returncode, 0, first.stderr)
        new = self.repo('new-parent', 'solution')
        subprocess.run(['git', 'init', '-q', str(new.parent)], check=True)
        subprocess.run(['git', '-C', str(new.parent), 'remote', 'add', 'origin', 'https://github.com/test/new.git'], check=True)

        def from_new(*args):
            return subprocess.run(['/opt/homebrew/bin/bash', str(ENTRY), *args], cwd=new.parent, text=True, capture_output=True)

        moved = from_new('--link', '--target', str(self.target.parent))
        self.assertNotEqual(moved.returncode, 0)
        self.assertIn('未闭环', moved.stdout + moved.stderr)
        self.assertFalse((new / 'governance' / 'operations').exists())
        cleaned = self.run_link('--unlink', '--target', str(self.target.parent))
        self.assertEqual(cleaned.returncode, 0, cleaned.stderr)
        finished = from_new('--link', '--target', str(self.target.parent))
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse((new / 'governance' / 'operations').exists())
