#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
PYTHON="${PYTHON:-python3}"
exec "$PYTHON" -B "$ROOT/agent/dev/evaluation/run.py" "$@"
