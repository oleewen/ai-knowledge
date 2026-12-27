#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT
OUT_FILE="$FAKE_HOME/out.txt"
run_agent_install "$FAKE_HOME" --scope=a --agents=cursor --dry-run >"$OUT_FILE" 2>&1
assert_dir_not_exists "$FAKE_HOME/.agents"
assert_dir_not_exists "$FAKE_HOME/.cursor"
assert_contains "$FAKE_HOME/.cursor/modules -> $FAKE_HOME/.agents/modules" "$OUT_FILE"
assert_contains "$FAKE_HOME/.cursor/skills/agent-install -> $FAKE_HOME/.agents/skills/agent-install" "$OUT_FILE"
pass "首次 dry-run 无写入且列出 modules 和技能链接"
