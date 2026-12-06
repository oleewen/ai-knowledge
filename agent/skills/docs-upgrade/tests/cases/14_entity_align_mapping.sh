#!/usr/bin/env bash
# 已有真实实体按同父目录或同级非样例目录样例递归映射；已合规单列，缺失样例抑制，不写实体正文。
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS" "$META/application"
git -C "$PROJECT" init -q
cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=application
EOF
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

write_file() {
  local root="$1" rel="$2"
  mkdir -p "$(dirname "$root/$rel")"
  cat >"$root/$rel"
}

sample_entity() {
  local id="$1" type="$2" perspective="$3" hierarchy="$4" tags="$5"
  cat <<EOF
---
type: $type
title: 样例 $id
description: 样例占位
tags: [$tags]
timestamp: "2026-12-04T08:00:00+08:00"
id: $id
perspective: $perspective
hierarchy: $hierarchy
layer_scope: application
---
<!-- markdownlint-disable-next-line MD025 -->
# 样例 $id

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

- 样例占位。
EOF
}

meta_file() {
  local rel="$1" id="$2" type="$3" perspective="$4" hierarchy="$5" tags="$6"
  sample_entity "$id" "$type" "$perspective" "$hierarchy" "$tags" | write_file "$META/application" "$rel"
}

meta_file 'knowledge/business/BL/BL-EXAMPLE.md' 'BL-EXAMPLE' 'Business Line' 'business' 'BL' 'business, BL'
meta_file 'knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md' 'BD-EXAMPLE' 'Business Domain' 'business' 'BD' 'business, BD'
meta_file 'knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md' 'BSD-EXAMPLE' 'Business Subdomain' 'business' 'BSD' 'business, BSD'
meta_file 'knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md' 'BSD-EXAMPLE-L2' 'Business Subdomain Level 2' 'business' 'BSD' 'business, BSD'
meta_file 'knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md' 'BSD-EXAMPLE-L2' 'Business Subdomain Level 2' 'business' 'BSD' 'business, BSD'
meta_file 'knowledge/business/ZZ-EXAMPLE/ZZ-EXAMPLE-L2/ZZ-EXAMPLE-L2.md' 'ZZ-EXAMPLE-L2' 'Business Subdomain Level 2' 'business' 'ZZ' 'business, ZZ'
meta_file 'knowledge/application/MS-EXAMPLE/API-EXAMPLE.md' 'API-EXAMPLE' 'API Endpoint' 'application' 'API' 'application, API'
printf '# MS host\n' | write_file "$META/application" 'knowledge/application/MS-EXAMPLE/CONTEXT.md'
meta_file 'knowledge/application/TS-EXAMPLE.md' 'TS-EXAMPLE' 'Technical Service' 'technical' 'TS' 'technical, TS'
meta_file 'knowledge/application/PL-EXAMPLE.md' 'PL-EXAMPLE' 'Product Line' 'product' 'PL' 'product, PL'
meta_file 'knowledge/application/VC-EXAMPLE.md' 'VC-EXAMPLE' 'Value Chain' 'business' 'VC' 'business, VC'
meta_file 'knowledge/application/XX-EXAMPLE-A.md' 'XX-EXAMPLE-A' 'X Type' 'business' 'XX' 'business, XX'
meta_file 'knowledge/application/XX-EXAMPLE-B.md' 'XX-EXAMPLE-B' 'X Type' 'business' 'XX' 'business, XX'
meta_file 'knowledge/application/AN-EXAMPLE.md' 'AN-EXAMPLE' 'Analysis Entity' 'business' 'AN' 'business, AN'
printf '%s\n' '---' 'type: Broken Sample' 'title: 无效样例' 'description: 缺三段' 'tags: [business, WX]' 'timestamp: "2026-12-04T08:00:00+08:00"' 'id: WX-EXAMPLE' 'perspective: business' 'hierarchy: WX' 'layer_scope: application' '---' '<!-- markdownlint-disable-next-line MD025 -->' '# 无效样例' | write_file "$META/application" 'knowledge/application/WX-EXAMPLE.md'

