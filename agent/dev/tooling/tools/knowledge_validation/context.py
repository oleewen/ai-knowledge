"""Configuration and evidence snapshots; never evaluate configuration as shell code."""
from __future__ import annotations

from pathlib import Path

from . import document
import hashlib
import os
import re
import shutil
import subprocess

def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "dev/migrations/ontology-v1/fixtures/schema.json",
        "modules/knowledge/ontology/model/schemas/schema.json",
        "modules/knowledge/federation/src/operations.py",
    )
    for path in (cur, *cur.parents):
        if any((path / marker).is_file() for marker in markers):
            return path
        if (path / "scripts").is_dir() and (
            (path / "modules").is_dir() or (path / "dev").is_dir() or (path / "skills").is_dir()
        ):
            return path
    raise RuntimeError(f"cannot locate agent root from {cur}")

AGENT = _discover_agent_root()
LAYERS = {'application', 'system', 'solution', 'company'}


def contained(path, root):
    return path == root or root in path.parents


def git_info(path):
    result = {}
    for key, args in [('commit', ['rev-parse', 'HEAD']), ('version', ['describe', '--tags', '--always'])]:
        p = subprocess.run(['git', '-C', str(path), *args], capture_output=True, text=True)
        result[key] = p.stdout.strip() if p.returncode == 0 else None
    return result


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def resolve(start, bundle=None, layer=None, snapshot=None):
    start = Path(start).resolve()
    cfg = next((p / '.docsconfig' for p in (start, *start.parents) if (p / '.docsconfig').is_file()), None)
    if cfg is None:
        raise ValueError('缺少 .docsconfig；不能猜测文档根')
    if snapshot is not None:
        raw=snapshot.read(cfg)
        values=dict(re.findall(r'^([A-Z_]+)=(.*)$',raw,re.M))
        ar=values.get('AGENT_ROOT','').strip().strip('\"').strip("'")
        ad=values.get('AGENT_DIR','').strip().strip('\"').strip("'")
        if ar and ad:
            snapshot.observe_optional(Path(ar).expanduser()/ad/'configs')
    shell = os.environ.get('KNOWLEDGE_VALIDATION_BASH') or os.environ.get('BASH') or shutil.which('bash')
    script = '''source "$1" || exit 1
docsconfig_bootstrap_validate || exit 1
printf '%s\\0' "$CONFIG_OWNER_ROOT" "$(docsconfig_doc_abs)" "$KNOWLEDGE_TYPE" "$AGENT_ROOT" "$AGENT_DIR" "$WORK_SPACE"
'''
    docsconfig = AGENT / 'modules/core/foundation/scripts/lib/docsconfig.sh'
    if not docsconfig.is_file():
        docsconfig = AGENT / 'scripts/lib/docsconfig.sh'
    p = subprocess.run([shell, '-c', script, 'knowledge-validation', str(docsconfig)],
                       cwd=cfg.parent, capture_output=True)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors='replace').strip() or '配置解析失败')
    values = p.stdout.decode().split('\0')
    if len(values) != 7:
        raise ValueError('配置解析器未返回完整上下文')
    repo, default, kind, agent_root, agent_dir, workspace = values[:6]
    if Path(agent_dir).is_absolute() or '..' in Path(agent_dir).parts:
        raise ValueError('AGENT_DIR 必须为不越界的相对路径')
    repo = Path(repo).resolve()
    if kind not in LAYERS | {'meta'}:
        raise ValueError('KNOWLEDGE_TYPE 非法或缺失')
    if kind == 'meta':
        if not bundle:
            raise ValueError('元库必须显式指定 --docs-dir')
        inferred = Path(bundle).name
        if inferred not in LAYERS:
            raise ValueError('元库 docs-dir 末级目录必须是 application/system/solution/company')
        if layer and layer != inferred:
            raise ValueError('--layer 与 docs-dir 推断的逻辑层冲突')
        layer = inferred
    elif layer and layer != kind:
        raise ValueError('--layer 与 .docsconfig 逻辑层冲突')
    layer = layer or kind
    if layer not in LAYERS:
        raise ValueError('逻辑层非法')
    target = Path(bundle) if bundle else Path(default)
    if not target.is_absolute():
        target = repo / target
    target = target.resolve()
    if not contained(target, repo) or not target.is_dir():
        raise ValueError('bundle 不存在或越出配置仓库')
    if '.sdd' in target.parts or '.superpowers' in target.parts or ('superpowers' in target.parts and any(x in target.parts for x in ('specs','plans'))):
        raise ValueError('会话目录不能作为知识校验目标')
    return {'repo': str(repo), 'bundle': str(target), 'doc_dir': default, 'layer': layer,
            'knowledge_type': kind, 'agent_root': agent_root, 'agent_dir': agent_dir,
            'workspace': workspace, 'config': str(cfg), 'source_revision': git_info(repo)}


class Snapshot:
    def __init__(self):
        self.files = {}
        self.absent = set()
        self.inventories = {}

    def read(self, path):
        path = Path(path).resolve()
        raw = path.read_bytes()
        self.files.setdefault(str(path), digest(raw))
        return raw.decode('utf-8')

    def observe_optional(self, path):
        path=Path(path).resolve()
        if path.is_file():
            return self.read(path)
        self.absent.add(str(path))
        return None

    def inventory(self, root, paths):
        self.inventories[str(root)]=set(map(str,paths))

    def changed(self):
        changed = [name for name in self.absent if Path(name).exists()]
        if self.inventories:
            for root,expected in self.inventories.items():
                actual=set(map(str,document.iter_bundle_markdown_files(Path(root))))
                if expected!=actual:
                    changed.append(root)
        for name, expected in self.files.items():
            try:
                actual = digest(Path(name).read_bytes())
            except OSError:
                actual = None
            if actual != expected:
                changed.append(name)
        return changed


def rule_baseline(snapshot):
    paths = [
        AGENT / 'dev/migrations/ontology-v1/fixtures/schema.json',
        AGENT / 'modules/knowledge/instance/contracts/okf.md',
        AGENT / 'modules/platform/validation/contracts/quality.md',
        AGENT / 'modules/knowledge/instance/contracts/profile.md',
        AGENT / 'modules/knowledge/instance/contracts/identity.md',
        AGENT / 'modules/knowledge/federation/contracts/federation.md',
        AGENT / 'modules/knowledge/instance/contracts/storage.md',
    ]
    for path in paths:
        snapshot.read(path)
    return {**git_info(AGENT), 'profile': 'ai-knowledge/v2', 'files': {str(p.resolve()):snapshot.files[str(p.resolve())] for p in paths}}
