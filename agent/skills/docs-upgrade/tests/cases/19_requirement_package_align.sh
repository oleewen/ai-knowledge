#!/usr/bin/env bash
# 已有需求包按应用槽位 REQUIREMENT-EXAMPLE 迁移结构；通用 requirements 示例仅在无真实包时补骨架。
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT

PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
META="$TMP_DIR/meta"
APP_REPO="$TMP_DIR/application/app"
OUT="$TMP_DIR/output"
mkdir -p "$DOCS/requirements" "$META/system" "$APP_REPO"
git -C "$PROJECT" init -q
init_meta_main "$META"
cat >"$PROJECT/.docsconfig" <<EOF
REPO_DIR=project
DOC_DIR=docs
AGENT_ROOT=$TMP_DIR/agent-home
AGENT_DIR=.agents
KNOWLEDGE_TYPE=system
EOF
pin_workspace_for_repo "$PROJECT" "$TMP_DIR/agent-home"

write_file() {
  local root="$1" rel="$2"
  mkdir -p "$(dirname "$root/$rel")"
  cat >"$root/$rel"
}

sample_package() {
  local root="$1"
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/README.md'
---
type: Requirement Package
title: REQUIREMENT-EXAMPLE — 需求包结构示例
---
# REQUIREMENT-EXAMPLE — 需求包结构示例

结构示例。
PKG
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/index.md'
# REQUIREMENT-EXAMPLE

## 子目录

* [MVP-Phase-1](MVP-Phase-1/index.md)

## 目录文件

（无）

## 阅读顺序

1. [README.md](README.md)
2. [MVP-Phase-1/index.md](MVP-Phase-1/index.md)

## 关联索引

- 上一级索引：[../index.md](../index.md)
PKG
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/index.md'
# MVP-Phase-1

## 子目录

* [specs](specs/FUNCTION-EXAMPLE-1-exampleapp-examplems.md)

## 目录文件

* [示例 PRD](PRD-EXAMPLE.md)
* [示例 ASD](ASD-EXAMPLE-1.md)
* [示例 TDD](TDD-EXAMPLE.md)

## 阅读顺序

1. [PRD-EXAMPLE.md](PRD-EXAMPLE.md)
2. [ASD-EXAMPLE-1.md](ASD-EXAMPLE-1.md)
3. [TDD-EXAMPLE.md](TDD-EXAMPLE.md)

## 关联索引

- 上一级索引：[../index.md](../index.md)
PKG
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/PRD-EXAMPLE.md'
---
type: PRD
title: 示例 PRD
id: "PRD-EXAMPLE"
parent: "REQUIREMENT-EXAMPLE"
mvp_phase: 1
status: draft
tags: [example]
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例 PRD

结构示例。
PKG
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/specs/FUNCTION-EXAMPLE-1-exampleapp-examplems.md'
---
type: FUNCTION
title: 示例功能规约
id: "FUNCTION-EXAMPLE-1-exampleapp-examplems"
parent: "ASD-EXAMPLE-1"
status: draft
tags: [example]
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例功能规约

结构示例。
PKG
  cat <<'PKG' | write_file "$root" 'requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/ASD-EXAMPLE-1.md'
---
type: ASD
title: 示例 ASD
id: "ASD-EXAMPLE-1"
parent: "PRD-EXAMPLE"
status: draft
tags: [example]
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例 ASD

结构示例。
PKG
}

sample_package "$META/system"
sample_package "$APP_REPO/docs"
mkdir -p "$DOCS/application-slots"
ln -s "$APP_REPO/docs" "$DOCS/application-slots/application-demo"

REAL_REL='requirements/REQUIREMENT-260902-增值计费'
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/README.md"
---
type: Requirement Package
title: REQUIREMENT-260902-增值计费
---
# REQUIREMENT-260902-增值计费

真实需求包说明。
PKG
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/index.md"
# REQUIREMENT-260902-增值计费

真实包索引。
PKG
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/MVP-Phase-1/index.md"
# MVP-Phase-1

## 子目录

（无）

## 目录文件

