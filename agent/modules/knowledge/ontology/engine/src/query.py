"""查询分面：先读存储，再分发查询。两条都不写模型。"""
from __future__ import annotations


def read_store(config):
    """从派生索引读取数据集。索引不是事实来源。"""
    from ontology.query import load_dataset

    return load_dataset(config)


def dispatch(argv) -> int:
    """把查询命令交给只读分发器。"""
    from ontology.cli import main

    return main(list(argv))
