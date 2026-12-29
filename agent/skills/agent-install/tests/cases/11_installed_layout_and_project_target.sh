#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$fixture/installed/skills/agent-install" "$fixture/project"
cp -R "$ROOT_DIR/agent/skills/agent-install/scripts" "$fixture/installed/skills/agent-install/"
cp -R "$ROOT_DIR/agent/modules" "$fixture/installed/"
AGENT_INSTALL_SCRIPT="$fixture/installed/skills/agent-install/scripts/agent-install.sh"
cd "$meta"
reject preview --packages demo
assert_contains demo "$log"
reject apply --meta "$meta" --target "$fixture/project"
assert_contains target "$log"
[[ "$(snapshot_tree "$fixture/project")" == '{}' ]]
mkdir "$fixture/external"
cp "$demo/SKILL.md" "$fixture/external/"
preview --from "$fixture/external"
assert_contains "$fixture/external" "$plan"
pass "已安装入口不猜上级元库，不写工程，可审核外部来源"
