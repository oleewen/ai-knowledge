"""Run pytest -q agent/skills/sdd/tests/execution/test_schedule_preview.py.

Feed this JSON shape to sdd.py schedule --limit LIMIT on stdin.
LIMIT=3 is a comparison setting, not a measured historical concurrency.
"""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/sdd.py"
# feature-enterprise-knowledge, 01–15, original blocked_by in ticket order.
GRAPH = ["", "01", "02", "02", "03 04", "05", "02", "05", "02", "02",
         "02", "05 07", "06 07 08 09", "10 11 12 13", "14"]


def preview(directory, suggestions):
    tickets = [{"id": f"{i:02}", "blocked_by": deps.split()}
               for i, deps in enumerate(GRAPH, 1)]
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "schedule", "--limit", "3"],
        input=json.dumps(dict(tickets=tickets, suggestions=suggestions)),
        cwd=directory, text=True, capture_output=True)


def test_replay(tmp_path):
    suggestions = [
        dict(id="13", dependencies={"06": "interface", "07": "interface",
                                    "08": "integration", "09": "integration"},
             reason="回放输入可独立构造", inputs="已批准的身份和就绪字段样例",
             preparation="准备退款和双包裹输入", verification="接入真实查询验证四层下钻"),
    ]
    result = preview(tmp_path, suggestions)
    assert result.returncode == 0, result.stderr
    assert not list(tmp_path.iterdir())
    report = json.loads(result.stdout)
    original, proposed = report["original"], report["proposed"]
    assert original["depth"] == 8
    assert "01 02 03 05 08 13 14 15".split() in original["critical_paths"]
    assert report["suggestions"] == suggestions
    for plan in (original, proposed):
        assert plan["minutes"] is None
        assert all(len(batch) <= 3 for batch in plan["rounds"])
        order = {key: i for i, batch in enumerate(plan["rounds"]) for key in batch}
        for i, deps in enumerate(GRAPH, 1):
            key = f"{i:02}"
            assert plan["blocked_by"][key][:len(deps.split())] == deps.split()
            assert all(order[d] < order[key] for d in deps.split())
    assert original["blocked_by"]["13"] == ["06", "07", "08", "09"]
    assert proposed["blocked_by"]["13"][-1] == "prepare-13"
    assert order["prepare-13"] < order["08"]
    assert report["dependencies"]["05"] == {"03": "hard", "04": "hard"}


def test_invalid_advice_fails_closed(tmp_path):
    item = dict(id="05", reason="可提前写测试", inputs="已批准领域接口",
                preparation="准备查询测试", verification="校验共享模型",
                dependencies={"03": "interface"})
    for invalid in (dict(item, dependencies={"03": "skip"}),
                    dict(item, dependencies={"01": "integration"}),
                    dict(item, verification=" "), dict(item, inputs=None)):
        result = preview(tmp_path, [invalid])
        assert result.returncode == 1 and not json.loads(result.stdout)["ok"]
    assert not list(tmp_path.iterdir())
    valid = json.loads(preview(tmp_path, [item]).stdout)
    assert valid["proposed"]["blocked_by"]["prepare-05"] == ["04"]
    fallback = json.loads(preview(tmp_path, []).stdout)
    assert fallback["original"] == fallback["proposed"] == valid["original"]
