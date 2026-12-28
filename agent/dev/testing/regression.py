"""One content-bound Full + Integration round for CI and local operations."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import uuid

from .repository.release import validate_suite

SUITES = {"full": ["--full", "--no-integration"], "integration": ["--suite", "integration"]}
EXCLUDED = {".git", ".venv", ".worktrees", ".sdd", ".agent-regression", ".agents",
            ".codex", ".pytest_cache", ".hypothesis", "__pycache__", ".mypy_cache",
            ".ruff_cache", "node_modules", ".DS_Store"}
ENV = ("PATH", "BASH5", "TEST_BASH5", "TEST_PYTHON", "PYTHON", "PYTHONPATH",
       "KNOWLEDGE_PYTHON", "LANG", "LC_ALL", "TZ", "CI", "PYTHONHASHSEED",
       "PYTEST_ADDOPTS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "TEST_JOBS")


def fingerprint(repo):
    digest = hashlib.sha256()

    def add(*values):
        digest.update(json.dumps(values, sort_keys=True).encode() + b"\n")

    add(platform.platform(), sys.version, sys.executable, {k: os.getenv(k) for k in ENV})
    add(sorted((d.name, d.version) for d in importlib.metadata.distributions()))
    for tool in ("bash", "git", "perl", "rsync", "rg", "python3", "shellcheck",
                 sys.executable, "/opt/homebrew/bin/bash", "/usr/local/bin/bash",
                 *(os.getenv(key, "") for key in ("BASH5", "TEST_BASH5", "PYTHON",
                                                  "TEST_PYTHON", "KNOWLEDGE_PYTHON"))):
        path = shutil.which(tool)
        if path:
            add(path, hashlib.sha256(Path(path).read_bytes()).hexdigest())

    def visit(directory):
        for path in sorted(directory.iterdir()):
            if path.name in EXCLUDED or path.suffix == ".pyc":
                continue
            name = str(path.relative_to(repo))
            if path.is_symlink():
                add(name, "link", os.readlink(path))
            elif path.is_dir():
                visit(path)
            elif path.is_file():
                add(name, path.stat().st_mode & 0o111, hashlib.sha256(path.read_bytes()).hexdigest())
    visit(repo)
    return digest.hexdigest()


class Gate:
    def __init__(self, repo):
        self.repo = Path(repo).resolve()
        self.root = self.repo / ".agent-regression"
        self._plans = {}
        self.runner = self.repo / "agent/dev/testing/run.sh"

    def _run(self, name, *args, **extra):
        env = dict(os.environ, AGENT_REGRESSION_ACTIVE="1", **extra)
        env.setdefault("PYTHON", sys.executable)
        env.setdefault("TEST_PYTHON", sys.executable)
        env.pop("SUITE_TEST_ROOT", None)
        return subprocess.run(["bash", self.runner, *SUITES[name], *args], cwd=self.repo,
                              env=env, check=True, text=True, stdout=subprocess.PIPE).stdout

    def plan(self, name):
        lines = self._run(name, "--print-plan").splitlines()
        plan = [tuple(line.split()) for line in lines]
        if not plan or any(len(pair) != 2 for pair in plan):
            raise ValueError("回归计划为空或格式错误")
        if name == "integration" and plan != [("integration", "integration")]:
            raise ValueError("Integration 计划错误")
        return plan

    def _expected(self, name, baseline):
        key = name, baseline
        if key not in self._plans:
            self._plans[key] = self.plan(name)
        return self._plans[key]

    def preview(self):
        return self._inspect(fingerprint(self.repo))

    def _inspect(self, baseline):
        try:
            receipt = json.loads((self.root / "current.json").read_text())
            if (not isinstance(receipt, dict) or receipt.get("baseline") != baseline
                    or not isinstance(receipt.get("round_id"), str)
                    or not re.fullmatch("[0-9a-f]{32}", receipt["round_id"])
                    or self.root.is_symlink() or (self.root / receipt["round_id"]).is_symlink()):
                receipt = {}
        except (OSError, ValueError):
            receipt = {}
        round_id = receipt.get("round_id", "")
        valid = {}
        if round_id:
            for name in SUITES:
                folder = self.root / round_id / name
                try:
                    digest = hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()
                    if digest != receipt.get(name):
                        continue
                    status, _ = validate_suite(folder, self._expected(name, baseline), round_id, baseline)
                    if status == "PASS":
                        valid[name] = digest
                except (OSError, ValueError, subprocess.CalledProcessError):
                    continue
        missing = [name for name in SUITES if name not in valid]
        return dict(round_id=round_id, baseline=baseline, ready=not missing, missing=missing, **valid)

    def bind(self, plan):
        """Bind approval to inputs, independent of evidence acquired after preview."""
        state = self.preview()
        payload = json.dumps([str(self.repo), state["baseline"], plan], sort_keys=True)
        return dict(regression=state, approval=hashlib.sha256(payload.encode()).hexdigest())

    def recheck(self, evidence):
        # Under the target lock, even a list-only runner invocation is forbidden.
        if (not evidence["ready"] or any((name, evidence["baseline"]) not in self._plans for name in SUITES)
                or fingerprint(self.repo) != evidence["baseline"]
                or self._inspect(evidence["baseline"]) != evidence):
            raise ValueError("回归输入或证据已变化，须重新预览")

    def ensure(self, baseline=None):
        if os.getenv("AGENT_REGRESSION_ACTIVE"):
            raise ValueError("禁止回归套件递归执行")
        state = self.preview()
        if baseline is not None and baseline != state["baseline"]:
            raise ValueError("回归输入已变化，须重新预览")
        if state["ready"]:
            return state
        if self.root.is_symlink():
            raise ValueError("回归目录不能为链接")
        if not state["round_id"] or len(state["missing"]) == len(SUITES):
            state["round_id"] = uuid.uuid4().hex
        batch = self.root / state["round_id"]
        batch.mkdir(parents=True, exist_ok=True)
        if batch.is_symlink():
            raise ValueError("轮次目录不能为链接")
        for name in state["missing"]:
            plan = self._expected(name, state["baseline"])
            folder = batch / name
            if folder.exists() or folder.is_symlink():
                folder.rename(batch / f"invalid-{uuid.uuid4().hex}")
            try:
                self._run(name, "--results-dir", folder, TEST_ROUND_ID=state["round_id"],
                          TEST_BASELINE=state["baseline"])
            except subprocess.CalledProcessError as exc:
                print(exc.stdout, file=sys.stderr)
                raise ValueError(f"{name} 回归失败，须重新预览") from exc
            status, errors = validate_suite(folder, plan, state["round_id"], state["baseline"])
            if status != "PASS" or fingerprint(self.repo) != state["baseline"]:
                raise ValueError(f"{name} 输入变化或证据无效，须重新预览 {errors}")
            state[name] = hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()
            receipt = {k: v for k, v in state.items() if k not in ("missing", "ready")}
            tmp = self.root / uuid.uuid4().hex
            tmp.write_text(json.dumps(receipt))
            tmp.replace(self.root / "current.json")
        state.update(ready=True, missing=[])
        self.recheck(state)
        return state


if __name__ == "__main__":
    print(json.dumps(Gate(Path.cwd()).ensure()))
