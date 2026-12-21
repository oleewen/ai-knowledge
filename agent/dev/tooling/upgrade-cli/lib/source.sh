#!/usr/bin/env bash
entry="$(dirname "${BASH_SOURCE[0]}")/../../../../modules/platform/distribution/upgrade/cli/lib/source.sh"
[[ -f "$entry" ]] || { echo "[ERROR] missing required export: $entry" >&2; return 2 2>/dev/null || exit 2; }
source "$entry"
unset entry
