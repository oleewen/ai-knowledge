#!/usr/bin/env bash
# agent-config.sh — agent-install / bootstrap 共用默认值、枚举与共享库入口。
# 依赖 Bash 5+；source modules/core/foundation/scripts/lib/docs-core.sh

if [[ -n "${_AGENT_CONFIG_SH_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
readonly _AGENT_CONFIG_SH_LOADED=1

readonly AGENT_CONFIG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$(cd "${AGENT_CONFIG_DIR}/../../.." && pwd)"
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh"
else
  echo "[ERROR] missing lib/bash.sh under $_AGENT_HOME" >&2
  exit 1
fi
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/docs-core.sh"
else
  echo "[ERROR] missing docs-core.sh under $_AGENT_HOME" >&2
  exit 1
fi

readonly VERSION='3.0.0'

declare -A AGENT_DIR_MAP=(
  [cursor]='.cursor'
  [trae]='.trae'
  [claude]='.claude'
  [kiro]='.kiro'
  [codex]='.codex'
  [workbuddy]='.workbuddy'
)

readonly DEFAULT_AGENT_SCOPE='a'
readonly DEFAULT_AGENTS_OPT='cursor,codex,claude'

validate_agent_scope_token() {
  case "${1:-}" in
    a|s|m|c) return 0 ;;
    *) return 1 ;;
  esac
}

validate_agents() {
  local raw="${1:-}" agent
  local -a agents=()
  [[ "$raw" != *$'\n'* && "$raw" != *$'\r'* ]] || return 1
  IFS=', ' read -ra agents <<< "$raw"
  (( ${#agents[@]} > 0 )) || return 1
  if (( ${#agents[@]} == 1 )) && [[ "${agents[0]}" == a || "${agents[0]}" == all ]]; then
    return 0
  fi
  for agent in "${agents[@]}"; do
    [[ -n "$agent" && -n "${AGENT_DIR_MAP[$agent]:-}" ]] || return 1
  done
}

normalize_agents() {
  local -a agents=()
  IFS=', ' read -ra agents <<< "${1:-}"
  if (( ${#agents[@]} == 1 )) && [[ "${agents[0]}" == a || "${agents[0]}" == all ]]; then
    agents_normalize all
  else
    agents_normalize "${1:-}"
  fi
}

agent_dirs_space_separated_for() {
  local ag d out=''
  for ag in "$@"; do
    d="$(get_agent_dir "$ag")"
    out="${out:+$out }$d"
  done
  printf '%s' "$out"
}

get_agent_dir() {
  local agent="${1:-}"
  [[ -n "$agent" && -n "${AGENT_DIR_MAP[$agent]:-}" ]] || return 1
  printf '%s' "${AGENT_DIR_MAP[$agent]}"
}
