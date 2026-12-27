import unittest
from entry_fixture import EntrypointFixture
from federation_write.operations import Plan


class CompletionIdentityTests(EntrypointFixture, unittest.TestCase):
    def test_unregister_http_needs_opt_in_and_verified_identity(self):
        # Link business -> system, where a system product refers to its business product line.
        from fixtures import entity
        p = self.source / 'knowledge/product/PL/PL-A/PL-A.md'
        p.parent.mkdir(parents=True)
        p.write_text("""---
ontology:
  version: 1
  model_version: v2
  id: PL-A
  hierarchy: PL
  type: Product Line
  title: 示例产品线
  description: 用于核对注销后的纯 ID 引用。
  tags: [product, PL]
  timestamp: "2026-11-07T00:00:00+08:00"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例产品线

## 关系

## 跨视角

## 详细说明

本产品线由业务层维护。
""")
        r = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(r.returncode, 0, r.stderr)
        body = self.target / 'knowledge/product/PD/PD-A/PD-A.md'
        body.parent.mkdir(parents=True)
        body.write_text(entity('PD-A', 'PD', 'product', 'system'))
        url = 'https://github.com/test/consumer/blob/main/docs/knowledge/product/PL/PL-A/PL-A.md'
        body.write_text(body.read_text() + f'\n上游 [PL-A]({url})\n')
        r = self.run_link('--unlink', '--target', str(self.target.parent))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('--downgrade-http', r.stderr)
        r = self.run_link('--unlink', '--target', str(self.target.parent), '--downgrade-http')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(url, body.read_text())
        self.assertIn('上游 PL-A', body.read_text())

    def test_operation_check_rejected_without_journal(self):
        r = self.run_link('--link', '--target', str(self.target.parent))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.source / 'governance' / 'operations').exists())
        r = self.run_link('--operation-check', '0' * 32)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('不使用操作记录', r.stdout + r.stderr)

    def test_governance_symlink_does_not_block_plan(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (self.source / 'governance').symlink_to(outside, target_is_directory=True)
        plan = Plan(self.source, [self.source], 'test')
        self.assertIsNone(plan.journal)
        plan.file(self.source / 'probe.txt', 'ok')
        result = plan.execute()
        self.assertTrue(all(item['status'] == 'written' for item in result))
        self.assertEqual((self.source / 'probe.txt').read_text(), 'ok')
        self.assertEqual(list(outside.iterdir()), [])
