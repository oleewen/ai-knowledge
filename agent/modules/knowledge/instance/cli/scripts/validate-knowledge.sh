#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

_source_lib() {
  local name="$1" d="$SCRIPT_DIR"
  if [[ -f "$SCRIPT_DIR/../lib/$name" ]]; then
    # shellcheck disable=SC1090
    source "$SCRIPT_DIR/../lib/$name"
    return 0
  fi
  while [[ "$d" != "/" ]]; do
    if [[ -f "$d/modules/core/foundation/scripts/lib/$name" ]]; then
      # shellcheck disable=SC1090
      source "$d/modules/core/foundation/scripts/lib/$name"
      return 0
    fi
    d="$(dirname "$d")"
  done
  echo "[ERROR] cannot find lib/$name from $SCRIPT_DIR" >&2
  exit 1
}

# shellcheck disable=SC1091
_source_lib bash.sh
export PYTHONDONTWRITEBYTECODE=1
export KNOWLEDGE_VALIDATION_BASH="$BASH"
_py="$(resolve_python3)" || exit 1
exec "$_py" -B "$SCRIPT_DIR/validate_knowledge.py" "$@"