printf '# Real BL retail\n' | write_file "$DOCS" 'knowledge/business/BL/BL-RETAIL.md'
printf '# Real BL wholesale\n' | write_file "$DOCS" 'knowledge/business/BL/BL-WHOLESALE.md'
printf '# Real BD\n' | write_file "$DOCS" 'knowledge/business/BD/BD-SALES/BD-SALES.md'
printf '# Real BSD\n' | write_file "$DOCS" 'knowledge/business/BD/BD-SALES/BSD-SALES.md'
printf '# Real BSD L2\n' | write_file "$DOCS" 'knowledge/business/BSD-ORDERS-L2/BSD-ORDERS-L2.md'
printf '# Real ZZ\n' | write_file "$DOCS" 'knowledge/business/ZZ-REAL/ZZ-REAL-L2/ZZ-REAL-L2.md'
sample_entity 'BSD-CHARGING-CHARGE' 'Business Subdomain Level 2' 'business' 'BSD' 'business, BSD' | write_file "$DOCS" 'knowledge/business/BSD-CHARGING/BSD-CHARGING-CHARGE/BSD-CHARGING-CHARGE.md'
cp "$DOCS/knowledge/business/BSD-CHARGING/BSD-CHARGING-CHARGE/BSD-CHARGING-CHARGE.md" "$TMP_DIR/bsd-compliant-before"
printf '# Real MS\n' | write_file "$DOCS" 'knowledge/application/MS-REAL/MS-REAL.md'
printf '# Real API\n' | write_file "$DOCS" 'knowledge/application/MS-REAL/API-REAL.md'
printf '# Real XX\n' | write_file "$DOCS" 'knowledge/application/XX-REAL.md'
printf '# Real WX\n' | write_file "$DOCS" 'knowledge/application/WX-REAL.md'
cat >"$TMP_DIR/anchor.md" <<'EOF'
---
type: &type Analysis Entity
title: Anchor 实体
description: anchor
tags: [business, AN]
timestamp: "2026-12-04T08:00:00+08:00"
id: AN-REAL
perspective: business
hierarchy: AN
layer_scope: application
---
# Anchor 实体
## 关系
## 跨视角
## 详细说明
EOF
write_file "$DOCS" 'knowledge/application/AN-REAL.md' <"$TMP_DIR/anchor.md"

cat >"$TMP_DIR/invalid.md" <<'EOF'
---
type: Technical Service
type: Duplicate
title: 重复键
id: TS-REAL
perspective: technical
hierarchy: TS
layer_scope: application
description: duplicate
tags: [technical, TS]
timestamp: "2026-12-04T08:00:00+08:00"
---
# 重复键
## 关系
## 跨视角
## 详细说明
EOF
write_file "$DOCS" 'knowledge/application/TS-REAL.md' <"$TMP_DIR/invalid.md"

cat >"$TMP_DIR/title-conflict.md" <<'EOF'
---
type: Product Line
title: 前端标题
description: 冲突
tags: [product, PL]
timestamp: "2026-12-04T08:00:00+08:00"
id: PL-REAL
perspective: product
hierarchy: PL
layer_scope: application
---
# 另一个标题
## 关系
## 跨视角
## 详细说明
EOF
write_file "$DOCS" 'knowledge/application/PL-REAL.md' <"$TMP_DIR/title-conflict.md"

cat >"$TMP_DIR/vc-compliant.md" <<'EOF'
---
type: Value Chain
title: 真实价值链
description: 已合规实体
tags: [business, VC, local-extra]
timestamp: "2026-12-05T08:00:00+08:00"
id: VC-REAL
perspective: business
hierarchy: VC
layer_scope: application
---
<!-- markdownlint-disable-next-line MD025 -->
# 真实价值链

## 关系

- (none)

## 跨视角

- (none)

## 详细说明

- 已合规。
EOF
write_file "$DOCS" 'knowledge/application/VC-REAL.md' <"$TMP_DIR/vc-compliant.md"
cp "$DOCS/knowledge/business/BL/BL-RETAIL.md" "$TMP_DIR/bl-before"

