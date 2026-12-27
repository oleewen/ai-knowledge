#!/usr/bin/env bash
# runtime-paths.sh — 解析共享模块入口
# 无加载哨兵：随 docs-core / 调用方重 source 刷新。

agent_foundation_scripts() {
  local home="${1:?agent home is required}"
  if [[ -f "$home/modules/core/foundation/scripts/lib/docs-core.sh" ]]; then
    printf '%s\n' "$home/modules/core/foundation/scripts"
    return 0
  fi
  return 1
}

agent_source_docs_core() {
  local home="${1:?agent home is required}" root
  root="$(agent_foundation_scripts "$home")" || {
    printf '[ERROR] 未找到 docs-core.sh（foundation/scripts/lib）: %s\n' "$home" >&2
    return 1
  }
  # shellcheck disable=SC1090
  source "$root/lib/docs-core.sh"
}

agent_source_lib() {
  local home="${1:?agent home is required}" name="${2:?lib name is required}" root
  root="$(agent_foundation_scripts "$home")" || {
    printf '[ERROR] 未找到 lib/%s: %s\n' "$name" "$home" >&2
    return 1
  }
  # shellcheck disable=SC1090
  source "$root/lib/$name"
}
