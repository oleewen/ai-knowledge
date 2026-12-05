#!/usr/bin/env bash
# 元库固定 main：有 origin 时只读 origin/main；脏工作区忽略；--ref 已移除
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
REMOTE="$TMP_DIR/origin.git"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS" "$META/application"
git -C "$PROJECT" init -q
init_meta_main "$META"

printf '%s\n' '---' 'version: 2026.12.01' '---' '# Design' >"$META/application/DESIGN.md"
printf '%s\n' '# Main release' >"$META/application/main.md"
commit_meta_release "$META" 2026.12.01

git init -q --bare "$REMOTE"
git -C "$META" remote add origin "$REMOTE"
git -C "$META" push -q -u origin main

# 本地 main 领先远端，但升级不得读取未推送提交。
printf '%s\n' '# Local-only main' >"$META/application/local-only.md"
commit_meta_release "$META" 2026.12.02
git -C "$META" checkout -q -b feature
printf '%s\n' '# Feature only' >"$META/application/feature.md"
git -C "$META" add -A
git -C "$META" commit -qm 'feature work'

# tracked + untracked 脏文件均不得进入来源。
printf '%s\n' '# DIRTY WORKTREE' >"$META/application/main.md"
printf '%s\n' '# Dirty untracked' >"$META/application/dirty-untracked.md"

cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

run_upgrade() {
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1
}

run_upgrade --dry-run
assert_contains 'main_ref=origin/main' "$OUT"
assert_contains ' main.md' "$OUT"
assert_not_contains ' local-only.md' "$OUT"
assert_not_contains ' feature.md' "$OUT"
assert_not_contains ' dirty-untracked.md' "$OUT"
assert_contains '工作区有未提交改动，已忽略' "$OUT"

run_upgrade --list-versions
assert_contains 'recommended_version=2026.12.01' "$OUT"
assert_not_contains '2026.12.02' "$OUT"

set +e
run_upgrade --dry-run --ref main
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '--ref 必须报错'
assert_contains 'ref 已移除' "$OUT"

pass 'main 权威：origin/main 优先、本地领先忽略、脏工作区忽略、--ref 移除'