run_upgrade() {
  ensure_meta_release "$META"
  (cd "$PROJECT" && "$BASH" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1 \
    || { cat "$OUT"; fail '升级命令失败'; }
}

bucket() {
  local title="$1" output="$2"
  awk -v title="$title" 'index($0, "== " title " (") == 1 { active=1; next } active && /^ / { print; next } active { exit }' "$OUT" >"$output"
}

run_upgrade --dry-run
bucket '新增骨架' "$TMP_DIR/add"
bucket '跳过' "$TMP_DIR/skip"
bucket '实体样例对齐' "$TMP_DIR/align"
bucket '实体样例已合规' "$TMP_DIR/compliant"
bucket '实体迁移阻断' "$TMP_DIR/blocked"
bucket '本库独有(保留)' "$TMP_DIR/local"

for pair in \
  'knowledge/business/BL/BL-EXAMPLE.md => knowledge/business/BL/BL-RETAIL.md' \
  'knowledge/business/BL/BL-EXAMPLE.md => knowledge/business/BL/BL-WHOLESALE.md' \
  'knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md => knowledge/business/BD/BD-SALES/BD-SALES.md' \
  'knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md => knowledge/business/BD/BD-SALES/BSD-SALES.md' \
  'knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md => knowledge/business/BSD-ORDERS-L2/BSD-ORDERS-L2.md' \
  'knowledge/business/ZZ-EXAMPLE/ZZ-EXAMPLE-L2/ZZ-EXAMPLE-L2.md => knowledge/business/ZZ-REAL/ZZ-REAL-L2/ZZ-REAL-L2.md' \
  'knowledge/application/MS-EXAMPLE/API-EXAMPLE.md => knowledge/application/MS-REAL/API-REAL.md'; do
  assert_contains "$pair" "$TMP_DIR/align"
done
assert_contains 'knowledge/application/TS-EXAMPLE.md => knowledge/application/TS-REAL.md (frontmatter 重复键: type)' "$TMP_DIR/blocked"
assert_contains 'knowledge/application/PL-EXAMPLE.md => knowledge/application/PL-REAL.md (title 与 H1 冲突)' "$TMP_DIR/blocked"
assert_contains 'knowledge/application/XX-REAL.md' "$TMP_DIR/blocked"
assert_contains '样例候选歧义' "$TMP_DIR/blocked"
assert_contains 'knowledge/application/WX-EXAMPLE.md => knowledge/application/WX-REAL.md (样例结构无效: 样例正文 H2 顺序必须为: 关系 / 跨视角 / 详细说明)' "$TMP_DIR/blocked"
assert_contains 'knowledge/application/AN-EXAMPLE.md => knowledge/application/AN-REAL.md (frontmatter 含 YAML anchor/alias/merge，无法安全迁移)' "$TMP_DIR/blocked"
assert_not_contains 'VC-REAL.md' "$TMP_DIR/align"
assert_contains 'knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md => knowledge/business/BSD-CHARGING/BSD-CHARGING-CHARGE/BSD-CHARGING-CHARGE.md' "$TMP_DIR/compliant"
assert_not_contains 'knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md' "$TMP_DIR/add"
assert_contains 'knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md (同类实例已存在:' "$TMP_DIR/skip"
assert_not_contains 'BSD-CHARGING-CHARGE.md' "$TMP_DIR/align"
assert_not_contains 'BSD-CHARGING-CHARGE.md' "$TMP_DIR/local"
assert_not_contains 'BL-RETAIL.md' "$TMP_DIR/local"
assert_file_not_exists "$PROJECT/.docs-init"

run_upgrade --apply-scaffold --batch dir:knowledge
handoff="$(sed -n 's/^.*重填交接: //p' "$OUT")"
[[ -f "$handoff/source.txt" ]] || fail '缺少 source.txt'
assert_contains '[entity-align]' "$handoff/source.txt"
assert_contains $'knowledge/business/BL/BL-EXAMPLE.md\tknowledge/business/BL/BL-RETAIL.md' "$handoff/source.txt"
assert_contains '[entity-compliant]' "$handoff/source.txt"
assert_contains $'knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md\tknowledge/business/BSD-CHARGING/BSD-CHARGING-CHARGE/BSD-CHARGING-CHARGE.md' "$handoff/source.txt"
assert_contains '[entity-blocked]' "$handoff/source.txt"
cmp -s "$TMP_DIR/bl-before" "$DOCS/knowledge/business/BL/BL-RETAIL.md" || fail '脚本映射阶段不得改写实体'
cmp -s "$TMP_DIR/vc-compliant.md" "$DOCS/knowledge/application/VC-REAL.md" || fail '合规实体不得改写'
cmp -s "$TMP_DIR/bsd-compliant-before" "$DOCS/knowledge/business/BSD-CHARGING/BSD-CHARGING-CHARGE/BSD-CHARGING-CHARGE.md" || fail '同级目录已合规实体不得改写'
assert_file_not_exists "$DOCS/knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md"

pass '实体样例：文件/目录/递归/后缀映射，阻断与合规实体均正确交接'
