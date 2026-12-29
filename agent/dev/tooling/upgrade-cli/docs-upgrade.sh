#!/usr/bin/env bash
if [[ -n "${DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED:-}${DOCS_UPGRADE_PACKAGE_PLAN_REQUESTED:-}" ]]; then
  echo "[ERROR] Agent 包升级请使用 agent-upgrade" >&2
  exit 2
fi
entry="$(dirname "${BASH_SOURCE[0]}")/../../../modules/knowledge/distribution/cli/docs-upgrade.sh"
[[ -f "$entry" ]] || { echo "[ERROR] missing required export: $entry" >&2; return 2 2>/dev/null || exit 2; }
export PYTHONPATH="$(dirname "${BASH_SOURCE[0]}")/../tools${PYTHONPATH:+:$PYTHONPATH}"
exec "$BASH" "$entry" "$@"
