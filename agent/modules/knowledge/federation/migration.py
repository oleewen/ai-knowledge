"""Lossless migration of legacy KB layout to ``knowledge.yaml`` metadata.

Legacy libraries keep KB identity/state in ``.docsconfig`` and cross KB
relationships in ``knowledge-links.yaml``. The migration maps only known
legacy structure, preserves every non-KB setting and body file, verifies
identity/relationships/cross-view references, and keeps backup evidence.
"""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time
import uuid

import yaml

from modules.core.foundation.common.filesystem import transaction as tx
from modules.knowledge.distribution import lifecycle, resolution

META = lifecycle.META
LEGACY_MANIFEST = 'knowledge-links.yaml'
LEGACY_CONFIG = '.docsconfig'
BACKUP_ROOT = 'kb-migrate'
ENTRY_FIELDS = frozenset({
    'type', 'repository', 'path', 'dir', 'name', 'label', 'target_layer',
    'entity_ids',
})
ENTRY_TYPES = ('parent', 'child', 'meta', 'dependency')
KB_KEYS = frozenset(lifecycle.KB_CONFIG_KEYS | {
    'LIBRARY_NAME', 'SCHEMA_VERSION', 'FORMAT_VERSION', 'STRUCTURE_VERSION',
})
KNOWN_MODEL_VERSIONS = frozenset({'definitions-1', 'definitions-2', 'v1', 'v2'})
STRUCTURE_KEYS = ('SCHEMA_VERSION', 'FORMAT_VERSION', 'STRUCTURE_VERSION')
LAYERS = lifecycle.LAYERS
ID_PATTERN = re.compile(r'KB-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


class MigrationError(ValueError):
    """Migration failed; ``result`` contains evidence and rollback details."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result if result is not None else {}


def _sha(data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    return sha256(data).hexdigest()


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
            + '\n').encode('utf-8')


def _valid_id(value):
    if not isinstance(value, str) or not value.startswith('KB-'):
        return False
    try:
        return str(uuid.UUID(value[3:])) == value[3:]
    except (ValueError, AttributeError):
        return False


def _safe_target(value):
    root = Path(value).absolute()
    if '..' in root.parts or root.is_symlink() or '.git' in root.parts:
        raise MigrationError('目标路径不安全')
    try:
        if root.resolve() != root or not root.is_dir():
            raise MigrationError('目标目录不存在或不安全')
    except OSError as exc:
        raise MigrationError('目标目录不可访问') from exc
    return root


def _git_root(root):
    try:
        out = subprocess.check_output(
            ['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
            text=True, stderr=subprocess.PIPE).rstrip('\n')
    except (OSError, subprocess.CalledProcessError) as exc:
        raise MigrationError('目标不是 Git 仓库') from exc
    repo = Path(out)
    if repo.resolve() != repo or root != repo and repo not in root.parents:
        raise MigrationError('Git 仓库路径不安全')
    try:
        root.relative_to(repo)
    except ValueError as exc:
        raise MigrationError('目标不在仓库内') from exc
    return repo


def _git_dir(repo):
    try:
        out = subprocess.check_output(
            ['git', '-C', str(repo), 'rev-parse', '--absolute-git-dir'],
            text=True, stderr=subprocess.PIPE).rstrip('\n')
    except (OSError, subprocess.CalledProcessError) as exc:
        raise MigrationError('无法定位 Git 元数据目录') from exc
    path = Path(out)
    if path.is_symlink() or not path.is_dir():
        raise MigrationError('Git 元数据目录不安全')
    return path


def _state(path):
    path = Path(path)
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        return {'kind': 'symlink', 'target': os.readlink(path)}
    if not path.is_file():
        return {'kind': 'other'}
    return {'kind': 'file', 'sha256': _sha(path.read_bytes()),
            'mode': stat.S_IMODE(path.stat().st_mode)}


def _same(left, right):
    return left == right


def _read_config(path):
    if path.is_symlink() or not path.is_file():
        raise MigrationError('旧配置不是普通文件')
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise MigrationError('旧配置不可读取') from exc
    values = {}
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if '=' not in raw:
            raise MigrationError('未知旧配置格式')
        key, value = raw.split('=', 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise MigrationError('未知旧配置格式')
        if key in values:
            raise MigrationError(f'旧配置字段重复: {key}')
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        values[key] = value
    return text, values


def _remaining_config(text):
    """Keep non-KB settings; return None when nothing meaningful remains."""
    lines = text.splitlines()
    non_kb = False
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith('#'):
            continue
        key = stripped.split('=', 1)[0].strip()
        if key and key not in KB_KEYS:
            non_kb = True
            break
    if not non_kb:
        return None
    kept = []
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith('#') and '=' in raw:
            key = raw.split('=', 1)[0].strip()
            if key in KB_KEYS:
                continue
        kept.append(raw)
    while kept and not kept[-1].strip():
        kept.pop()
    return '\n'.join(kept) + '\n'


def _parse_manifest(path):
    if not os.path.lexists(path):
        return {'self': None, 'entries': []}
    if path.is_symlink() or not path.is_file():
        raise MigrationError('旧建联清单不是普通文件')
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise MigrationError('旧建联清单不可读取') from exc
    if not text.strip():
        return {'self': None, 'entries': []}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise MigrationError('未知旧建联清单格式') from exc
    if data is None:
        return {'self': None, 'entries': []}
    if not isinstance(data, dict):
        raise MigrationError('未知旧建联清单格式')
    unknown = set(data) - {'links', 'self'}
    if unknown:
        raise MigrationError(f'旧建联清单含未知字段: {sorted(unknown)[0]}')
    self_value = data.get('self')
    if self_value is not None:
        if not isinstance(self_value, dict):
            raise MigrationError('旧建联 self 格式无效')
        extra = set(self_value) - {'id', 'layer', 'name'}
        if extra:
            raise MigrationError(f'旧建联 self 含未知字段: {sorted(extra)[0]}')
        for key in self_value:
            if not isinstance(self_value[key], str) and self_value[key] is not None:
                raise MigrationError('旧建联 self 字段必须为字符串')
        if 'layer' in self_value and self_value['layer'] not in LAYERS:
            raise MigrationError('旧建联 self 层級无效')
    links = data.get('links', [])
    if links is None:
        links = []
    if not isinstance(links, list):
        raise MigrationError('旧建联 links 须为列表')
    entries = []
    for index, entry in enumerate(links):
        if not isinstance(entry, dict):
            raise MigrationError(f'旧建联条目 {index} 格式无效')
        extra = set(entry) - ENTRY_FIELDS
        if extra:
            raise MigrationError(f'旧建联条目含未知字段: {sorted(extra)[0]}')
        kind = entry.get('type')
        if kind not in ENTRY_TYPES:
            raise MigrationError('旧建联条目类型未知')
        for key in ('repository', 'path', 'dir'):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise MigrationError(f'旧建联条目缺少 {key}')
        if kind == 'dependency':
            if not isinstance(entry.get('name'), str) or not entry['name'].strip():
                raise MigrationError('旧建联 dependency 缺少 name')
            if entry.get('target_layer') not in LAYERS:
                raise MigrationError('旧建联 dependency target_layer 无效')
            ids = entry.get('entity_ids')
            if not isinstance(ids, list) or not ids or not all(
                    isinstance(item, str) and item for item in ids):
                raise MigrationError('旧建联 dependency entity_ids 无效')
        clean = {key: entry[key] for key in ENTRY_FIELDS if key in entry}
        clean['_index'] = index
        entries.append(clean)
    if sum(entry['type'] == 'parent' for entry in entries) > 1:
        raise MigrationError('旧建联存在多个 parent')
    return {'self': self_value, 'entries': entries}


def _layer(value, label='层级'):
    mapped = 'enterprise' if value == 'meta' else value
    if mapped not in LAYERS:
        raise MigrationError(f'未知{label}: {value}')
    return mapped


def _name_for(root, config, manifest):
    self_data = manifest.get('self') or {}
    candidates = [
        self_data.get('name'),
        config.get('NAME') if config else None,
        config.get('LIBRARY_NAME') if config else None,
    ]
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip()
    lib_id = (config or {}).get('LIBRARY_ID')
    if lib_id and not _valid_id(lib_id):
        return lib_id
    try:
        repo = _git_root(root)
    except MigrationError:
        repo = root
    return root.name if root == repo else repo.name


def _canonical_repository(repo):
    try:
        remotes = sorted(resolution.remote_urls(repo))
    except ValueError:
        return None
    if len(remotes) != 1:
        return None
    return remotes[0]


def _generated_id(name, repository, directory):
    seed = f'ai-knowledge-kb:{repository or ""}:{directory}:{name}'
    return 'KB-' + str(uuid.uuid5(uuid.NAMESPACE_URL, seed))


def _directory_label(root, repo):
    relative = root.relative_to(repo)
    return '.' if not relative.parts else relative.as_posix()


def _candidate_roots(workspace, current_root):
    if workspace is None:
        return []
    found = []
    for path, dirs, files in os.walk(workspace):
        dirs[:] = [name for name in sorted(dirs)
                   if name != '.git' and not (Path(path) / name).is_symlink()]
        here = Path(path)
        has_git = '.git' in files or '.git' in dirs
        has_marker = any(os.path.lexists(here / name)
                         for name in (META, LEGACY_MANIFEST, LEGACY_CONFIG))
        chosen = here
        if has_marker and os.path.lexists(here / LEGACY_CONFIG):
            try:
                _, values = _read_config(here / LEGACY_CONFIG)
                doc_dir = values.get('DOC_DIR')
                if doc_dir and doc_dir != '.':
                    resolution.directory_path(doc_dir)
                    doc_root = here / doc_dir
                    if doc_root.is_dir() and doc_root != here:
                        chosen = doc_root
                elif not doc_dir:
                    guess = here / 'docs'
                    if guess.is_dir() and (
                            os.path.lexists(guess / META)
                            or os.path.lexists(guess / LEGACY_MANIFEST)
                            or (guess / 'knowledge').is_dir()):
                        chosen = guess
            except (MigrationError, ValueError):
                chosen = here
        if has_git and has_marker:
            if chosen != current_root and chosen not in found:
                found.append(chosen)
        elif has_marker and chosen != current_root and chosen not in found:
            if not (has_git and chosen != here):
                found.append(chosen)
    return sorted(found)


def _legacy_id_at(root, repo):
    """Read an existing stable identity without generating one."""
    meta = root / META
    if meta.is_file() and not meta.is_symlink():
        try:
            data = lifecycle.read_metadata(root)
            return data['id']
        except ValueError:
            pass
    configs = [root / LEGACY_CONFIG]
    if repo != root:
        configs.append(repo / LEGACY_CONFIG)
    values = {}
    for path in configs:
        if path.is_file() and not path.is_symlink():
            try:
                _, parsed = _read_config(path)
            except MigrationError:
                continue
            values = parsed
            break
    manifest = {'self': None}
    for path in (root / LEGACY_MANIFEST,):
        if path.is_file() and not path.is_symlink():
            try:
                manifest = _parse_manifest(path)
            except MigrationError:
                manifest = {'self': None}
    self_data = manifest.get('self') or {}
    if _valid_id(self_data.get('id')):
        return self_data['id']
    if _valid_id(values.get('SELF_ID')):
        return values['SELF_ID']
    if _valid_id(values.get('LIBRARY_ID')):
        return values['LIBRARY_ID']
    return None


def _external_references(workspace, current_root, identifiers):
    referenced = {identifier: [] for identifier in identifiers if identifier}
    if not identifiers or workspace is None:
        return referenced
    roots = _candidate_roots(workspace, current_root)
    if current_root not in roots:
        roots.append(current_root)
    for root in roots:
        is_current = root == current_root
        meta = root / META
        if not is_current and meta.is_file() and not meta.is_symlink():
            try:
                data = lifecycle.read_metadata(root)
            except ValueError:
                data = None
            if data:
                refs = list(data.get('children', [])) + list(data.get('references', []))
                if data.get('parent'):
                    refs.append(data['parent'])
                for ref in refs:
                    identifier = ref.get('id')
                    if identifier in referenced:
                        relative = meta.relative_to(workspace).as_posix()
                        if relative not in referenced[identifier]:
                            referenced[identifier].append(relative)
        for path, dirs, files in os.walk(root):
            dirs[:] = [name for name in sorted(dirs)
                       if name != '.git' and not (Path(path) / name).is_symlink()]
            for name in sorted(files):
                file = Path(path) / name
                if file.is_symlink() or not file.is_file() or file.suffix != '.md':
                    continue
                try:
                    text = file.read_text(encoding='utf-8')
                except (OSError, UnicodeError):
                    continue
                for identifier in referenced:
                    if identifier in text:
                        relative = file.relative_to(workspace).as_posix()
                        if relative not in referenced[identifier]:
                            referenced[identifier].append(relative)
    return referenced


def _choose_identity(root, repo, config, manifest):
    values = config or {}
    self_data = manifest.get('self') or {}
    self_id = self_data.get('id') if _valid_id(self_data.get('id')) else None
    if self_id is None and _valid_id(values.get('SELF_ID')):
        self_id = values['SELF_ID']
    library_id = values.get('LIBRARY_ID') if _valid_id(values.get('LIBRARY_ID')) else None
    name = _name_for(root, values, manifest)
    try:
        workspace = resolution.workspace_root(None)
    except ValueError as exc:
        raise MigrationError('缺少 WORK_SPACE，无法核查身份引用与重号') from exc
    source = ''
    if self_id and library_id and self_id != library_id:
        refs = _external_references(workspace, root, [self_id, library_id])
        used_self = bool(refs[self_id])
        used_lib = bool(refs[library_id])
        if used_self and used_lib:
            raise MigrationError('双身份均被引用，无法无损选择')
        if used_lib and not used_self:
            chosen, source = library_id, 'LIBRARY_ID'
        else:
            chosen, source = self_id, 'self.id'
    elif self_id:
        chosen, source = self_id, 'self.id'
    elif library_id:
        chosen, source = library_id, 'LIBRARY_ID'
    else:
        legacy_ids = [
            candidate for candidate in (
                self_data.get('id'), values.get('SELF_ID'),
                values.get('LIBRARY_ID'),
            )
            if isinstance(candidate, str) and candidate.strip()
            and not _valid_id(candidate)
        ]
        if legacy_ids:
            refs = _external_references(workspace, root, legacy_ids)
            for legacy_id in legacy_ids:
                if refs[legacy_id]:
                    raise MigrationError('旧身份仍被引用，无法无损生成新身份')
        repository = _canonical_repository(repo)
        directory = _directory_label(root, repo)
        chosen = _generated_id(name, repository, directory)
        source = 'name-generated' if (
            self_data.get('name') or values.get('NAME') or values.get('LIBRARY_NAME')
            or (values.get('LIBRARY_ID') and not _valid_id(values.get('LIBRARY_ID')))
        ) else 'generated'
    duplicate = []
    for other in _candidate_roots(workspace, root):
        _, other_repo = _layout_repo(other)
        if other_repo is None:
            continue
        if _legacy_id_at(other, other_repo) == chosen:
            duplicate.append(str(other))
    if duplicate:
        raise MigrationError('独立知识库身份重号: ' + duplicate[0])
    return {'id': chosen, 'name': name, 'source': source,
            'self_id': self_data.get('id'), 'library_id': values.get('LIBRARY_ID')}


def _layout_repo(root):
    try:
        repo = _git_root(root)
    except MigrationError:
        return root, None
    return root, repo


def _resolve_target_root(value):
    target = _safe_target(value)
    repo = _git_root(target)
    config_path = None
    for candidate in (target / LEGACY_CONFIG, repo / LEGACY_CONFIG):
        if os.path.lexists(candidate):
            config_path = candidate
            break
    if config_path is None:
        return target, repo, None
    if config_path.is_symlink() or not config_path.is_file():
        raise MigrationError('旧配置不是普通文件')
    _, values = _read_config(config_path)
    doc_dir = values.get('DOC_DIR')
    if doc_dir:
        try:
            resolution.directory_path(doc_dir)
        except ValueError as exc:
            raise MigrationError('旧配置 DOC_DIR 无效') from exc
        doc_root = repo / doc_dir if doc_dir != '.' else repo
        if target == repo and doc_root != repo and doc_root.is_dir():
            target = doc_root
        elif target != doc_root and not (target / META).is_file():
            raise MigrationError('目标目录与旧配置 DOC_DIR 不符')
    return target, repo, config_path


def _parse_repository(value):
    canonical = resolution.canonical_remote(value)
    if canonical is None:
        raise MigrationError('旧建联 repository 无效或含凭据')
    return canonical


def _resolve_legacy_path(value, workspace):
    text = value.strip()
    if text == '${WORK_SPACE}':
        base = workspace
    elif text.startswith('${WORK_SPACE}/'):
        if workspace is None:
            raise MigrationError('缺少 WORK_SPACE，无法解析旧建联路径')
        base = workspace / text[len('${WORK_SPACE}/'):]
    elif text.startswith('${WORK_SPACE}'):
        raise MigrationError('旧建联路径无效')
    elif os.path.isabs(text):
        base = Path(text)
    else:
        raise MigrationError('旧建联路径缺少 WORK_SPACE 前缀')
    if '..' in base.parts or base.is_symlink():
        raise MigrationError('旧建联路径越界')
    try:
        resolved = base.resolve()
    except OSError as exc:
        raise MigrationError('旧建联路径不可解析') from exc
    if resolved != base or not resolved.is_dir():
        raise MigrationError('旧建联目标目录不存在或含链接')
    if workspace is not None:
        try:
            resolved.relative_to(workspace)
        except ValueError as exc:
            raise MigrationError('旧建联目标不在 WORK_SPACE 内') from exc
    return resolved


def _target_identity(target_root, target_repo):
    for candidate in (target_root / META,):
        if candidate.is_file() and not candidate.is_symlink():
            try:
                return lifecycle.read_metadata(target_root)['id']
            except ValueError:
                pass
    configs = [target_root / LEGACY_CONFIG]
    if target_repo != target_root:
        configs.append(target_repo / LEGACY_CONFIG)
    values = {}
    for path in configs:
        if path.is_file() and not path.is_symlink():
            try:
                _, values = _read_config(path)
                break
            except MigrationError:
                pass
    manifest = {'self': None}
    manifest_path = target_root / LEGACY_MANIFEST
    if manifest_path.is_file() and not manifest_path.is_symlink():
        try:
            manifest = _parse_manifest(manifest_path)
        except MigrationError:
            pass
    existing = _legacy_id_at(target_root, target_repo)
    if existing:
        return existing
    name = _name_for(target_root, values, manifest)
    repository = _canonical_repository(target_repo)
    directory = _directory_label(target_root, target_repo)
    return _generated_id(name, repository, directory)


def _target_layer(target_root, target_repo):
    manifest_path = target_root / LEGACY_MANIFEST
    if manifest_path.is_file() and not manifest_path.is_symlink():
        try:
            manifest = _parse_manifest(manifest_path)
        except MigrationError:
            manifest = {'self': None}
        layer = (manifest.get('self') or {}).get('layer')
        if layer:
            return _layer(layer, '目标库层级')
    configs = [target_root / LEGACY_CONFIG]
    if target_repo != target_root:
        configs.append(target_repo / LEGACY_CONFIG)
    for path in configs:
        if path.is_file() and not path.is_symlink():
            try:
                _, values = _read_config(path)
            except MigrationError:
                continue
            if values.get('KNOWLEDGE_TYPE'):
                return _layer(values['KNOWLEDGE_TYPE'], '目标库层级')
    if (target_root / META).is_file() and not (target_root / META).is_symlink():
        try:
            return lifecycle.read_metadata(target_root)['layer']
        except ValueError:
            pass
    return None


def _resolve_entry(entry, current_root, current_repo, workspace):
    repository = _parse_repository(entry['repository'])
    base = _resolve_legacy_path(entry['path'], workspace)
    directory = entry['dir']
    try:
        resolution.directory_path(directory)
    except ValueError as exc:
        raise MigrationError('旧建联目录无效') from exc
    target_repo = _git_root(base)
    if base == target_repo:
        target_root = target_repo if directory == '.' else target_repo / directory
    elif directory != '.' and base == target_repo / directory:
        target_root = base
    else:
        raise MigrationError('旧建联 path 不是仓库根目录')
    if target_root.is_symlink():
        raise MigrationError('旧建联目标含链接')
    if not target_root.is_dir():
        raise MigrationError('旧建联目标目录不存在')
    if target_root == current_root:
        raise MigrationError('旧建联存在自关联')
    if target_repo == current_repo:
        locator_repo = 'local'
    else:
        try:
            remotes = resolution.remote_urls(target_repo)
        except ValueError as exc:
            raise MigrationError('旧建联目标仓库无有效远端') from exc
        if repository not in remotes:
            raise MigrationError('旧建联目标仓库与登记 repository 不符')
        locator_repo = repository
    target_id = _target_identity(target_root, target_repo)
    locator = {
        'id': target_id, 'repository': locator_repo,
        'directory': _directory_label(target_root, target_repo),
    }
    return locator, _target_layer(target_root, target_repo)


def _validate_relations(metadata):
    own = metadata['id']
    parent = metadata.get('parent')
    children = metadata.get('children', [])
    references = metadata.get('references', [])
    seen = set()
    for label, items in (('children', children), ('references', references)):
        for item in items:
            if item['id'] == own:
                raise MigrationError('关系引用自身')
            if item['id'] in seen:
                raise MigrationError('关系身份重复或冲突')
            seen.add(item['id'])
    if parent:
        if parent['id'] == own:
            raise MigrationError('关系引用自身')
        if parent['id'] in seen:
            raise MigrationError('关系身份重复或冲突')
    return True


def _document_digest(root):
    base = root
    result = {}
    if not base.is_dir():
        return result
    for path, dirs, files in os.walk(base):
        dirs[:] = [name for name in sorted(dirs)
                   if name != '.git' and not (Path(path) / name).is_symlink()]
        for name in sorted(files):
            file = Path(path) / name
            if file.is_symlink() or not file.is_file() or file.suffix != '.md':
                continue
            relative = file.relative_to(root).as_posix()
            result[relative] = _sha(file.read_bytes())
    return result


def _reference_digest(root):
    refs = {}
    base = root
    if not base.is_dir():
        return refs
    for path, dirs, files in os.walk(base):
        dirs[:] = [name for name in sorted(dirs)
                   if name != '.git' and not (Path(path) / name).is_symlink()]
        for name in sorted(files):
            file = Path(path) / name
            if file.is_symlink() or not file.is_file() or file.suffix != '.md':
                continue
            relative = file.relative_to(root).as_posix()
            try:
                text = file.read_text(encoding='utf-8')
            except (OSError, UnicodeError):
                continue
            ids = sorted(set(ID_PATTERN.findall(text)))
            links = sorted(set(re.findall(r'\[[^\]]+\]\(([^)]+)\)', text)))
            refs[relative] = {'ids': ids, 'links': links}
    return refs


def _render_meta(metadata):
    payload = {
        'schemaVersion': '1.0.0',
        'id': metadata['id'],
        'name': metadata['name'],
        'layer': metadata['layer'],
    }
    for field in ('parent', 'children', 'references'):
        if metadata.get(field):
            payload[field] = metadata[field]
    return yaml.safe_dump(payload, allow_unicode=True, sort_keys=False).encode('utf-8')


def _plan_files(root, repo, config_path, manifest_path, metadata, config_text):
    files = {}
    repo_rel = lambda path: path.relative_to(repo).as_posix()
    meta_path = root / META
    files[repo_rel(meta_path)] = {
        'path': str(meta_path), 'before': _state(meta_path),
        'after_bytes': _render_meta(metadata),
    }
    if config_path is not None:
        remaining = _remaining_config(config_text)
        if remaining is None:
            files[repo_rel(config_path)] = {
                'path': str(config_path), 'before': _state(config_path),
                'after_bytes': None,
            }
        elif remaining != config_text:
            files[repo_rel(config_path)] = {
                'path': str(config_path), 'before': _state(config_path),
                'after_bytes': remaining.encode('utf-8'),
            }
    if manifest_path is not None and os.path.lexists(manifest_path):
        files[repo_rel(manifest_path)] = {
            'path': str(manifest_path), 'before': _state(manifest_path),
            'after_bytes': None,
        }
    for value in files.values():
        value['after'] = _bytes_state(value['after_bytes'], value['before'])
    return files


def _bytes_state(data, before):
    if data is None:
        return None
    mode = before.get('mode', 0o644) if before and before.get('kind') == 'file' else 0o644
    return {'kind': 'file', 'sha256': _sha(data), 'mode': mode}


def _public(files):
    return {
        key: {'before': value['before'], 'after': value['after']}
        for key, value in sorted(files.items())
    }


def _build_plan(target_input):
    root, repo, config_path = _resolve_target_root(target_input)
    _validate_repo_remote(repo, root)
    pending = _latest_batch(repo, root, {'writing', 'interrupted'})
    if pending:
        raise MigrationError(
            '存在中断迁移，请先使用同一授权回退', {'batch': pending.get('id')})
    if os.path.lexists(root / LEGACY_MANIFEST) and (root / LEGACY_MANIFEST).is_symlink():
        raise MigrationError('旧建联清单不是普通文件')
    if os.path.lexists(root / META):
        if (root / META).is_symlink() or not (root / META).is_file():
            raise MigrationError('现有元数据不是普通文件')
        try:
            current = lifecycle.read_metadata(root)
        except ValueError as exc:
            raise MigrationError('未知现有元数据版本或格式') from exc
        legacy_config = config_path is not None and _has_kb_keys(config_path)
        if legacy_config or os.path.lexists(root / LEGACY_MANIFEST):
            raise MigrationError('新旧结构并存，请先核实')
        compatible = {
            'operation': 'kb-migrate', 'status': 'compatible',
            'target': str(root), 'repo': str(repo),
            'identity': {'id': current['id'], 'name': current['name'],
                         'layer': current['layer'], 'source': 'current'},
            'metadata': current, 'files': {},
            'changes': [], 'preserved_config': None, 'writes': False,
            'body_digest': _document_digest(root),
            'references': _reference_digest(root),
            'verification': {'schema': '1.0.0', 'relations': True,
                             'cross_view_references': True},
        }
        compatible['approval'] = lifecycle.approval_digest(compatible)
        return compatible, {}
    if config_path is None:
        raise MigrationError('无法识别旧结构：缺少 .docsconfig 与 knowledge.yaml')
    config_text, values = _read_config(config_path)
    for key in STRUCTURE_KEYS:
        value = values.get(key)
        if value is not None and value not in ('1', '1.0.0'):
            raise MigrationError(f'未知结构版本: {value}')
    model_version = values.get('MODEL_VERSION')
    if model_version is not None and model_version not in KNOWN_MODEL_VERSIONS:
        raise MigrationError(f'未知模型版本: {model_version}')
    if values.get('KNOWLEDGE_TYPE') is None:
        raise MigrationError('旧配置缺少 KNOWLEDGE_TYPE')
    kind_layer = _layer(values['KNOWLEDGE_TYPE'], '知识库层级')
    manifest_path = root / LEGACY_MANIFEST
    manifest = _parse_manifest(manifest_path)
    self_data = manifest.get('self') or {}
    self_layer = self_data.get('layer')
    if self_layer:
        self_layer = _layer(self_layer, 'self 层级')
        if self_layer != kind_layer:
            raise MigrationError('旧配置与 self 层级冲突')
    metadata_base = {'id': '', 'name': '', 'layer': kind_layer}
    identity = _choose_identity(root, repo, values, manifest)
    metadata = {
        'schemaVersion': '1.0.0', 'id': identity['id'],
        'name': identity['name'], 'layer': kind_layer,
    }
    if not metadata['name'] or not metadata['name'].isprintable():
        raise MigrationError('知识库名称无效')
    try:
        workspace = resolution.workspace_root(None)
    except ValueError as exc:
        raise MigrationError('缺少 WORK_SPACE，无法核查关系目标') from exc
    mapped = {'parent': None, 'children': [], 'references': []}
    layer_index = LAYERS.index(kind_layer)
    for entry in manifest['entries']:
        kind = entry['type']
        if kind == 'meta':
            continue
        ref, target_layer = _resolve_entry(entry, root, repo, workspace)
        if kind == 'parent':
            if layer_index == 0:
                raise MigrationError('该层级没有上层父库')
            if target_layer is not None and target_layer != LAYERS[layer_index - 1]:
                raise MigrationError('父库层级非相邻上层')
            mapped['parent'] = ref
        elif kind == 'child':
            if layer_index == len(LAYERS) - 1:
                raise MigrationError('该层级没有下层子库')
            if target_layer is not None and target_layer != LAYERS[layer_index + 1]:
                raise MigrationError('子库层级非相邻下层')
            mapped['children'].append(ref)
        elif kind == 'dependency':
            if entry.get('target_layer') and target_layer is not None and entry['target_layer'] != target_layer:
                raise MigrationError('依赖目标层级与登记不符')
            mapped['references'].append(ref)
    for field in ('children', 'references'):
        seen = set()
        for ref in mapped[field]:
            if ref['id'] in seen:
                raise MigrationError('关系身份重复或冲突')
            seen.add(ref['id'])
    if mapped['parent'] and mapped['parent']['id'] in {
            ref['id'] for field in ('children', 'references') for ref in mapped[field]}:
        raise MigrationError('关系身份重复或冲突')
    if mapped['parent']:
        metadata['parent'] = mapped['parent']
    if mapped['children']:
        metadata['children'] = mapped['children']
    if mapped['references']:
        metadata['references'] = mapped['references']
    _validate_relations(metadata)
    files = _plan_files(root, repo, config_path, manifest_path, metadata, config_text)
    preserved = _remaining_config(config_text)
    body_before = _document_digest(root)
    refs_before = _reference_digest(root)
    legacy_summary = {
        'config': str(config_path),
        'manifest': str(manifest_path) if os.path.lexists(manifest_path) else None,
        'links': [
            {'type': entry['type'], 'index': entry['_index']}
            for entry in manifest['entries']
        ],
    }
    body_digest = body_before
    references = refs_before
    plan = {
        'operation': 'kb-migrate', 'status': 'ready',
        'target': str(root), 'repo': str(repo),
        'identity': identity, 'metadata': metadata,
        'legacy': legacy_summary,
        'files': _public(files),
        'changes': sorted(files),
        'preserved_config': preserved,
        'writes': True,
        'body_digest': body_digest,
        'references': references,
        'ownership': {
            'parent': mapped['parent'],
            'children': mapped['children'],
            'references': mapped['references'],
        },
        'verification': {
            'schema': '1.0.0',
            'body_unchanged': True,
            'relations': True,
            'cross_view_references': True,
            'references_digest': _sha(json.dumps(refs_before, sort_keys=True)),
        },
    }
    plan['approval'] = lifecycle.approval_digest(plan)
    return plan, files


def _validate_repo_remote(repo, root):
    try:
        lifecycle.repository(root)
    except (ValueError, StopIteration) as exc:
        raise MigrationError(f'目标仓库缺少有效 Git 远端: {exc}') from exc


def _has_kb_keys(path):
    try:
        _, values = _read_config(path)
    except MigrationError:
        return True
    return any(key in KB_KEYS for key in values)


def _clean_plan(plan):
    return {key: value for key, value in plan.items() if not key.startswith('_')}


def preview(target):
    plan, _ = _build_plan(target)
    return _clean_plan(plan)


def _batch_dir(repo):
    base = _git_dir(repo) / BACKUP_ROOT
    batches = base / 'batches'
    backups = base / 'backups'
    for path in (base, batches, backups):
        if path.is_symlink():
            raise MigrationError('迁移记录目录含链接')
        path.mkdir(parents=True, exist_ok=True)
    return batches, backups


def _load_batches(repo, target):
    batches_dir = _git_dir(repo) / BACKUP_ROOT / 'batches'
    records = []
    if batches_dir.is_symlink() or not batches_dir.is_dir():
        return records
    for path in sorted(batches_dir.glob('*.json')):
        if path.is_symlink():
            continue
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if record.get('target') == str(target):
            record['_record_path'] = str(path)
            records.append(record)
    return records


def _latest_batch(repo, target, statuses=None):
    records = _load_batches(repo, target)
    if statuses is not None:
        records = [record for record in records if record.get('status') in statuses]
    if not records:
        return None
    return max(records, key=lambda item: item.get('created_ns', 0))


def _write_record(path, record):
    temp = path.with_name(path.name + '.tmp')
    if temp.is_symlink():
        raise MigrationError('迁移记录临时文件含链接')
    temp.write_bytes(_json_bytes(record))
    os.replace(temp, path)


def _atomic_write(path, data, mode=0o644):
    path = Path(path)
    if path.is_symlink():
        raise MigrationError('拒绝写入符号链接')
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.{path.name}.kb-migrate.tmp-{os.getpid()}')
    if temp.is_symlink():
        raise MigrationError('临时文件路径含链接')
    with open(temp, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(temp, mode)
    os.replace(temp, path)


def _backup_file(path, backup_path):
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, backup_path)
    os.chmod(backup_path, stat.S_IMODE(path.stat().st_mode))


def _apply(target, approve, checkpoint=None):
    if not approve:
        raise MigrationError('缺少迁移授权，请先预览')
    plan, files = _build_plan(target)
    root = Path(plan['target'])
    repo = Path(plan['repo'])
    if not plan['writes']:
        latest_applied = _latest_batch(repo, root, {'applied'})
        if approve != plan['approval'] and not (
                latest_applied and latest_applied.get('approval') == approve):
            raise MigrationError('缺少授权或范围、快照变化，请重新预览授权')
        return {
            'changed': False, 'operation': 'kb-migrate', 'status': 'compatible',
            'target': str(root), 'approval': plan['approval'],
            'identity': plan['identity'], 'files': {},
            'verification': plan['verification'],
            'body_digest': plan['body_digest'],
            'references': plan['references'],
        }
    if approve != plan['approval']:
        raise MigrationError('缺少授权或范围、快照变化，请重新预览授权')
    batches, backups = _batch_dir(repo)
    before_body = _document_digest(root)
    before_refs = _reference_digest(root)
    batch_id = f"{plan['approval'][:16]}-{os.urandom(4).hex()}"
    backup_dir = backups / batch_id
    record_path = batches / f'{batch_id}.json'
    record = {
        'id': batch_id, 'target': str(root), 'repo': str(repo),
        'approval': plan['approval'], 'created_ns': time.time_ns(),
        'status': 'writing', 'backup_dir': str(backup_dir),
        'identity': plan['identity'], 'metadata': plan['metadata'],
        'files': {}, 'verification': plan['verification'],
        'body_digest': plan['body_digest'], 'references': plan['references'],
        'preserved_config': plan['preserved_config'],
    }
    for relative, value in files.items():
        before = value['before']
        after = value['after']
        backup = None
        if before and before.get('kind') == 'file':
            backup = backup_dir / 'files' / relative
            _backup_file(Path(value['path']), backup)
        record['files'][relative] = {
            'path': value['path'], 'before': before, 'after': after,
            'backup': str(backup) if backup else None,
        }
    _write_record(record_path, record)
    written = []
    try:
        order = sorted(files, key=lambda relative: (
            0 if Path(relative).name == META else 1, relative))
        for relative in order:
            item = record['files'][relative]
            current = _state(Path(item['path']))
            if not _same(current, item['before']):
                raise MigrationError('文件在授权后被外部修改，停止迁移')
            if item['after'] is None:
                path = Path(item['path'])
                if os.path.lexists(path):
                    path.unlink()
            else:
                _atomic_write(Path(item['path']), files[relative]['after_bytes'],
                              item['after'].get('mode', 0o644))
            written.append(relative)
            if checkpoint is not None:
                checkpoint(relative, 'written')
        _verify_applied(plan, root, repo, files, before_body, before_refs)
        batch = _latest_batch(repo, root, {'writing'})
        if batch and batch.get('id') == batch_id:
            record['status'] = 'applied'
            record['written'] = written
            record['applied_ns'] = time.time_ns()
            record['result'] = {
                'changed': True, 'target': str(root),
                'approval': plan['approval'],
                'identity': plan['identity'],
                'files': sorted(files), 'verification': plan['verification'],
                'backup': str(backup_dir),
            }
            _write_record(record_path, record)
        return {
            'changed': True, 'operation': 'kb-migrate', 'status': 'migrated',
            'target': str(root), 'approval': plan['approval'],
            'identity': plan['identity'], 'metadata': plan['metadata'],
            'files': sorted(files), 'backup': str(backup_dir),
            'batch': batch_id, 'verification': plan['verification'],
            'body_digest': plan['body_digest'],
            'references': plan['references'],
        }
    except BaseException as exc:
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            record['status'] = 'interrupted'
            record['error'] = '迁移被中断'
            _write_record(record_path, record)
            raise
        if isinstance(exc, Exception):
            record['error'] = str(exc)
        else:
            record['error'] = type(exc).__name__
        rollback_result = _rollback_record(repo, root, record, record_path,
                                          auto=True)
        result = {
            'changed': bool(written), 'operation': 'kb-migrate',
            'status': 'failed', 'target': str(root),
            'approval': plan['approval'], 'identity': plan['identity'],
            'error': str(exc), 'batch': batch_id,
            'rollback': rollback_result,
            'evidence': str(record_path),
        }
        if isinstance(exc, MigrationError):
            raise MigrationError(str(exc), result) from exc
        raise MigrationError(f'迁移失败: {exc}', result) from exc


def _read_backup_bytes(item, backup_dir):
    backup = Path(item['backup']) if item.get('backup') else None
    if backup is None or backup.is_symlink() or not backup.is_file():
        raise MigrationError('迁移备份缺失')
    return backup.read_bytes()


def _verify_applied(plan, root, repo, files, before_body, before_refs):
    try:
        current = lifecycle.read_metadata(root)
    except ValueError as exc:
        raise MigrationError('迁移后元数据校验失败') from exc
    if current != plan['metadata']:
        raise MigrationError('迁移后元数据与本批计划不符')
    for relative, item in files.items():
        if not _same(_state(Path(item['path'])), item['after']):
            raise MigrationError(f'迁移后文件状态不符: {relative}')
    if (root / LEGACY_MANIFEST).exists():
        raise MigrationError('迁移后旧建联清单仍存在')
    if _document_digest(root) != before_body:
        raise MigrationError('迁移后正文摘要变化')
    if _reference_digest(root) != before_refs:
        raise MigrationError('迁移后跨视角引用变化')
    _validate_relations(current)


def apply(target, approve, *, checkpoint=None):
    if not approve:
        raise MigrationError('缺少迁移授权，请先预览')
    _, repo, _ = _resolve_target_root(target)
    with tx.exclusive(Path(repo)):
        return _apply(target, approve, checkpoint=checkpoint)


def _rollback_record(repo, root, record, record_path, auto=False):
    result = {
        'changed': False, 'restored': [], 'already': [],
        'preserved_external': [], 'missing_backup': [],
        'backup': record.get('backup_dir'),
    }
    # Preflight backups before touching any file.
    for relative, item in record.get('files', {}).items():
        if item.get('before') is None:
            continue
        backup = Path(item['backup']) if item.get('backup') else None
        if backup is None or backup.is_symlink() or not backup.is_file():
            result['missing_backup'].append(relative)
    if result['missing_backup']:
        raise MigrationError('回退备份缺失，未修改任何文件', result)
    touched = []
    for relative in reversed(list(record.get('files', {}))):
        item = record['files'][relative]
        path = Path(item['path'])
        current = _state(path)
        if _same(current, item['before']):
            result['already'].append(relative)
            continue
        if not _same(current, item['after']):
            result['preserved_external'].append({
                'path': relative, 'current': current,
                'expected_after': item['after'],
            })
            continue
        touched.append(relative)
    for relative in touched:
        item = record['files'][relative]
        path = Path(item['path'])
        if item['before'] is None:
            if os.path.lexists(path):
                path.unlink()
        else:
            data = _read_backup_bytes(item, record.get('backup_dir'))
            _atomic_write(path, data, item['before'].get('mode', 0o644))
        result['restored'].append(relative)
        result['changed'] = True
    for relative in result['restored']:
        item = record['files'][relative]
        if not _same(_state(Path(item['path'])), item['before']):
            raise MigrationError('回退后文件状态校验失败', result)
    record['status'] = 'rolled_back'
    record['rollback'] = {
        'auto': auto, 'restored': result['restored'],
        'already': result['already'],
        'preserved_external': result['preserved_external'],
        'rolled_back_ns': time.time_ns(),
    }
    if 'error' in record:
        record.setdefault('errors', []).append(record['error'])
    _write_record(record_path, record)
    return result


def rollback(target, approve):
    if not approve:
        raise MigrationError('缺少回退授权，请先提供迁移授权摘要')
    root, repo, _ = _resolve_target_root(target)
    with tx.exclusive(Path(repo)):
        _validate_repo_remote(repo, root)
        record = _latest_batch(repo, root, {'writing', 'interrupted', 'applied'})
        if record is None:
            raise MigrationError('没有可回退的迁移批次')
        if record.get('approval') != approve:
            raise MigrationError('缺少授权或范围变化，请重新确认回退')
        _batch_dir(repo)
        record_path = Path(record.pop('_record_path'))
        result = _rollback_record(repo, root, record, record_path, auto=False)
        result.update({
            'operation': 'kb-migrate', 'status': 'rolled_back',
            'target': str(root), 'approval': approve,
            'batch': record.get('id'), 'evidence': str(record_path),
        })
        return result
