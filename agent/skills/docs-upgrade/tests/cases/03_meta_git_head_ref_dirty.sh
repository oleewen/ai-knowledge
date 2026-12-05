#!/usr/bin/env bash
# 兼容回归：--ref 已移除；main/dirty 权威见 03_meta_git_main_dirty.sh
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT
PROJECT="$TMP_DIR/project"
META="$TMP_DIR/meta"
OUT="$TMP_DIR/output"
mkdir -p "$PROJECT/docs" "$META/application"
git -C "$PROJECT" init -q
init_meta_main "$META"
printf '%s\n' '# Template' >"$META/application/new.md"
commit_meta_release "$META" 2026.12.01
cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

set +e
(cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" --dry-run --ref main) >"$OUT" 2>&1
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail '--ref 必须非零退出'
assert_contains 'ref 已移除' "$OUT"
pass '--ref 已移除：升级固定 main'
