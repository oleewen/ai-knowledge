#!/usr/bin/env bash
# runtime-paths.sh — 解析 foundation / tooling 真源，安装树回退到 scripts/
# 无加载哨兵：随 docs-core / 调用方重 source 刷新。

agent_foundation_scripts() {
  local home="${1:?agent home is required}"
  if [[ -f "$home/modules/core/foundation/scripts/docs-core.sh" ]]; then
    printf '%s\n' "$home/modules/core/foundation/scripts"
    return 0
  fi
  if [[ -f "$home/scripts/docs-core.sh" ]]; then
    printf '%s\n' "$home/scripts"
    return 0
  fi
  return 1
}

agent_tools_dir() {
  local home="${1:?agent home is required}"
  if [[ -d "$home/dev/tooling/tools" ]]; then
    printf '%s\n' "$home/dev/tooling/tools"
    return 0
  fi
  if [[ -d "$home/scripts/tools" ]]; then
    printf '%s\n' "$home/scripts/tools"
    return 0
  fi
  return 1
}

agent_source_docs_core() {
  local home="${1:?agent home is required}" root
  root="$(agent_foundation_scripts "$home")" || {
    printf '[ERROR] 未找到 docs-core.sh（modules/.../foundation/scripts 或 scripts/）: %s\n' "$home" >&2
    return 1
  }
  # shellcheck disable=SC1090
  source "$root/docs-core.sh"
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
