import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parents[1]/'knowledge-validation'))
sys.path.insert(0,str(HERE.parents[3]/'dev/tooling/tools'))
from validation_fixture import entity
os.environ['KNOWLEDGE_VALIDATION_BASH']='/opt/homebrew/bin/bash'


class ManifestFixture:
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve()
        (self.base/'agents').mkdir(); (self.base/'agents/configs').write_text(f'WORK_SPACE={self.base}\n')
        # 安装树物化：docs-core + lib（无 scripts 薄包装）
        foundation = HERE.parents[3] / 'modules/core/foundation/scripts'
        scripts = self.base / 'agents/scripts'
        scripts.mkdir(parents=True)
        shutil.copy2(foundation / 'docs-core.sh', scripts / 'docs-core.sh')
        shutil.copytree(foundation / 'lib', scripts / 'lib')
        self.source=self.repo('consumer','solution'); self.target=self.repo('provider','system')
        self.put(self.target,'SYS-A'); self.put(self.target,'SYS-B')

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec('federation_write.manifests'),'缺少共享登记计划器')
        from federation_write import manifests
        return manifests

    def repo(self,name,layer):
        r=self.base/name; (r/'docs').mkdir(parents=True)
        (r/'.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR={name}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n')
        (r/'docs/knowledge-links.yaml').write_text('links: []\n')
        return r/'docs'

    def evidence_path(self,doc,eid='EVID-000001'):
        from federation_write.operations import evidence_store_dir
        path=evidence_store_dir(doc)/f'{eid}.md'
        self.addCleanup(shutil.rmtree,path.parent,ignore_errors=True)
        return path

    def put(self,doc,eid):
        p=doc/f'knowledge/application/{eid}/{eid}.md'; p.parent.mkdir(parents=True)
        p.write_text(entity(eid,'SYS','application','system','- implements_to: SLN-A'))

    def add(self,ids):
        return self.module().dependency_plan(self.source,self.target,'https://github.com/test/provider.git',ids)
