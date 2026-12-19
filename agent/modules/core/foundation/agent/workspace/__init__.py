"""Resolve workspace-relative repositories and repository-relative document roots."""
from pathlib import Path
from typing import NamedTuple

from modules.core.foundation.agent import config
from modules.core.foundation.common import filesystem


class Context(NamedTuple):
    workspace: Path
    repo: Path
    docs: Path
    runtime: Path | None
    source: str
    overridden: str | None


def _one(value, kind):
    if isinstance(value, (list, tuple)):
        if len(value) != 1:
            raise ValueError(f"AMBIGUOUS_{kind}: {value}")
        value = value[0]
    if not value:
        raise ValueError(f"{kind}_NOT_FOUND")
    return value


def _inside(root, value, kind, *, optional=False):
    path = (root / _one(value, kind)).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"PATH_ESCAPE: {value}")
    if not path.is_dir() and (not optional or path.exists()):
        raise ValueError(f"{kind}_NOT_FOUND: {value}")
    return path


def discover(workspace, repo, *, docs=None, runtime=None):
    root = Path(_one(workspace, "WORKSPACE")).resolve(strict=True)
    owner = _inside(root, repo, "WORKSPACE")
    try:
        document = config.read(owner)
    except FileNotFoundError:
        if docs is None:
            raise ValueError("CONFIG_MISSING") from None
        document = None
    fields = document.values if document else {}
    if fields.get("REPO_DIR", owner.name) != owner.name:
        raise ValueError("CONFIG_OWNER_MISMATCH")
    configured = fields.get("DOC_DIR")
    selected = _inside(owner, configured if docs is None else docs, "DOC_ROOT")
    anchor = None if runtime is None else _inside(root, runtime, "RUNTIME", optional=True)
    if document and filesystem.snapshot(owner, ".docsconfig") != document.baseline:
        raise ValueError("CONFIG_DRIFT")
    return Context(root, owner, selected, anchor, "config" if docs is None else "explicit",
                   configured if docs is not None else None)



def runtime_scripts(home):
    """Locate docs-core in a selected source or installed agent root, without sourcing it."""
    root = Path(home).resolve(strict=True)
    for name in ("modules/core/foundation/scripts", "scripts"):
        candidate = root / name / "docs-core.sh"
        if candidate.is_file():
            if not candidate.resolve().is_relative_to(root):
                raise ValueError("PATH_ESCAPE")
            return candidate.resolve().parent
    raise ValueError("RUNTIME_NOT_FOUND")
