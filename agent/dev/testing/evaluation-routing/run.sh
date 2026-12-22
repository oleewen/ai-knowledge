#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
"${PYTHON:-python3}" -B "$ROOT/agent/dev/evaluation/run.py" --routing-contract
