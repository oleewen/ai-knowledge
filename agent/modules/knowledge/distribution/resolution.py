"""Resolve KB references in WORK_SPACE and read local or committed snapshots."""
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit

from .lifecycle import META, _identity, _valid_repository, read_metadata

_HEX_COMMIT = re.compile(r'[0-9a-f]{40}(?:[0-9a-f]{24})?')
_SOURCE_REF = re.compile(r'[A-Za-z0-9][A-Za-z0-9._/-]*')


class Snapshot:
    """A verified local working copy or a committed remote snapshot."""

    def __init__(self, root, metadata, *, commit=None, source='local',
                 formal=False, branch=None, scratch=None):
        self.root = Path(root)
        self.metadata = metadata
        self.commit = commit
        self.source = source
        self.formal = formal
        self.branch = branch
        self._scratch = Path(scratch) if scratch is not None else None

    def close(self):
        if self._scratch is not None:
            shutil.rmtree(self._scratch, ignore_errors=True)
            self._scratch = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def _git_env():
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('GIT_') or k in {
               'GIT_ALLOW_PROTOCOL', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM'}}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1', GIT_OPTIONAL_LOCKS='0')
    return env


def _run_git(cwd, *args):
    command = ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false']
    if cwd is not None:
        command.extend(['-C', str(cwd)])
    command.extend(args)
    result = subprocess.run(command, env=_git_env(), capture_output=True)
    if result.returncode:
        raise ValueError('Git 操作失败，请检查仓库、远端和权限')
    return result.stdout


def _git(repo, *args):
    return _run_git(repo, *args)


def _canonical_remote(url):
    if not isinstance(url, str):
        return None
    text = url.strip().rstrip('/')
    if not text or any(ord(char) < 32 for char in text):
        return None
    if text.startswith('git@') and '://' not in text and ':' in text:
        host, path = text[4:].split(':', 1)
        if not host or not path:
            return None
        return f'ssh://{host.lower()}/{path.lstrip("/")}'
    try:
        parts = urlsplit(text)
        if parts.scheme not in ('https', 'ssh') or not parts.hostname:
            return None
        port = parts.port
    except ValueError:
        return None
    host = parts.hostname.lower()
    default = 443 if parts.scheme == 'https' else 22
    if port is not None and port != default:
        host = f'{host}:{port}'
    path = parts.path.lstrip('/')
    if not path:
        return None
    return f'{parts.scheme}://{host}/{path}'


def _display_source(value):
    text = str(value)
    if '://' not in text:
        return text
    try:
        parts = urlsplit(text)
        if parts.username is None and parts.password is None:
            return text
        host = parts.hostname or ''
        if parts.port is not None:
            host = f'{host}:{parts.port}'
        return parts._replace(netloc=host).geturl()
    except ValueError:
        return '<远端>'


def _raw_remotes(repo):
    root = Path(repo).resolve()
    top = Path(os.fsdecode(
        _git(root, 'rev-parse', '--show-toplevel').rstrip(b'\n')))
    if top.resolve() != root:
        raise ValueError('非仓库根目录')
    data = _git(root, 'config', '--local', '-z', '--get-regexp',
                r'^remote\..+\.url$')
    remotes = []
    for item in data.split(b'\0'):
        if not item or b'\n' not in item:
            continue
        key, value = item.split(b'\n', 1)
        name = os.fsdecode(key)[len('remote.'):-len('.url')]
        remotes.append((name, os.fsdecode(value)))
    return remotes


def _remote(repo):
    remotes = {_canonical_remote(url) for _, url in _raw_remotes(repo)}
    remotes.discard(None)
    if not remotes:
        raise ValueError('仓库未配置有效远端')
    return remotes


def _directory(directory):
    if (not isinstance(directory, str) or not directory.strip()
            or directory.strip() != directory or not directory.isprintable()
            or any(c in directory for c in '\\:?#')
            or '.git' in directory.lower().split('/')
            or directory != '.' and any(
                part in ('', '.', '..') for part in directory.split('/'))):
        raise ValueError('引用目录越界')
    return Path(directory)


def _library_path(repo, directory):
    root = Path(repo)
    for part in directory.parts:
        root = root / part
        if root.is_symlink() or os.path.lexists(root / '.git'):
            raise ValueError('拒绝链接或嵌套 Git 仓库')
    return root


def _check_id(root, identity):
    data = read_metadata(root)
    if data['id'] != identity:
        raise ValueError('知识库 ID 不符')
    return root


