#!/usr/bin/env bash
# main 唯一发布线：版本列表、精确版本、全量/增量、忽略脏工作区、--ref 移除
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS" "$META/application/knowledge"
git -C "$PROJECT" init -q
git -C "$META" init -q
git -C "$META" symbolic-ref HEAD refs/heads/main
git -C "$META" config user.name fixture
git -C "$META" config user.email fixture@example.invalid
cat >"$PROJECT/.docsconfig" <<EOF2
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF2
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

snapshot() {
  git -C "$META" add -A
  git -C "$META" commit -qm "$1"
}

printf '%s\n' '---' 'version: 2026.12.01' '---' '# Design' >"$META/application/DESIGN.md"
printf '%s\n' '# Root v1' >"$META/application/root.md"
printf '%s\n' '# Stable v1' >"$META/application/knowledge/stable.md"
printf '%s\n' '# Changed v1' >"$META/application/knowledge/changed.md"
snapshot 'docs-publish: version 2026.12.01'
V1_SHA="$(git -C "$META" rev-parse HEAD)"
cp "$META/application/DESIGN.md" "$DOCS/DESIGN.md"
printf '%s\n' '# Local root' >"$DOCS/root.md"
mkdir -p "$DOCS/knowledge"
printf '%s\n' '# Local stable' >"$DOCS/knowledge/stable.md"
printf '%s\n' '# Local changed' >"$DOCS/knowledge/changed.md"

printf '%s\n' '# Root v2' >"$META/application/root.md"
printf '%s\n' '# Changed v2' >"$META/application/knowledge/changed.md"
printf '%s\n' '# New v2' >"$META/application/knowledge/new.md"
snapshot 'docs-publish: version 2026.12.02'
V2_SHA="$(git -C "$META" rev-parse HEAD)"

printf '%s\n' '# Stable v3' >"$META/application/knowledge/stable.md"
printf '%s\n' '# Latest v3' >"$META/application/latest.md"
snapshot 'docs-publish: version 2026.12.03'
printf '%s\n' '# Duplicate release' >"$META/application/duplicate.md"
snapshot 'docs-publish: version 2026.12.03'
V3_SHA="$(git -C "$META" rev-parse HEAD)"

printf '%s\n' '# DIRTY WORKTREE' >"$META/application/root.md"
printf '%s\n' '# Dirty untracked' >"$META/application/dirty-untracked.md"

run_upgrade() {
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1
}

run_upgrade --list-versions
assert_contains 'recommended_version=2026.12.03' "$OUT"
assert_contains "2026.12.03"$'\t'"$V3_SHA" "$OUT"
[[ "$(grep -c '2026\.12\.03' "$OUT")" -eq 2 ]] || fail '重复规范化版本应只列一次（加推荐行）'
assert_contains '2026.12.02' "$OUT"
assert_contains '2026.12.01' "$OUT"
assert_not_contains 'dirty-untracked.md' "$OUT"

run_upgrade --dry-run --mode incremental --version 2026.12.02
assert_contains '模板增量: 2026.12.01 -> 2026.12.02' "$OUT"
assert_contains "$V1_SHA..$V2_SHA" "$OUT"
assert_contains ' root.md' "$OUT"
assert_contains ' knowledge/changed.md' "$OUT"
assert_contains ' knowledge/new.md' "$OUT"
assert_not_contains ' knowledge/stable.md' "$OUT"
assert_not_contains ' duplicate.md' "$OUT"
assert_not_contains 'dirty-untracked.md' "$OUT"

run_upgrade --dry-run --mode full --version 2026.12.03
assert_contains '全量升级: 2026.12.01 -> 2026.12.03' "$OUT"
assert_contains ' knowledge/stable.md' "$OUT"
assert_contains ' duplicate.md' "$OUT"
assert_contains ' latest.md' "$OUT"
assert_not_contains 'dirty-untracked.md' "$OUT"

set +e
run_upgrade --dry-run --ref main
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '--ref 必须报错'
assert_contains 'ref 已移除' "$OUT"

set +e
run_upgrade --dry-run knowledge/changed.md
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '路径参数必须报错'
assert_contains '未知参数' "$OUT"

# 全量允许 DESIGN.version 不在 main；增量仍须硬停。
printf '%s\n' '---' 'version: 2026.11.30' '---' '# Divergent baseline' >"$DOCS/DESIGN.md"
run_upgrade --dry-run --mode full --version 2026.12.02
assert_contains '全量升级: 2026.11.30 -> 2026.12.02' "$OUT"
set +e
run_upgrade --dry-run --mode incremental --version 2026.12.02
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '增量缺 DESIGN.version 对应发布必须失败'
assert_contains 'DESIGN.version 对应发布提交' "$OUT"

pass 'main 发布线：列表/精确版本/全量/增量/脏忽略/ref 与路径移除'
