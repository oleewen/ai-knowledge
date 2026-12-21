import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

AGENT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(AGENT))


class OperationsFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.a = self.root / 'a'; self.b = self.root / 'b'
        self.a.mkdir(); self.b.mkdir()

    def engine(self):
        self.assertIsNotNone(importlib.util.find_spec('modules.knowledge.federation'), '缺少联邦写入引擎')
        from modules.knowledge.federation import operations
        return operations

    def plan(self):
        m = self.engine()
        p = m.Plan(self.a, [self.a, self.b], 'test')
        p.file(self.a / 'knowledge-links.yaml', 'one')
        p.file(self.b / 'knowledge-links.yaml', 'two')
        return m, p


class OperationsTests(OperationsFixture, unittest.TestCase):
    def test_preview_is_zero_write(self):
        m, p = self.plan()
        before = list(self.root.rglob('*'))
        p.execute(dry_run=True)
        self.assertEqual(before, list(self.root.rglob('*')))

    def test_atomic_steps_preserve_permissions_without_journal(self):
        m, p = self.plan()
        f = self.a / 'knowledge-links.yaml'
        f.write_text('old'); f.chmod(0o600)
        p = m.Plan(self.a, [self.a, self.b], 'test'); p.file(f, 'one')
        self.assertIsNone(p.journal)
        result = p.execute()
        self.assertEqual(f.read_text(), 'one')
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertTrue(result)
        self.assertTrue(all(item['status'] == 'written' for item in result))
        self.assertFalse((self.a / 'governance' / 'operations').exists())

    def test_changed_baseline_writes_nothing(self):
        m, p = self.plan()
        (self.b/'knowledge-links.yaml').write_text('other')
        with self.assertRaisesRegex(ValueError, '指纹'):
            p.execute()
        self.assertFalse((self.a/'knowledge-links.yaml').exists())

    def test_partial_failure_keeps_writes_and_allows_revised_plan(self):
        m, p = self.plan()
        real = m.apply_step
        def fail_second(step):
            if step['path'].startswith(str(self.b)):
                raise OSError('disk failure')
            real(step)
        with patch.object(m, 'apply_step', fail_second):
            failed = p.execute()
        self.assertEqual([item['status'] for item in failed], ['written', 'failed'])
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertFalse((self.b/'knowledge-links.yaml').exists())
        self.assertIsNone(p.journal)
        # 无操作记录可续办；修订计划后可对未完成侧继续写入。
        revised = m.Plan(self.b, [self.b], 'revised')
        revised.file(self.b/'knowledge-links.yaml', 'two')
        self.assertTrue(all(item['status'] == 'written' for item in revised.execute()))
        self.assertEqual((self.b/'knowledge-links.yaml').read_text(), 'two')

    def test_mid_write_crash_keeps_partial_without_resume(self):
        m, p = self.plan()
        real = m.apply_step
        def interrupted(step):
            real(step)
            raise OSError('after write')
        with patch.object(m, 'apply_step', interrupted):
            stopped = p.execute()
        self.assertEqual([item['status'] for item in stopped], ['failed', 'not-written'])
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertFalse((self.b/'knowledge-links.yaml').exists())
        self.assertIsNone(p.journal)
        with self.assertRaises(TypeError):
            m.resume(p.journal)

    def test_no_journal_path_means_save_journal_unused(self):
        m, p = self.plan()
        self.assertIsNone(p.journal)
        with patch.object(m, 'save_journal', side_effect=OSError('journal full')):
            result = p.execute()
        self.assertTrue(all(item['status'] == 'written' for item in result))
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertEqual((self.b/'knowledge-links.yaml').read_text(), 'two')

    def test_symlink_create_and_removal(self):
        m = self.engine()
        link = self.a/'slot'; link.symlink_to('old')
        p = m.Plan(self.a, [self.a], 'repair'); p.symlink(link, str(self.b))
        p.execute(); self.assertEqual(os.readlink(link), str(self.b))
        p = m.Plan(self.a, [self.a], 'unlink'); p.symlink(link, None)
        p.execute(); self.assertFalse(link.is_symlink())

    def test_regular_slot_and_manifest_symlink_rejected(self):
        m = self.engine()
        f = self.a/'slot'; f.write_text('keep')
        p = m.Plan(self.a, [self.a], 'repair')
        with self.assertRaises(ValueError): p.symlink(f, str(self.b))
        link=self.a/'knowledge-links.yaml'; link.symlink_to(f)
        with self.assertRaises(ValueError): p.file(link, 'overwrite')
        self.assertEqual(f.read_text(), 'keep')

    def test_sorted_cross_process_locks(self):
        m = self.engine()
        with m.Locks([self.b, self.a]):
            code='from modules.knowledge.federation.operations import Locks; import sys\nwith Locks(sys.argv[1:]): pass'
            env={**os.environ,'PYTHONPATH':str(AGENT),'PYTHONDONTWRITEBYTECODE':'1'}
            run=subprocess.run([sys.executable,'-B','-c',code,str(self.a),str(self.b)],env=env,capture_output=True,text=True)
            self.assertNotEqual(run.returncode,0)
            self.assertIn('锁冲突',run.stderr)
        with m.Locks([self.a,self.b]): pass

    def test_plan_has_no_resume_handle(self):
        m, p = self.plan()
        with patch.object(m,'apply_step',side_effect=OSError('stop')):
            stopped = p.execute()
        self.assertEqual(stopped[0]['status'], 'failed')
        self.assertIsNone(p.journal)
        self.assertFalse((self.a/'governance'/'operations').exists())

    def test_markdown_recipe_does_not_store_body(self):
        m = self.engine()
        f=self.a/'entity.md'; f.write_text('secret body [APP-A](https://host/a)')
        p=m.Plan(self.a,[self.a],'unlink')
        p.replace(f, {'[APP-A](https://host/a)':'APP-A'})
        result=p.execute()
        self.assertEqual(f.read_text(),'secret body APP-A')
        self.assertTrue(all(item['status'] == 'written' for item in result))
        self.assertNotIn('secret body', json.dumps(result, ensure_ascii=False))

    def test_unclosed_validation_fails_without_operation_id(self):
        m, p = self.plan()
        p.record['validation'] = {'mode': 'test'}
        with patch('modules.knowledge.federation.plan_validation.validate_result', return_value={'complete': False, 'issues': [{'status': 'UNVERIFIED'}], 'coverage': []}):
            with self.assertRaisesRegex(ValueError, '未闭环') as ctx:
                p.execute()
        self.assertNotIn('操作 ID', str(ctx.exception))
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertEqual((self.b/'knowledge-links.yaml').read_text(), 'two')
        self.assertFalse((self.a/'governance'/'operations').exists())


