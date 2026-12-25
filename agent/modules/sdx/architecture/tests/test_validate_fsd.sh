#!/usr/bin/env bash
set -euo pipefail

# 行为回归：只在系统临时目录准备样例，逐次检查被校验工程未发生写入。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VALIDATOR="${SDX_TEST_VALIDATOR:-$SCRIPT_DIR/../src/sdx-architect/validate-fsd.sh}"
_rt_home="$(cd "${SCRIPT_DIR}/../../../.." && pwd)"
if [[ -f "$_rt_home/modules/core/foundation/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_rt_home/modules/core/foundation/scripts/lib/bash.sh"
elif [[ -f "$_rt_home/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_rt_home/scripts/lib/bash.sh"
else
  echo "[ERROR] missing lib/bash.sh" >&2
  exit 1
fi
TEST_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/sdx-function-test.XXXXXX")"
PASSED=0
FAILED=0
CASE_REPO=''
CASE_CWD=''
OUTPUT=''
STATUS=0

new_case() {
  local name="$1" kind="${2:-system}"
  CASE_REPO="${TEST_ROOT}/${name}/repo space"
  CASE_CWD="$CASE_REPO"
  mkdir -p "$CASE_REPO/docs/requirements" "${TEST_ROOT}/${name}/agent"
  printf 'WORK_SPACE=%s\n' "${TEST_ROOT}/${name}" >"${TEST_ROOT}/${name}/agent/configs"
  cat >"$CASE_REPO/.docsconfig" <<EOF
AGENT_ROOT=${TEST_ROOT}/${name}
AGENT_DIR=agent
REPO_DIR=repo space
DOC_DIR=docs
KNOWLEDGE_TYPE=${kind}
EOF
  write_entities
}

write_app_ms_fixtures() {
  local app="$1" ms="$2" root="$CASE_REPO/docs/knowledge/application/SYS-CASE"
  mkdir -p "$root/$app/$ms"
  cat >"$root/$app/$app.md" <<EOF
---
ontology:
  version: 1
  id: "$app"
  type: "Application"
  title: "Test Application"
  description: "Test entity"
  tags: [application, APP]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: APP
---
<!-- markdownlint-disable-next-line MD025 -->
# Test Application

## 关系

- implements_to: SYS-CASE
- implemented_by: $app/$ms

## 跨视角

## 详细说明

Test.
EOF
  cat >"$root/$app/$ms/$ms.md" <<EOF
---
ontology:
  version: 1
  id: "$app/$ms"
  type: "Microservice"
  title: "Test Microservice"
  description: "Test entity"
  tags: [application, MS]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: MS
---
<!-- markdownlint-disable-next-line MD025 -->
# Test Microservice

## 关系

- implements_to: $app

## 跨视角

## 详细说明

Test.
EOF
}

write_entities() {
  write_app_ms_fixtures APP-SAMPLE-QUOTE MS-SAMPLE-QUOTE
  write_app_ms_fixtures APP-SAMPLE-APP MS-SAMPLE-MS
  write_app_ms_fixtures APP-SAMPLE-SERVICE MS-SAMPLE-ORDER
}

write_valid_function() {
  local path="${1:-${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-app-sample-ms.md}"
  mkdir -p "$(dirname "$path")"
  cat >"$path" <<'FIXTURE'
---
id: "FSD-CASE-1-sample-app-sample-ms"
title: "测试功能规约"
version: "1.0.0"
status: "draft"
created: "2026-12-11"
updated: "2026-12-11"
author: "architect"
reviewers: []
parent: "ASD-CASE-1"
refs: ["../PRD-CASE-1.md"]
scope:
  fr: ["FR-1"]
  uc: ["UC-1"]
  br: ["BR-1"]
  ex: ["EX-1"]
---
# 功能规约
## 1. 功能范围
## 2. 业务术语与概念
## 3. 功能条目（FR）
## 4. 用例条目（UC）
## 5. 接口契约
## 6. 元数据
FIXTURE
}

snapshot() {
  local path
  while IFS= read -r -d '' path; do
    ls -ld "$path"
    if [[ -f "$path" && -r "$path" ]]; then cksum "$path"; fi
  done < <(find "$(dirname "$CASE_REPO")" -print0 2>/dev/null)
}

check() {
  local name="$1" expected="$2" pattern="$3" before after
  shift 3
  before="$(snapshot)"
  if OUTPUT="$(cd "$CASE_CWD" && "$BASH" "$VALIDATOR" "$@" 2>&1)"; then STATUS=0; else STATUS=$?; fi
  after="$(snapshot)"
  if [[ "$STATUS" == "$expected" && "$OUTPUT" == *"$pattern"* && "$before" == "$after" ]]; then
    printf 'PASS %s\n' "$name"
    PASSED=$((PASSED + 1))
  else
    printf 'FAIL %s (exit=%s，期望=%s；关键输出=%s)\n%s\n' "$name" "$STATUS" "$expected" "$pattern" "$OUTPUT"
    [[ "$before" == "$after" ]] || printf 'FAIL 校验器修改了输入工程\n'
    FAILED=$((FAILED + 1))
  fi
}

valid_path() { printf '%s' "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-app-sample-ms.md"; }

new_case baseline
write_entities
write_valid_function
check '合法功能规约通过' 0 '错误: 0' --file "$(valid_path)"
check '合法功能规约严格模式通过' 0 '校验通过' --strict --file "$(valid_path)"

new_case id_mismatch
write_valid_function
sed 's/^id:.*/id: "FSD-CASE-1-appy-msx"/' "$(valid_path)" >"$(valid_path).tmp" && mv "$(valid_path).tmp" "$(valid_path)"
check 'id 与文件名不一致' 1 'id 与文件名不一致' --file "$(valid_path)"

new_case wrong_directory
write_valid_function
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/FSD-CASE-1-sample-app-sample-ms.md"
check '落点目录不符' 1 '落点目录' --file "${CASE_REPO}/docs/requirements/FSD-CASE-1-sample-app-sample-ms.md"

new_case mvp_mismatch
write_valid_function
mkdir -p "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-2/fsds"
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-2/fsds/FSD-CASE-1-sample-app-sample-ms.md"
check 'MVP 编号与目录不一致' 1 'MVP' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-2/fsds/FSD-CASE-1-sample-app-sample-ms.md"

new_case registered_hyphen_label
write_entities
write_valid_function
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-quote.md"
sed -i.bak 's/^id:.*/id: "FSD-CASE-1-sample-quote"/' "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-quote.md"
check '已登记连字符归属标签通过' 0 '[OK]' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-quote.md"

new_case dynamic_hyphen_label
write_entities
write_valid_function
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-service-sample-order.md"
sed -i.bak 's/^id:.*/id: "FSD-CASE-1-sample-service-sample-order"/' "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-service-sample-order.md"
check 'APP/MS 动态派生连字符标签通过' 0 '[OK]' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-sample-service-sample-order.md"

new_case unknown_hyphen_label
write_entities
write_valid_function
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-foo-bar.md"
sed -i.bak 's/^id:.*/id: "FSD-CASE-1-foo-bar"/' "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-foo-bar.md"
check '未登记连字符归属标签被拒' 1 '归属标签' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/FSD-CASE-1-foo-bar.md"

new_case parent_mismatch
write_valid_function
sed 's/^parent:.*/parent: "PRD-CASE-1"/' "$(valid_path)" >"$(valid_path).tmp" && mv "$(valid_path).tmp" "$(valid_path)"
check 'parent 必须是同链 ASD' 1 'parent' --file "$(valid_path)"

new_case legacy_prefix
write_valid_function
cat >"${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/spec-asd-CASE-1-app.md" <<'LEGACY'
---
id: "spec-asd-CASE-1-app"
---
# 旧规约
LEGACY
check '旧前缀 spec-asd 被拒绝' 1 '旧前缀' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/spec-asd-CASE-1-app.md"

new_case legacy_scan
write_valid_function
cat >"${CASE_REPO}/docs/requirements/REQUIREMENT-CASE/MVP-1/fsds/spec-asd-CASE-1-app.md" <<'LEGACY'
---
id: "spec-asd-CASE-1-app"
---
# 旧规约
LEGACY
check '扫描发现旧前缀文件' 1 '旧前缀'

new_case inline_scope
write_valid_function
python3 - "$(valid_path)" <<'PY2'
import sys
from pathlib import Path
path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
text = text.replace('scope:\n  fr: ["FR-1"]\n  uc: ["UC-1"]\n  br: ["BR-1"]\n  ex: ["EX-1"]\n', 'scope: {fr:[], uc:[], br:[], ex:[]}\n')
path.write_text(text, encoding="utf-8")
PY2
check '内联 scope 形态通过' 0 '错误: 0' --file "$(valid_path)"

new_case refs_missing
write_valid_function
sed 's/^refs:.*/refs: []/' "$(valid_path)" >"$(valid_path).tmp" && mv "$(valid_path).tmp" "$(valid_path)"
check 'refs 缺少 PRD 路径被拒' 1 'refs' --file "$(valid_path)"

new_case refs_with_asd
write_valid_function
python3 - "$(valid_path)" <<'PY2'
import sys
from pathlib import Path
path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
text = text.replace('refs: ["../PRD-CASE-1.md"]', 'refs: ["../PRD-CASE-1.md", "../ASD-CASE-1.md"]')
path.write_text(text, encoding="utf-8")
PY2
check 'refs 含 ASD 路径被拒' 1 'refs 只应包含 PRD 路径' --file "$(valid_path)"

new_case refs_with_other_type
write_valid_function
python3 - "$(valid_path)" <<'PY2'
import sys
from pathlib import Path
path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
text = text.replace('refs: ["../PRD-CASE-1.md"]', 'refs: ["../PRD-CASE-1.md", "../SRS-CASE.md"]')
path.write_text(text, encoding="utf-8")
PY2
check 'refs 含非 PRD 类型被拒' 1 'refs 只应包含 PRD 路径' --file "$(valid_path)"

new_case refs_block_form
write_valid_function
python3 - "$(valid_path)" <<'PY2'
import sys
from pathlib import Path
path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
text = text.replace('refs: ["../PRD-CASE-1.md"]\n', 'refs:\n  - "../PRD-CASE-1.md"\n')
path.write_text(text, encoding="utf-8")
PY2
check 'refs 块列表形态通过' 0 '错误: 0' --file "$(valid_path)"

new_case idea_with_digits
write_valid_function
mkdir -p "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE-2/MVP-1/fsds"
mv "$(valid_path)" "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE-2/MVP-1/fsds/FSD-CASE-2-1-sample-app-sample-ms.md"
sed -i '' -e 's/FSD-CASE-1-sample-app-sample-ms/FSD-CASE-2-1-sample-app-sample-ms/' -e 's/ASD-CASE-1/ASD-CASE-2-1/' "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE-2/MVP-1/fsds/FSD-CASE-2-1-sample-app-sample-ms.md"
check 'IDEA-ID 含数字段仍可反解' 0 '错误: 0' --file "${CASE_REPO}/docs/requirements/REQUIREMENT-CASE-2/MVP-1/fsds/FSD-CASE-2-1-sample-app-sample-ms.md"

new_case no_files
check '空扫描默认不失败' 0 '未找到 FSD 文档'
check '不存在的显式文件' 1 '指定文件不存在' --file missing.md

new_case cross_cwd
write_valid_function
CASE_CWD="$TEST_ROOT"
check '跨 cwd 使用目标工程配置' 0 '错误: 0' --file "$(valid_path)"

new_case invalid_config
write_valid_function
sed 's/AGENT_DIR=agent/AGENT_DIR=missing/' "$CASE_REPO/.docsconfig" >"$CASE_REPO/.docsconfig.tmp" && mv "$CASE_REPO/.docsconfig.tmp" "$CASE_REPO/.docsconfig"
check '无效配置必须阻断显式文件校验' 2 '无效的 .docsconfig' --file "$(valid_path)"

new_case help
check '帮助无需工程配置' 0 '--strict' --help
check '缺失参数值' 2 '--file 需要非空文件路径' --file

printf '\n结果: %s 通过，%s 失败；fixture: %s\n' "$PASSED" "$FAILED" "$TEST_ROOT"
[[ "$FAILED" -eq 0 ]]
