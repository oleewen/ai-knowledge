import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
GRAPH = {"01": [], "02": [], "03": ["02"], "04": ["03"]}


def run(data, *args, code=0):
    result = subprocess.run([sys.executable, "-B", SCRIPTS / args[0], *args[1:]],
                            input=json.dumps(data), text=True, capture_output=True)
    assert result.returncode == code, result.stderr
    return json.loads(result.stdout)


def test_preview_prioritizes_chain_and_matches_legacy():
    data = dict(tickets=[dict(id=k, blocked_by=v) for k, v in GRAPH.items()])
    old = run(data, "publish.py", "--analyze-schedule", "1")
    assert old["original"]["rounds"] == [["02"], ["03"], ["01"], ["04"]]
    assert run(data, "sdd.py", "schedule", "--limit", "1") == dict(old, ok=True)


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
