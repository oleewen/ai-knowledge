#!/usr/bin/env bash
# 不再支持指定路径/文件升级；路径参数必须报错，范围只由版本与批次决定。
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
init_meta_main "$META"
printf '%s\n' '# Root scaffold' >"$META/application/root.md"
printf '%s\n' '# Knowledge scaffold' >"$META/application/knowledge/topic.md"
commit_meta_release "$META" 2026.12.01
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

set +e
run_upgrade --dry-run knowledge/topic.md
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '路径参数必须报错'
assert_contains '未知参数' "$OUT"

run_upgrade --dry-run
assert_contains '== 分批计划 ==' "$OUT"
assert_contains ' root' "$OUT"
assert_contains ' dir:knowledge' "$OUT"
assert_contains ' global' "$OUT"
assert_not_contains '指定路径' "$OUT"
assert_dir_not_exists "$PROJECT/.docs-init"

pass '路径模式移除：路径参数报错，范围只由版本与批次决定'
