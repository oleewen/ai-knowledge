#!/usr/bin/env bash
# 断代守卫：功能规约取代架构规约后，spec-asd / architecture_ref 不得再被识别或产出。
# 白名单只有拒绝旧前缀与废弃字段的守卫实现及其测试夹具；其余位置出现即视为断代回潮。
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
TARGETS=(agent application system solution company)
WHITELIST=(
  "agent/skills/sdx-architect/scripts/validate-function.sh"
  "agent/skills/sdx-architect/tests/test_validate_function.sh"
  "agent/modules/sdx/architecture/src/sdx-architect/validate-function.sh"
  "agent/skills/sdx-design/scripts/validate-dsd.sh"
  "agent/skills/sdx-design/tests/test_validate_dsd.sh"
  "agent/modules/sdx/design/src/sdx-design/validate-dsd.sh"
  "agent/dev/testing/forbidden-file-refs/cases/17_legacy_function_break.sh"
)

existing=()
for target in "${TARGETS[@]}"; do
  [[ -d "$REPO_ROOT/$target" ]] && existing+=("$target")
done
((${#existing[@]} > 0)) || fail '未找到可扫描的知识层目录'

# 扫描范围＝受版本控制的仓内内容：--hidden 覆盖点文件，.gitignore 仍生效（构建产物、索引缓存与点文件不入契约）。
hits="$(cd "$REPO_ROOT" && rg --hidden -n --no-heading --glob '!.git/**' -e 'spec-asd' -e 'architecture_ref' "${existing[@]}" || true)"
filtered="$hits"
for allowed in "${WHITELIST[@]}"; do
  filtered="$(printf '%s\n' "$filtered" | grep -v -F "$allowed:" || true)"
done
if [[ -n "${filtered//[[:space:]]/}" ]]; then
  printf '%s\n' "$filtered" >&2
  fail '存在已退役标识（spec-asd / architecture_ref）残留'
fi
pass '功能规约断代：仓内无 spec-asd / architecture_ref 残留（守卫白名单除外）'
