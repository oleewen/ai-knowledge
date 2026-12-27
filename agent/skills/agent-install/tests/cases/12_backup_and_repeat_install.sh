#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_meta_fixture "$FIXTURE/meta"
mkdir -p "$FIXTURE/project/.codex/skills"
printf 'keep me\n' >"$FIXTURE/project/.codex/skills/item.txt"
ln -s "$FIXTURE/missing" "$FIXTURE/project/.codex/skills/other.txt"
printf 'other\n' >"$FIXTURE/meta/agent/skills/other.txt"

skills="$FIXTURE/project/.codex/skills"
install_and_check() {
  run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=s --target "$FIXTURE/project" --agents=codex >"$FIXTURE/out" 2>&1
  [[ -f "$skills/item.txt" && ! -L "$skills/item.txt" ]] || fail "用户文件应保留为普通文件"
  printf 'keep me\n' | cmp - "$skills/item.txt" || fail "用户文件字节被改动"
  [[ -L "$skills/other.txt" && ! -e "$skills/other.txt" && "$(readlink "$skills/other.txt")" == "$FIXTURE/missing" ]] || fail "未知断链应保留原目标"
  assert_dir_not_exists "$FIXTURE/project/.docs-init"
  assert_dir_not_exists "$FIXTURE/.docs-init"
  assert_symlink_points_to "$skills/demo" "$FIXTURE/.agents/skills/demo"
  cmp "$FIXTURE/meta/agent/skills/demo/SKILL.md" "$skills/demo/SKILL.md" || fail "新技能入口不可用"
}

install_and_check
before="$(snapshot_tree "$FIXTURE/project")"
install_and_check
[[ "$(snapshot_tree "$FIXTURE/project")" == "$before" ]] || fail "重装改变了项目内容或链接"
pass "保留用户文件和未知断链，新技能可用，重装幂等且无备份"
