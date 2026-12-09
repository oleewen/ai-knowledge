"""Resolve docs-okf index configuration from a repository ``.docsconfig`` file.

The parser is deliberately non-evaluating: it reads ``KEY=value`` lines and
never sources the file as shell code. Path values that escape the repository
are rejected, and required keys are enforced.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

LAYERS = frozenset({"application", "system", "solution", "company"})
KNOWN_TYPES = LAYERS | {"meta"}

_INDEX_DIR_NAME = ".knowledge-index"
_INDEX_DB_NAME = "knowledge.sqlite3"

_REQUIRED_KEYS = ("REPO_DIR", "DOC_DIR", "KNOWLEDGE_TYPE", "AGENT_ROOT", "AGENT_DIR")


class ConfigError(ValueError):
    """Raised when ``.docsconfig`` cannot be resolved to a valid IndexConfig."""


@dataclass(frozen=True)
class IndexConfig:
    """Resolved index configuration."""

    repo: Path
    doc_root: Path
    knowledge_root: Path
    layer: str
    knowledge_type: str
    agent_tree: Path
    index_dir: Path
    index_db: Path
    config_path: Path


def _contained(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _parse_config(config_path: Path) -> dict[str, str]:
    raw = config_path.read_text(encoding="utf-8")
    values: dict[str, str] = {}
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().rstrip("\r")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        values[key] = value
    return values


def _validate_relative_path(value: str, label: str) -> None:
    if not value:
        raise ConfigError("%s 不能为空" % label)
    if value.startswith("~"):
        raise ConfigError("%s 不能使用 ~" % label)
    path = Path(value)
    if path.is_absolute():
        raise ConfigError("%s 必须为相对路径" % label)
    parts = path.parts
    if not parts or ".." in parts or "." in parts:
        raise ConfigError("%s 含非法段: %s" % (label, value))


def _resolve_agent_tree(config_path: Path, agent_root: str, agent_dir: str) -> Path:
    agent_dir_path = Path(agent_dir)
    if agent_dir_path.is_absolute():
        raise ConfigError("AGENT_DIR 必须为相对路径")
    if ".." in agent_dir_path.parts:
        raise ConfigError("AGENT_DIR 不能包含 ..")
    agent_root_path = Path(agent_root).expanduser()
    if not agent_root_path.is_absolute():
        agent_root_path = (config_path.parent / agent_root_path).resolve()
    else:
        agent_root_path = agent_root_path.resolve()
    return (agent_root_path / agent_dir_path).resolve()


def resolve_config(
    repo: Path,
    knowledge: Optional[str] = None,
    layer: Optional[str] = None,
) -> IndexConfig:
    """Resolve a repository's ``.docsconfig`` into an ``IndexConfig``.

    ``knowledge`` is the optional repo-relative CLI override (``--knowledge``).
    It defaults to ``{DOC_DIR}/knowledge``. Meta repositories infer their
    logical layer from the final directory name; public callers do not need to
    pass ``--layer``.
    """
    repo = Path(repo).expanduser().resolve()
    config_path = repo / ".docsconfig"
    if not config_path.is_file():
        raise ConfigError("缺少 .docsconfig: %s" % config_path)

    values = _parse_config(config_path)
    missing = [key for key in _REQUIRED_KEYS if not values.get(key)]
    if missing:
        raise ConfigError(".docsconfig 缺少必需键: %s" % ", ".join(missing))

    knowledge_type = values["KNOWLEDGE_TYPE"]
    if knowledge_type not in KNOWN_TYPES:
        raise ConfigError("非法 KNOWLEDGE_TYPE: %s" % knowledge_type)

    agent_tree = _resolve_agent_tree(
        config_path, values["AGENT_ROOT"], values["AGENT_DIR"]
    )

    configured_docs_dir = values["DOC_DIR"]
    _validate_relative_path(configured_docs_dir, "DOC_DIR")
    default_knowledge = (Path(configured_docs_dir) / "knowledge").as_posix()
    effective_knowledge = knowledge if knowledge is not None else default_knowledge
    _validate_relative_path(effective_knowledge, "--knowledge")

    if knowledge_type == "meta":
        inferred = Path(effective_knowledge).name
        if inferred not in LAYERS:
            raise ConfigError("meta --knowledge 末级目录必须是 application/system/solution/company")
        if layer is not None and layer != inferred:
            raise ConfigError("--layer 与 --knowledge 推断的逻辑层冲突")
        effective_layer = inferred
    else:
        if layer is not None and layer != knowledge_type:
            raise ConfigError("--layer 与 KNOWLEDGE_TYPE=%s 冲突" % knowledge_type)
        effective_layer = knowledge_type

    if effective_layer not in LAYERS:
        raise ConfigError("非法逻辑层: %s" % effective_layer)

    doc_root = (repo / configured_docs_dir).resolve()
    knowledge_root = (repo / effective_knowledge).resolve()
    if not _contained(doc_root, repo):
        raise ConfigError("DOC_DIR 越出仓库: %s" % configured_docs_dir)
    if not _contained(knowledge_root, repo):
        raise ConfigError("--knowledge 越出仓库: %s" % effective_knowledge)

    index_dir = doc_root / _INDEX_DIR_NAME
    return IndexConfig(
        repo=repo,
        doc_root=doc_root,
        knowledge_root=knowledge_root,
        layer=effective_layer,
        knowledge_type=knowledge_type,
        agent_tree=agent_tree,
        index_dir=index_dir,
        index_db=index_dir / _INDEX_DB_NAME,
        config_path=config_path,
    )
