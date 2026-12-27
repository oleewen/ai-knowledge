"""Real CLI regressions: invalid inputs must never become an empty successful report."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[7]
CLI = ROOT / 'agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh'
BASH = shutil.which('bash')
if Path('/opt/homebrew/bin/bash').exists():
    BASH = '/opt/homebrew/bin/bash'


def entity(eid='VC-A', hierarchy='VC', perspective='business', layer='enterprise', relations='', cross=''):
    types = {'SC': 'System Capability', 'VC': 'Value Chain', 'VS': 'Value Stream', 'BD': 'Business Domain', 'EC': 'Enterprise Capability', 'BU': 'Business Unit',
             'MS': 'Microservice', 'API': 'API Endpoint', 'APP': 'Application', 'SYS': 'System', 'TPL': 'Technical Platform', 'PD': 'Product', 'BSD': 'Business Subdomain',
             'DS': 'Data Store', 'ENT': 'Entity', 'TBL': 'Data Table'}
    owner = '\nend_to_end_owner: 订单组' if hierarchy == 'VS' else ''
    return f'''---
type: {types[hierarchy]}
title: Example
description: Test entity
tags: [{perspective}, {hierarchy}]
timestamp: "2026-11-07T00:00:00+08:00"
id: {eid}
perspective: {perspective}
hierarchy: {hierarchy}
layer_scope: {layer}{owner}
---
<!-- markdownlint-disable-next-line MD025 -->
# Example

## 关系
{relations}
## 跨视角
{cross}
## 详细说明
Test.
'''


def v2_entity(id, hierarchy, perspective, layer, relations=''):
    types = {'APP': 'Application', 'MS': 'Microservice', 'API': 'API Endpoint'}
    return f'''---
ontology:
  version: 1
  id: "{id}"
  type: "{types[hierarchy]}"
  title: Example
  description: Test entity
  tags: [{perspective}, {hierarchy}]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: {hierarchy}
---
<!-- markdownlint-disable-next-line MD025 -->
# Example

## 关系
{relations}
## 跨视角
## 详细说明
Test.
'''


class ValidationCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='knowledge-validation-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / 'repo'
        self.doc = self.repo / 'custom/docs'
        self.doc.mkdir(parents=True)
        (self.base / 'agents').mkdir()
        (self.base / 'agents/configs').write_text(f'WORK_SPACE={self.base}\n')
        self.config()

    def config(self, layer='enterprise'):
        (self.repo / '.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=custom/docs\nKNOWLEDGE_TYPE={layer}\n')

    def put(self, name, text):
        path = self.doc / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_cli(self, *args, cwd=None):
        self.assertTrue(CLI.is_file(), 'unified entrypoint is not implemented')
        p = subprocess.run([BASH, str(CLI), '--json', *args], cwd=cwd or self.repo,
                           text=True, capture_output=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        try:
            data = json.loads(p.stdout)
        except json.JSONDecodeError:
            self.fail(f'not a JSON report: {p.stdout}\n{p.stderr}')
        expected = 1 if any(x['status']=='FAIL' for x in data['checks']) else 2 if (data.get('summary',{}).get('UNVERIFIED') or data.get('summary',{}).get('NOT_RUN') or data.get('status') in ('INCOMPLETE','NOT_RUN')) else 0
        self.assertEqual(p.returncode, expected, p.stderr)
        return data

    def has(self, report, domain, status, rule=None):
        return any(x['domain']==domain and x['status']==status and (rule is None or rule in x['rule']) for x in report['checks'])

    def valid(self):
        return self.put('knowledge/business/VC-A/VC-A.md', entity())

    def parent_fixture(self):
        self.config('business')
        upstream=self.base/'upstream'
        upstream.mkdir()
        (upstream/'.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=upstream\nDOC_DIR=docs\nKNOWLEDGE_TYPE=enterprise\n')
        (upstream/'docs').mkdir()
        self.put('knowledge-links.yaml','- type: parent\n  name: upstream\n  repository: https://github.com/test/upstream.git\n  path: ${WORK_SPACE}/upstream\n  dir: docs\n')
        self.put('knowledge/business/SCN/SCN-A.md',"""---
type: Business Scenario
title: Scenario
description: Test
tags: [business, SCN]
timestamp: "2026-11-07T00:00:00+08:00"
id: SCN-A
perspective: business
hierarchy: SCN
layer_scope: business
---
<!-- markdownlint-disable-next-line MD025 -->
# Scenario
## 关系
- uses_to: DC-MISSING
## 跨视角
## 详细说明
Test
""")
        return upstream
