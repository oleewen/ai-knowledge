import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
GRAPH = {"01": [], "02": [], "03": ["02"], "04": ["03"]}


def run(data, *args, code=0):
    result = subprocess.run([sys.executable, "-B", SCRIPTS / args[0], *args[1:]],
                            input=json.dumps(data), text=True, capture_output=True)
    assert result.returncode == code, result.stderr
    return json.loads(result.stdout)


def test_preview_prioritizes_chain():
    data = dict(tickets=[dict(id=k, blocked_by=v) for k, v in GRAPH.items()])
    result = run(data, "sdd.py", "schedule", "--limit", "1")
    assert result["ok"] is True
    assert result["original"]["rounds"] == [["02"], ["03"], ["01"], ["04"]]


def test_real_write_contention_before_capacity(tmp_path):
    def declaration(key, path):
        root = tmp_path / key
        subprocess.run(["git", "init", "-q", root], check=True)
        return dict(workspace=str(root), writes=[path])

    data = dict(dependencies=GRAPH, ready=["01", "02"], active=[],
                candidates={"01": declaration("a", "src"), "02": declaration("b", "src/lib")})
    for action in ("schedule", "dispatch"):
        args = ("sdd.py", action, "--preflight", "--limit", "2")
        assert run(data, *args)["batch"] == ["02"]
        busy = declaration("busy", "src/lib")
        assert run(dict(data, active=[busy]), *args)["batch"] == []
        assert run(dict(data, ready=["01"]), *args)["batch"] == ["01"]


def test_refresh_from_feature_without_waiting_for_slow_peer(tmp_path):
    feature = tmp_path / "spec-refresh"
    issues = feature / "issues"
    issues.mkdir(parents=True)
    from scripts.api import requirements_digest

    graph = {**GRAPH, "02": ["05", "06"], "05": [], "06": []}
    for key, deps in graph.items():
        (issues / f"{key}-step.md").write_text(
            f'---\nformat_version: 1\nid: "{key}"\ntype: task\nstatus: pending\n'
            f'blocked_by: {json.dumps(deps)}\n---\n# 任务 {key}\n\n## Outcome\n完成\n\n'
            '## Acceptance Criteria\n- [ ] 已验证\n')
    data = dict(active=["slow"], candidates={k: [k] for k in graph})
    for key in ("05", "06"):
        ticket = issues / f"{key}-step.md"
        status = ticket.read_text().replace("pending", "resolved").replace("[ ]", "[x]")
        ticket.write_text(status)
        record = dict(version="a" * 40, dirty="clean", environment=sys.version,
                      commands="fixture", requirements=requirements_digest(feature, key),
                      inputs=key, results=["verified"], limitations="fixture", verdict="pass",
                      baseline={}, failures={}, exceptions={}, references={})
        if key == "06":
            for action in ("schedule", "dispatch"):
                result = run(data, "sdd.py", action, feature, "--limit", "1")
                assert result["batch"] == ["01"]
        ticket.write_text(status + "## Evidence\n```yaml\n" + json.dumps(record) + "\n```\n")
    for action in ("schedule", "dispatch"):
        args = ("sdd.py", action, feature, "--limit", "1")
        assert run(data, *args)["batch"] == ["02"]
        assert run(dict(data, active=["slow", "02"]), *args)["batch"] == ["01"]
        assert run(dict(data, ready=["03"]), *args, code=1)["batch"] == []
        assert run(data, "sdd.py", action, feature, "--limit", "0")["batch"] == []
    ticket = issues / "02-step.md"
    ticket.write_text(ticket.read_text().replace("status: pending",
                      "status: blocked\nreason: 复验失败\nunblock_when: 修复"))
    for action in ("schedule", "dispatch"):
        assert run(data, "sdd.py", action, feature, "--limit", "2")["batch"] == ["01"]


def test_live_dispatch_requires_each_active_ticket(tmp_path):
    feature = tmp_path / "spec-live"
    issues = feature / "issues"
    issues.mkdir(parents=True)
    claim = dict(run="r", workspace=str(tmp_path), worker="w", base="v", started_at="now",
                 signature="a" * 64, requirements_digest="b" * 64)
    for key, status in (("1", "claimed"), ("2", "pending"), ("3", "implemented")):
        header = dict(format_version=1, id=key, type="task", status=status, blocked_by=[])
        if status != "pending":
            header["claim"] = claim
        (issues / f"{key}-step.md").write_text(
            f"---\n{json.dumps(header)}\n---\n# Task\n## Outcome\nShip\n"
            "## Acceptance Criteria\n- [ ] Done\n")
    data = dict(active=[], candidates={"2": ["src"]})
    for action in ("dispatch", "schedule"):
        args = ("sdd.py", action, feature, "--limit", "1")
        assert run(data, *args, code=1)["batch"] == []
        assert run(dict(data, active={"1": ["docs"]}), *args, code=1)["batch"] == []
        active = {"1": ["docs"], "3": ["src"]}
        assert run(dict(data, active=active), *args)["batch"] == []
        active["3"] = ["db"]
        assert run(dict(data, active=active), *args)["batch"] == ["2"]

    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    resource = dict(workspace=str(tmp_path.resolve()), writes=["src"])
    args = ("sdd.py", "dispatch", feature, "--limit", "1", "--preflight")
    data = dict(active={"1": resource}, candidates={"2": resource})
    assert run(data, *args, code=1)["batch"] == []
    data["active"]["3"] = resource
    assert run(data, *args)["batch"] == []


