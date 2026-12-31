"""Read-only entity reference resolution and checks over effective KB relations."""
from __future__ import annotations

import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

import yaml

from modules.knowledge.federation import links as legacy_links
from modules.knowledge.federation import relationships

ID_RE = re.compile(r'^[A-Z][A-Z0-9]*(?:-[A-Za-z0-9_][A-Za-z0-9_-]*)+$')
MD_LINK_RE = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
ENTITY_FILE_SUFFIX = '.md'


def _frontmatter_id(path: Path):
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return None
    if not text.startswith('---'):
        return None
    parts = text.split('---', 2)
    if len(parts) < 3:
        return None
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict):
        return None
    nested = data.get('ontology')
    if isinstance(nested, dict) and isinstance(nested.get('id'), str):
        return nested['id'].strip() or None
    value = data.get('id')
    return value.strip() if isinstance(value, str) and value.strip() else None


def entities(root):
    """Return (mapping id -> relative path, duplicate id -> paths)."""
    root = Path(root)
    base = root / 'knowledge'
    mapping = {}
    duplicates = {}
    if not base.is_dir():
        return mapping, duplicates
    for path in sorted(base.rglob('*')):
        if path.is_symlink() or not path.is_file() or path.suffix != ENTITY_FILE_SUFFIX:
            continue
        identity = _frontmatter_id(path)
        if not identity:
            continue
        relative = path.relative_to(root).as_posix()
        if identity in mapping:
            duplicates.setdefault(identity, [mapping[identity]]).append(relative)
        else:
            mapping[identity] = relative
    return mapping, duplicates


def _related(root):
    """Return effective related roots with their relation kind and metadata."""
    view = relationships.view(root)
    targets = []
    parent = view.get('parent_status') or {}
    if parent.get('effective') and parent.get('root'):
        targets.append({'kind': 'parent', 'root': parent['root'],
                        'id': view.get('parent', {}).get('id')})
    for item in view.get('children_status') or []:
        if item.get('effective') and item.get('root'):
            targets.append({'kind': 'child', 'root': item['root'],
                            'id': (item.get('ref') or {}).get('id')})
    for item in view.get('references_status') or []:
        if item.get('resolved') and item.get('root'):
            targets.append({'kind': 'reference', 'root': item['root'],
                            'id': item.get('id')})
    return view, targets


def resolve(root, entity_id):
    """Resolve one entity ID through local files and effective relations only.

    Relationships that are declared but not effective are reported as
    unresolved contexts, never searched by scanning unrelated workspace dirs.
    """
    root = Path(root).resolve()
    if not isinstance(entity_id, str) or not entity_id.strip():
        raise ValueError('实体身份无效')
    identity = entity_id.strip()
    mapping, duplicates = entities(root)
    if identity in duplicates:
        return {'resolved': False, 'id': identity, 'scope': 'local',
                'reason': '本地实体身份重复', 'paths': duplicates[identity]}
    if identity in mapping:
        return {'resolved': True, 'id': identity, 'scope': 'local',
                'root': str(root), 'path': mapping[identity], 'via': []}
    frontier = [{'root': root, 'kind': 'local', 'via': []}]
    seen = {str(root)}
    unavailable = []
    for _ in range(4):
        if not frontier:
            break
        next_frontier = []
        for current in frontier:
            current_root = Path(current['root'])
            try:
                view, targets = _related(current_root)
            except (ValueError, OSError, RuntimeError) as exc:
                unavailable.append({'root': str(current_root), 'reason': str(exc)})
                continue
            for target in targets:
                target_root = str(Path(target['root']).resolve())
                if target_root in seen:
                    continue
                seen.add(target_root)
                target_mapping, target_duplicates = entities(target_root)
                if identity in target_duplicates:
                    return {'resolved': False, 'id': identity,
                            'scope': target['kind'], 'root': target_root,
                            'reason': '目标实体身份重复',
                            'paths': target_duplicates[identity]}
                if identity in target_mapping:
                    return {'resolved': True, 'id': identity,
                            'scope': target['kind'], 'root': target_root,
                            'path': target_mapping[identity],
                            'via': current['via'] + [target['kind']]}
                next_frontier.append({
                    'root': target_root, 'kind': target['kind'],
                    'via': current['via'] + [target['kind']],
                })
        frontier = next_frontier
    return {'resolved': False, 'id': identity, 'scope': '',
            'reason': '实体未在已生效关系范围内解析',
            'unavailable': unavailable}


