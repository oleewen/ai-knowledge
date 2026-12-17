#!/usr/bin/env bash
# docs-agent 输出模板（assets/*.md）静态校验：围栏成对、占位符齐全、无仓库专有路径。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ASSETS_DIR="$SCRIPT_DIR/../assets"
AGENTS_SKELETON="$ASSETS_DIR/agents-skeleton.md"
README_SKELETON="$ASSETS_DIR/readme-skeleton.md"

fails=0
ok() { printf '[OK]    %s\n' "$1"; }
bad() { printf '[FAIL]  %s\n' "$1"; fails=$((fails + 1)); }

check_fences() {
  local file="$1" label="$2" count
  count="$(grep -c '^```' "$file" || true)"
  if ((count >= 2 && count % 2 == 0)); then
    ok "$label 围栏成对（$count 行）"
  else
    bad "$label 围栏不成对或缺失（$count 行）"
  fi
}

check_required() {
  local file="$1" label="$2"
  shift 2
  local token
  for token in "$@"; do
    if grep -Fq -- "$token" "$file"; then
      ok "$label 含占位符 $token"
    else
      bad "$label 缺少占位符 $token"
    fi
  done
}

check_links() {
  local file="$1" label="$2" target offenders=""
  while IFS= read -r target; do
    [[ -n "$target" ]] || continue
    case "$target" in
      *'{'*) continue ;;
      */*) offenders="$offenders $target" ;;
    esac
  done < <(grep -oE '\]\([^)]*\)' "$file" | sed 's/^](//; s/)$//' || true)
  if [[ -z "$offenders" ]]; then
    ok "$label 无仓库专有链接"
  else
    bad "$label 含仓库专有链接:$offenders"
  fi
}

check_absent() {
  local file="$1" label="$2" needle
  shift 2
  for needle in "$@"; do
    if grep -Fq -- "$needle" "$file"; then
      bad "$label 仍含仓库专有路径片段 $needle"
    else
      ok "$label 不含 $needle"
    fi
  done
}

for f in "$AGENTS_SKELETON" "$README_SKELETON"; do
  if [[ -f "$f" ]]; then
    ok "存在 $(basename "$f")"
  else
    bad "缺失 $(basename "$f")"
  fi
done

if [[ -f "$AGENTS_SKELETON" ]]; then
  check_fences "$AGENTS_SKELETON" "agents-skeleton"
  if grep -q '^```markdown' "$AGENTS_SKELETON"; then
    ok "agents-skeleton 含 markdown 代码块"
  else
    bad "agents-skeleton 缺少 markdown 代码块"
  fi
  check_required "$AGENTS_SKELETON" "agents-skeleton" \
    '{项目名}' '{日期}' '{一句领域}' '{实测 INDEX 路径}' '{规范目录}' '{禁止事项}' \
    '{工程特有约束}' '{仓库内规范目录}' '{必过检查命令或验收脚本}' '{位置}' \
    '{实测 Agent 布局契约路径}' '{INDEX}'
  check_links "$AGENTS_SKELETON" "agents-skeleton"
  check_absent "$AGENTS_SKELETON" "agents-skeleton" 'agent/modules/' 'agent/layouts/'
fi

if [[ -f "$README_SKELETON" ]]; then
  check_fences "$README_SKELETON" "readme-skeleton"
  check_required "$README_SKELETON" "readme-skeleton" \
    '{项目名}' '{一句话}' '{实际 INDEX 路径}' '{许可证}' '{root}'
  check_links "$README_SKELETON" "readme-skeleton"
fi

printf '\n'
if ((fails > 0)); then
  printf 'assets 校验失败: %d 项\n' "$fails"
  exit 1
fi
printf 'assets 校验通过\n'
