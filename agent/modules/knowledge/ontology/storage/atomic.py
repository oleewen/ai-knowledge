"""Validation and atomic replacement for the ontology SQLite database."""
from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Iterable

from modules.knowledge.ontology.model.terms import GRAPH_ROWS, QUAD_INDEXES, REQUIRED_TABLES


def _fsync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _backup_target(target_path: Path):
    if not target_path.exists():
        return None
    descriptor, backup_name = tempfile.mkstemp(
        prefix=f".{target_path.name}.old-",
        suffix=".sqlite3",
        dir=str(target_path.parent),
    )
    os.close(descriptor)
    backup_path = Path(backup_name)
    backup_path.unlink()
    try:
        try:
            os.link(str(target_path), str(backup_path))
        except OSError:
            shutil.copy2(str(target_path), str(backup_path))
            _fsync_file(backup_path)
    except OSError:
        try:
            backup_path.unlink()
        except OSError:
            pass
        raise
    return backup_path


def validate_database(path: Path, required_tables: Iterable = REQUIRED_TABLES) -> None:
    connection = sqlite3.connect(str(path))
    try:
        check = connection.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise ValueError(f"SQLite integrity_check 失败: {check!r}")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("SQLite foreign_key_check 失败")
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        missing = sorted(set(required_tables) - tables)
        if missing:
            raise ValueError("SQLite 缺少必需表: " + ", ".join(missing))
        indexes = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        for name, expected_columns in QUAD_INDEXES.items():
            if name not in indexes:
                raise ValueError(f"SQLite 缺少必需索引: {name}")
            actual_columns = tuple(
                row[2] for row in connection.execute("PRAGMA index_info(%s)" % name)
            )
            if actual_columns != expected_columns:
                raise ValueError(f"SQLite 索引列不匹配: {name}")
        graphs = dict(connection.execute("SELECT name, iri FROM graphs").fetchall())
        if graphs != dict(GRAPH_ROWS):
            raise ValueError("SQLite 命名图不符合 ontology schema")
    finally:
        connection.close()


def atomic_replace_db(temp_path: Path, target_path: Path) -> None:
    """Fsync, validate, then replace the target; any failure keeps target intact."""
    temp_path = Path(temp_path)
    target_path = Path(target_path)
    if temp_path.parent.resolve() != target_path.parent.resolve():
        raise ValueError("临时数据库必须与目标数据库同目录")
    backup_path = None
    replaced = False
    try:
        _fsync_file(temp_path)
        validate_database(temp_path)
        backup_path = _backup_target(target_path)
        os.replace(str(temp_path), str(target_path))
        replaced = True
        _fsync_directory(target_path.parent)
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        if replaced:
            if backup_path is not None and backup_path.exists():
                try:
                    os.replace(str(backup_path), str(target_path))
                    try:
                        _fsync_directory(target_path.parent)
                    except OSError:
                        pass
                except OSError:
                    pass
            elif backup_path is None and target_path.exists():
                try:
                    target_path.unlink()
                except OSError:
                    pass
        elif backup_path is not None and backup_path.exists():
            try:
                backup_path.unlink()
            except OSError:
                pass
        raise
    if backup_path is not None and backup_path.exists():
        try:
            backup_path.unlink()
            _fsync_directory(target_path.parent)
        except OSError:
            pass
