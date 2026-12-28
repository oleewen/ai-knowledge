#!/usr/bin/env bash
entry="$(dirname "${BASH_SOURCE[0]}")/../../../modules/platform/distribution/upgrade/cli/docs-upgrade.sh"
if [[ -z "${DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED:-}" ]]; then
  entry="$(dirname "${BASH_SOURCE[0]}")/../../../modules/knowledge/distribution/cli/docs-upgrade.sh"
fi
[[ -f "$entry" ]] || { echo "[ERROR] missing required export: $entry" >&2; return 2 2>/dev/null || exit 2; }
export PYTHONPATH="$(dirname "${BASH_SOURCE[0]}")/../tools${PYTHONPATH:+:$PYTHONPATH}"
exec "$BASH" "$entry" "$@"
