#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$demo/nested" "$fixture/bin"
echo payload >"$demo/nested/data"
echo dev >"$demo/README.md"
echo dev >"$demo/nested/readme.md"
package skill demo '' nested/data
printf '#!/bin/sh\nexit 99\n' >"$fixture/bin/rsync"
chmod +x "$fixture/bin/rsync"
PATH="$fixture/bin:$PATH" install_packages demo
assert_contains payload "$ide/demo/nested/data"
assert_file_not_exists "$ide/demo/README.md"
assert_file_not_exists "$ide/demo/nested/readme.md"
pass "无可用 rsync 仍只交付清单文件"