def _web_base(repository, directory):
    home = legacy_links.https_repo_home(repository or '')
    if not home:
        return None
    parsed = urlsplit(home)
    host = parsed.hostname or ''
    known = legacy_links.KNOWN_BLOB.get(host.lower())
    normalized = directory if directory not in ('', '.') else ''
    if known:
        base = f'{home}{known.format(ref="main")}'
        return base.rstrip('/') + ('/' + normalized if normalized else '')
    base = home.rstrip('/') + '/blob/main/'
    return base.rstrip('/') + ('/' + normalized if normalized else '')


def _git_meta(root):
    import subprocess
    from modules.knowledge.distribution import resolution
    try:
        top = subprocess.check_output(
            ['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
            text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None, None
    if not top:
        return None, None
    repo = Path(top).resolve()
    root = Path(root).resolve()
    if repo == root:
        directory = '.'
    elif repo in root.parents:
        directory = root.relative_to(repo).as_posix()
    else:
        return None, None
    try:
        remotes = sorted(resolution.remote_urls(repo))
    except ValueError:
        return None, directory
    return (remotes[0] if len(remotes) == 1 else None), directory


def _target_for_url(url, targets):
    href = url.split('#', 1)[0]
    for target in targets:
        target_root = Path(target['root'])
        if not target_root.is_dir():
            continue
        repository, directory = _git_meta(target_root)
        if not directory:
            continue
        base = _web_base(repository or '', directory)
        if not base or not (href == base or href.startswith(base + '/')):
            continue
        relative = unquote(href[len(base):].lstrip('/'))
        if not relative:
            continue
        candidate = (target_root / relative).resolve()
        if target_root.resolve() not in candidate.parents:
            return {'target': target, 'relative': relative,
                    'status': 'boundary', 'detail': '引用路径越出目标库'}
        if not candidate.is_file():
            return {'target': target, 'relative': relative,
                    'status': 'missing', 'detail': f'目标库缺实体文件: {relative}'}
        return {'target': target, 'relative': relative,
                'status': 'ok', 'path': str(candidate)}
    return None


def check(root):
    """Read-only entity reference findings for one library."""
    root = Path(root).resolve()
    mapping, duplicates = entities(root)
    findings = []
    for identity, paths in sorted(duplicates.items()):
        findings.append({
            'code': 'entity_duplicate', 'path': paths[0],
            'detail': f'实体身份重复: {identity} ({len(paths)} 处)',
            'category': 'content',
        })
    try:
        view, targets = _related(root)
    except (ValueError, OSError, RuntimeError) as exc:
        return {'writes': False, 'entities': len(mapping), 'findings': findings,
                'relationships_error': str(exc)}
    for item in targets:
        target_root = Path(item['root'])
        if not target_root.is_dir():
            findings.append({
                'code': 'relationship_unavailable',
                'path': str(target_root),
                'detail': f'{item["kind"]} 目标库不可读',
                'category': 'link',
            })
    knowledge = root / 'knowledge'
    if not knowledge.is_dir():
        return {'writes': False, 'entities': len(mapping), 'findings': findings,
                'resolved_targets': len(targets)}
    for path in sorted(knowledge.rglob('*.md')):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            continue
        relative = path.relative_to(root).as_posix()
        for raw in MD_LINK_RE.findall(text):
            href = raw.strip()
            if not href or href.startswith('#') or href.startswith('mailto:'):
                continue
            split = urlsplit(href)
            if split.scheme in ('http', 'https'):
                resolved = _target_for_url(href, targets)
                if resolved is None:
                    if '/knowledge/' in split.path:
                        findings.append({
                            'code': 'unlinked_reference', 'path': relative,
                            'detail': f'跨层实体链接未匹配已生效关系: {href}',
                            'category': 'link',
                        })
                    continue
                if resolved['status'] == 'missing':
                    findings.append({
                        'code': 'entity_missing', 'path': relative,
                        'detail': resolved['detail'], 'category': 'content',
                    })
                elif resolved['status'] == 'boundary':
                    findings.append({
                        'code': 'entity_boundary', 'path': relative,
                        'detail': resolved['detail'], 'category': 'content',
                    })
                continue
            if split.scheme or href.startswith('//'):
                continue
            target_text = unquote(split.path)
            if not target_text:
                continue
            target = ((root / target_text.lstrip('/'))
                      if target_text.startswith('/')
                      else path.parent / target_text)
            try:
                target = target.resolve()
            except OSError:
                continue
            if not target.exists():
                findings.append({
                    'code': 'broken_link', 'path': relative,
                    'detail': f'本地引用不存在: {href}', 'category': 'content',
                })
    return {'writes': False, 'entities': len(mapping), 'findings': findings,
            'resolved_targets': len(targets)}


__all__ = ['entities', 'resolve', 'check', 'ID_RE']
