#!/usr/bin/env bash
set -euo pipefail
AGENT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
source "$AGENT_ROOT/dev/testing/test-core.sh"

fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT

cat >"$fixture/nested_case.sh" <<'NESTED'
#!/usr/bin/env bash
set -euo pipefail
if [[ -t 0 ]]; then
  printf 'nested case inherited TTY stdin\n' >&2
  exit 1
fi
printf 'nested case received non-TTY stdin\n'
NESTED

aggregate="$fixture/aggregate.sh"
{
  printf '#!/usr/bin/env bash\n'
  printf 'set -euo pipefail\n'
  printf '[[ -t 0 ]] || { printf "aggregate runner missing TTY stdin\\n" >&2; exit 2; }\n'
  printf 'source %q\n' "$AGENT_ROOT/dev/testing/test-core.sh"
  printf 'test_run_case_suite %q "$BASH" %q\n' 'PTY 嵌套 stdin 回归' "$fixture/nested_case.sh"
} >"$aggregate"

if ! python3 - "$BASH" "$aggregate" >"$fixture/output" 2>&1 <<'PY'
import errno
import os
import pty
import subprocess
import sys

master, slave = pty.openpty()
try:
    proc = subprocess.Popen(
        [sys.argv[1], sys.argv[2]],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        close_fds=True,
    )
finally:
    os.close(slave)

try:
    while True:
        try:
            data = os.read(master, 4096)
        except OSError as exc:
            if exc.errno == errno.EIO:
                break
            raise
        if not data:
            break
        os.write(sys.stdout.fileno(), data)
finally:
    os.close(master)

raise SystemExit(proc.wait())
PY
then
  cat "$fixture/output" >&2
  fail '聚合运行器让嵌套用例继承了 TTY stdin'
fi
assert_contains 'nested case received non-TTY stdin' "$fixture/output"
pass '聚合运行器在 PTY 中仍向嵌套用例提供非 TTY stdin'
