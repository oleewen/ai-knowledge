#!/usr/bin/env bash
# docs-config.sh — 仅供 docs-install.sh source（docs-install 配置层 + docs-core）

if [[ -n "${_DOCS_CONFIG_SH_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
readonly _DOCS_CONFIG_SH_LOADED=1

if ! declare -p DOCS_CONFIG_DIR >/dev/null 2>&1; then
  readonly DOCS_CONFIG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
_AGENT_HOME="$(cd "${DOCS_CONFIG_DIR}/../../.." && pwd)"
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh"
elif [[ -f "$_AGENT_HOME/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/lib/bash.sh"
else
  echo "[ERROR] missing lib/bash.sh under $_AGENT_HOME" >&2
  exit 1
fi
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh"
elif [[ -f "$_AGENT_HOME/scripts/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/docs-core.sh"
else
  echo "[ERROR] missing docs-core.sh under $_AGENT_HOME" >&2
  exit 1
fi

readonly KINIT_DEFAULT_SCOPE='k'
readonly KINIT_DEFAULT_TYPE='application'
readonly KINIT_DEFAULT_MODE='standalone'

validate_mode() { [[ "${1:-}" =~ ^(standalone|central|s|c)$ ]]; }

normalize_mode() {
  case "${1:-}" in
    s|standalone) printf 'standalone' ;;
    c|central) printf 'central' ;;
    *) printf '%s' "${1:-}" ;;
  esac
}
validate_type() { [[ "${1:-}" =~ ^(application|system|solution|company)$ ]]; }

normalize_type() {
  case "${1,,}" in
    application|a) printf 'application' ;;
    system|s) printf 'system' ;;
    solution|sln) printf 'solution' ;;
    company|c) printf 'company' ;;
    *) printf '%s' "${1:-}" ;;
  esac
}

validate_scope() { [[ "${1:-}" =~ ^(knowledge|k|config|c|cfg)$ ]]; }

normalize_scope() {
  case "${1:-}" in
    k|knowledge) printf 'knowledge' ;;
    c|config|cfg) printf 'config' ;;
    *) printf '%s' "${1:-}" ;;
  esac
}
