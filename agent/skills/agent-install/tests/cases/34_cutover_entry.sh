#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

fixture="$(new_fake_home)"
trap 'rm -rf "$fixture"' EXIT
home="$fixture/home"
mkdir -p "$home"

for scope in r R sh SH k K knowledge rules scripts cli all A S C M; do
  if run_agent_install "$home" --scope="$scope" --dry-run >"$fixture/log" 2>&1 ||
      ! grep -q '无效 --scope' "$fixture/log"; then
    echo "未拒绝旧 scope=$scope" >&2
    exit 1
  fi
done
[[ "$(snapshot_tree "$home")" == '{}' ]]

# 单独伪造子进程标记不能跳过迁移检查。
mkdir -p "$home/.agents/scripts" "$fixture/demo"
printf 'legacy\n' >"$home/.agents/scripts/custom"
printf '# demo\n' >"$fixture/demo/SKILL.md"
before="$(snapshot_tree "$home")"
if AM_MIGRATION_CHILD=1 run_agent_install "$home" --scope=s --from "$fixture/demo" >"$fixture/log" 2>&1; then
  fail "伪造子进程标记仍能安装"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]]

grep -q '拒绝非迁移入口回调' "$fixture/log" || fail "未明确拒绝伪造回调"
if run_agent_install "$home" --scope=m >"$fixture/log" 2>&1; then
  fail "scope=m 未选包仍能安装"
fi
grep -q 'scope=m 需要选择模块包' "$fixture/log"
if run_agent_install "$home" --approve-migration one --approve-migration=two >"$fixture/log" 2>&1; then
  fail "接受了两个迁移审批值"
fi
grep -q '重复的 --approve-migration' "$fixture/log"
[[ "$(snapshot_tree "$home")" == "$before" ]]
pass "旧范围、伪造回调、空模块选择和重复审批均在写入前拒绝"