def _workspace(value):
    if value is None:
        config = Path.home() / '.agents/configs'
        if not config.is_file() or config.is_symlink():
            raise ValueError('WORK_SPACE 缺失或重复')
        entries = []
        for line in config.read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith('WORK_SPACE='):
                entries.append(stripped.split('=', 1)[1].strip())
        if len(entries) != 1 or not entries[0]:
            raise ValueError('WORK_SPACE 缺失或重复')
        value = entries[0]
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
    base = Path(value).expanduser()
    if not base.is_absolute() or not base.is_dir() or base.resolve() != base:
        raise ValueError('WORK_SPACE 必须是安全的绝对目录')
    return base


def _copies(base, target, directory, identity):
    copies = []
    for path, dirs, files in os.walk(base):
        has_git = '.git' in dirs or '.git' in files
        if '.git' in dirs:
            dirs.remove('.git')
        dirs[:] = [name for name in dirs
                   if not (Path(path) / name).is_symlink()]
        if not has_git:
            continue
        repo = Path(path)
        if (repo / '.git').is_symlink():
            continue
        try:
            if target not in _remote(repo):
                continue
        except ValueError:
            continue
        root = _library_path(repo, directory)
        if os.path.lexists(root / META):
            copies.append(_check_id(root, identity))
    return copies


def _clone(remote, base, destination, directory, identity):
    if destination is None:
        raise ValueError('确认克隆须指定目标目录')
    dest = Path(destination).expanduser()
    if not dest.is_absolute() or '..' in dest.parts:
        raise ValueError('克隆目标须为安全绝对路径')
    try:
        relative = dest.relative_to(base)
    except ValueError as exc:
        raise ValueError('克隆目标须位于 WORK_SPACE') from exc
    if not relative.parts:
        raise ValueError('克隆目标须位于 WORK_SPACE 子目录')
    cursor = base
    for part in relative.parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink() or not cursor.is_dir():
            raise ValueError('克隆目标父目录须存在且无链接')
    if os.path.lexists(dest):
        raise ValueError('克隆目标已存在')
    scratch = Path(tempfile.mkdtemp(prefix='.kb-clone-', dir=base))
    try:
        temp_repo = scratch / 'repo'
        _run_git(None, 'clone', '--quiet', '--', remote, str(temp_repo))
        root = _library_path(temp_repo, directory)
        _check_id(root, identity)
        if os.path.lexists(dest):
            raise ValueError('克隆目标已存在')
        os.rename(temp_repo, dest)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return _check_id(_library_path(dest, directory), identity)


def resolve_library(ref, workspace=None, *, current_repo=None,
                    clone_to=None, confirm_clone=False):
    """Resolve a reference without trusting a cached path; clone only when confirmed."""
    if not isinstance(ref, dict):
        raise ValueError('知识库引用无效')
    _identity(ref.get('id'))
    identity = ref['id']
    remote = ref.get('repository')
    if not isinstance(remote, str) or not _valid_repository(remote):
        raise ValueError('仓库定位无效')
    directory = _directory(ref.get('directory'))
    base = _workspace(workspace)
    if remote == 'local':
        if current_repo is None:
            raise ValueError('同仓引用须指定当前仓库')
        repo = Path(current_repo).expanduser().absolute()
        if '..' in repo.parts or repo.resolve() != repo or (repo / '.git').is_symlink():
            raise ValueError('当前仓库位置不安全')
        try:
            repo.relative_to(base)
        except ValueError as exc:
            raise ValueError('当前仓库不在 WORK_SPACE') from exc
        _remote(repo)
        return _check_id(_library_path(repo, directory), identity)
    target = _canonical_remote(remote)
    if target is None:
        raise ValueError('仓库定位无效')
    copies = _copies(base, target, directory, identity)
    if len(copies) > 1:
        raise ValueError('多副本歧义，请明确选择')
    if copies:
        return copies[0]
    if not confirm_clone:
        raise ValueError('未找到知识库，克隆须确认')
    return _clone(remote, base, clone_to, directory, identity)


def _local_repository(root):
    resolved = Path(root).absolute()
    if resolved.resolve() != resolved or not resolved.is_dir():
        raise ValueError('本地知识库路径无效')
    repo = Path(os.fsdecode(
        _git(resolved, 'rev-parse', '--show-toplevel').rstrip(b'\n'))).resolve()
    if resolved != repo and repo not in resolved.parents:
        raise ValueError('本地知识库不在仓库内')
    relative = resolved.relative_to(repo)
    directory = '.' if not relative.parts else relative.as_posix()
    return resolved, repo, directory


