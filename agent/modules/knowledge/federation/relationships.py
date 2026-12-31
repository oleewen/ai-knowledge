"""Declared KB relationships: preview, authorize and validate local metadata."""
from copy import deepcopy
import os
from pathlib import Path

import yaml

from modules.core.foundation.common.filesystem import transaction as tx
from modules.knowledge.distribution import lifecycle, resolution

RELATION_FIELDS = (
    ('parent', False),
    ('children', True),
    ('references', True),
)
LOCATOR_KEYS = {'id', 'repository', 'directory'}


class PartialWriteError(ValueError):
    """A cross-repository plan wrote some sides but could not finish others."""

    def __init__(self, message, result):
        super().__init__(message)
        self.result = result


def _load(value):
    root = Path(value).absolute()
    if '..' in root.parts or not root.is_dir():
        raise ValueError('知识库目录不存在或不安全')
    repo, _ = lifecycle.repository(root)
    data = lifecycle.read_metadata(root)
    lifecycle.check_markers(root)
    if repo != root:
        lifecycle.check_markers(repo)
    return root, repo, data


def _meta_rel(root, repo):
    return (root / lifecycle.META).relative_to(repo).as_posix()


def _directory(root, repo):
    relative = root.relative_to(repo)
    return '.' if not relative.parts else relative.as_posix()


def _canonical_remote(repo):
    remotes = resolution.remote_urls(repo)
    if len(remotes) != 1:
        raise ValueError('仓库远端不唯一，无法登记无凭据位置')
    return next(iter(remotes))


def _locator(target_root, target_repo, target_data, context_repo):
    repository = ('local' if target_repo == context_repo
                  else _canonical_remote(target_repo))
    directory = _directory(target_root, target_repo)
    resolution.directory_path(directory)
    return {'id': target_data['id'], 'repository': repository,
            'directory': directory}


def _strict_ref(ref, label):
    if not isinstance(ref, dict) or set(ref) != LOCATOR_KEYS:
        raise ValueError(f'{label}仅允许 id、repository、directory')
    try:
        resolution.directory_path(ref['directory'])
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{label}目录无效') from exc


def _problems(data):
    problems = []
    for field, multiple in RELATION_FIELDS:
        refs = [data[field]] if field in data and not multiple else data.get(field, [])
        if multiple and not isinstance(refs, list):
            problems.append(f'{field}须为列表')
            continue
        seen = set()
        for index, ref in enumerate(refs):
            try:
                _strict_ref(ref, f'{field}[{index}]')
            except ValueError as exc:
                problems.append(str(exc))
                continue
            if multiple and ref['id'] in seen:
                problems.append(f'{field}身份重复')
            seen.add(ref['id'])
    return problems


def _check_metadata(data, label):
    problems = _problems(data)
    if problems:
        raise ValueError(f'{label}关系无效: {problems[0]}')


def _locate(ref, context_repo):
    _strict_ref(ref, '引用')
    directory = resolution.directory_path(ref['directory'])
    if ref['repository'] == 'local':
        root = resolution.library_path(context_repo, directory)
        data = lifecycle.read_metadata(root)
        if data['id'] != ref['id']:
            raise ValueError('知识库 ID 不符')
        return root, context_repo, data
    root = resolution.resolve_library(ref, current_repo=context_repo)
    repo, _ = lifecycle.repository(root)
    data = lifecycle.read_metadata(root)
    if data['id'] != ref['id']:
        raise ValueError('知识库 ID 不符')
    return root, repo, data


def _matches(ref, target_root, target_data, target_repo, context_repo):
    try:
        _strict_ref(ref, '引用')
    except ValueError:
        return False
    if ref['id'] != target_data['id']:
        return False
    if ref['directory'] != _directory(target_root, target_repo):
        return False
    if ref['repository'] == 'local':
        return context_repo == target_repo
    canonical = resolution.canonical_remote(ref['repository'])
    if canonical is None:
        return False
    try:
        return canonical in resolution.remote_urls(target_repo)
    except ValueError:
        return False


def _layer_parent(child_layer):
    if child_layer not in lifecycle.LAYERS:
        raise ValueError('库层级无效')
    index = lifecycle.LAYERS.index(child_layer)
    if index == 0:
        raise ValueError('该层级没有上层父库')
    return lifecycle.LAYERS[index - 1]


def _layer_child(parent_layer):
    if parent_layer not in lifecycle.LAYERS:
        raise ValueError('库层级无效')
    index = lifecycle.LAYERS.index(parent_layer)
    if index == len(lifecycle.LAYERS) - 1:
        raise ValueError('该层级没有下层子库')
    return lifecycle.LAYERS[index + 1]


