#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
for value in demo ./demo "$demo"; do
  AGENT_INSTALL_PACKAGES="$value" reject preview --meta "$meta"
  assert_contains AGENT_INSTALL_PACKAGES "$log"
done
reject preview --packages-file "$fixture/frozen"
assert_contains packages-file "$log"
# 复用 13 的本地 Git 发行夹具，Shell 独立回放精确锁。
publish_packages
export AGENT_OFFICIAL_GIT="$fixture/origin"
"$TEST_PYTHON" -B - "$ROOT_DIR/agent/skills/agent-publish/tests" "$meta" <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_official import V1, commit, git, publish
repo = Path(sys.argv[2])
origin = Path(os.environ["AGENT_OFFICIAL_GIT"])
origin.mkdir()
for root in (repo, origin):
    git(root, "init", "-q")
    (root / ".gitignore").write_text(".agent-regression/\n")
    commit(root)
(repo / "agent/dev/test_bundle.py").write_text(
    'import unittest\nfrom pathlib import Path\nclass Bundle(unittest.TestCase):\n'
    '    def test_entry(self): self.assertIn("name: agent-publish", '
    '(Path.home() / ".agents/skills/agent-publish/SKILL.md").read_text())\n')
commit(repo)
record = origin.parent / "record.json"
record.write_text(json.dumps(dict(version=V1, roots={"skill:agent-publish": "[1.0.0, 2.0.0)"},
                                  acceptance="agent/dev/test_bundle.py")))
publish((repo, origin, record))
PY
lock="$AGENT_OFFICIAL_GIT/releases/2026.1228.1/manifest.lock"
mkdir "$fixture/agent-publish"
cd "$fixture"
reject preview --lock "$lock" --packages ./agent-publish
reject preview --lock "$lock" --packages other
reject preview --lock "$lock" --meta "$meta"
cp "$lock" invalid
echo wrong >>invalid
reject preview --lock invalid
preview --version 2026.1228.1
assert_contains agent-publish "$plan"
preview --lock "$lock" --packages agent-publish
invoke apply --lock "$lock" --packages agent-publish --approve "$(approval)" >"$log"
cmp "$lock" "$store/manifest.lock"
assert_file_exists "$store/modules/platform/distribution/publishing/__init__.py"
assert_contains agent-publish "$ide/agent-publish/SKILL.md"
pass "旧固定入口拒绝，正式版本与精确锁使用本地 Git，拒绝错锁和选择漂移"
