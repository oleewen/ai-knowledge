#!/usr/bin/env bash
# --rewrite-agent-paths：consumer 第二次改写；meta 硬错；与 apply 互斥
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

TMP_DIR="$(new_tmp_dir)"
ensure_test_agent_home "$TMP_DIR"
OUT="$TMP_DIR/out"
trap 'rm -rf "$TMP_DIR"' EXIT

# --- consumer：scaffold 改 ADD；重填后第二次 CLI 改 RESTRUCTURE ---
PROJECT="$TMP_DIR/consumer"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta-consumer"
mkdir -p "$DOCS" "$META/application"
git -C "$PROJECT" init -q
cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=$(basename "$PROJECT")
DOC_DIR=docs
AGENT_ROOT=$HOME
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT" "$HOME" .agents

cat >"$META/application/README.md" <<'EOF'
# Docs
EOF
cat >"$META/application/keep.md" <<'EOF'
# Keep

body stays
EOF
# 与本库不同正文 → RESTRUCTURE
cat >"$DOCS/keep.md" <<'EOF'
# Keep

local body with agent/skills/old-path
EOF
cat >"$META/application/added.md" <<'EOF'
# Added

Link: agent/skills/docs-upgrade
EOF
ensure_meta_release "$META"

run_c() {
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1
}

run_c --dry-run --mode full
assert_contains 'consumer 路径收尾' "$OUT"
assert_contains 'keep.md' "$OUT"
assert_contains 'rewrite-agent-paths --batch' "$OUT"

run_c --apply-scaffold --mode full --batch root
[[ -L "$DOCS/.agents" ]] || fail '内容批应建软链'
assert_contains '.agents/skills/docs-upgrade' "$DOCS/added.md"
assert_not_contains 'agent/skills/docs-upgrade' "$DOCS/added.md"
# RESTRUCTURE 未在 scaffold 写入；仍为本地正文
assert_contains 'agent/skills/old-path' "$DOCS/keep.md"
assert_contains '<!-- sdx-agent-dirs-note:begin -->' "$DOCS/README.md"

# 模拟 Agent 重填：仍留下裸 agent/（正文与 meta 不同，保持 RESTRUCTURE）
printf '%s\n' '# Keep' '' 'local rewritten still has agent/skills/after-restructure' >"$DOCS/keep.md"

run_c --rewrite-agent-paths --mode full --batch root
assert_contains '.agents/skills/after-restructure' "$DOCS/keep.md"
assert_not_contains 'agent/skills/after-restructure' "$DOCS/keep.md"
assert_contains '<!-- sdx-agent-dirs-note:begin -->' "$DOCS/README.md"

set +e
run_c --apply-scaffold --rewrite-agent-paths --mode full --batch root
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail 'apply 与 rewrite-agent-paths 不得同时使用'

# --- meta：--rewrite-agent-paths 硬错 ---
MPROJ="$TMP_DIR/meta-proj"
MDOCS="$MPROJ/meta"
MMETA="$TMP_DIR/meta-src"
mkdir -p "$MDOCS" "$MMETA/meta" "$HOME/.agents"
git -C "$MPROJ" init -q
cat >"$MPROJ/.docsconfig" <<EOF
REPO_DIR=$(basename "$MPROJ")
DOC_DIR=meta
AGENT_ROOT=$HOME
AGENT_DIR=.agents
KNOWLEDGE_TYPE=meta
EOF
pin_workspace_for_repo "$MPROJ" "$HOME" .agents
printf '%s\n' '# Meta' >"$MMETA/meta/README.md"
printf '%s\n' '# New' >"$MMETA/meta/n.md"
ensure_meta_release "$MMETA"

set +e
(cd "$MPROJ" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$MMETA" --rewrite-agent-paths --batch root --mode full) >"$OUT" 2>&1
rc=$?
set -e
[[ "$rc" -ne 0 ]] || fail 'meta 上 --rewrite-agent-paths 必须硬错'
assert_contains 'meta 库不做内容批路径提前改写' "$OUT"

pass 'rewrite-agent-paths：consumer 第二次改写；与 apply 互斥；meta 硬错'
