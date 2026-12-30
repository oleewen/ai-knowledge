"""Create only absent KB entry files; never rewrite existing content."""
from pathlib import Path
from uuid import uuid4

import yaml

from modules.core.foundation.common.filesystem import transaction as tx
from .lifecycle import META, LAYERS, approval_digest, authorize, repository, snapshot, read_metadata


def _plan(target, name, layer):
    root = Path(target).absolute()
    repo, remote = repository(root)
    if layer not in LAYERS or not name.strip() or not name.isprintable():
        raise ValueError('名称或层级无效')
    names = {file: str((root / file).relative_to(repo)) for file in (META, 'README.md')}
    baseline, directories = snapshot(repo, root, names.values())
    files = [file for file, path in names.items() if baseline[path] is None]
    if META not in files:
        data = read_metadata(root)
        if data['name'] != name or data['layer'] != layer:
            raise ValueError('库名称或层级冲突')
        risk = 'repair' if files else 'read'
    else:
        risk = 'adopt' if any(baseline.values()) or len(directories) > 1 else 'create'
    plan = dict(operation='kb-init', target=str(root), name=name, layer=layer,
                remote=remote, snapshot=baseline, files=files, risk=risk, directories=directories)
    return plan, repo, names


def preview(target, name, layer):
    plan, _, _ = _plan(target, name, layer)
    return {**plan, 'approval': approval_digest(plan)}


def apply(target, name, layer, approve):
    plan, repo, names = _plan(target, name, layer)
    authorize(plan, approve)
    meta = dict(id=f'KB-{uuid4()}', name=name, layer=layer, schemaVersion='1.0.0')
    content = {META: yaml.safe_dump(meta, allow_unicode=True, sort_keys=False),
               'README.md': f'# {name}\n'}
    changes = {names[file]: tx.File(content[file].encode()) for file in plan['files']}
    def validate():
        if _plan(target, name, layer)[0] != plan:
            raise ValueError('范围变化，请重新预览授权')

    tx.commit(repo, changes, plan['snapshot'], validate=validate)
    return dict(target=plan['target'], files=plan['files'])