def _chain_has(parent_root, parent_data, child_root, child_id):
    if parent_root == child_root or parent_data['id'] == child_id:
        return True
    current_root, current_repo, current_data = parent_root, None, parent_data
    seen = {(parent_root, parent_data['id'])}
    for _ in range(len(lifecycle.LAYERS)):
        ref = current_data.get('parent')
        if ref is None:
            return False
        try:
            target, target_repo, target_data = _locate(
                ref, current_repo or lifecycle.repository(current_root)[0])
        except (ValueError, OSError, RuntimeError):
            return False
        marker = (target, target_data['id'])
        if marker in seen:
            return True
        seen.add(marker)
        if target == child_root or target_data['id'] == child_id:
            return True
        current_root, current_repo, current_data = target, target_repo, target_data
    return False


def _parent_status(root, repo, data):
    ref = data.get('parent')
    if ref is None:
        return {'effective': False, 'root': None, 'reason': '未声明父库'}
    try:
        target, target_repo, target_data = _locate(ref, repo)
    except (ValueError, OSError, RuntimeError) as exc:
        return {'effective': False, 'root': None, 'reason': f'父库不可核实: {exc}'}
    try:
        expected = _layer_parent(data['layer'])
    except ValueError as exc:
        return {'effective': False, 'root': None, 'reason': str(exc)}
    if target_data['layer'] != expected:
        return {'effective': False, 'root': None, 'reason': '父库层级非相邻上层'}
    entries = [entry for entry in target_data.get('children', [])
               if isinstance(entry, dict) and entry.get('id') == data['id']]
    if not entries:
        return {'effective': False, 'root': str(target), 'reason': '对方未声明子库'}
    if len(entries) != 1:
        return {'effective': False, 'root': str(target), 'reason': '对方子库声明重复'}
    entry = entries[0]
    if not _matches(entry, root, data, repo, target_repo):
        return {'effective': False, 'root': str(target), 'reason': '对方子库定位不符'}
    return {'effective': True, 'root': str(target), 'reason': ''}


def _child_status(root, repo, data, ref):
    try:
        target, target_repo, target_data = _locate(ref, repo)
    except (ValueError, OSError, RuntimeError) as exc:
        return {'ref': ref, 'effective': False, 'root': None,
                'reason': f'子库不可核实: {exc}'}
    if not _matches(ref, target, target_data, target_repo, repo):
        return {'ref': ref, 'effective': False, 'root': str(target),
                'reason': '子库定位不符'}
    try:
        expected = _layer_child(data['layer'])
    except ValueError as exc:
        return {'ref': ref, 'effective': False, 'root': str(target), 'reason': str(exc)}
    if target_data['layer'] != expected:
        return {'ref': ref, 'effective': False, 'root': str(target),
                'reason': '子库层级非相邻下层'}
    backlink = target_data.get('parent')
    if backlink is None:
        return {'ref': ref, 'effective': False, 'root': str(target),
                'reason': '子库未声明父库'}
    if not _matches(backlink, root, data, repo, target_repo):
        return {'ref': ref, 'effective': False, 'root': str(target),
                'reason': '子库父库定位不符'}
    return {'ref': ref, 'effective': True, 'root': str(target), 'reason': ''}


def view(root):
    """Report declarations and effective relationships without writing."""
    root, repo, data = _load(root)
    children = [_child_status(root, repo, data, ref)
                for ref in data.get('children', [])
                if isinstance(ref, dict)]
    references = []
    for ref in data.get('references', []):
        try:
            target, target_repo, target_data = _locate(ref, repo)
            status = {'ref': ref, 'resolved': bool(
                _matches(ref, target, target_data, target_repo, repo)),
                'root': str(target), 'id': target_data['id'], 'reason': ''}
            if not status['resolved']:
                status['reason'] = '引用定位不符'
        except (ValueError, OSError, RuntimeError) as exc:
            status = {'ref': ref, 'resolved': False, 'root': None,
                      'id': ref.get('id') if isinstance(ref, dict) else None,
                      'reason': str(exc)}
        references.append(status)
    return {
        'root': str(root), 'id': data['id'], 'name': data['name'],
        'layer': data['layer'], 'schemaVersion': data['schemaVersion'],
        'parent': data.get('parent'), 'children': data.get('children', []),
        'references': data.get('references', []),
        'parent_status': _parent_status(root, repo, data),
        'children_status': children, 'references_status': references,
        'problems': _problems(data), 'writes': False,
    }


