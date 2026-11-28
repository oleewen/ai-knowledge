#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/bash.sh
source "$SCRIPT_DIR/../lib/bash.sh"
export PYTHONDONTWRITEBYTECODE=1
export KNOWLEDGE_VALIDATION_BASH="$BASH"
_py="$(resolve_python3)" || exit 1
exec "$_py" -B "$SCRIPT_DIR/validate_knowledge.py" "$@"