def test_equal_priority_uses_numeric_ticket_order():
    data = dict(tickets=[dict(id=k, blocked_by=[]) for k in ("10", "2")])
    result = run(data, "sdd.py", "schedule", "--limit", "1")
    assert result["original"]["rounds"] == [["2"], ["10"]]


def test_refill_from_published_snapshot(tmp_path):
    feature = tmp_path / "spec-refund"
    feature.mkdir()
    rows, units, resources = [], {}, {}
    for key, goal in zip(GRAPH, ("恢复退款入口", "校验退款金额", "原路退款", "核对流水")):
        deps = GRAPH[key]
        unit = "U" + key
        units[unit] = [key, deps]
        snapshot = dict(unit=unit, source="退款设计", version="v1", requirement=goal,
                        design="订单号必填，重复请求只退款一次", shared={"C01 v1": "金额以分计"})
        rows.append(dict(id=key, title=goal, slug="refund", type="task", blocked_by=deps,
                         outcome=goal, criteria=["重复请求不重复扣款"], snapshot=snapshot,
                         verification="对照订单与流水核实退款金额"))
        tree = tmp_path / key
        subprocess.run(["git", "init", "-q", tree], check=True)
        resources[key] = dict(workspace=str(tree.resolve()))
    plan = dict(tickets=rows, units=units, confirmed=list(units))
    publish = ("sdd.py", "publish", feature)
    run(plan, *publish, "--approved", run(plan, *publish)["approval"])
    data = dict(resource_version=2, active={}, candidates=resources,
                priority_groups=[["04", "01"]])
    for action in ("schedule", "dispatch"):
        args = ("sdd.py", action, feature, "--preflight", "--limit", "1")
        assert run(data, *args)["batch"] == ["01"]
        assert run(dict(data, priority_groups=[]), *args)["batch"] == ["02"]
        assert run(dict(data, candidates={**resources, "01": None}), *args)["batch"] == ["02"]
        assert run(dict(data, active={"slow": None}), *args, code=1)["batch"] == []
        for missing in ({}, {"01": dict(workspace=str(tmp_path / "gone"))}):
            partial = dict(data, candidates={"02": resources["02"], **missing})
            result = run(partial, *args)
            assert result["batch"] == ["02"]
            assert result["deferred"] == ["01"]
        busy = dict(data, active={"01": resources["01"]})
        for _ in range(2):  # duplicate completion hints must reread current occupancy
            result = run(busy, *args)
            assert result["batch"] == ["02"]
            assert set(result["resources"]) == {"01", "02"}
    (feature / ".publish-pending.json").write_text("{")
    for action in ("schedule", "dispatch"):
        result = run(data, "sdd.py", action, feature, "--preflight", "--limit", "1", code=1)
        assert result["batch"] == [] and "未核验" in result["error"]


def test_planned_tree_refill_reaches_start_once():
    from execution import test_ownership, test_startup

    host = test_startup.Startup()
    host.setUp()
    try:
        host.prepare[-1] = "parallel"
        host.apply(host.prepare)
        one, two = host.root / "one", host.root / "two"
        host.apply(host.start(one, "--branch", "one"))
        test_ownership.Ownership.ticket(host, "02")
        data = dict(resource_version=2, active={"01": dict(workspace=str(one))},
                    candidates={"02": dict(workspace=str(two), planned=True)})
        args = ("sdd.py", "dispatch", host.feature, "--preflight", "--limit", "1")
        proposal = run(data, *args)
        assert proposal["batch"] == ["02"]
        assert not two.exists()
        request = dict(run="r", workspace=str(two), branch="two", base=host.base,
                       worker="two", evidence="evidence/base.txt", authorized=True,
                       host_confirmed=True, resources=proposal["resources"],
                       resource_version=proposal["resource_version"])
        preview = host.request("start", request, "02")
        request.update(preview["ticket_version"], revision=preview["revision"])
        host.request("start", dict(request, resource_version=1), "02", "--apply", fail=True)
        assert not two.exists()
        host.request("start", request, "02", "--apply")
        assert host.git(two, "rev-parse", "HEAD") == host.base
        assert run(data, *args, code=1)["batch"] == []
        data["active"]["02"] = dict(workspace=str(two))
        assert run(data, *args)["batch"] == []
    finally:
        host.doCleanups()