* [PRD](PRD-260902-增值计费-1-收单.md)
* [ASD](ASD-260902-增值计费-1-收单.md)

## 阅读顺序

（待补充）
PKG
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/MVP-Phase-1/PRD-260902-增值计费-1-收单.md"
---
type: PRD
title: 真实 PRD
id: "PRD-260902-增值计费-1-收单"
parent: "REQUIREMENT-260902-增值计费"
mvp_phase: 1
status: draft
tags: [vas]
---
<!-- markdownlint-disable-next-line MD025 -->
# 真实 PRD

真实业务正文。
PKG
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/MVP-Phase-1/specs/FUNCTION-260902-增值计费-1-收单.md"
---
type: FUNCTION
title: 真实功能规约
id: "FUNCTION-260902-增值计费-1-收单"
parent: "ASD-260902-增值计费-1-收单"
status: draft
tags: [vas]
---
<!-- markdownlint-disable-next-line MD025 -->
# 真实功能规约

真实业务正文。
PKG
cat <<'PKG' | write_file "$DOCS" "$REAL_REL/MVP-Phase-1/ASD-260902-增值计费-1-收单.md"
---
type: ASD
title: 真实 ASD
id: "ASD-260902-增值计费-1-收单"
parent: "PRD-260902-增值计费-1-收单"
status: draft
tags: [vas]
---
<!-- markdownlint-disable-next-line MD025 -->
# 真实 ASD

## 应用承接

真实业务正文。
PKG
cp "$DOCS/$REAL_REL/index.md" "$TMP_DIR/real-before"
commit_meta_release "$META" '2026.12.05'

run_upgrade() {
  (cd "$PROJECT" && "${BASH:-bash}" "$DOCS_UPGRADE_SCRIPT" --meta-path "$META" "$@") >"$OUT" 2>&1 \
    || { cat "$OUT"; fail '升级命令失败'; }
}

run_upgrade --dry-run
assert_contains '== 需求包样例对齐 (2) ==' "$OUT"
assert_contains 'application-slots/application-demo/requirements/REQUIREMENT-EXAMPLE/index.md => requirements/REQUIREMENT-260902-增值计费/index.md' "$OUT"
assert_contains 'application-slots/application-demo/requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/index.md => requirements/REQUIREMENT-260902-增值计费/MVP-Phase-1/index.md' "$OUT"
assert_contains '== 需求包样例已合规 (4) ==' "$OUT"
assert_contains 'application-slots/application-demo/requirements/REQUIREMENT-EXAMPLE/MVP-Phase-1/ASD-EXAMPLE-1.md => requirements/REQUIREMENT-260902-增值计费/MVP-Phase-1/ASD-260902-增值计费-1-收单.md' "$OUT"
assert_contains 'requirements/REQUIREMENT-EXAMPLE/README.md (同类需求包实例已存在: requirements/REQUIREMENT-260902-增值计费)' "$OUT"
assert_contains 'MVP-Phase-1/specs/FUNCTION-EXAMPLE-1-exampleapp-examplems.md' "$OUT"
assert_not_contains '== 新增骨架 (1) ==' "$OUT"
cmp "$DOCS/$REAL_REL/index.md" "$TMP_DIR/real-before"

run_upgrade --apply-scaffold --batch dir:requirements
HANDOFF="$(find "$PROJECT/.docs-init" -path '*/.source-*/source.txt' -print | tail -1)"
[[ -n "$HANDOFF" && -f "$HANDOFF" ]] || fail '缺少重填交接 source.txt'
assert_contains '[requirement-align]' "$HANDOFF"
assert_contains $'application-slots/application-demo/requirements/REQUIREMENT-EXAMPLE/index.md\trequirements/REQUIREMENT-260902-增值计费/index.md' "$HANDOFF"
assert_contains '[requirement-compliant]' "$HANDOFF"
cmp "$DOCS/$REAL_REL/index.md" "$TMP_DIR/real-before"

pass '需求包样例：应用槽位样例优先；真实包映射、通用示例跳过、不自动写正文'
