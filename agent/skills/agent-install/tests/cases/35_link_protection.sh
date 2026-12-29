#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$ide/demo" "$fixture/private" "$home/.cursor/skills" "$home/.kiro"
echo keep >"$ide/demo/custom"
ln -s "$fixture/missing" "$home/.cursor/skills/demo"
ln -s "$fixture/private" "$home/.claude"
ln -s "$fixture/private" "$home/.kiro/skills"
reject preview --meta "$meta" --packages demo
assert_contains .codex/skills/demo "$log"
reject apply --meta "$meta" --packages demo
package skill other
install_packages other
assert_contains keep "$ide/demo/custom"
assert_file_exists "$ide/other/SKILL.md"
[[ "$(readlink "$home/.cursor/skills/demo")" == "$fixture/missing" ]]
[[ "$(snapshot_tree "$fixture/private")" == '{}' && ! -e "$home/.docs-init" ]]
pass "保留自有目录、断链与链接父目录，独立技能仍可安装"
