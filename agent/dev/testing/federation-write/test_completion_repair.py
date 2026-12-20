import unittest
from entry_fixture import EntrypointFixture


class CompletionRepairTests(EntrypointFixture, unittest.TestCase):
    def test_selected_repair_ignores_unrelated_invalid_child(self):
        m = self.module()
        r = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(r.returncode, 0, r.stderr)
        f = self.source / 'knowledge-links.yaml'
        entries = m.read(f)
        entries.append({'type': 'child', 'repository': 'https://example.com/offline.git', 'path': '${WORK_SPACE}/../../escape', 'dir': 'docs', 'name': 'offline', 'label': 'offline'})
        f.write_text(m.render(entries))
        slot = self.source / 'system-slots/system-provider'
        slot.unlink()
        repaired = self.run_link('--repair', '--target', str(self.target.parent))
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertEqual(slot.resolve(), self.target)

    def test_selected_repair_ignores_unrelated_missing_fields(self):
        m = self.module()
        r = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(r.returncode, 0, r.stderr)
        f = self.source / 'knowledge-links.yaml'
        original = f.read_text()
        slot = self.source / 'system-slots/system-provider'
        for missing in ('dir', 'path'):
            with self.subTest(missing=missing):
                e = {'type': 'child', 'repository': 'https://example.com/offline.git', 'path': '${WORK_SPACE}/offline', 'dir': 'docs', 'name': 'offline', 'label': 'offline'}
                del e[missing]
                f.write_text(original + m.render([e]).split('links:\n', 1)[1])
                slot.unlink()
                repaired = self.run_link('--repair', '--target', str(self.target.parent))
                self.assertEqual(repaired.returncode, 0, repaired.stderr)
                self.assertEqual(slot.resolve(), self.target)
