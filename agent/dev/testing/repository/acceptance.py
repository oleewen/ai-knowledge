"""Release-only checks against installed copies of the repository combinations."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from ..discovery import _python_env, discover
from ..receipt import read_evidence

INSTALLER = "skill:agent-install:agent-install-python"
# Independent expectations for the combinations in skills/sdd/tests/release_cases.py.
PLAN = {
    ("sdd",): (
        "core/foundation/common/filesystem", "core/foundation/common/git",
        "core/foundation/common/markdown", "core/foundation/common/yaml",
        "core/foundation/common/runtime",  # Transitive dependency of git.
    ),
    ("sdx-srs", "kn-tag"): (
        "sdx/shared", "core/foundation/scripts/lib", "sdx/srs",
        "knowledge/authoring/authoring/overview", "knowledge/ontology/model",
        "knowledge/authoring/maintenance/tag",
    ),
}
SRS = "SRS-261022-审批提效.md"
COMMANDS = {
    "sdd": ["scripts/sdd.py", "status", "spec-smoke", "--root", "."],
    "sdx-srs": ["scripts/srs.py", "validate", "--file", SRS],
    "kn-tag": ["scripts/tag.py", "discover", "--file", SRS, "--keywords", "审批"],
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def installation_cases(repo, root, state):
    data = read_evidence(root / "integration/report.json")
    if digest(data) != state["integration"]:
        raise ValueError("安装场景与同轮集成回执不符")
    details = json.loads(data)["results"][0]["details"]
    modules = subprocess.check_output(
        ["bash", repo / "agent/dev/testing/run.sh", "--list", "--suite", "install"],
        cwd=repo, text=True).splitlines()
    if not modules or len(set(modules)) != len(modules):
        raise ValueError("安装场景计划为空或重复")
    passed = Counter(t["id"] for run in details["processes"] for t in run["timings"]
                     if t["passed"] or t["passed_subtests"])
    cases = []
    for module in modules:
        prefix = module + "."
        selected = [name for name in details["collected"] if name.startswith(prefix)]
        if (not selected or any(name.startswith(prefix) for name in details["skipped"])
                or any(passed[name] != 1 for name in selected)):
            raise ValueError(f"安装场景缺少有效执行 {module}")
        cases.extend(selected)
    return cases


def installer_cases(log):
    records = re.findall(r"(?m)^INSTALLER_CASES (.+)$", log)
    if len(records) != 1:
        raise ValueError("无法核实安装器功能覆盖记录")
    record = json.loads(records[0])
    for key in ("collected", "passed"):
        if not isinstance(record, dict) or not isinstance(record.get(key), list) or not all(
                isinstance(name, str) and name for name in record[key]):
            raise ValueError(f"安装器功能覆盖记录无效 {key}")
    return record


def reference(repo, root, state):
    # Only the Gate-verified Full command may supply installer functional cases.
    data = read_evidence(root / "full/report.json")
    if not state.get("ready") or digest(data) != state.get("full"):
        raise ValueError("安装器功能回执未通过同轮核验")
    repo = repo.resolve()
    suite = discover(repo, strict=True).get(INSTALLER)
    tests = repo / "agent/skills/agent-install/tests"
    if not suite or suite["runner"] != "pytest" or Path(suite["path"]) != tests:
        raise ValueError("安装器功能命令未覆盖完整 pytest 目录")
    rows = [r for r in json.loads(data)["results"] if r["identity"] == INSTALLER]
    if len(rows) != 1 or not rows[0]["details"].get("cases"):
        raise ValueError(f"缺少安装器功能用例 {INSTALLER}")
    # Collect the unfiltered plan without running installer tests a second time.
    env = _python_env(repo)
    env.pop("PYTEST_ADDOPTS", None)
    collected = subprocess.check_output(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "--collect-only",
         "-p", "agent.dev.testing.installer_evidence", "--color=no", "-q", "-o", "addopts=", str(tests)],
        cwd=repo, env=env, text=True)
    expected = Counter(installer_cases(collected)["collected"])
    actual = rows[0]["details"]["cases"]
    log = read_evidence(root / "full" / rows[0]["evidence"]["artifact"]).decode()
    evidence = installer_cases(log)
    if (not expected or expected.total() != len(expected) or type(actual) is not int
            or actual != len(expected) or re.search(r"\b[1-9]\d* deselected\b", log)):
        raise ValueError(f"安装器功能覆盖不完整 {INSTALLER} 应收 {len(expected)} 实收 {actual}")
    for phase in ("collected", "passed"):
        observed = Counter(evidence[phase])
        if observed != expected:
            raise ValueError(f"安装器功能覆盖不完整 {phase} 缺少 {expected - observed} "
                             f"多出 {observed - expected}")
    return dict(identity=INSTALLER, runner=suite["runner"], path=str(tests.relative_to(repo)),
                full=state["full"], integration=state["integration"],
                integration_cases=installation_cases(repo, root, state),
                cases=rows[0]["details"]["cases"], evidence=rows[0]["evidence"])


def exercise(repo, home, roots, state):
    from modules.platform.distribution.installation import Install, artifacts
    from modules.platform.distribution.resolution import dump_lock

    request = Install(home, meta=repo, packages=roots)
    plan = request.preview()
    store = home / ".agents"
    if store.exists():
        raise ValueError("安装预览修改了隔离目标")
    request.apply(plan["approval"], gate=lambda _: state)
    lock = (store / "manifest.lock").read_bytes()
    if lock != dump_lock(plan["lock"]):
        raise ValueError(f"隔离安装锁不符 {roots}")
    installed = {}
    for package in plan["lock"]["packages"]:
        base = store / (package["kind"] + "s") / package["name"]
        files = {p.relative_to(base).as_posix(): (p.read_bytes(), bool(p.stat().st_mode & 0o111))
                 for p in base.rglob("*") if p.is_file()}
        installed[package["name"]] = digest(artifacts.encode(files))
        if installed[package["name"]] != package["artifact_sha256"]:
            raise ValueError(f"隔离安装内容不符 {base}")
    if "sdd" in roots:
        issues = home / "spec-smoke/issues"
        issues.mkdir(parents=True)
        shutil.copyfile(store / "skills/sdd/assets/ticket-template.md", issues / "01-smoke.md")
    else:
        shutil.copyfile(repo / "agent/modules/sdx/srs/tests/fixtures" / SRS, home / SRS)
    calls = {}
    for name in roots:
        script, *args = COMMANDS[name]
        run = subprocess.run([sys.executable, "-IB", store / "skills" / name / script, *args],
                             cwd=home, env=dict(os.environ, HOME=str(home)), stdout=subprocess.PIPE)
        if run.returncode:
            raise ValueError(f"组合 {roots} 根包 {name} 调用失败 {run.returncode}")
        calls[name] = dict(command=COMMANDS[name], exit_code=run.returncode, output=json.loads(run.stdout))
    return dict(round_id=state["round_id"], baseline=state["baseline"], lock=json.loads(lock),
                installed=installed, calls=calls, source="execute")


def execute(repo, root, folder, state):
    folder.mkdir()
    report = dict(round_id=state["round_id"], baseline=state["baseline"],
                  reuse=reference(repo, root, state), combinations={})
    for roots in PLAN:
        key = "+".join(roots)
        with tempfile.TemporaryDirectory() as tmp:
            record = exercise(repo, Path(tmp).resolve(), roots, state)
        data = json.dumps(record, sort_keys=True).encode()
        (folder / (key + ".json")).write_bytes(data)
        report["combinations"][key] = dict(sha256=digest(data), roots=list(roots))
    (folder / "report.json").write_text(json.dumps(report))


def check_record(repo, folder, record, roots, state):
    from modules.platform.distribution.installation import Install

    if record["source"] != "execute" or any(record[k] != state[k] for k in ("round_id", "baseline")):
        raise ValueError(f"组合 {roots} 执行来源、轮次或候选不符")
    packages = record["lock"]["packages"]
    expected = [("skill", r) for r in roots] + [("module", m) for m in PLAN[roots]]
    if sorted((p["kind"], p["name"]) for p in packages) != sorted(expected):
        raise ValueError(f"组合 {roots} 依赖闭包不符")
    # Reconstruct the clean candidate lock without previewing or writing an installation.
    if (folder / ".agents").exists() or (folder / ".agents").is_symlink():
        raise ValueError("证据目录含安装状态")
    if record["lock"] != Install(folder.resolve(), meta=repo, packages=roots).source().plan.lock:
        raise ValueError(f"组合 {roots} 候选锁不符")
    if record.get("installed") != {p["name"]: p["artifact_sha256"] for p in packages}:
        raise ValueError(f"组合 {roots} 安装内容未核实")
    for name in roots:
        call = record["calls"].get(name)
        if (not call or call["command"] != COMMANDS[name] or type(call["exit_code"]) is not int
                or call["exit_code"] != 0 or not valid_output(name, call["output"])):
            raise ValueError(f"组合 {roots} 缺少有效根包调用 {name}")
    if set(record["calls"]) != set(roots):
        raise ValueError(f"组合 {roots} 根包不符")


def valid_output(name, output):
    if name == "sdd":
        return output.get("ready") == ["01"] and output.get("stage") == "development"
    if name == "sdx-srs":
        return output.get("ok") is True and output.get("writes") is False
    return output.get("writes") is False and any("审批" in c["term"] for c in output["candidates"])


def validate(repo, root, folder, report, state):
    if not report:
        return "NOT_RUN", ["隔离安装报告缺失"]
    try:
        if "error" in report:
            raise ValueError(report["error"])
        if not report.get("combinations"):
            raise ValueError("缺少隔离安装组合证据")
        if any(report[k] != state[k] for k in ("round_id", "baseline")):
            raise ValueError("隔离安装轮次或候选不符")
        if report["reuse"] != reference(repo, root, state):
            raise ValueError("安装器功能引用不符")
        for roots in PLAN:
            key = "+".join(roots)
            entry = report["combinations"].get(key)
            if not entry or entry["roots"] != list(roots):
                raise ValueError(f"缺少组合或根包 {key}")
            data = read_evidence(folder / (key + ".json"))
            if digest(data) != entry["sha256"]:
                raise ValueError(f"组合 {key} 证据摘要不符")
            check_record(repo, folder, json.loads(data), roots, state)
        if len(report["combinations"]) != len(PLAN):
            raise ValueError("发行组合计划不符")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        return "ERROR", [f"安装验收失败 {exc}"]
    return "PASS", []
