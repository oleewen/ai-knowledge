#!/usr/bin/env bash
# 分批：root / dir:<顶层> / global；多批必须显式 --batch；全局收尾最后执行
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS" "$META/application" "$META/application/knowledge" "$META/application/analysis"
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
snapshot 'docs-publish: version 2026.12.01'
cp "$META/application/DESIGN.md" "$DOCS/DESIGN.md"

printf '%s\n' '# Root new' 'Link: [skill](agent/skills/docs-upgrade)' >"$META/application/root-new.md"
printf '%s\n' '# Knowledge new' >"$META/application/knowledge/new.md"
printf '%s\n' '# Analysis new' >"$META/application/analysis/new.md"
snapshot 'docs-publish: version 2026.12.02'

run_upgrade() {
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1
}

run_upgrade --dry-run --mode incremental --version 2026.12.02
assert_contains '== 分批计划 ==' "$OUT"
assert_contains ' root' "$OUT"
assert_contains ' dir:analysis' "$OUT"
assert_contains ' dir:knowledge' "$OUT"
assert_contains ' global' "$OUT"

run_upgrade --dry-run --mode incremental --version 2026.12.02 --batch dir:knowledge
assert_contains '### 批次 dir:knowledge' "$OUT"
assert_not_contains '### 批次 root' "$OUT"
assert_contains ' knowledge/new.md' "$OUT"
assert_not_contains ' analysis/new.md' "$OUT"

set +e
run_upgrade --apply-scaffold --mode incremental --version 2026.12.02
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '多内容批次省略 --batch 必须报错'
assert_contains '存在多个内容批次' "$OUT"

run_upgrade --apply-scaffold --mode incremental --version 2026.12.02 --batch root
assert_file_exists "$DOCS/root-new.md"
assert_file_not_exists "$DOCS/knowledge/new.md"
assert_file_not_exists "$DOCS/analysis/new.md"
[[ -L "$DOCS/.agents" ]] || fail 'consumer 内容批应提前创建 .agents'
assert_contains '.agents/skills/docs-upgrade' "$DOCS/root-new.md"
assert_not_contains 'agent/skills/docs-upgrade' "$DOCS/root-new.md"

run_upgrade --apply-scaffold --mode incremental --version 2026.12.02 --batch dir:knowledge
assert_file_exists "$DOCS/knowledge/new.md"
assert_file_not_exists "$DOCS/analysis/new.md"
[[ -L "$DOCS/.agents" ]] || fail '后续内容批应保持 .agents'

run_upgrade --apply-scaffold --mode incremental --version 2026.12.02 --batch dir:analysis
assert_file_exists "$DOCS/analysis/new.md"
[[ -L "$DOCS/.agents" ]] || fail '全局收尾前内容批已应有 .agents'

run_upgrade --apply-scaffold --mode incremental --version 2026.12.02 --batch global
[[ -L "$DOCS/.agents" ]] || fail 'global 批次应保持 .agents 软链'
assert_contains '.agents/skills/docs-upgrade' "$DOCS/root-new.md"
assert_not_contains 'agent/skills/docs-upgrade' "$DOCS/root-new.md"
assert_contains 'version: 2026.12.01' "$DOCS/DESIGN.md"

pass '分批计划：root / dir / global，内容批提前软链改写，版本最后推进'
