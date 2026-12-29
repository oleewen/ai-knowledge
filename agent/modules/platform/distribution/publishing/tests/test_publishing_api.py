"""Verify local Git releases, exact replay, and partial delivery reporting."""
import json
import subprocess

import pytest

from modules.platform.distribution.publishing import stable
from modules.platform.distribution.resolution import official, replay


def test_offline_combination_and_digest_gate(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                        *args], cwd=tmp_path, check=True)

    suite = "agent/dev/test_combination.py"
    (tmp_path / suite).parent.mkdir(parents=True)
    (tmp_path / suite).write_text("def test_pair(): pass\n")
    for name in "ab":
        folder = tmp_path / "agent/modules" / name
        folder.mkdir(parents=True)
        (folder / "run").write_text(name)
        (folder / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="module", name=name, version="2026.1219.1", contract="1.0.0",
            dependencies={"b": "[1.0.0, 2.0.0)"} if name == "a" else {},
            exports={"api": "run"}, distribution={"include": ["manifest.yaml", "run"]})))
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "fixture")
    request = dict(version="2026.1219.1", roots={"module:a": None}, acceptance=suite)
    monkeypatch.delenv("AGENT_OFFICIAL_GIT", raising=False)
    with pytest.raises(ValueError, match="正式源缺失"):
        official.Index()
    monkeypatch.setenv("AGENT_OFFICIAL_GIT", str(tmp_path))
    index = official.Index()
    result, payload, pool, tools = stable.plan(tmp_path, request, index)
    assert [item["tag"] for item in result["releases"]] == [
        "modules/b/v2026.1219.1", "modules/a/v2026.1219.1"]
    assert stable.plan(tmp_path, request, index)[:2] == (result, payload)
    for item in result["releases"]:
        assert official.digest(payload[item["artifact"]]) == item["digest"]
    with pytest.raises(ValueError):
        stable.plan(tmp_path, dict(request, bytes={"a": "tampered"}), index)
    batch = stable.batch(index, result, payload, {})
    raw = batch["releases/2026.1219.1/manifest.lock"].data
    lock = result["lock"]
    assert replay(raw, pool, source=index.source, platform=lock["platform"], cli=tools,
                  snapshot=index.revision, lock_sha256=result["lock_sha256"]) == lock

    def destination(action, tag, commit, source):
        if tag.startswith("modules/a/"):
            raise RuntimeError("offline")

    report = stable.deliver(result, ["tag", "push"], destination)
    assert report == dict(completed=["record", "tag:modules/b/v2026.1219.1"],
                          stopped="tag:modules/a/v2026.1219.1", error="offline")
