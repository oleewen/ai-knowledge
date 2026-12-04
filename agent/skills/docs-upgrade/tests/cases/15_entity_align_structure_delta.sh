#!/usr/bin/env bash
# 版本增量只在样例结构签名变化时映射真实实体；示例正文变化不触发。
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS" "$META/application/knowledge/business/BL"
git -C "$PROJECT" init -q
git -C "$META" init -q
git -C "$META" symbolic-ref HEAD refs/heads/main
cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

write_sample() {
  local description="$1" first_h2="$2" second_h2="$3" third_h2="$4" extra_tag="${5:-}"
  cat >"$META/application/knowledge/business/BL/BL-EXAMPLE.md" <<EOF
---
type: Business Line
title: 样例业务线
description: $description
tags: [business, BL${extra_tag}]
timestamp: "2026-12-04T08:00:00+08:00"
id: BL-EXAMPLE
perspective: business
hierarchy: BL
layer_scope: application
---
<!-- markdownlint-disable-next-line MD025 -->
# 样例业务线

## $first_h2

- 示例关系

## $second_h2

- 示例跨视角

## $third_h2

- 示例正文
EOF
}

snapshot() {
  git -C "$META" add -A
  git -C "$META" -c user.name=fixture -c user.email=fixture@example.invalid commit -qm "$1"
}

printf '%s\n' '---' 'version: 2026.12.01' '---' '# Design' >"$META/application/DESIGN.md"
write_sample '基线样例' '关系' '跨视角' '详细说明'
snapshot 'docs-publish: version 2026.12.01'
cp "$META/application/DESIGN.md" "$DOCS/DESIGN.md"
mkdir -p "$DOCS/knowledge/business/BL"
printf '# 真实业务线\n' >"$DOCS/knowledge/business/BL/BL-REAL.md"

write_sample '仅示例正文变化' '关系' '跨视角' '详细说明'
snapshot 'docs-publish: version 2026.12.02'

run_upgrade() {
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1 \
    || { cat "$OUT"; fail '升级命令失败'; }
}

run_upgrade --dry-run
assert_not_contains 'knowledge/business/BL/BL-EXAMPLE.md => knowledge/business/BL/BL-REAL.md' "$OUT"

write_sample '结构值变化' '关系' '跨视角' '详细说明' ', structural-change'
snapshot 'docs-publish: version 2026.12.03'

run_upgrade --dry-run
assert_contains '== 实体样例对齐 (1) ==' "$OUT"
assert_contains 'knowledge/business/BL/BL-EXAMPLE.md => knowledge/business/BL/BL-REAL.md' "$OUT"

pass '实体样例结构签名增量：正文变化不触发，结构值变化触发'
