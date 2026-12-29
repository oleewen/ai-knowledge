#!/usr/bin/env bash
set -euo pipefail
AGENT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
source "$AGENT_ROOT/skills/agent-install/tests/test-lib.sh"
fixture_setup
args=(--meta "$meta" --packages demo)

unset IO_FORCE
install_packages demo
[[ ! -v IO_FORCE ]] || fail '安装授权泄漏到调用方'
cmp "$demo/SKILL.md" "$ide/demo/SKILL.md"
approved="$(approval)"

# 旧批准和 Shell 强制覆盖均不能授权另一份内容。
echo updated >>"$demo/SKILL.md"
export IO_FORCE=1
reject apply "${args[@]}"
assert_contains '须重新预览' "$log"
reject apply "${args[@]}" --approve "$approved"
assert_contains '须重新预览' "$log"

export IO_FORCE=caller
install_packages demo
cmp "$demo/SKILL.md" "$ide/demo/SKILL.md"
[[ "$IO_FORCE" == caller ]] || fail '安装授权覆盖了调用方的值'
pass '仅当前计划的批准允许更新，Shell 授权不泄漏也不能绕过批准'
