#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"
"${PYTHON:-python3}" -B "$ROOT/agent/dev/testing/high_risk_acceptance.py"
