#!/usr/bin/env bash
# link-config.sh — docs-link 配置层；knowledge-links 解析见 docs-core.sh

readonly LINK_CONFIG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$LINK_CONFIG_DIR"
while [[ "$_AGENT_HOME" != "/" && ! -d "$_AGENT_HOME/modules" ]]; do
  _AGENT_HOME="$(dirname "$_AGENT_HOME")"
done
_core=""
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh" ]]; then
  _core="$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh"
elif [[ -f "$_AGENT_HOME/scripts/docs-core.sh" ]]; then
  _core="$_AGENT_HOME/scripts/docs-core.sh"
fi
if [[ -n "$_core" ]]; then
  # shellcheck disable=SC1090
  source "$_core"
else
  for _bootstrap in \
    "${HOME}/.agents/scripts/docs-core.sh" \
    "${HOME}/.cursor/scripts/docs-core.sh" \
    "${HOME}/.trae/scripts/docs-core.sh" \
    "${HOME}/.claude/scripts/docs-core.sh" \
    "${HOME}/.kiro/scripts/docs-core.sh" \
    "${HOME}/.codex/scripts/docs-core.sh"; do
    if [[ -f "$_bootstrap" ]]; then
      # shellcheck source=/dev/null
      source "$_bootstrap"
      break
    fi
  done
fi
declare -f source_docs_core_from_layout >/dev/null 2>&1 || {
  printf '错误: 未找到 docs-core（foundation/scripts 或 ~/.agents|cursor/scripts/docs-core.sh）。\n' >&2
  exit 1
}
source_docs_core_from_layout "$LINK_CONFIG_DIR" || exit 1

normalize_target_repo_root() {
  local raw="${1:-}"
  [[ -n "$raw" ]] || return 1
  strip_trailing_slash "$(abs_path "$raw")"
}
