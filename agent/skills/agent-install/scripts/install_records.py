"""Offline v1 journal projection only. Never import the active installer."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

import yaml

STATE = ".agent-install/environment.json"


class InstallPlanError(ValueError):
    pass


def runtime_files(package_dir: Path) -> list[Path]:
    includes = None
    manifest = package_dir / "manifest.yaml"
    if manifest.is_file():
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        distribution = data.get("distribution") if isinstance(data, dict) else None
        if isinstance(distribution, dict) and "include" in distribution:
            includes = distribution.get("include") or []
    candidates: list[Path] = []
    if includes is None:
        candidates = [p for p in package_dir.rglob("*") if p.is_file()]
    else:
        for item in includes:
            path = package_dir / str(item)
            if path.is_file():
                candidates.append(path)
            elif path.is_dir():
                candidates.extend(p for p in path.rglob("*") if p.is_file())
    excluded = {"README", "README.md", "readme.md", "grader.md", "test-core.sh"}
    selected = []
    for path in sorted(set(candidates)):
        rel = path.relative_to(package_dir)
        if any(part in {"tests", "evals", "__pycache__", ".pytest_cache", ".hypothesis"} for part in rel.parts):
            continue
        if path.name in excluded and rel.as_posix() != "references/README.md":
            continue
        selected.append(path)
    return selected


def artifact_digest_of_dir(package_dir: Path, manifest_digest: str = "") -> str:
    """Runtime artifact digest for an installed directory (same formula as the plan)."""
    digest = hashlib.sha256(b"package\0" + str(manifest_digest).encode())
    for path in runtime_files(Path(package_dir)):
        rel = path.relative_to(Path(package_dir)).as_posix().encode()
        digest.update(b"\0" + rel + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _inside(store: Path, relative: str) -> Path:
    child = Path(relative)
    if not child.parts or child.is_absolute() or ".." in child.parts:
        raise InstallPlanError(f"无效运行路径: {relative}")
    path = store
    for part in child.parts:
        path = path / part
        if path.is_symlink():
            raise InstallPlanError(f"受管路径含软链: {path}")
    return path


def _exact(item: dict) -> tuple:
    return tuple(item[key] for key in ("kind", "version", "manifest_digest", "artifact_digest", "store_path"))


def _check_installed(path: Path, record: dict) -> None:
    expected = record["files"]
    if not path.exists():
        raise InstallPlanError(f"包缺失，请先修复: {record['name']}")
    if not path.is_dir():
        raise InstallPlanError(f"安装路径类型变化: {path}")
    actual = set()
    for file in path.rglob("*"):
        if file.is_symlink():
            raise InstallPlanError(f"安装路径含未授权软链: {file}")
        if file.is_file():
            relative = file.relative_to(path).as_posix()
            if relative not in expected or hashlib.sha256(file.read_bytes()).hexdigest() != expected[relative]:
                raise InstallPlanError(f"存在手改或未受管文件: {file}")
            actual.add(relative)
        elif not file.is_dir():
            raise InstallPlanError(f"安装路径含不支持的文件类型: {file}")
    if actual != set(expected):
        raise InstallPlanError(f"包文件缺失，请先修复: {record['name']}")


def _files(item: dict) -> dict[str, str]:
    source = Path(item["source"])
    files = {}
    for path in runtime_files(source):
        relative = path.relative_to(source).as_posix()
        _inside(source, relative)
        if not path.is_file():
            raise InstallPlanError(f"运行文件不可读: {path}")
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    if "manifest.yaml" not in files:
        raise InstallPlanError(f"运行包未包含清单: {item['name']}")
    return files


def _check_disjoint_paths(records: list[dict]) -> None:
    paths = [Path(item["store_path"]) for item in records]
    for index, path in enumerate(paths):
        if any(other == path or other in path.parents or path in other.parents
               for other in paths[:index]):
            raise InstallPlanError(f"包运行路径重叠: {path}")


def load_lock(path: str | Path) -> list[dict[str, Any]]:
    file = Path(path)
    if not file.is_file():
        raise InstallPlanError(f"缺少锁: {file}")
    raw = file.read_bytes()
    try:
        data = yaml.safe_load(raw.decode("utf-8")) or {}
    except (UnicodeError, yaml.YAMLError) as exc:
        raise InstallPlanError(f"锁无法解析: {file}") from exc
    if not isinstance(data, dict) or "schema" in data:
        raise InstallPlanError(f"无效锁: {file}")
    packages = data.get("packages")
    if not isinstance(packages, list):
        raise InstallPlanError(f"锁缺少 packages: {file}")
    if any(not isinstance(item, dict) or not item.get("name") for item in packages):
        raise InstallPlanError(f"无效锁条目: {file}")
    if len({item["name"] for item in packages}) != len(packages):
        raise InstallPlanError(f"锁包含重复包: {file}")
    return packages


def validate_lock(plan: Mapping[str, Any], lock_packages: list[dict[str, Any]]) -> None:
    """锁必须精确匹配预览计划的版本、清单摘要和制品摘要。"""
    by_name = {str(item["name"]): item for item in plan.get("packages") or []}
    locked = {str(item.get("name")): item for item in lock_packages}
    if set(by_name) != set(locked):
        raise InstallPlanError("锁与安装计划包集合不匹配")
    for name, item in by_name.items():
        other = locked[name]
        if str(other.get("version")) != str(item.get("version")):
            raise InstallPlanError(f"锁版本失配: {name}")
        if str(other.get("kind")) != str(item.get("kind")):
            raise InstallPlanError(f"锁种类失配: {name}")
        expected = str(other.get("artifact_digest") or other.get("digest") or "")
        if not expected or expected != str(item.get("artifact_digest")):
            raise InstallPlanError(f"锁摘要失配: {name}")
        manifest_expected = str(other.get("manifest_digest") or "")
        if manifest_expected and manifest_expected != str(item.get("manifest_digest")):
            raise InstallPlanError(f"锁清单摘要失配: {name}")


def write_lock(packages: list[dict[str, Any]]) -> str:
    lines = ["packages:"]
    for item in packages:
        lines.extend([
            f"  - kind: {item['kind']}",
            f"    name: {item['name']}",
            f'    version: "{item["version"]}"',
            f'    digest: "{item.get("artifact_digest", item.get("digest"))}"',
            f'    manifest_digest: "{item["manifest_digest"]}"',
        ])
    return "\n".join(lines) + "\n"


def merge_install_records(store: Path, plan: Mapping[str, Any]) -> tuple[list[dict], dict]:
    """只合并元数据，未选的包不参与本次复制或重新求解。"""
    lock = store / "manifest.lock"
    ownership = store / ".agent-install/ownership.json"
    locked = load_lock(lock) if lock.is_file() else []
    owned = json.loads(ownership.read_text(encoding="utf-8"))["packages"] if ownership.is_file() else []
    selected = plan["packages"]
    names = {p["name"] for p in selected}

    def merge(previous):
        return [p for p in previous if p["name"] not in names] + selected

    return merge(locked), {"packages": merge(owned)}


def project(store, plan):
    if "schema" in plan:
        raise InstallPlanError("仅支持历史计划")
    locked, owned = merge_install_records(store, plan)
    packages = owned["packages"]
    validate_lock(owned, locked)
    names = {item["name"] for item in packages}
    if len(names) != len(packages) or len(locked) != len(packages):
        raise InstallPlanError("duplicate installation records")

    state = _inside(store, STATE)
    previous = json.loads(state.read_bytes()) if state.exists() else {"version": 1, "roots": [], "packages": []}
    if ("schema" in previous or previous.get("version") != 1
            or not isinstance(previous.get("roots"), list) or not isinstance(previous.get("packages"), list)):
        raise InstallPlanError("仅支持历史环境")
    prior = {item["name"]: item for item in previous["packages"]}
    if len(prior) != len(previous["packages"]) or not prior.keys() <= names:
        raise InstallPlanError("inconsistent environment records")
    # Pre-environment installs lost their explicit selection. Keep such packages
    # as roots so removing a different root cannot silently remove them.
    selected = {item["name"] for item in plan["packages"]}
    roots = set(previous["roots"]) | set(plan["requested"]) | (names - selected - prior.keys())
    if not roots <= names:
        raise InstallPlanError("unknown installation root")

    records = []
    for item in packages:
        name = item["name"]
        rel = item["kind"] + "s/" + name
        path = _inside(store, rel)
        record = dict(item, target=rel, store_path=rel)
        if name in selected:
            if item["store_path"] != rel:
                raise InstallPlanError(f"noncanonical installation path: {name}")
            record["files"] = _files(item)
        else:
            # Unselected sources may have moved or advanced. Trust only the
            # locked installed bytes, never an old absolute IDE target.
            if artifact_digest_of_dir(path, item["manifest_digest"]) != item["artifact_digest"]:
                raise InstallPlanError(f"retained package changed: {name}")
            if name in prior and _exact(prior[name]) == _exact(record):
                record["files"] = prior[name]["files"]
            else:
                record["files"] = _files(dict(item, source=str(path)))
            _check_installed(path, record)
        records.append(record)
    _check_disjoint_paths(records)
    return locked, dict(version=1, roots=sorted(roots), packages=records)


def metadata(projection, agents):
    """Predict bytes in memory so the legacy journal cannot write installation records."""
    locked, state = projection
    lock = write_lock(locked).encode()
    fields = ("name", "kind", "version", "source", "target", "manifest_digest", "artifact_digest")

    def record(keys):
        return [{k: item[k] for k in keys} for item in state["packages"]]

    def encode(data):
        return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

    discovery = dict(version=1, lock="manifest.lock", lock_sha256=hashlib.sha256(lock).hexdigest(),
                     packages=record(("name", "version", "artifact_digest")), agents=agents)
    return {"manifest.lock": lock, STATE: encode(state),
            ".agent-install/ownership.json": encode(dict(version=1, packages=record(fields))),
            "platform-discovery.json": encode(discovery)}
