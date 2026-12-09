#!/usr/bin/env bash
# resolve-okf-paths.sh — 从当前工程的 .docsconfig 解析 docs 目录与脚本路径
# Usage: source .../resolve-okf-paths.sh && resolve_okf_paths
set -euo pipefail

_resolve_okf_agent_home() {
  local resolve_dir
  resolve_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  cd "$resolve_dir/../../.." && pwd
}

resolve_okf_paths() {
  local agent_home bootstrap doc_abs

  agent_home="$(_resolve_okf_agent_home)"
  bootstrap="${agent_home}/scripts/lib/docsconfig.sh"
  if [[ ! -f "$bootstrap" ]]; then
    printf '[okf] 未找到 docsconfig.sh: %s\n' "$bootstrap" >&2
    exit 1
  fi

  # shellcheck disable=SC1091
  source "$bootstrap"
  docsconfig_bootstrap_validate || exit 1

  if [[ -z "${KNOWLEDGE_TYPE:-}" ]]; then
    docsconfig_bootstrap_fail "[okf] .docsconfig 缺少 KNOWLEDGE_TYPE。请使用 docs-install.sh --scope=knowledge --target <目标工程文档目录> 写入 KNOWLEDGE_TYPE。"
  fi

  if [[ -z "${AGENT_DIR:-}" ]]; then
    docsconfig_bootstrap_fail "[okf] .docsconfig 缺少 AGENT_DIR。OKF 脚本依赖 {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/；请 docs-install --scope=config 补齐。"
  fi

  docsconfig_validate_knowledge_type "$KNOWLEDGE_TYPE" || exit 1

  doc_abs="$(docsconfig_doc_abs)"
  OKF_DOC_DIR="$DOC_DIR"
  OKF_KNOWLEDGE_DIR="${DOC_DIR%/}/knowledge"
  # 脚本树始终来自配置的 DOC_DIR，而不是可覆盖的 --knowledge。
  OKF_AGENT_TREE="${doc_abs%/}/${AGENT_DIR}"
  OKF_SCRIPTS="${OKF_AGENT_TREE}/skills/docs-okf/scripts"
}

# --knowledge 必须是非空、仓库相对的目录字面量。
okf_require_knowledge_value() {
  local value="${1:-}"
  if [[ -z "$value" || "$value" == -* || "$value" == /* || "$value" == "~"* || "$value" == *".."* ]]; then
    printf '[okf] 缺少或非法 --knowledge: %s\n' "$value" >&2
    exit 1
  fi
}

# 默认 KNOWLEDGE_DIR 取 {DOC_DIR}/knowledge；--knowledge 覆盖仓库相对完整路径。
resolve_okf_target() {
  local requested="${1:-}" target_abs repo_real
  resolve_okf_paths
  repo_abs="$(docsconfig_repo_abs)"
  KNOWLEDGE_DIR="${requested:-$OKF_KNOWLEDGE_DIR}"
  okf_require_knowledge_value "$KNOWLEDGE_DIR"
  while [[ "$KNOWLEDGE_DIR" != / && "$KNOWLEDGE_DIR" == */ ]]; do
    KNOWLEDGE_DIR="${KNOWLEDGE_DIR%/}"
  done
  if [[ "$KNOWLEDGE_TYPE" == meta ]]; then
    case "${KNOWLEDGE_DIR##*/}" in
      application|system|solution|company) ;;
      *)
        printf '[okf] meta --knowledge 末级目录必须是 application/system/solution/company: %s\n' "$KNOWLEDGE_DIR" >&2
        exit 1
        ;;
    esac
  fi
  repo_real="$(cd "$repo_abs" && pwd -P)"
  if ! target_abs="$(cd "$repo_real" && cd "$KNOWLEDGE_DIR" && pwd -P)"; then
    printf '[okf] --knowledge 不存在: %s\n' "$KNOWLEDGE_DIR" >&2
    exit 1
  fi
  case "$target_abs" in
    "$repo_real"/*) ;;
    *)
      printf '[okf] --knowledge 越出仓库: %s\n' "$KNOWLEDGE_DIR" >&2
      exit 1
      ;;
  esac
  if [[ "$target_abs" == "$repo_real" ]]; then
    printf '[okf] --knowledge 不能是仓库根: %s\n' "$KNOWLEDGE_DIR" >&2
    exit 1
  fi
  if [[ -n "$requested" && "$KNOWLEDGE_DIR" != "$OKF_KNOWLEDGE_DIR" ]]; then
    printf '[okf] knowledge 覆盖: %s\n' "$KNOWLEDGE_DIR" >&2
  fi
  OKF_DIR="${OKF_SCRIPTS:?}"
  if [[ ! -d "$OKF_DIR" ]]; then
    printf '[okf] 未找到 OKF 脚本目录: %s（请 docs-install 建软链或 /agent-install）\n' "$OKF_DIR" >&2
    exit 1
  fi
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  printf 'Usage: source %s && resolve_okf_paths\n' "$0" >&2
  exit 1
fi
