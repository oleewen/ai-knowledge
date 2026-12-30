"""Read-only KB audit and authorized repair routing."""
from __future__ import annotations

import os
from pathlib import Path

from modules.knowledge.distribution import lifecycle
from modules.knowledge.federation import entity_refs, relationships

ROUTE_META = {
    'init': {'label': '初始化', 'skill': 'kb-init'},
    'link': {'label': '建联', 'skill': 'kb-link'},
    'migrate': {'label': '迁移', 'skill': 'kb-migrate'},
    'index': {'label': '索引', 'skill': 'kn-index'},
    'content': {'label': '内容治理', 'skill': 'kn-build'},
    'human': {'label': '人工裁决', 'skill': None},
}
CATEGORY_ROUTE = {
    'init': 'init',
    'initialization': 'init',
    'link': 'link',
    'relationship': 'link',
    'migrate': 'migrate',
    'migration': 'migrate',
    'index': 'index',
    'content': 'content',
    'fact_conflict': 'human',
    'hot': 'human',
    'human': 'human',
}


def _git_root(root):
    import subprocess
    try:
        top = subprocess.check_output(
            ['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
            text=True, stderr=subprocess.PIPE).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(top).resolve() if top else None


def _legacy_markers(root):
    markers = []
    candidates = [root]
    repo = _git_root(root)
    if repo is not None and repo != root and repo not in candidates:
        candidates.append(repo)
    for base in candidates:
        config = base / '.docsconfig'
        if os.path.lexists(config) and lifecycle.legacy_config_marker(config):
            markers.append(str(config))
        links = base / 'knowledge-links.yaml'
        if os.path.lexists(links):
            markers.append(str(links))
    return markers


def _has_knowledge_content(root):
    base = Path(root) / 'knowledge'
    if not base.is_dir():
        return False
    for path in sorted(base.rglob('*.md')):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if path.read_text(encoding='utf-8').strip():
                return True
        except (OSError, UnicodeError):
            continue
    return False


def _finding(code, detail, category, path=None, **extra):
    item = {'code': code, 'detail': detail, 'category': category}
    if path is not None:
        item['path'] = path
    item.update(extra)
    return item


def repairs(findings):
    """Group findings by the authorized repair route they need."""
    grouped = {}
    for finding in findings:
        key = CATEGORY_ROUTE.get(finding.get('category'), 'content')
        meta = ROUTE_META[key]
        entry = grouped.setdefault(key, {
            'category': key, 'label': meta['label'],
            'skill': meta['skill'], 'authorized': False, 'findings': [],
        })
        entry['findings'].append(finding)
    order = ['migrate', 'init', 'link', 'index', 'content', 'human']
    return [grouped[key] for key in order if key in grouped]


def inspect(root):
    """Run all read-only library checks and return issues plus repair routes."""
    root = Path(root).resolve()
    findings = []
    metadata = None
    view = None
    legacy = _legacy_markers(root)
    meta_path = root / 'knowledge.yaml'
    if meta_path.is_file() and not meta_path.is_symlink():
        try:
            metadata = lifecycle.read_metadata(root)
        except ValueError as exc:
            findings.append(_finding(
                'metadata_invalid', str(exc), 'migrate',
                path=str(meta_path)))
        if metadata is not None:
            try:
                view = relationships.view(root)
            except (ValueError, OSError, RuntimeError) as exc:
                findings.append(_finding(
                    'relationship_invalid', str(exc), 'link', path=str(root)))
            if view:
                for problem in view.get('problems') or []:
                    findings.append(_finding(
                        'relationship_problem', str(problem), 'link',
                        path=str(root)))
                parent = view.get('parent')
                parent_status = view.get('parent_status') or {}
                if parent and not parent_status.get('effective'):
                    findings.append(_finding(
                        'parent_ineffective',
                        str(parent_status.get('reason') or '父库关系未生效'),
                        'link', path=str(root)))
                for item in view.get('children_status') or []:
                    if not item.get('effective'):
                        ref = item.get('ref') or {}
                        findings.append(_finding(
                            'child_ineffective',
                            str(item.get('reason') or '子库关系未生效'),
                            'link', path=str(ref.get('id') or root)))
                for item in view.get('references_status') or []:
                    if not item.get('resolved'):
                        findings.append(_finding(
                            'reference_unresolved',
                            str(item.get('reason') or '普通引用未解析'),
                            'link', path=str((item.get('ref') or {}).get('id') or root)))
    else:
        if legacy:
            findings.append(_finding(
                'legacy_structure', '存在历史知识库结构，需先迁移', 'migrate',
                path=legacy[0]))
        else:
            findings.append(_finding(
                'missing_structure', '缺少 knowledge.yaml，需初始化或迁移', 'init',
                path=str(root)))
    if metadata is not None and legacy:
        findings.append(_finding(
            'legacy_marker', '当前元数据旁仍存在旧结构标记', 'migrate',
            path=legacy[0]))
    entity_report = {'writes': False, 'entities': 0, 'findings': []}
    if metadata is not None:
        try:
            entity_report = entity_refs.check(root)
        except (ValueError, OSError, RuntimeError) as exc:
            entity_report = {'writes': False, 'entities': 0, 'findings': [
                _finding('entity_check_failed', str(exc), 'content', path=str(root)),
            ]}
        findings.extend(entity_report.get('findings') or [])
    index_present = (root / 'INDEX-GUIDE.md').is_file()
    content_present = _has_knowledge_content(root)
    index_info = {
        'present': index_present,
        'content_present': content_present,
        'required': bool(metadata is not None and content_present),
        'writes': False,
    }
    if metadata is not None and content_present and not index_present:
        findings.append(_finding(
            'index_missing', '存在知识正文但缺少 INDEX-GUIDE.md，可按需创建索引',
            'index', path=str(root)))
    return {
        'writes': False,
        'root': str(root),
        'library': metadata,
        'legacy_markers': legacy,
        'relationships': view,
        'entity_references': entity_report,
        'index': index_info,
        'findings': findings,
        'repairs': repairs(findings),
    }


__all__ = ['inspect', 'repairs', 'ROUTE_META', 'CATEGORY_ROUTE']
