"""Frozen flat v1 timestamp semantics and schema-derived scoped host chains."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'agent/scripts/tools'))
sys.path.insert(0, str(ROOT / 'agent/skills/docs-okf/scripts'))

import okf_lib  # noqa: E402
from knowledge_validation import core  # noqa: E402
from knowledge_validation import ontology_profile  # noqa: E402

LEGACY = """---
type: Value Chain
title: Example
description: Test entity
tags: [business, VC]
timestamp: "{timestamp}"
id: VC-A
perspective: business
hierarchy: VC
layer_scope: company
---
<!-- markdownlint-disable-next-line MD025 -->
# Example

## 关系

## 跨视角

## 详细说明

Test.
"""


def _v2(full_id: str, hierarchy: str, type_name: str, timestamp: str = '2026-12-10T10:00:00Z') -> dict:
    return {
        'ontology': {
            'full_id': full_id,
            'type': type_name,
            'title': 'Example',
            'description': 'Test entity',
            'timestamp': timestamp,
            'hierarchy': hierarchy,
        }
    }


class TimestampPolicyTests(unittest.TestCase):
    def test_flat_v1_regex_stays_strict_plus_0800(self):
        self.assertTrue(okf_lib.ISO8601_RE.match('2026-12-10T10:00:00+08:00'))
        for value in ('2026-12-10T10:00:00Z', '2026-12-10T10:00:00+00:00', '2026-12-10T10:00:00'):
            with self.subTest(value=value):
                self.assertIsNone(okf_lib.ISO8601_RE.match(value))
        self.assertTrue(okf_lib.ISO8601_TZ_RE.match('2026-12-10T10:00:00Z'))

    def _structure(self, timestamp: str):
        with tempfile.TemporaryDirectory(prefix='kv-timestamp-') as tmp:
            root = Path(tmp) / 'company'
            (root / 'knowledge/business').mkdir(parents=True)
            path = root / 'knowledge/business/VC-A.md'
            text = LEGACY.format(timestamp=timestamp)
            path.write_text(text, encoding='utf-8')
            report = core.Report()
            record = core.structure(report, path, root, 'company', text)
        return record, report

    def test_legacy_entity_with_z_timestamp_fails(self):
        record, report = self._structure('2026-12-10T10:00:00Z')
        self.assertFalse(record['valid'])
        failures = [check for check in report.checks if check['status'] == 'FAIL']
        self.assertTrue(any('timestamp' in str(check['evidence']) for check in failures), failures)

    def test_legacy_entity_with_plus_0800_timestamp_passes(self):
        record, _report = self._structure('2026-12-10T10:00:00+08:00')
        self.assertTrue(record['valid'])

    def test_profile_v2_still_accepts_z(self):
        profile = ontology_profile.parse_ontology_profile(_v2('APP-A/MS-A', 'MS', 'Microservice'))
        self.assertEqual(profile.timestamp, '2026-12-10T10:00:00Z')


class ScopedHostPolicyTests(unittest.TestCase):
    def test_host_chains_are_derived_from_schema(self):
        hosts = ontology_profile._schema()['identity']['scoped_hosts']
        derived = ontology_profile._scoped_prefixes()
        self.assertEqual(set(derived), set(hosts) | set(hosts.values()))
        self.assertEqual(derived['APP'], ('APP',))
        self.assertEqual(derived['MS'], ('APP', 'MS'))
        self.assertEqual(derived['API'], ('APP', 'MS', 'API'))

    def test_wrong_host_segment_is_rejected(self):
        with self.assertRaises(ValueError):
            ontology_profile.parse_ontology_profile(_v2('APP-A/SYS-B', 'MS', 'Microservice'))
        profile = ontology_profile.parse_ontology_profile(_v2('APP-A/MS-B', 'MS', 'Microservice'))
        self.assertEqual(profile.full_id, 'APP-A/MS-B')


if __name__ == '__main__':
    unittest.main()