def parent_status(root):
    root, repo, data = _load(root)
    _check_metadata(data, str(root))
    return _parent_status(root, repo, data)


def child_statuses(root):
    root, repo, data = _load(root)
    _check_metadata(data, str(root))
    return [_child_status(root, repo, data, ref)
            for ref in data.get('children', [])]


def _changed_relation_fields(root, repo, data, new_data, fields):
    rel = _meta_rel(root, repo)
    state = tx.snapshot(repo, [rel])[rel]
    content = yaml.safe_dump(
        new_data, allow_unicode=True, sort_keys=False).encode()
    before = {field: deepcopy(data[field]) for field in fields if field in data}
    after = {field: deepcopy(new_data[field]) for field in fields if field in new_data}
    return {
        'root': str(root), 'id': data['id'], 'file': rel,
        'changed': new_data != data, 'before': before, 'after': after,
        'baseline': state,
    }, content


def _assemble(operation, side, specs):
    public = {'operation': operation, 'side': side, 'sides': [],
              'writes': []}
    writes = []
    for label, root, repo, data, new_data, fields in specs:
        info, content = _changed_relation_fields(root, repo, data, new_data, fields)
        info['label'] = label
        public['sides'].append(info)
        if info['changed']:
            public['writes'].append(label)
            writes.append({'label': label, 'root': str(root), 'repo': str(repo),
                           'file': info['file'], 'content': content,
                           'baseline': info['baseline']})
    public['approval'] = lifecycle.approval_digest(public)
    return public, writes


def _validate_action(action, side):
    allowed = {
        'link': {'both', 'child', 'parent'},
        'unlink': {'both', 'child', 'parent'},
        'reparent': {'all', 'child'},
    }
    if action not in allowed:
        raise ValueError('未知关系动作')
    if side is None:
        side = 'all' if action == 'reparent' else 'both'
    if side not in allowed[action]:
        raise ValueError('无效关系授权侧')
    return side


def _build_link(child_root, child_repo, child_data,
                parent_root, parent_repo, parent_data, side):
    if child_root == parent_root or child_data['id'] == parent_data['id']:
        raise ValueError('禁止自关联')
    if parent_data['layer'] != _layer_parent(child_data['layer']):
        raise ValueError('父库须为相邻上层')
    if _chain_has(parent_root, parent_data, child_root, child_data['id']):
        raise ValueError('禁止归属环')
    parent_ref = _locator(parent_root, parent_repo, parent_data, child_repo)
    child_ref = _locator(child_root, child_repo, child_data, parent_repo)
    child_new = deepcopy(child_data)
    parent_new = deepcopy(parent_data)
    existing = child_data.get('parent')
    if existing is not None:
        existing = dict(existing)
        _strict_ref(existing, 'parent')
        if not _matches(existing, parent_root, parent_data, parent_repo, child_repo):
            if existing['id'] == parent_data['id']:
                raise ValueError('父库声明冲突')
            raise ValueError('已有父库，请先解除或变更归属')
    elif side in ('both', 'child'):
        child_new['parent'] = parent_ref
    entries = deepcopy(parent_data.get('children', []))
    found = [entry for entry in entries if entry.get('id') == child_data['id']]
    if found:
        if len(found) != 1:
            raise ValueError('子库声明重复')
        if not _matches(found[0], child_root, child_data, child_repo, parent_repo):
            raise ValueError('子库声明冲突')
    elif side in ('both', 'parent'):
        entries.append(child_ref)
        parent_new['children'] = entries
    specs = [('child', child_root, child_repo, child_data, child_new, ['parent']),
             ('parent', parent_root, parent_repo, parent_data, parent_new, ['children'])]
    return _assemble('link', side, specs)


def _build_unlink(child_root, child_repo, child_data,
                  parent_root, parent_repo, parent_data, side):
    if child_root == parent_root or child_data['id'] == parent_data['id']:
        raise ValueError('禁止自关联')
    child_new = deepcopy(child_data)
    parent_new = deepcopy(parent_data)
    if side in ('both', 'child'):
        existing = child_data.get('parent')
        if existing is not None:
            existing = dict(existing)
            _strict_ref(existing, 'parent')
            if not _matches(existing, parent_root, parent_data, parent_repo, child_repo):
                raise ValueError('父库声明不符')
            child_new.pop('parent', None)
    if side in ('both', 'parent'):
        entries = deepcopy(parent_data.get('children', []))
        matching = [entry for entry in entries if entry.get('id') == child_data['id']]
        if matching:
            if len(matching) != 1:
                raise ValueError('子库声明重复')
            if not _matches(matching[0], child_root, child_data, child_repo, parent_repo):
                raise ValueError('子库声明不符')
            entries = [entry for entry in entries if entry.get('id') != child_data['id']]
            if entries:
                parent_new['children'] = entries
            else:
                parent_new.pop('children', None)
    specs = [('child', child_root, child_repo, child_data, child_new, ['parent']),
             ('parent', parent_root, parent_repo, parent_data, parent_new, ['children'])]
    return _assemble('unlink', side, specs)


