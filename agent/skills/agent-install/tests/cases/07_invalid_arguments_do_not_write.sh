#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"

fixture="$(new_fake_home)"
trap 'rm -rf "$fixture"' EXIT
export HOME="$fixture"
for scope in a s c m r R rules sh SH scripts k K knowledge references all cli skills modules A S C M invalid ''; do
  if "$BASH5" "$AGENT_INSTALL_SCRIPT" --scope="$scope" --agents=codex --workspace "$fixture" --dry-run >"$fixture/log" 2>&1; then
    fail "仍接受旧 scope=$scope"
  fi
  assert_contains 'preview' "$fixture/log"
  assert_dir_not_exists "$fixture/.agents"
done
pass "无动作的旧范围调用不能进入安装器"
