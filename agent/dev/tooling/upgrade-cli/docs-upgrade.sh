#!/usr/bin/env bash
entry="$(dirname "${BASH_SOURCE[0]}")/../../../modules/platform/distribution/upgrade/cli/docs-upgrade.sh"
[[ -f "$entry" ]] || { echo "[ERROR] missing required export: $entry" >&2; return 2 2>/dev/null || exit 2; }
export PYTHONPATH="$(dirname "${BASH_SOURCE[0]}")/../tools${PYTHONPATH:+:$PYTHONPATH}"
exec "$BASH" "$entry" "$@"
