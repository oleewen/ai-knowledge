#!/usr/bin/env bash
# consumer 内容批提前：软链 + ADD/OVERWRITE 改写 + README 注记；global 全树幂等；不改 IDE 段
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

TMP_DIR="$(new_tmp_dir)"
ensure_test_agent_home "$TMP_DIR"
PROJECT_DIR="$TMP_DIR/project"
DOCS_DIR="$PROJECT_DIR/docs"
META_ROOT="$TMP_DIR/meta"
OUT_FILE="$TMP_DIR/case01.out"

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

mkdir -p "$DOCS_DIR" "$META_ROOT/application"
git -C "$PROJECT_DIR" init -q

cat >"$PROJECT_DIR/.docsconfig" <<EOF
REPO_DIR=$(basename "$PROJECT_DIR")
DOC_DIR=docs
AGENT_ROOT=~
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT_DIR" "$HOME" .agents

cat >"$META_ROOT/application/README.md" <<'EOF'
# App docs

See agent/skills/docs-indexing for indexing.
EOF

cat >"$META_ROOT/application/scaffold-new.md" <<'EOF'
# New

Link: agent/skills/docs-upgrade
EOF

cat >"$DOCS_DIR/README.md" <<'EOF'
# App docs

See agent/skills/docs-indexing for indexing.
EOF

cat >"$DOCS_DIR/local-only.md" <<'EOF'
# Local

Still points to agent/skills/docs-install
Nested one: ../agent/modules/knowledge/ontology/model/contracts/glossary.md
Nested two: ../../agent/skills/docs-indexing
Nested three: ../../../agent/modules/knowledge/instance/contracts/storage.md
Also old IDE: .claude/skills/docs-tag
Also tilde: ~/.agents/skills/docs-tag
EOF

ensure_meta_release "$META_ROOT"

(
  cd "$PROJECT_DIR"
  "${BASH:-$(command -v bash)}" "$DOCS_UPGRADE_SCRIPT" --dry-run --meta-path "$META_ROOT" >"$OUT_FILE" 2>&1
)

assert_contains "agent/skills/docs-indexing" "$DOCS_DIR/README.md"
assert_contains "agent/skills/docs-install" "$DOCS_DIR/local-only.md"
assert_contains ".claude/skills/docs-tag" "$DOCS_DIR/local-only.md"
assert_not_contains ".agents/skills" "$DOCS_DIR/README.md"
[[ ! -f "$DOCS_DIR/scaffold-new.md" ]] || fail "dry-run 不应写入 scaffold-new.md"
[[ ! -e "$DOCS_DIR/.agents" ]] || fail "dry-run 不应建 .agents 软链"
assert_contains "consumer 路径收尾" "$OUT_FILE"
assert_contains "rewrite-agent-paths --batch" "$OUT_FILE"

(
  cd "$PROJECT_DIR"
  "${BASH:-$(command -v bash)}" "$DOCS_UPGRADE_SCRIPT" --apply-scaffold --batch root --meta-path "$META_ROOT" >"$OUT_FILE" 2>&1
)

assert_file_exists "$DOCS_DIR/scaffold-new.md"
[[ -L "$DOCS_DIR/.agents" ]] || fail "consumer 内容批应提前建 .agents 软链"
assert_contains ".agents/skills/docs-upgrade" "$DOCS_DIR/scaffold-new.md"
assert_not_contains "agent/skills/docs-upgrade" "$DOCS_DIR/scaffold-new.md"
assert_contains "<!-- sdx-agent-dirs-note:begin -->" "$DOCS_DIR/README.md"
# local-only 不在 ADD/OVERWRITE，内容批不改；README 若 SKIP 亦留给 global
assert_contains "agent/skills/docs-install" "$DOCS_DIR/local-only.md"

(
  cd "$PROJECT_DIR"
  "${BASH:-$(command -v bash)}" "$DOCS_UPGRADE_SCRIPT" --rewrite-agent-paths --batch root --meta-path "$META_ROOT" >"$OUT_FILE" 2>&1
)
[[ -L "$DOCS_DIR/.agents" ]] || fail "rewrite-agent-paths 应保持 .agents 软链"
assert_contains "<!-- sdx-agent-dirs-note:begin -->" "$DOCS_DIR/README.md"

(
  cd "$PROJECT_DIR"
  "${BASH:-$(command -v bash)}" "$DOCS_UPGRADE_SCRIPT" --apply-scaffold --batch global --meta-path "$META_ROOT" >"$OUT_FILE" 2>&1
)
[[ -L "$DOCS_DIR/.agents" ]] || fail "global 批次应保持 .agents 软链"
assert_contains ".agents/skills/docs-upgrade" "$DOCS_DIR/scaffold-new.md"
assert_contains ".agents/skills/docs-indexing" "$DOCS_DIR/README.md"
assert_not_contains "agent/skills/docs-indexing" "$DOCS_DIR/README.md"
assert_contains "<!-- sdx-agent-dirs-note:begin -->" "$DOCS_DIR/README.md"
assert_not_contains "IDE 软链目录" "$DOCS_DIR/README.md"

assert_contains ".agents/skills/docs-install" "$DOCS_DIR/local-only.md"
assert_contains ".agents/modules/knowledge/ontology/model/contracts/glossary.md" "$DOCS_DIR/local-only.md"
assert_contains ".agents/skills/docs-indexing" "$DOCS_DIR/local-only.md"
assert_contains ".agents/modules/knowledge/instance/contracts/storage.md" "$DOCS_DIR/local-only.md"
assert_contains ".claude/skills/docs-tag" "$DOCS_DIR/local-only.md"
assert_not_contains "~/.agents/" "$DOCS_DIR/local-only.md"
assert_not_contains "../agent/" "$DOCS_DIR/local-only.md"
assert_not_contains "agent/skills/docs-install" "$DOCS_DIR/local-only.md"

printf '%s\n' '# Local again' 'agent/skills/docs-tag' '.cursor/skills/docs-link' >"$DOCS_DIR/local-only.md"
(
  cd "$PROJECT_DIR"
  "${BASH:-$(command -v bash)}" "$DOCS_UPGRADE_SCRIPT" --apply-scaffold --batch global --meta-path "$META_ROOT" >"$OUT_FILE" 2>&1
)
assert_contains ".agents/skills/docs-tag" "$DOCS_DIR/local-only.md"
assert_contains ".cursor/skills/docs-link" "$DOCS_DIR/local-only.md"
assert_not_contains "agent/skills/docs-tag" "$DOCS_DIR/local-only.md"

pass "consumer 内容批提前改写；rewrite-agent-paths 与 global 幂等；不改 IDE 段"