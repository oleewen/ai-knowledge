#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
publish_packages
install_packages agent-publish,kb-publish
for name in agent-publish kb-publish; do
  assert_symlink_points_to "$ide/$name" "$store/skills/$name"
  assert_contains "$name" "$store/.agent-install/environment.json"
  reject preview --from "$meta/agent/skills/$name"
done
"$TEST_PYTHON" -B - "$store" <<'PY'
import json, sys
from pathlib import Path
store = Path(sys.argv[1])
lock = json.loads((store / "manifest.lock").read_bytes())
assert sorted(p["name"] for p in lock["packages"]) == [
    "agent-publish", "core/shared", "kb-publish", "platform/distribution/publishing"]
assert json.loads((store / ".agent-install/environment.json").read_bytes())["lock"] == lock
PY
assert_file_exists "$store/modules/core/shared/__init__.py"
assert_file_exists "$store/modules/platform/distribution/publishing/__init__.py"
pass "显式发布双根共享完整依赖，锁、归属和链接一致"