def _build_reparent(child_root, child_repo, child_data,
                    parent_root, parent_repo, parent_data, side):
    if child_root == parent_root or child_data['id'] == parent_data['id']:
        raise ValueError('禁止自关联')
    if parent_data['layer'] != _layer_parent(child_data['layer']):
        raise ValueError('父库须为相邻上层')
    if _chain_has(parent_root, parent_data, child_root, child_data['id']):
        raise ValueError('禁止归属环')
    current = child_data.get('parent')
    if current is None:
        raise ValueError('无现有父库，请使用 link')
    current = dict(current)
    old_root, old_repo, old_data = _locate(current, child_repo)
    if old_root == parent_root:
        raise ValueError('父库未变更，请使用 link 补齐')
    parent_ref = _locator(parent_root, parent_repo, parent_data, child_repo)
    child_ref = _locator(child_root, child_repo, child_data, parent_repo)
    old_child_ref = _locator(child_root, child_repo, child_data, old_repo)
    child_new = deepcopy(child_data)
    if side in ('all', 'child'):
        child_new['parent'] = parent_ref
    new_parent = deepcopy(parent_data)
    old_parent = deepcopy(old_data)
    if side == 'all':
        entries = deepcopy(parent_data.get('children', []))
        found = [entry for entry in entries if entry.get('id') == child_data['id']]
        if found:
            if len(found) != 1 or not _matches(
                    found[0], child_root, child_data, child_repo, parent_repo):
                raise ValueError('新父库子库声明冲突')
        else:
            entries.append(child_ref)
            new_parent['children'] = entries
        old_entries = deepcopy(old_data.get('children', []))
        old_found = [entry for entry in old_entries if entry.get('id') == child_data['id']]
        if old_found:
            if len(old_found) != 1 or not _matches(
                    old_found[0], child_root, child_data, child_repo, old_repo):
                raise ValueError('旧父库子库声明冲突')
            old_entries = [entry for entry in old_entries
                           if entry.get('id') != child_data['id']]
            if old_entries:
                old_parent['children'] = old_entries
            else:
                old_parent.pop('children', None)
        else:
            if not _matches(old_child_ref, child_root, child_data, child_repo, old_repo):
                raise ValueError('旧父库子库声明冲突')
    specs = [('parent', parent_root, parent_repo, parent_data, new_parent, ['children']),
             ('old_parent', old_root, old_repo, old_data, old_parent, ['children']),
             ('child', child_root, child_repo, child_data, child_new, ['parent'])]
    return _assemble('reparent', side, specs)


def preview(child, parent, *, action='link', side=None):
    """Preview a link, reparent or unlink plan for both libraries."""
    side = _validate_action(action, side)
    child_root, child_repo, child_data = _load(child)
    parent_root, parent_repo, parent_data = _load(parent)
    _check_metadata(child_data, str(child_root))
    _check_metadata(parent_data, str(parent_root))
    builder = {'link': _build_link, 'unlink': _build_unlink,
               'reparent': _build_reparent}[action]
    public, _ = builder(child_root, child_repo, child_data,
                        parent_root, parent_repo, parent_data, side)
    return public


def _preflight(writes):
    for spec in writes:
        repo = Path(spec['repo'])
        meta = repo / spec['file']
        if not os.access(repo, os.W_OK | os.X_OK):
            raise ValueError(f'仓库不可写: {repo}')
        if not os.access(meta.parent, os.W_OK | os.X_OK):
            raise ValueError(f'元数据目录不可写: {meta.parent}')


