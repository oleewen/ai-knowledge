#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
source "$ROOT/agent/dev/testing/test-core.sh"

printf '== 本地门禁入口 ==\n'
out="$(bash "$ROOT/agent/dev/testing/local-gate.sh" --static-only)"
[[ "$out" == *"本地门禁：静态检查"* && "$out" == *"[OK]"* ]]
printf 'PASS 本地门禁静态检查入口\n'