def _default_remote(repo):
    remotes = [(name, url) for name, url in _raw_remotes(repo)
               if _canonical_remote(url) is not None or '://' in url]
    if len(remotes) != 1:
        raise ValueError('须显式指定来源仓库')
    return remotes[0][1]


def _extract_tree(clone, commit, directory, destination):
    prefix = PurePosixPath(directory)
    args = ['archive', '--format=tar', commit]
    if directory != '.':
        args.extend(['--', directory])
    raw = _run_git(clone, *args)
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=BytesIO(raw), mode='r:') as archive:
        for member in archive:
            member_path = PurePosixPath(member.name)
            parts = member_path.parts
            if (not parts or member_path.is_absolute()
                    or any(part in ('', '.', '..') for part in parts)):
                raise ValueError('快照路径无效')
            if directory != '.':
                target_parts = prefix.parts
                if parts[:len(target_parts)] != target_parts:
                    raise ValueError('快照路径越界')
                parts = parts[len(target_parts):]
            if not parts:
                if not member.isdir():
                    raise ValueError('快照内容无效')
                continue
            target = destination.joinpath(*parts)
            if target.is_symlink():
                raise ValueError('快照包含链接')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise ValueError('快照包含不支持的文件类型')
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                raise ValueError('快照路径重复')
            with archive.extractfile(member) as source:
                if source is None:
                    raise ValueError('快照文件不可读')
                target.write_bytes(source.read())
            target.chmod(member.mode & 0o777)
    return destination


def _resolve_commit(clone, revision):
    if revision is None:
        return os.fsdecode(
            _run_git(clone, 'rev-parse', '--verify', 'HEAD^{commit}').strip())
    candidates = [f'{revision}^{{commit}}']
    if '/' not in revision and not _HEX_COMMIT.fullmatch(revision):
        candidates.append(f'origin/{revision}^{{commit}}')
    for query in candidates:
        try:
            return os.fsdecode(
                _run_git(clone, 'rev-parse', '--verify', query).strip())
        except ValueError:
            continue
    _run_git(clone, 'fetch', '--quiet', '--', 'origin', revision)
    return os.fsdecode(
        _run_git(clone, 'rev-parse', '--verify', 'FETCH_HEAD^{commit}').strip())


def read_snapshot(root, *, formal=False, source=None, repository=None,
                  expected_id=None):
    """Read local worktree by default; formal mode reads a committed remote snapshot."""
    local_root = Path(root).absolute()
    if not formal:
        if source is not None or repository is not None:
            raise ValueError('本地读取不接受远端来源')
        metadata = read_metadata(local_root)
        if expected_id is not None and metadata['id'] != expected_id:
            raise ValueError('知识库 ID 不符')
        return Snapshot(local_root, metadata)
    local_root, local_repo, directory = _local_repository(local_root)
    remote = (str(repository) if repository is not None
              else _default_remote(local_repo))
    if (not remote or not remote.isprintable()
            or any(ord(c) < 32 for c in remote)):
        raise ValueError('来源仓库无效')
    revision = source
    if revision is not None:
        if (not isinstance(revision, str)
                or not _SOURCE_REF.fullmatch(revision) or '..' in revision):
            raise ValueError('快照来源无效')
    scratch = Path(tempfile.mkdtemp(prefix='kb-snapshot-'))
    try:
        clone = scratch / 'repo'
        _run_git(None, 'clone', '--quiet', '--no-checkout', '--', remote, str(clone))
        commit = _resolve_commit(clone, revision)
        if not _HEX_COMMIT.fullmatch(commit):
            raise ValueError('快照提交号无效')
        branch = None
        if revision is None:
            try:
                branch = os.fsdecode(
                    _run_git(clone, 'symbolic-ref', '--quiet', '--short', 'HEAD').strip())
            except ValueError:
                branch = None
        files = scratch / 'files'
        snapshot_root = _extract_tree(clone, commit, directory, files)
        metadata = read_metadata(snapshot_root)
        if expected_id is not None and metadata['id'] != expected_id:
            raise ValueError('知识库 ID 不符')
        return Snapshot(snapshot_root, metadata, commit=commit,
                        source=_display_source(remote), formal=True,
                        branch=branch, scratch=scratch)
    except Exception:
        shutil.rmtree(scratch, ignore_errors=True)
        raise
