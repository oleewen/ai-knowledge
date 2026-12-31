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
