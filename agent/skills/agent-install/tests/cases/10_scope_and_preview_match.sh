#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_meta_fixture "$FIXTURE/meta"

run_agent_install "$FIXTURE" --meta "$ROOT_DIR" --scope=m --packages core/engineering/contracts --agents=cursor >"$FIXTURE/out" 2>&1
run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=s --agents=codex --dry-run >"$FIXTURE/preview" 2>&1
assert_dir_not_exists "$FIXTURE/.codex"
assert_file_exists "$FIXTURE/.agents/modules/core/engineering/contracts/git.md"
assert_not_contains "$FIXTURE/.codex/modules" "$FIXTURE/preview"
assert_not_contains "$FIXTURE/.codex/semantics" "$FIXTURE/preview"
assert_not_contains "$FIXTURE/.codex/protocols" "$FIXTURE/preview"
assert_contains "$FIXTURE/.codex/skills/item.txt -> $FIXTURE/.agents/skills/item.txt" "$FIXTURE/preview"
run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=s --agents=codex >"$FIXTURE/out" 2>&1
assert_symlink_points_to "$FIXTURE/.codex/skills/item.txt" "$FIXTURE/.agents/skills/item.txt"
assert_dir_not_exists "$FIXTURE/.codex/modules"
assert_dir_not_exists "$FIXTURE/.codex/semantics"
assert_dir_not_exists "$FIXTURE/.codex/protocols"

# Existing stores must not hide newly added source entries in the preview.
printf 'new\n' >"$FIXTURE/meta/agent/skills/new.txt"
run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=s --agents=codex --dry-run >"$FIXTURE/preview" 2>&1
assert_contains "$FIXTURE/.codex/skills/new.txt -> $FIXTURE/.agents/skills/new.txt" "$FIXTURE/preview"
assert_file_not_exists "$FIXTURE/.agents/skills/new.txt"
pass "scope 不扩链其他资源；已有安装树的预览包含新增条目且不写入"
