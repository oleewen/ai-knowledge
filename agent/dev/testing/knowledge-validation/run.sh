#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
# shellcheck source=../../testing/env.sh
source "$ROOT/agent/dev/testing/env.sh"
PYTHON="$(env_select_python)" || { echo '[FAIL] 需要 Python 3.10+' >&2; exit 1; }
export PYTHONDONTWRITEBYTECODE=1
"$PYTHON" -B -m unittest discover -s "$(dirname "${BASH_SOURCE[0]}")" -p "test_*.py"
