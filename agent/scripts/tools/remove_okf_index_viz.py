#!/usr/bin/env python3
"""One-time removal of OKF index.md/viz.html artifacts.

The migration is safe by default: it only prints the plan. ``--apply`` deletes
tracked targets whose working-tree and index states are clean. Untracked and
dirty targets are reported and left untouched.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Iterable


TARGET_NAMES = frozenset({"index.md", "viz.html"})


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
    )


def require_git_root(repo: Path) -> None:
    result = git(repo, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        raise SystemExit(f"not a Git repository: {repo}")
    root = Path(result.stdout.strip()).resolve()
    if root != repo.resolve():
        raise SystemExit(f"--repo must be Git root: {root}")


def tracked_targets(repo: Path) -> list[str]:
    result = git(repo, "ls-files", "-z")
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "git ls-files failed")
    return sorted(
        item for item in result.stdout.split("\0")
        if item and Path(item).name in TARGET_NAMES
    )


def untracked_targets(repo: Path, tracked: Iterable[str]) -> list[str]:
    known = set(tracked)
    found: list[str] = []
    for path in repo.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            relative = path.relative_to(repo).as_posix()
        except ValueError:
            continue
        if ".git" in path.parts:
            continue
        if path.name in TARGET_NAMES and relative not in known:
            found.append(relative)
    return sorted(found)


def is_clean(repo: Path, relative: str) -> bool:
    worktree = git(repo, "diff", "--quiet", "--", relative)
    staged = git(repo, "diff", "--cached", "--quiet", "--", relative)
    return worktree.returncode == 0 and staged.returncode == 0


def run(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    require_git_root(repo)
    tracked = tracked_targets(repo)
    untracked = untracked_targets(repo, tracked)
    mode = "apply" if args.apply else "dry-run"
    print(f"mode: {mode}")
    print(f"repo: {repo}")
    print(f"tracked targets: {len(tracked)}")
    print(f"untracked targets: {len(untracked)}")

    deleted = 0
    skipped: list[str] = []
    for relative in tracked:
        path = repo / relative
        if not path.exists() or path.is_symlink():
            skipped.append(f"missing-or-symlink: {relative}")
            continue
        if not is_clean(repo, relative):
            skipped.append(f"dirty: {relative}")
            continue
        print(f"{'delete' if args.apply else 'would-delete'}: {relative}")
        if args.apply:
            path.unlink()
            deleted += 1

    for relative in untracked:
        skipped.append(f"untracked: {relative}")

    if skipped:
        for item in skipped:
            print(f"SKIP {item}")
    print(f"deleted: {deleted}")
    print(f"skipped: {len(skipped)}")
    if not args.apply:
        print("dry-run: no files changed; pass --apply to delete")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Remove tracked, clean OKF index.md/viz.html artifacts"
    )
    parser.add_argument("--repo", default=".", help="Git repository root")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="delete safe targets; default is dry-run",
    )
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
