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
    docsconfig_bootstrap_fail "[okf] .docsconfig 缺少 AGENT_DIR。OKF 脚本依赖 {DOCS_DIR}/{AGENT_DIR}/skills/docs-okf/；请 docs-install --scope=config 补齐。"
  fi

  docsconfig_validate_knowledge_type "$KNOWLEDGE_TYPE" || exit 1

  doc_abs="$(docsconfig_doc_abs)"
  OKF_DOCS_DIR="$DOC_DIR"
  # 脚本树始终来自配置的 DOC_DIR，而不是可覆盖的 --docs-dir。
  OKF_AGENT_TREE="${doc_abs%/}/${AGENT_DIR}"
  OKF_SCRIPTS="${OKF_AGENT_TREE}/skills/docs-okf/scripts"
}

# --docs-dir 必须是非空、仓库相对的目录字面量。
okf_require_docs_dir_value() {
  local value="${1:-}"
  if [[ -z "$value" || "$value" == -* || "$value" == /* || "$value" == "~"* || "$value" == *".."* ]]; then
    printf '[okf] 缺少或非法 --docs-dir: %s\n' "$value" >&2
    exit 1
  fi
}

# 默认 DOCS_DIR 取 .docsconfig 的 DOC_DIR；--docs-dir 仅覆盖目标文档目录。
resolve_okf_target() {
  local requested="${1:-}" target_abs default_abs repo_real
  resolve_okf_paths
  repo_abs="$(docsconfig_repo_abs)"
  DOCS_DIR="${requested:-$OKF_DOCS_DIR}"
  okf_require_docs_dir_value "$DOCS_DIR"
  while [[ "$DOCS_DIR" != / && "$DOCS_DIR" == */ ]]; do
    DOCS_DIR="${DOCS_DIR%/}"
  done
  if [[ "$KNOWLEDGE_TYPE" == meta ]]; then
    case "${DOCS_DIR##*/}" in
      application|system|solution|company) ;;
      *)
        printf '[okf] meta docs-dir 末级目录必须是 application/system/solution/company: %s\n' "$DOCS_DIR" >&2
        exit 1
        ;;
    esac
  fi
  repo_real="$(cd "$repo_abs" && pwd -P)"
  if ! target_abs="$(cd "$repo_real" && cd "$DOCS_DIR" && pwd -P)"; then
    printf '[okf] docs-dir 不存在: %s\n' "$DOCS_DIR" >&2
    exit 1
  fi
  case "$target_abs" in
    "$repo_real"/*) ;;
    *)
      printf '[okf] docs-dir 越出仓库: %s\n' "$DOCS_DIR" >&2
      exit 1
      ;;
  esac
  if [[ "$target_abs" == "$repo_real" ]]; then
    printf '[okf] docs-dir 不能是仓库根: %s\n' "$DOCS_DIR" >&2
    exit 1
  fi
  default_abs="$(docsconfig_doc_abs)"
  default_abs="$(cd "$default_abs" && pwd -P)"
  if [[ "$target_abs" != "$default_abs" ]]; then
    printf '[okf] docs-dir 覆盖: %s\n' "$DOCS_DIR" >&2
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
