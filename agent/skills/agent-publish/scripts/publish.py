#!/usr/bin/env python3
"""One approval-bound local publishing entry point."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

AGENT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.distribution.publishing import stable
from modules.platform.distribution.resolution import official
from modules.platform.distribution.installation.official import isolated


def verify(repo, result, candidates, tools):
    from dev.architecture.audit import audit_graph
    from dev.architecture.rules import REPOSITORY_RULES
    from dev.testing.reporting import log_result

    skipped = {}
    findings = audit_graph(repo / "agent", extra_rules=REPOSITORY_RULES, skipped=skipped)
    if findings or any(path.endswith("manifest.yaml") for path in skipped):
        raise ValueError(f"架构检查失败 {findings} {skipped}")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        state = isolated(result["lock"], candidates, tools, home)
        suite = repo / result["scope"]["suite"]

        def exercise(home):
            return subprocess.run(
                [sys.executable, "-IB", "-m", "unittest", "discover",
                 "-s", suite.parent, "-p", suite.name, "-v"], cwd=home,
                env=dict(os.environ, HOME=str(home), AGENT_REGRESSION_ACTIVE="1"),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

        # Negative controls distinguish a passing suite from one sensitive to each root.
        controls = []
        for root in result["scope"]["roots"]:
            with tempfile.TemporaryDirectory() as control:
                control_home = Path(control).resolve()
                isolated(result["lock"], candidates, tools, control_home)
                path = control_home / ".agents" / (root["kind"] + "s") / root["name"]
                with tempfile.TemporaryDirectory() as scratch:
                    path.rename(Path(scratch) / "root")
                    missing = exercise(control_home)
            if missing.returncode != 1 or b"FAILED (" not in missing.stdout:
                raise ValueError(f"组合验收未检出缺少根包 {root['name']}")
            controls.append(official.digest(missing.stdout))
        run = exercise(home)
        status, cases = log_result(run.stdout.decode(), run.returncode)
        if status != "PASS" or not cases or b"skipped=" in run.stdout:
            raise ValueError(f"组合验收未通过 {run.stdout.decode()}")
        return dict(architecture=official.digest(stable.canonical([result["commit"], findings, skipped])),
                    install=official.digest(stable.canonical(state)),
                    combination=official.digest(stable.canonical([result["scope"], result["lock_sha256"],
                                                                  controls, official.digest(run.stdout)])))


def execute(args, destination):
    repo = args.meta.resolve()
    official.head(repo, clean=True)
    if not (AGENT_ROOT / "dev" / "testing").is_dir():
        sys.path.append(str(repo / "agent"))
    from dev.testing.regression import Gate
    from modules.core.foundation.common.filesystem import transaction as tx

    index = official.Index(clean=True)
    if args.output.resolve() != index.repo / "releases":
        raise ValueError("只允许写指定正式 Git 仓库的 releases")
    request = json.loads(args.record.read_bytes())
    result, payload, candidates, tools = stable.plan(repo, request, index)
    gate = Gate(repo)
    if args.push and not args.tag:
        raise ValueError("推送须先授权创建 Tag")
    actions = [action for action in ("tag", "push") if getattr(args, action)]
    binding = gate.bind([request, result, str(index.repo), actions])
    permissions = {a: official.digest(stable.canonical([binding["approval"], a])) for a in actions}
    if args.action != "apply":
        return dict(result, permissions=permissions, **binding)
    if args.approve != binding["approval"]:
        raise ValueError("未授权写记录或输入已变化")
    if args.tag and args.approve_tag != permissions["tag"]:
        raise ValueError("未授权创建 Tag")
    if args.push and args.approve_push != permissions["push"]:
        raise ValueError("未授权推送")
    if actions and not destination:
        raise ValueError("隔离模式缺少目标适配器，拒绝创建 Tag 或推送")
    regression = gate.ensure(binding["regression"]["baseline"])
    evidence = {k: regression[k] for k in ("round_id", "baseline", "full", "integration")}
    evidence.update(verify(repo, result, candidates, tools))

    def validate():
        if (official.head(repo, clean=True) != result["commit"]
                or official.head(index.repo, clean=True) != index.revision
                or json.loads(args.record.read_bytes()) != request):
            raise ValueError("发布输入已变化")
        gate.recheck(regression)

    validate()
    if result["releases"]:
        changes = stable.batch(index, result, payload, evidence)
        tx.commit(index.repo, changes, dict.fromkeys(changes), validate=validate)
    receipt = stable.deliver(result, actions, destination)
    return dict(result, evidence=evidence, receipt=receipt)


def main(argv=None, *, destination=None):
    parser = argparse.ArgumentParser(prog="agent-publish", allow_abbrev=False)
    parser.add_argument("action", choices=("plan", "preview", "apply"))
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--meta", type=Path, default=AGENT_ROOT.parent)
    parser.add_argument("--approve")
    for action in ("tag", "push"):
        parser.add_argument("--" + action, action="store_true")
        parser.add_argument("--approve-" + action)
    args = parser.parse_args(argv)
    try:
        result = execute(args, destination)
        print(json.dumps(result, sort_keys=True))
        return int("stopped" in result.get("receipt", {}))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