class InstallGuardTests(OperationsFixture, unittest.TestCase):
    def test_install_guard_holds_lock_across_child_meta_write(self):
        m=self.engine()
        from modules.knowledge.federation import cli
        self.assertTrue(hasattr(cli,'guard_install'),'安装器缺少跨进程 guard')
        script='from modules.knowledge.federation.operations import Plan; import sys; from pathlib import Path; p=Plan(sys.argv[1],[sys.argv[1]],"meta-upsert"); p.file(Path(sys.argv[1])/"knowledge-links.yaml","meta"); p.execute()'
        env={**os.environ,'PYTHONPATH':str(AGENT)}
        with patch.dict(os.environ,env):
            result=cli.guard_install(self.a,[sys.executable,'-B','-c',script,str(self.a)])
        self.assertEqual(result,0)
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(),'meta')

    def test_install_guard_after_partial_failure_does_not_require_resume(self):
        m,p=self.plan()
        from modules.knowledge.federation import cli
        with patch.object(m,'apply_step',side_effect=OSError('failed')):
            stopped = p.execute()
        self.assertEqual(stopped[0]['status'], 'failed')
        # 无操作记录待办；guard 仍可启动子进程（此处立即退出）。
        result=cli.guard_install(self.a,[sys.executable,'-c','raise SystemExit(0)'])
        self.assertEqual(result,0)


class NoJournalContractTests(OperationsFixture, unittest.TestCase):
    def test_governance_symlink_does_not_redirect_writes(self):
        m,p=self.plan(); outside=self.root/'outside'; outside.mkdir()
        (self.a/'governance').symlink_to(outside,target_is_directory=True)
        result=p.execute()
        self.assertTrue(all(item['status'] == 'written' for item in result))
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertEqual(list(outside.iterdir()),[])

    def test_limitations_fail_closed_without_journal(self):
        m, p = self.plan()
        p.record['limitations'].append('目标侧未更新、跨库待核实')
        with self.assertRaisesRegex(ValueError, '目标侧未更新'):
            p.execute()
        self.assertEqual((self.a/'knowledge-links.yaml').read_text(), 'one')
        self.assertFalse((self.a/'governance'/'operations').exists())
