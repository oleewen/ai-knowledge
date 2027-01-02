"""One content-bound Full + Integration round for CI and local operations."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import tempfile
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
from typing import NamedTuple
import uuid

from .reporting import diagnostic
from .receipt import command_inputs, differences, read_evidence
from .repository.release import validate_suite

SUITES = {"full": ["--full", "--no-integration"], "integration": ["--suite", "integration"]}
TARGETS = {
    "regression": (),
    "development": (),
    "release": ("architecture", "install", "combination", "release-approval"),
    "source-install": ("target-preview", "source-checks", "install-approval", "locked-recheck"),
}
RUNNER = ["bash", "agent/dev/testing/run.sh"]
EXCLUDED = {".git", ".venv", ".worktrees", ".sdd", ".agent-regression", ".agents",
            ".codex", ".pytest_cache", ".hypothesis", "__pycache__", ".mypy_cache",
            ".ruff_cache", "node_modules", ".DS_Store"}
TOOL_ENV = ("PATH", "BASH5", "TEST_BASH5", "TEST_PYTHON", "PYTHON", "KNOWLEDGE_PYTHON")
PARAM_ENV = ("PYTHONPATH", "LANG", "LC_ALL", "TZ", "CI", "PYTHONHASHSEED",
             "PYTEST_ADDOPTS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "TEST_FAIL_FAST", "TEST_SELECTION")


def fingerprint(repo):
    return _inputs(repo)[0]


def _inputs(repo):
    digest = hashlib.sha256()
    groups = {}

    def add(category, *values):
        data = json.dumps([category, *values], sort_keys=True).encode() + b"\n"
        digest.update(data)
        groups.setdefault(category, hashlib.sha256()).update(data)

    add("repository", str(repo.resolve()))
    add("tools", platform.platform(), sys.version, sys.executable,
        {k: os.getenv(k) for k in TOOL_ENV})
    add("parameters", {k: os.getenv(k) for k in PARAM_ENV})
    add("command", {name: command_inputs(args) for name, args in SUITES.items()})
    add("dependencies", sorted((d.name, d.version) for d in importlib.metadata.distributions()))
    for tool in ("bash", "git", "perl", "rsync", "rg", "python3", "shellcheck",
                 sys.executable, "/opt/homebrew/bin/bash", "/usr/local/bin/bash",
                 *(os.getenv(key, "") for key in ("BASH5", "TEST_BASH5", "PYTHON",
                                                  "TEST_PYTHON", "KNOWLEDGE_PYTHON"))):
        path = shutil.which(tool)
        if path:
            add("tools", path, hashlib.sha256(Path(path).read_bytes()).hexdigest())

    def visit(directory):
        for path in sorted(directory.iterdir()):
            if path.name in EXCLUDED or path.suffix == ".pyc":
                continue
            name = str(path.relative_to(repo))
            if path.is_symlink():
                add("repository", name, "link", os.readlink(path))
            elif path.is_dir():
                visit(path)
            elif path.is_file():
                add("repository", name, path.stat().st_mode & 0o111, hashlib.sha256(path.read_bytes()).hexdigest())
    visit(repo)
    for key in ("SDD_I05_CANDIDATE", "SDD_I05_LEGACY"):
        override = os.getenv(key)
        if override:
            _sample_inputs(key, Path(override), add)
    upstream = os.getenv("SDD_UPSTREAM_ROOT")
    if upstream:
        _upstream_inputs(repo, Path(upstream), add)
    return digest.hexdigest(), {key: value.hexdigest() for key, value in groups.items()}


def _upstream_inputs(repo, source, add):
    """Mirror test_pinned_execution_files without walking the upstream checkout."""
    key = "SDD_UPSTREAM_ROOT"
    try:
        if not source.is_absolute():
            raise ValueError
        add("parameters", key, str(source))
        lock_path = repo / "agent/skills/sdd/tests/upstream/sources.lock.json"
        try:
            lock = json.loads(lock_path.read_bytes())
        except FileNotFoundError:
            if lock_path.is_symlink():
                raise
            add("repository", key, "sources.lock.json", "missing")
            return
        paths = {Path(lock["license_path"])}
        for entry in lock["skills"].values():
            paths.update(Path(entry["path"]) / name for name in entry["sha256"])
        for name in sorted(paths):
            if name.is_absolute() or ".." in name.parts:
                raise ValueError
            path = source / name
            try:
                if not stat.S_ISREG(path.stat().st_mode):
                    raise ValueError
                value = hashlib.sha256(path.read_bytes()).hexdigest()
            except (FileNotFoundError, NotADirectoryError):
                value = "missing"
            add("repository", key, str(name), value)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
        raise ValueError(f"{key} 外部样本无法核实") from None


def _sample_inputs(key, source, add):
    """I05 copies packages under agent, following links and ignoring bytecode."""
    ancestors = set()

    def visit(directory):
        info = directory.stat()
        identity = info.st_dev, info.st_ino
        if identity in ancestors:
            raise ValueError
        ancestors.add(identity)
        for path in sorted(directory.iterdir()):
            if path.name == "__pycache__" or path.suffix == ".pyc":
                continue
            name = str(path.relative_to(source))
            if path.is_symlink():
                add("repository", key, name, "link", os.readlink(path))
            if path.is_dir():
                add("repository", key, name, "directory")
                visit(path)
            elif path.is_file():
                add("repository", key, name, path.stat().st_mode & 0o111,
                    hashlib.sha256(path.read_bytes()).hexdigest())
            else:
                raise ValueError
        ancestors.remove(identity)

    try:
        # Integration runs from a temporary directory, so relative paths are ambiguous.
        if not source.is_absolute():
            raise ValueError
        source = source.resolve(strict=True)
        add("parameters", key, str(source))
        visit(source / "agent")
    except (OSError, RuntimeError, ValueError):
        raise ValueError(f"{key} 外部样本无法核实") from None


def validate_schedule_load(rows):
    """Limit drift across all trials to one unit of one-minute system load."""
    loads = [row.get("measured_load") for row in rows]
    if not loads or any(type(n) not in (int, float) or n < 0 or not math.isfinite(n)
                        for n in loads):
        raise ValueError("实测负载缺失或无效")
    if max(loads) - min(loads) > 1:
        raise ValueError("实测负载极差超过 1，样本不可比")


def schedule(profile, total):
    full, integration = (profile["seconds"][name] for name in SUITES)
    if not all(math.isfinite(t) and t > 0 for t in (full, integration)):
        return {}, ""
    slots = min(total - 1, max(1, round(total * full / (full + integration))))
    files = profile.get("files", {})
    ranked = sorted((name for name, duration in files.items()
                     if re.fullmatch(r"test_[\w.-]+\.py", name)
                     and math.isfinite(duration) and duration >= 0),
                    key=lambda name: (-files[name], name))
    return dict(full=slots, integration=total - slots), "\n".join(ranked)


class TargetPlan(NamedTuple):
    scope: list[str]
    pending: dict
    affected: dict
    base: str
    partial: bool


class Gate:
    def __init__(self, repo):
        self.repo = Path(repo).resolve()
        self.root = self.repo / ".agent-regression"
        self._plans = {}
        self._bound_plan = None
        self.runner = self.repo / "agent/dev/testing/run.sh"

    def _environment(self, **extra):
        env = dict(os.environ, AGENT_REGRESSION_ACTIVE="1", **extra)
        for key in ("AGENT_TOTAL_JOBS", "AGENT_PEER_DONE", "AGENT_FILE_ORDER"):
            if key not in extra:
                env.pop(key, None)
        env.setdefault("PYTHON", sys.executable)
        env.setdefault("TEST_PYTHON", sys.executable)
        env.pop("SUITE_TEST_ROOT", None)
        return env

    def preflight(self, base=None):
        if os.getenv("AGENT_REGRESSION_ACTIVE"):
            raise ValueError("禁止回归套件递归执行")
        args = ["bash", self.runner, "--preflight"]
        if base is not None:
            args.extend(["--affected-base", base])
        result = subprocess.run(args, cwd=self.repo, text=True, capture_output=True,
                                env=self._environment())
        if result.returncode:
            raise ValueError(f"回归预检失败 {result.stderr}{result.stdout}".strip())
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")

    def ticket_preflight(self, base, *, require_partial=False):
        """Run the approved ticket range without publishing formal evidence."""
        if os.getenv("AGENT_REGRESSION_ACTIVE"):
            raise ValueError("禁止回归套件递归执行")
        plan = self._target_plan(["development"], (), base)
        if not plan.partial:
            if require_partial:
                raise ValueError("影响范围已扩大，须重新预览")
            self.preflight(base)
            return "full"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "affected"
            env = self._environment(AFFECTED_LOCAL_GATE="1")
            subprocess.run([*RUNNER, "--affected", "--affected-base", plan.base,
                            "--strict", "--results-dir", folder], cwd=self.repo,
                           env=env, check=True, stdout=sys.stderr)
            expected = "".join(f"{label} {key}\n" for key, label in plan.affected.items())
            subprocess.run([sys.executable, "-B", self.runner.with_name("affected.py"),
                            "--root", self.repo, "--base", plan.base, "--verify-local", folder],
                           cwd=self.repo, env=env, check=True, input=expected, text=True)
        return "affected"

    def _run(self, name, *args, **extra):
        env = self._environment(**extra)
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

    def preview(self, *, reuse=None, details=None):
        self._plans.clear()
        return self._inspect(*_inputs(self.repo), reuse=reuse, details=details)

    def _inspect(self, baseline, inputs, *, reuse=None, details=None):
        if not self.runner.is_file():
            return dict(round_id="", baseline=baseline, ready=False, missing=list(SUITES),
                        inputs=inputs, changes=["plan"])
        plans = {name: self._expected(name, baseline) for name in SUITES}
        inputs["plan"] = hashlib.sha256(json.dumps(plans, sort_keys=True).encode()).hexdigest()
        if details is None:
            details = {}
        changes = ["unknown"]
        try:
            receipt = json.loads(read_evidence(self.root / "current.json"))
            if isinstance(receipt, dict):
                changes = differences(receipt, baseline, inputs)
                candidate = receipt.get("round_id")
                if (not isinstance(candidate, str) or not re.fullmatch("[0-9a-f]{32}", candidate)
                        or self.root.is_symlink() or (self.root / candidate).is_symlink()):
                    changes.append("round")
            if changes:
                receipt = {}
        except FileNotFoundError:
            changes = ["missing"]
            receipt = {}
        except (OSError, ValueError):
            receipt = {}
        round_id = receipt.get("round_id", "")
        valid = {}
        if round_id:
            for name in SUITES:
                begin = diagnostic("now") if reuse is not None else None
                folder = self.root / round_id / name
                try:
                    details[name] = ("invalid", "report", "")
                    report = read_evidence(folder / "report.json")
                    digest = hashlib.sha256(report).hexdigest()
                    details[name] = ("invalid", "report", digest)
                    data = json.loads(report)
                    if not isinstance(data, dict):
                        continue
                    if data == {"complete": False, "results": []}:
                        changes.append("interrupted")
                        continue
                    other = data.get("round_id")
                    if ((isinstance(other, str) and re.fullmatch("[0-9a-f]{32}", other)
                         and other != round_id) or data.get("baseline") != baseline):
                        changes.append("round" if other != round_id else "unknown")
                        valid.clear()
                        details.clear()
                        round_id = ""
                        break
                    rows = data.get("results")
                    details[name] = ("invalid", "digest" if digest != receipt.get(name)
                                     else "validation", digest)
                    if isinstance(rows, list):
                        for (_, identity), row in zip(plans[name], rows):
                            if not isinstance(row, dict) or row.get("identity") != identity:
                                continue
                            if row.get("status") == "SKIP":
                                details[name, identity] = ("skipped", "suite_skipped", digest)
                            elif row.get("status") == "FAIL":
                                details[name, identity] = ("failed", "suite_failed", digest)
                    if digest != receipt.get(name):
                        continue
                    status, _ = validate_suite(folder, plans[name], round_id, baseline)
                    if status == "PASS":
                        valid[name] = digest
                        if reuse is not None:
                            reuse[name] = ("reuse", name, begin, diagnostic("now"))
                except FileNotFoundError:
                    details[name] = ("missing", "report", "")
                    changes.append("missing")
                except (OSError, ValueError):
                    changes.append("evidence")
        missing = [name for name in SUITES if name not in valid]
        if missing and not changes:
            changes.append("evidence" if round_id else "unknown")
        return dict(round_id=round_id, baseline=baseline, ready=not missing, missing=missing,
                    inputs=inputs, changes=list(dict.fromkeys(changes)), **valid)

    def _target_plan(self, targets, required, base):
        """Only Full + Integration determine ready. Other obligations stay separate."""
        scope = list(dict.fromkeys(targets or ["regression"]))
        if not set(scope) <= TARGETS.keys():
            raise ValueError("未知回归目标")
        affected = {}
        base = base or ""
        partial = False
        if "development" in scope:
            revision = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "--end-of-options",
                                       f"{base}^{{commit}}"], cwd=self.repo, capture_output=True, text=True)
            start = revision.stdout.strip()
            if (not base or revision.returncode or subprocess.run(
                    ["git", "merge-base", "--is-ancestor", start, "HEAD"],
                    cwd=self.repo, capture_output=True).returncode):
                print("无法核实影响基线，回退完整回归", file=sys.stderr)
                args = ["--full"]
            else:
                base = start
                args = ["--affected", "--affected-base", base]
            output = subprocess.check_output([*RUNNER, *args, "--print-plan"], cwd=self.repo,
                                             env=self._environment(AFFECTED_LOCAL_GATE="1"), text=True)
            partial = scope == ["development"] and output.startswith("Affected 套件:")
            for line in output.splitlines():
                if line.startswith("Affected "):
                    continue
                label, identity = line.split()
                affected[identity] = label
            if not affected:
                raise ValueError("影响计划为空")
        pending = {}
        for label in dict.fromkeys(required):
            if not re.fullmatch(r"[\w][\w.-]*(?::[\w./-]+:[\w.-]+)?", label):
                raise ValueError(f"无效定向套件 {label!r}")
            output = subprocess.check_output([*RUNNER, "--suite", label, "--print-plan"],
                                             cwd=self.repo, env=self._environment(), text=True)
            pair = output.split()
            if len(pair) != 2 or pair[0] != label:
                raise ValueError(f"定向计划身份不符 {label}")
            pending[pair[1]] = None
        return TargetPlan(scope, pending, affected, base, partial)

    def _targeted(self, state, check, execute):
        identity = check["identity"]
        round_id = state["round_id"]
        if not round_id:
            return
        key = identity.encode()
        if identity == "affected-consumers":
            cases = subprocess.check_output([*check["command"], "--list"], cwd=self.repo,
                                            env=self._environment())
            if not cases.strip():
                raise ValueError("消费方用例为空")
            key += b"\0" + cases
        folder = self.root / round_id / ("targeted-" + hashlib.sha256(key).hexdigest())
        plan = [(identity, identity)]

        def verified():
            status, _ = validate_suite(folder, plan, round_id, state["baseline"])
            if status != "PASS":
                return ""
            return hashlib.sha256(read_evidence(folder / "report.json")).hexdigest()

        if ":" not in identity and check["suite"] == "targeted":
            script = self.runner.parent / identity / "run.sh"
            if not script.is_file() or not script.resolve().is_relative_to(self.runner.parent):
                scenarios = subprocess.run([*check["command"], "--list"], cwd=self.repo,
                                           env=self._environment(), capture_output=True, text=True)
                if scenarios.returncode or not scenarios.stdout.strip():
                    if execute:
                        raise ValueError(f"定向套件不可执行 {identity}")
                    check.update(reason="unavailable")
                    return
        # Publish the digest only after both the runner and evidence checks succeed.
        receipt = folder / "report.sha256"
        digest = verified()
        if digest:
            try:
                if read_evidence(receipt) != digest.encode():
                    digest = ""
            except (ValueError, OSError):
                digest = ""
        source = "reuse"
        if not digest and execute:
            if folder.exists() or folder.is_symlink():
                folder.rename(folder.with_name(f"invalid-{uuid.uuid4().hex}"))
            env = self._environment(TEST_ROUND_ID=round_id, TEST_BASELINE=state["baseline"])
            if identity == "integration" and check["suite"] == "affected":
                env["AFFECTED_LOCAL_GATE"] = "1"
            subprocess.run([*check["command"], "--results-dir", folder], cwd=self.repo,
                           env=env, stdout=subprocess.PIPE, check=True)
            digest = verified()
            if not digest:
                raise ValueError(f"定向套件 {identity} 证据无效")
            with receipt.open("xb") as stream:
                stream.write(digest.encode())
            source = "execute"
        if digest:
            check.update(status="passed", source=source, reason="verified", digest=digest,
                         evidence=str((folder / "report.json").relative_to(self.repo)))
        elif folder.exists() or folder.is_symlink():
            check.update(status="invalid", reason="validation")

    def inspect(self, *, targets=(), required=(), base=None):
        plan = self._target_plan(targets, required, base)
        details = {}
        state = self.preview(details=details)
        result = self._resolve(state, details, plan, execute=False)
        if plan.partial:
            result["partial"] = True
        return result

    def _resolve(self, state, details, plan, *, execute, executed=()):
        result = self._diagnosis(state, details, plan, executed)
        for check in result["checks"]:
            if check["suite"] in ("targeted", "affected"):
                self._targeted(state, check, execute)
        return result

    def _diagnosis(self, state, details, plan, executed=()):
        scope, pending, affected, base, partial = plan
        pending, affected = pending.copy(), affected.copy()
        if not partial and "affected-consumers" in affected:
            # The complete integration run includes the selected consumer cases.
            del affected["affected-consumers"]
            affected["integration"] = "integration"
        checks = []
        for name, args in SUITES.items():
            for label, identity in self._expected(name, state["baseline"]):
                reasons = [target for target in scope if target != "development"]
                if "development" in scope:
                    project = name == "full" and ":" not in identity
                    if project or identity in affected:
                        reasons.append("development")
                    if project:
                        reasons.append("project")
                    if identity in affected:
                        reasons.append("affected")
                        del affected[identity]
                if identity in pending:
                    reasons.append("targeted")
                    del pending[identity]
                if not reasons:
                    continue
                if partial and name not in state:
                    command = [*RUNNER, "--suite", identity]
                    if identity == "integration":
                        command.extend(["--affected-base", base])
                    checks.append(dict(identity=identity, label=identity, suite="affected",
                                       required_by=reasons, command=command,
                                       status="missing", source="not_run", reason="missing",
                                       evidence="", digest=""))
                    continue
                passed = name in state
                default = "missing" if state["changes"] == ["missing"] else "invalid"
                fallback = details.get(name, (default, ",".join(state["changes"]), ""))
                status, reason, digest = details.get((name, identity), fallback)
                checks.append(dict(identity=identity, label=label, suite=name,
                                   required_by=reasons, command=[*RUNNER, *args],
                                   status="passed" if passed else status,
                                   source="execute" if name in executed else "reuse" if passed else "not_run",
                                   reason="verified" if passed else reason,
                                   evidence=f".agent-regression/{state['round_id']}/{name}/report.json"
                                   if state["round_id"] else "", digest=state.get(name, digest)))

        def obligation(identity, suite, reasons, command):
            checks.append(dict(identity=identity, label=identity, suite=suite, required_by=reasons,
                               command=command, status="planned", source="not_run",
                               reason="outside_regression", evidence="", digest=""))

        for identity in affected:
            reasons = ["development", "affected"]
            if identity in pending:
                reasons.append("targeted")
                del pending[identity]
            command = [*RUNNER, "--suite", identity]
            if identity == "affected-consumers":
                command.extend(["--affected-base", base])
            obligation(identity, "affected", reasons, command)
        for identity in pending:
            obligation(identity, "targeted", [*scope, "targeted"], [*RUNNER, "--suite", identity])
        for target in scope:
            for identity in TARGETS[target]:
                obligation(identity, target, [target], [])
        return dict(schema_version=1, scope=scope, checks=checks, **state)

    def bind(self, plan):
        """Bind approval to inputs, independent of evidence acquired after preview."""
        state = self.preview()
        self._bound_plan = state.get("inputs", {}).get("plan")
        payload = json.dumps([str(self.repo), state["baseline"], self._bound_plan, plan], sort_keys=True)
        return dict(regression=state, approval=hashlib.sha256(payload.encode()).hexdigest())

    def recheck(self, evidence):
        # Under the target lock, even a list-only runner invocation is forbidden.
        baseline, inputs = _inputs(self.repo)
        if (not evidence["ready"] or any((name, evidence["baseline"]) not in self._plans for name in SUITES)
                or baseline != evidence["baseline"]
                or self._inspect(baseline, inputs) != evidence):
            raise ValueError("回归输入或证据已变化，须重新预览")

    def _clean_commit(self):
        head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=self.repo,
                              capture_output=True, text=True)
        if head.returncode:
            return None
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"],
                                cwd=self.repo, capture_output=True)
        if not status.returncode and not status.stdout:
            return head.stdout.strip()
        return None

    def _record_verified(self, commit, state, result):
        # A failed/new round can replace current.json. Keep the last success separately.
        if not commit or commit != self._clean_commit():
            return
        reports = {name: state[name] for name in SUITES if name in state}
        for check in result.get("checks", []):
            if check["suite"] in ("affected", "targeted") and check["status"] == "passed":
                reports[Path(check["evidence"]).parent.name] = check["digest"]
        if not reports:
            return
        record = dict(commit=commit, round_id=state["round_id"], baseline=state["baseline"],
                      reports=reports)
        tmp = self.root / uuid.uuid4().hex
        tmp.write_text(json.dumps(record))
        tmp.replace(self.root / "verified.json")

    def ensure(self, baseline=None, *, diagnose=False, targets=(), required=(), base=None):
        if os.getenv("AGENT_REGRESSION_ACTIVE"):
            raise ValueError("禁止回归套件递归执行")
        if not self.runner.is_file():
            raise ValueError("缺少回归入口，须重新预览")
        if self.root.is_symlink():
            raise ValueError("回归目录不能为链接")
        self.root.mkdir(exist_ok=True)
        directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            flags = os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            # Concurrent nonexclusive creates can return ENOENT on Darwin.
            try:
                fd = os.open("round.lock", flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
            except FileExistsError:
                fd = os.open("round.lock", flags, dir_fd=directory)
        except OSError as exc:
            raise ValueError("无法安全打开回归轮次锁") from exc
        finally:
            os.close(directory)
        with os.fdopen(fd, "w") as lock:
            start = diagnostic("now")
            fcntl.flock(lock, fcntl.LOCK_EX)
            events = [("wait", "round.lock", start, diagnostic("now"))]
            state = {}
            jobs = {}
            outcome = "ERROR"
            try:
                commit = self._clean_commit()
                plan = self._target_plan(targets, required, base)
                if not plan.partial:
                    self.preflight(base)
                result = self._ensure_locked(baseline, events, state, jobs, plan.partial)
                if diagnose or targets or required:
                    executed = {event[1] for event in events if event[0] in ("execute", "retry")}
                    result = self._resolve(state, {}, plan, execute=True, executed=executed)
                    if plan.partial:
                        verified = self.inspect(targets=targets, required=required, base=base)
                        if (verified["baseline"] != state["baseline"]
                                or verified["round_id"] != state["round_id"]
                                or any(c["status"] != "passed" for c in verified["checks"])
                                or [(c["identity"], c["digest"]) for c in verified["checks"]]
                                != [(c["identity"], c["digest"]) for c in result["checks"]]):
                            raise ValueError("开发回归计划或证据已变化，须重新预览")
                    elif any(c["suite"] == "targeted" for c in result["checks"]):
                        self.recheck(state)
                self._record_verified(commit, state, result)
                outcome = "PASS"
                return result
            finally:
                diagnostic("save", self.repo, "round", start, events, outcome,
                           state.get("round_id", ""), jobs=jobs)

    def _ensure_locked(self, baseline, events, state, jobs, partial=False):
        reuse = {}
        state.update(self.preview(reuse=reuse))
        if ((baseline is not None and baseline != state["baseline"])
                or (self._bound_plan and self._bound_plan != state["inputs"]["plan"])):
            raise ValueError("回归输入已变化，须重新预览")
        events.extend(event for name, event in reuse.items() if name in state)
        if state["ready"]:
            return state
        if partial:
            if not state["round_id"]:
                state["round_id"] = uuid.uuid4().hex
                (self.root / state["round_id"]).mkdir()
                # Bind targeted evidence without publishing Full or Integration digests.
                receipt = {key: state[key] for key in ("round_id", "baseline", "inputs")}
                tmp = self.root / uuid.uuid4().hex
                tmp.write_text(json.dumps(receipt))
                tmp.replace(self.root / "current.json")
            return state
        repair = bool(state["round_id"]) and len(state["missing"]) < len(SUITES)
        if self.root.is_symlink():
            raise ValueError("回归目录不能为链接")
        if not state["round_id"] or len(state["missing"]) == len(SUITES):
            state["round_id"] = uuid.uuid4().hex
        batch = self.root / state["round_id"]
        batch.mkdir(parents=True, exist_ok=True)
        if batch.is_symlink():
            raise ValueError("轮次目录不能为链接")
        if any(name in state for name in SUITES):
            previous = json.loads(read_evidence(self.root / "current.json")).get("jobs")
            if isinstance(previous, dict):
                jobs.update({name: previous[name] for name in SUITES
                             if name in state and type(previous.get(name)) is int})
        allocation, priorities = self._allocation(state)
        failures = []
        for name, output, error, begin, end in self._execute(batch, state, allocation, priorities):
            events.append(("retry" if repair else "execute", name, begin, end))
            folder = batch / name
            plan = self._expected(name, state["baseline"])
            match = re.search(r" jobs=([0-9]{1,10})[）)]\s*$", output)
            if match:
                jobs[name] = int(match[1])
            elif allocation:
                jobs[name] = allocation[name]
            if error:
                print(output, file=sys.stderr)
                failures.append(f"{name} 回归失败，须重新预览")
                if not allocation:
                    raise ValueError(failures[-1]) from error
                continue
            status, errors = validate_suite(folder, plan, state["round_id"], state["baseline"])
            if status != "PASS" or fingerprint(self.repo) != state["baseline"]:
                failures.append(f"{name} 输入变化或证据无效，须重新预览 {errors}")
                if not allocation:
                    raise ValueError(failures[-1])
                continue
            state[name] = hashlib.sha256(read_evidence(folder / "report.json")).hexdigest()
            receipt = {k: v for k, v in state.items() if k not in ("missing", "ready", "changes")}
            receipt["jobs"] = jobs
            tmp = self.root / uuid.uuid4().hex
            tmp.write_text(json.dumps(receipt))
            tmp.replace(self.root / "current.json")
        if failures:
            raise ValueError("；".join(failures))
        state.update(ready=True, missing=[], changes=[])
        self.recheck(state)
        return state

    def _allocation(self, state):
        """Only a matched, isolated R07 comparison can opt into overlap."""
        if len(state["missing"]) != 2 or os.getenv("TEST_FAIL_FAST") == "1":
            return {}, ""
        try:
            total = int(os.getenv("AGENT_RELEASE_JOBS") or os.getenv("TEST_JOBS")
                        or os.cpu_count() or 1)
            if not 2 <= total <= (os.cpu_count() or 1):
                return {}, ""
            profile = json.loads(read_evidence(self.root / "schedule.json"))
            rows = profile["samples"]
            validate_schedule_load(rows)
            conditions = rows[0]["conditions"]
            required = dict(baseline=state["baseline"], sample=state["inputs"]["plan"],
                            machine=platform.platform(), tools=sys.version, jobs=total,
                            coverage="same", nested=1)
            if rows[0]["phase"] != "round" or any(conditions[k] != v for k, v in required.items()):
                return {}, ""
            comparison = diagnostic("compare", rows)
            # Require disjoint observed ranges, including the slowest parallel run.
            if not comparison or comparison["on"]["high"] >= comparison["off"]["low"]:
                return {}, ""
            return schedule(profile, total)
        except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, AttributeError, RecursionError):
            return {}, ""

    def _execute(self, batch, state, allocation, priorities):
        def run(name, **env):
            begin = diagnostic("now")
            try:
                limit = ["--jobs", str(allocation[name])] if allocation else []
                output = self._run(name, "--results-dir", batch / name, *limit,
                                   TEST_ROUND_ID=state["round_id"], TEST_BASELINE=state["baseline"],
                                   **env)
                return name, output, None, begin, diagnostic("now")
            except (subprocess.CalledProcessError, OSError) as exc:
                return name, getattr(exc, "stdout", None) or str(exc), exc, begin, diagnostic("now")

        for name in state["missing"]:
            folder = batch / name
            if folder.exists() or folder.is_symlink():
                folder.rename(batch / f"invalid-{uuid.uuid4().hex}")
            if not allocation:
                yield run(name)
        if not allocation:
            return

        with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(2) as pool:
            futures = []
            for name, slots in allocation.items():
                tmp = Path(root) / name
                tmp.mkdir()
                peer = "integration" if name == "full" else "full"
                futures.append(pool.submit(run, name, AGENT_PEER_DONE=str(Path(root) / peer) + ".done",
                                           AGENT_TOTAL_JOBS=str(sum(allocation.values())),
                                           AGENT_FILE_ORDER=priorities if name == "integration" else "",
                                           TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp),
                                           TEST_JOBS=str(slots)))
            for future in as_completed(futures):
                result = future.result()
                (Path(root) / (result[0] + ".done")).touch()
                yield result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inspect", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    parser.add_argument("--affected-base")
    parser.add_argument("--target", action="append", choices=TARGETS)
    parser.add_argument("--require-suite", action="append", default=[])
    args = parser.parse_args()
    gate = Gate(Path.cwd())
    if args.affected_base is not None and not (args.preflight or "development" in (args.target or [])):
        parser.error("--affected-base requires --preflight")
    try:
        if args.preflight:
            gate.preflight(args.affected_base)
        options = dict(targets=args.target, required=args.require_suite, base=args.affected_base)
        result = (gate.inspect(**options) if args.inspect or args.preflight
                  else gate.ensure(diagnose=True, **options))
        if set(result["scope"]) - {"development"}:
            from .sdd_compatibility import candidate_inputs
            result["candidate"] = candidate_inputs(gate.repo, gate._clean_commit())
        print(json.dumps(result))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
