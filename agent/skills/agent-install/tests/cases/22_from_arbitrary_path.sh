#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
FROM_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-from.XXXXXX")"
trap 'rm -rf "$FAKE_HOME" "$FROM_ROOT"' EXIT

mkdir -p "$FROM_ROOT/ops-diagnose" "$FROM_ROOT/other-skill" "$FROM_ROOT/rules-only/rules"
printf 'name: ops-diagnose\n' >"$FROM_ROOT/ops-diagnose/SKILL.md"
printf 'diag\n' >"$FROM_ROOT/ops-diagnose/run.md"
printf 'name: other-skill\n' >"$FROM_ROOT/other-skill/SKILL.md"
printf 'other\n' >"$FROM_ROOT/other-skill/note.txt"
printf 'rule\n' >"$FROM_ROOT/rules-only/rules/extra.md"

# 完整外部元库（整体安装）
make_meta_fixture "$FROM_ROOT/full-meta"
printf 'company\n' >"$FROM_ROOT/full-meta/agent/rules/company.txt"

# 模拟已安装副本（非源码入口）
mkdir -p "$FAKE_HOME/.agents/skills/agent-install" "$FAKE_HOME/.agents/scripts"
cp -R "$ROOT_DIR/agent/skills/agent-install/scripts" "$FAKE_HOME/.agents/skills/agent-install/"
cp -R "$ROOT_DIR/agent/scripts/lib" "$FAKE_HOME/.agents/scripts/"
cp "$ROOT_DIR/agent/scripts/docs-core.sh" "$FAKE_HOME/.agents/scripts/"
INSTALLED="$FAKE_HOME/.agents/skills/agent-install/scripts/agent-install.sh"

run_installed() {
  HOME="$FAKE_HOME" "${BASH:-$(command -v bash)}" "$INSTALLED" \
    --workspace "$FAKE_HOME/workspaces" "$@"
}

# 技能路径 + scope=r 应失败
if run_installed --scope=r --from "$FROM_ROOT/ops-diagnose" --agents=cursor \
  >"$FAKE_HOME/out-r.txt" 2>&1; then
  fail "技能 --from 在 scope=r 时应失败"
fi
assert_dir_not_exists "$FAKE_HOME/.agents/skills/ops-diagnose"

# 无 --meta：单技能
run_installed --scope=s --from "$FROM_ROOT/ops-diagnose" --agents=cursor,codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/ops-diagnose/SKILL.md"
assert_symlink_points_to \
  "$FAKE_HOME/.cursor/skills/ops-diagnose" \
  "$FAKE_HOME/.agents/skills/ops-diagnose"

# 技能父目录
run_installed --scope=s --from "$FROM_ROOT" --agents=cursor >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/other-skill/note.txt"

# 分类目录 + scope=r
run_installed --scope=r --from "$FROM_ROOT/rules-only/rules" --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/rules/extra.md"
assert_symlink_points_to \
  "$FAKE_HOME/.codex/rules/extra.md" \
  "$FAKE_HOME/.agents/rules/extra.md"

# 整树 --scope=a --from=元库根
run_installed --scope=a --from "$FROM_ROOT/full-meta" --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/rules/company.txt"
assert_file_exists "$FAKE_HOME/.agents/skills/demo/nested/data.txt"
assert_file_exists "$FAKE_HOME/.agents/hooks/item.txt"
assert_file_exists "$FAKE_HOME/.agents/scripts/docs-core.sh"
assert_file_exists "$FAKE_HOME/.agents/semantics/item.txt"
assert_file_exists "$FAKE_HOME/.agents/layouts/item.txt"
assert_file_exists "$FAKE_HOME/.agents/protocols/item.txt"
assert_symlink_points_to \
  "$FAKE_HOME/.codex/semantics" \
  "$FAKE_HOME/.agents/semantics"

pass "--from 支持技能/分类/整树，且可不依赖 --meta"
