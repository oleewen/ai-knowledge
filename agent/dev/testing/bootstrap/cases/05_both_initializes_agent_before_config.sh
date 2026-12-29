#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT
prepare_install "$FAKE_HOME"
BOOTSTRAP_SOURCE="$FAKE_HOME/source"
prepare_source "$BOOTSTRAP_SOURCE"
mkdir -p "$FAKE_HOME/workspaces/app"
# 隔离验证双轨前置顺序：先 Agent，再知识库初始化。
run_docs_bootstrap_meta "$FAKE_HOME" --components=both \
  --doc-target "$FAKE_HOME/workspaces/app/docs" --agents=codex \
  >"$FAKE_HOME/out" 2>&1 || fail "全新环境双轨安装失败：$(cat "$FAKE_HOME/out")"
assert_file_exists "$FAKE_HOME/.agents/.agent-install/environment.json"
assert_file_exists "$FAKE_HOME/workspaces/app/.docsconfig"
assert_contains 'AGENT_DIR=.agents' "$FAKE_HOME/workspaces/app/.docsconfig"
assert_file_exists "$FAKE_HOME/workspaces/app/docs/knowledge-links.yaml"
assert_source "$BOOTSTRAP_SOURCE" "$FAKE_HOME/workspaces/app"
[[ "$(grep '^执行 ' "$FAKE_HOME/out")" == $'执行 agent-install\n执行 kb-install' ]] || fail '双轨阶段顺序错误'
pass "双轨在全新环境先建立 Agent 前置再初始化知识库"
