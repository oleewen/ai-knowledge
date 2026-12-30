"""Shared KB selection, identity and snapshot-bound write authorization."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import UUID

import yaml

from modules.core.foundation.common.filesystem import transaction as tx

LAYERS = ('enterprise', 'business', 'system', 'application')
META = 'knowledge.yaml'


def repository(location):
    path = Path(location).absolute()
    if '..' in path.parts or path.resolve() != path or '.git' in path.parts:
        raise ValueError('目标路径不安全')
    base = path if path.exists() else next(p for p in path.parents if p.exists())
    git = ['git', '-C', str(base)]
    repo = Path(subprocess.check_output([*git, 'rev-parse', '--show-toplevel'], text=True).rstrip('\n'))
    path.relative_to(repo)
    remotes = subprocess.run([*git, 'config', '--local', '--get-regexp', r'^remote\..+\.url$'],
                             capture_output=True, text=True)
    if remotes.returncode or not any(len(line.split()) > 1 for line in remotes.stdout.splitlines()):
        raise ValueError('须配置 Git 远端')
    return repo, sha256(remotes.stdout.encode()).hexdigest()


def approval_digest(plan):
    return sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def authorize(plan, approve):
    if plan['risk'] == 'read' and not plan['files'] and approve is None:
        return
    if not approve or approve != approval_digest(plan):
        raise ValueError('缺少授权或范围、快照变化，请重新预览授权')


class _UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        if len(mapping) != len(node.value):
            raise ValueError('元数据字段重复')
        return mapping


def _identity(value):
    if not isinstance(value, str) or not value.startswith('KB-') or str(UUID(value[3:])) != value[3:]:
        raise ValueError('无效 KB-UUID')


def _text(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def _valid_repository(value):
    if value == 'local':
        return True
    host = r'[\w-]+(?:\.[\w-]+)*'
    remote = re.fullmatch(
        rf'(?:(?:https://|ssh://(?:git@)?){host}(?::([0-9]{{1,5}}))?/|git@{host}:)'
        r'([\w.-]+(?:/[\w.-]+)*)', value)
    return bool(remote and 0 < int(remote[1] or '1') <= 65535
                and not {'.', '..'}.intersection(remote[2].split('/')))


def read_metadata(root):
    path = Path(root) / META
    if path.is_symlink() or not path.is_file():
        raise ValueError('缺少元数据或存在链接')
    try:
        data = yaml.load(path.read_bytes(), Loader=_UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError('元数据 YAML 无效') from exc
    if not isinstance(data, dict) or data.get('schemaVersion') != '1.0.0':
        raise ValueError('未知元数据版本，请迁移')
    _identity(data.get('id'))
    if not _text(data.get('name')) or data.get('layer') not in LAYERS:
        raise ValueError('元数据名称或层级无效')
    for field in ('parent', 'children', 'references'):
        if field not in data:
            continue
        refs = [data[field]] if field == 'parent' else data[field]
        if not isinstance(refs, list):
            raise ValueError('引用须为列表')
        for ref in refs:
            if not isinstance(ref, dict) or not all(_text(ref.get(k)) for k in ('repository', 'directory')):
                raise ValueError('引用信息不完整')
            _identity(ref.get('id'))
            if ref['id'] == data['id'] or not _valid_repository(ref['repository']):
                raise ValueError('引用自身或仓库定位无效')
            directory = ref['directory']
            if (directory != directory.strip() or any(c in directory for c in '\\:?#')
                    or directory != '.' and any(part in ('', '.', '..') for part in directory.split('/'))):
                raise ValueError('引用目录越界')
    return data


KB_CONFIG_KEYS = frozenset({
    'LIBRARY_ID', 'KNOWLEDGE_TYPE', 'SOURCE', 'BASELINE_VERSION',
    'BASELINE_COMMIT', 'MODEL_VERSION', 'MODEL_COMMIT', 'MODEL_SHA256',
    'NAME', 'SELF_ID',
})


def legacy_config_marker(path):
    """Return True when a .docsconfig still carries legacy KB structure.

    Non-KB settings left by migration are allowed to stay at their original
    location so other consumers keep working. Malformed or KB-key files are
    still treated as legacy markers and must be migrated first.
    """
    path = Path(path)
    if not os.path.lexists(path):
        return False
    if path.is_symlink() or not path.is_file():
        return True
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError):
        return True
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if '=' not in stripped:
            return True
        key = stripped.split('=', 1)[0].strip()
        if not key or key in KB_CONFIG_KEYS:
            return True
    return False


def _check_markers(directory):
    if tx.pending(directory):
        raise ValueError('存在中断事务，请先恢复')
    if legacy_config_marker(directory / '.docsconfig'):
        raise ValueError('旧结构须先迁移')
    if any(os.path.lexists(directory / marker) for marker in (
            '.kb-upgrade-pending.json', 'knowledge-links.yaml')):
        raise ValueError('旧结构须先迁移')


def snapshot(repo, root, required):
    """Capture paths, empty directories and file states before reading entry files."""
    root.relative_to(repo)
    names = set(required)
    directories = []
    for directory in (root, *root.parents):
        if directory != root and os.path.lexists(directory / META):
            raise ValueError('拒绝嵌套建库')
        _check_markers(directory)
        if directory == repo:
            break
    todo = [root] if root.exists() else []
    while todo:
        directory = todo.pop()
        if directory != root:
            _check_markers(directory)
        directories.append(str(directory.relative_to(repo)))
        for path in directory.iterdir():
            if path.name == '.git' and directory == repo:
                continue
            if path.is_symlink():
                raise ValueError(f'拒绝链接: {path}')
            if path.name == '.git' or path.name == META and directory != root:
                raise ValueError('嵌套仓库或库，范围冲突')
            if path.is_dir():
                todo.append(path)
            else:
                names.add(str(path.relative_to(repo)))
    return tx.snapshot(repo, sorted(names)), sorted(directories)


def select_library(location):
    """Select a containing KB, or a unique descendant from an explicit directory."""
    here = Path(location).absolute()
    repo, _ = repository(here)
    candidates = []
    for directory in (here, *here.parents):
        if os.path.lexists(directory / META):
            candidates.append(directory)
        if directory == repo:
            break
    if not candidates:
        todo = [here]
        while todo:
            directory = todo.pop()
            if os.path.lexists(directory / META):
                candidates.append(directory)
            for path in directory.iterdir():
                if path.name != '.git' and not path.is_symlink() and path.is_dir() and not (path / '.git').exists():
                    todo.append(path)
    if len(candidates) != 1:
        raise ValueError('选库歧义，请指定库目录' if candidates else '未找到知识库')
    read_metadata(candidates[0])
    return candidates[0]
