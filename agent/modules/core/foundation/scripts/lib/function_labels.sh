#!/usr/bin/env bash
# Dynamic FUNCTION ownership labels derived from registered APP/MS entities.

function_labels_tool() {
  local agent_home="${1:?agent home is required}"
  printf '%s/modules/sdx/architecture/labels.py' "$agent_home"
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
    PYTHONPATH="$agent_home" python3 -B "$tool" --docs-dir "$docs_dir" >"$output"
}
