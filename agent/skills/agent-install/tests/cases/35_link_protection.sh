#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

fixture="$(new_fake_home)"
trap 'rm -rf "$fixture"' EXIT
make_meta_fixture "$fixture/meta"
home="$fixture/home"
mkdir -p "$home/.codex/skills/demo" "$home/.cursor/skills" "$fixture/private"
printf 'keep\n' >"$home/.codex/skills/demo/custom"
ln -s "$fixture/missing" "$home/.cursor/skills/demo"
ln -s "$fixture/private" "$home/.cursor/skills/item.txt"
ln -s "$fixture/private" "$home/.claude"
mkdir -p "$home/.kiro"
ln -s "$fixture/private" "$home/.kiro/skills"

args=(--meta "$fixture/meta" --scope=s --agents=codex,cursor,claude,kiro)
run_agent_install "$home" "${args[@]}" --dry-run >"$fixture/preview" 2>&1
assert_not_contains '将备份' "$fixture/preview"
assert_not_contains 'skills/demo ->' "$fixture/preview"
assert_not_contains "$fixture/private/" "$fixture/preview"
run_agent_install "$home" "${args[@]}" >"$fixture/out" 2>&1
assert_contains keep "$home/.codex/skills/demo/custom"
[[ "$(readlink "$home/.cursor/skills/demo")" == "$fixture/missing" ]]
[[ "$(readlink "$home/.cursor/skills/item.txt")" == "$fixture/private" ]]
[[ "$(snapshot_tree "$fixture/private")" == '{}' ]]
assert_symlink_points_to "$home/.codex/skills/item.txt" "$home/.agents/skills/item.txt"
[[ -f "$home/.codex/skills/item.txt" ]] || fail "新增入口不可达"
assert_dir_not_exists "$home/.docs-init"
pass '保留自有目录、非受管断链及链接父目录，正常条目仍可安装'
