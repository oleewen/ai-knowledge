#!/usr/bin/env bash
# Dynamic FUNCTION ownership labels derived from registered APP/MS entities.

function_labels_tool() {
  local agent_home="${1:?agent home is required}" tools
  # shellcheck source=runtime-paths.sh
  source "${BASH_SOURCE[0]%/*}/runtime-paths.sh"
  tools="$(agent_tools_dir "$agent_home")" || {
    printf '%s/scripts/tools/function_labels.py' "$agent_home"
    return 0
  }
  printf '%s/function_labels.py' "$tools"
}

function_labels_write() {
  local agent_home="${1:?agent home is required}" docs_dir="${2:?docs dir is required}" output="${3:?output is required}"
  local tool
  tool="$(function_labels_tool "$agent_home")"
  [[ -f "$tool" ]] || {
    printf '[ERROR] 缺少 FUNCTION 标签派生工具: %s\n' "$tool" >&2
    return 2
  }
  KNOWLEDGE_VALIDATION_BASH="${KNOWLEDGE_VALIDATION_BASH:-${BASH:-bash}}" \
    python3 -B "$tool" --docs-dir "$docs_dir" >"$output"
}
