#!/usr/bin/env bash
set -eu
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$dir/../.."
[[ "$dir" != */dev/tooling/tools ]] || root="$root/.."
entry="$root/modules/knowledge/ontology/cli/scripts/validate-ontology.sh"
[[ -f "$entry" ]] || { echo "missing required export: $entry" >&2; exit 2; }
exec "$BASH" "$entry" "$@"
