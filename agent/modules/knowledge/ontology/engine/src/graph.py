"""图分面：来源读取与建图分开。来源读取不写文件。"""
from __future__ import annotations

from pathlib import Path


def read_sources(schema, repo_root=None):
    """读取模式来源行。不建图，不写文件。"""
    from modules.knowledge.ontology.engine.graph import schema_source

    root = Path(repo_root) if repo_root is not None else None
    return schema_source(schema, root)


def build_graph(config, schema, domain=None):
    """从来源与模式组装图。调用方决定是否落盘。"""
    from modules.knowledge.ontology.engine.graph import build_graph_bundle

    return build_graph_bundle(config, schema, domain)


def build_database(config):
    """校验通过后原子替换 SQLite。只给 build 命令用。"""
    from modules.knowledge.ontology.engine.pipeline import build_database as persist

    return persist(config)
