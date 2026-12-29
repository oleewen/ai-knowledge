#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$ide"
echo keep >"$ide/item.txt"
ln -s "$fixture/missing" "$ide/other"
install_packages demo
assert_symlink_points_to "$ide/demo" "$store/skills/demo"
cmp "$demo/SKILL.md" "$ide/demo/SKILL.md"
assert_contains keep "$ide/item.txt"
[[ "$(readlink "$ide/other")" == "$fixture/missing" && ! -e "$home/.docs-init" ]]
before="$(snapshot_tree "$home")"
install_packages demo
[[ "$(snapshot_tree "$home")" == "$before" ]]
pass "重复安装幂等，用户文件与未知断链原样保留"