def _commit_writes(writes):
    groups = {}
    order = []
    for spec in writes:
        repo = spec['repo']
        if repo not in groups:
            groups[repo] = {'changes': {}, 'baseline': {}, 'labels': []}
            order.append(repo)
        group = groups[repo]
        group['changes'][spec['file']] = tx.File(
            spec['content'], mode=(spec['baseline'] or {}).get('mode', 0o644))
        group['baseline'][spec['file']] = spec['baseline']
        group['labels'].append(spec['label'])
    completed = []
    for repo in order:
        group = groups[repo]
        try:
            tx.commit(Path(repo), group['changes'], group['baseline'])
        except Exception as exc:
            done = [label for item in completed for label in item['labels']]
            message = f'部分失败：已写 {done}；未写 {group["labels"]}: {exc}'
            raise PartialWriteError(message, {'written': completed,
                                              'failed': group['labels']}) from exc
        completed.append({'repo': repo, 'labels': group['labels']})
    return completed


def apply(child, parent, approve, *, action='link', side=None):
    """Execute only an approved relation plan; keep successful sides on failure."""
    side = _validate_action(action, side)
    child_root, child_repo, child_data = _load(child)
    parent_root, parent_repo, parent_data = _load(parent)
    _check_metadata(child_data, str(child_root))
    _check_metadata(parent_data, str(parent_root))
    builder = {'link': _build_link, 'unlink': _build_unlink,
               'reparent': _build_reparent}[action]
    public, writes = builder(child_root, child_repo, child_data,
                             parent_root, parent_repo, parent_data, side)
    if not approve or approve != public['approval']:
        raise ValueError('缺少授权或计划已变化，请重新预览授权')
    _preflight(writes)
    if not writes:
        return {'operation': action, 'side': side, 'written': [], 'changed': False}
    completed = _commit_writes(writes)
    return {'operation': action, 'side': side, 'written': completed,
            'changed': True}


def _build_reference(consumer_root, consumer_repo, consumer_data,
                     target_root, target_repo, target_data, action):
    if consumer_root == target_root or consumer_data['id'] == target_data['id']:
        raise ValueError('禁止引用自身')
    target_ref = _locator(target_root, target_repo, target_data, consumer_repo)
    new_data = deepcopy(consumer_data)
    entries = deepcopy(consumer_data.get('references', []))
    matching = [entry for entry in entries if entry.get('id') == target_data['id']]
    if action == 'add':
        if matching:
            if len(matching) != 1 or not _matches(
                    matching[0], target_root, target_data, target_repo, consumer_repo):
                raise ValueError('引用声明冲突')
        else:
            entries.append(target_ref)
            new_data['references'] = entries
    elif action == 'remove':
        if matching:
            if len(matching) != 1 or not _matches(
                    matching[0], target_root, target_data, target_repo, consumer_repo):
                raise ValueError('引用声明冲突')
            entries = [entry for entry in entries
                       if entry.get('id') != target_data['id']]
            if entries:
                new_data['references'] = entries
            else:
                new_data.pop('references', None)
    else:
        raise ValueError('引用动作无效')
    public, writes = _assemble('reference-' + action, 'consumer', [
        ('consumer', consumer_root, consumer_repo, consumer_data, new_data,
         ['references'])])
    public['target'] = {'root': str(target_root), 'id': target_data['id'],
                        'layer': target_data['layer']}
    public['approval'] = lifecycle.approval_digest(
        {key: value for key, value in public.items() if key != 'approval'})
    return public, writes


def preview_reference(consumer, target, *, action='add'):
    consumer_root, consumer_repo, consumer_data = _load(consumer)
    target_root, target_repo, target_data = _load(target)
    _check_metadata(consumer_data, str(consumer_root))
    _check_metadata(target_data, str(target_root))
    public, _ = _build_reference(
        consumer_root, consumer_repo, consumer_data,
        target_root, target_repo, target_data, action)
    return public


def apply_reference(consumer, target, approve, *, action='add'):
    consumer_root, consumer_repo, consumer_data = _load(consumer)
    target_root, target_repo, target_data = _load(target)
    _check_metadata(consumer_data, str(consumer_root))
    _check_metadata(target_data, str(target_root))
    public, writes = _build_reference(
        consumer_root, consumer_repo, consumer_data,
        target_root, target_repo, target_data, action)
    if not approve or approve != public['approval']:
        raise ValueError('缺少授权或计划已变化，请重新预览授权')
    _preflight(writes)
    if not writes:
        return {'operation': 'reference-' + action, 'written': [], 'changed': False}
    completed = _commit_writes(writes)
    return {'operation': 'reference-' + action, 'written': completed,
            'changed': True}


__all__ = [
    'PartialWriteError', 'view', 'parent_status', 'child_statuses',
    'preview', 'apply', 'preview_reference', 'apply_reference',
]
