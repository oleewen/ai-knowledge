"""Agent 安装/升级事务：提交前快照，捕获失败整批恢复，异常退出保留备份。

只处理调用方明确列出的包目录、锁、归属记录、平台发现入口与链接目标。
不改变知识库内容升级或联邦跨仓写入协议。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable


class TransactionError(ValueError):
    """事务快照或恢复失败。"""


def _state(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        return {"kind": "symlink", "target": os.readlink(path)}
    if path.is_file():
        return {"kind": "file", "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "mode": path.stat().st_mode & 0o777}
    if path.is_dir():
        return {"kind": "dir"}
    return {"kind": "absent"}


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def begin_transaction(backup_dir: str | Path, paths: Iterable[str | Path]) -> Path:
    """保存路径集合的原始状态。返回事务根；中途被终止时该目录保留。"""
    backup = Path(backup_dir)
    backup.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(paths):
        path = Path(raw)
        key = str(path)
        if not key or key in seen:
            continue
        seen.add(key)
        state = _state(path)
        record = {"path": key, "index": index, **state}
        if state["kind"] == "file":
            blob = backup / "files" / str(index)
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, blob)
            record["blob"] = str(blob.relative_to(backup))
        elif state["kind"] == "dir":
            blob = backup / "trees" / str(index)
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(path, blob, symlinks=True)
            record["blob"] = str(blob.relative_to(backup))
        records.append(record)
    (backup / "manifest.json").write_text(
        json.dumps({"version": 1, "paths": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return backup


def rollback_transaction(backup_dir: str | Path) -> None:
    """严格按 manifest 恢复；备份缺失时报告错误而不是静默放行。"""
    backup = Path(backup_dir)
    manifest = backup / "manifest.json"
    if not manifest.is_file():
        raise TransactionError(f"事务备份缺少 manifest: {backup}")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise TransactionError("无效事务备份")
    records = data.get("paths")
    if not isinstance(records, list):
        raise TransactionError("事务备份缺少 paths")
    for record in reversed(records):
        path = Path(record["path"])
        state = _state(path)
        if state["kind"] == "dir":
            _remove(path)
        elif state["kind"] == "file":
            _remove(path)
        elif state["kind"] == "symlink":
            _remove(path)
        original = record.get("kind")
        if original == "absent":
            _remove(path)
        elif original == "symlink":
            path.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(record["target"], path)
        elif original == "file":
            blob = backup / record["blob"]
            if not blob.is_file():
                raise TransactionError(f"事务备份文件缺失: {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(blob, path)
            try:
                os.chmod(path, int(record.get("mode", 0o644)))
            except OSError:
                pass
        elif original == "dir":
            blob = backup / record["blob"]
            if not blob.is_dir():
                raise TransactionError(f"事务备份目录缺失: {path}")
            _remove(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(blob, path, symlinks=True)
        else:
            raise TransactionError(f"未知备份状态: {original}")


def commit_transaction(backup_dir: str | Path) -> None:
    """事务成功后才删除备份。"""
    shutil.rmtree(Path(backup_dir), ignore_errors=False)


def write_ownership(store: str | Path, plan: dict[str, Any]) -> None:
    """写入包安装归属记录，包含精确版本、来源、目标、清单/制品摘要。"""
    file = Path(store) / ".agent-install" / "ownership.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "packages": [
            {
                "name": item["name"],
                "kind": item["kind"],
                "version": item["version"],
                "source": item["source"],
                "target": item["target"],
                "manifest_digest": item["manifest_digest"],
                "artifact_digest": item["artifact_digest"],
            }
            for item in plan.get("packages", [])
        ],
    }
    file.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def write_discovery(store: str | Path, plan: dict[str, Any], agents: list[str] | None = None) -> None:
    """写入平台发现入口；入口只指向已核验的包与锁。"""
    store_path = Path(store)
    lock = store_path / "manifest.lock"
    file = store_path / "platform-discovery.json"
    payload = {
        "version": 1,
        "lock": "manifest.lock",
        "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest() if lock.is_file() else "",
        "packages": [
            {"name": item["name"], "version": item["version"], "artifact_digest": item["artifact_digest"]}
            for item in plan.get("packages", [])
        ],
        "agents": list(agents or []),
    }
    file.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def transaction_paths(store: str | Path, plan: dict[str, Any], target: str | Path = "", agents: list[str] | None = None) -> list[Path]:
    store_path = Path(store)
    paths: list[Path] = [store_path / "manifest.lock", store_path / ".agent-install" / "ownership.json", store_path / "platform-discovery.json"]
    for item in plan.get("packages", []):
        source = Path(item["source"])
        store_rel = Path(item.get("store_path") or source.name)
        paths.append(store_path / store_rel)
    if target:
        for agent in agents or []:
            paths.append(Path(target) / f".{agent}/modules")
            paths.append(Path(target) / f".{agent}/skills")
    return paths


def _main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "restore":
        rollback_transaction(argv[1])
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
