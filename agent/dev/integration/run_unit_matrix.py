#!/usr/bin/env python3
"""对清单中的发布单元执行源码树与空安装树矩阵。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE), str(REPO / "agent")]

from units import (  # noqa: E402
    COMPAT_LIB,
    RELEASE_UNITS,
    iter_release_units,
    load_manifest,
    package_name,
    package_root,
    store_relpath,
)

from support import isolated_install
from modules.core.development.packaging import closure
DEV_NAMES = {"dev", "tests", "evals", "grader.md", "__pycache__", ".pytest_cache", ".hypothesis"}


def _dev_hits(root: Path) -> list[str]:
    hits = []
    if not root.exists():
        return hits
    for path in root.rglob("*"):
        if path.name in DEV_NAMES:
            hits.append(path.relative_to(root).as_posix())
    return hits


def source_row(repo: Path, unit: str) -> dict:
    root = package_root(repo, unit)
    manifest = load_manifest(repo, unit) if (root / "manifest.yaml").is_file() else {}
    distribution = manifest.get("distribution") if isinstance(manifest.get("distribution"), dict) else {}
    include = distribution.get("include") or []
    missing_include = []
    if isinstance(include, list):
        for item in include:
            target = root / str(item)
            if not target.exists():
                missing_include.append(str(item))
    include_text = " ".join(str(item) for item in include) if isinstance(include, list) else ""
    return {
        "unit": unit,
        "name": manifest.get("name"),
        "kind": manifest.get("kind"),
        "version": manifest.get("version"),
        "source_manifest": (root / "manifest.yaml").is_file(),
        "source_tests": (root / "tests").is_dir(),
        "source_evals": (root / "evals").is_dir(),
        "include_missing": missing_include,
        "include_leaks_dev": any(token in include_text for token in ("tests", "evals")),
    }


def install_row(repo: Path, unit: str, manifests) -> dict:
    with tempfile.TemporaryDirectory(prefix="unit-matrix-") as temp:
        home = Path(temp).resolve()
        if home == Path.home().resolve():
            raise ValueError("矩阵目标必须与用户主目录隔离")
        name = package_name(repo, unit)
        key = (load_manifest(repo, unit)["kind"], name)
        expected = {f"{kind}s/{pkg}" for kind, pkg in closure(manifests, [key])}
        proc = isolated_install(repo, home, name)
        store = home / ".agents"
        installed = store / store_relpath(repo, unit)
        actual = {p.parent.relative_to(store).as_posix() for p in store.rglob("manifest.yaml")}
        return {
            "install_exit": proc.returncode,
            "install_present": installed.is_dir() and (installed / "manifest.yaml").is_file(),
            "install_dev_leaks": _dev_hits(store),
            "closure_diff": sorted(actual ^ expected),
            "wrote_real_home": home == Path.home().resolve(),
            "stderr_tail": (proc.stderr or "")[-400:],
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-install", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--jobs", type=int, default=max(1, os.cpu_count() or 1))
    args = parser.parse_args()
    units = list(iter_release_units(args.repo))
    manifests = [] if args.skip_install else [load_manifest(args.repo, u) for u in [*units, COMPAT_LIB]]
    if args.limit is not None:
        units = units[: args.limit]

    def evaluate(unit: str) -> dict:
        row = source_row(args.repo, unit)
        source_ok = (
            row["source_manifest"]
            and not row["include_missing"]
            and not row["include_leaks_dev"]
        )
        if not args.skip_install:
            row.update(install_row(args.repo, unit, manifests))
            ok = (
                source_ok
                and row["install_exit"] == 0
                and row["install_present"]
                and not row["closure_diff"]
                and not row["install_dev_leaks"]
                and not row["wrote_real_home"]
            )
        else:
            ok = source_ok
        row["ok"] = ok
        return row

    jobs = 1 if args.skip_install else max(1, args.jobs)
    if jobs == 1:
        rows = [evaluate(unit) for unit in units]
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            rows = list(pool.map(evaluate, units))
    failed = 0
    for row in rows:
        if not row["ok"]:
            failed += 1
        print(
            f"{row['unit']}\tok={row['ok']}\tsource={row['source_manifest']}\tinstall={row.get('install_exit', 'skipped')}",
            flush=True,
        )
    payload = {
        "units": len(rows),
        "failed": failed,
        "compat_lib_excluded": COMPAT_LIB,
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failed or tuple(units) != RELEASE_UNITS[:args.limit] else 0


if __name__ == "__main__":
    raise SystemExit(main())
