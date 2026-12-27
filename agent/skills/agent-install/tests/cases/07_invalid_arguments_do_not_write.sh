#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT

for option in --scope=invalid --agents=invalid --scope= --agents= --target= --workspace= --meta= --from=; do
  if run_agent_install "$FAKE_HOME" "$option" >"$FAKE_HOME/out.txt" 2>&1; then
    fail "无效参数应失败: $option"
  fi
  assert_dir_not_exists "$FAKE_HOME/.agents"
done
mkdir -p "$FAKE_HOME/home"
before="$(snapshot_tree "$FAKE_HOME/home")"
for scope in r R rules sh SH scripts k K knowledge references all cli skills modules A S C M m; do
  for mode in preview install; do
    args=(--scope="$scope" --agents=codex)
    [[ "$mode" != preview ]] || args+=(--dry-run)
    if run_agent_install "$FAKE_HOME/home" "${args[@]}" >"$FAKE_HOME/out.txt" 2>&1; then
      fail "$mode 接受了无效范围或缺包参数 scope=$scope"
    fi
    assert_contains "scope" "$FAKE_HOME/out.txt"
    [[ "$(snapshot_tree "$FAKE_HOME/home")" == "$before" ]] || fail "$mode scope=$scope 写入 HOME"
  done
done
pass "无效参数在创建安装树前失败"
