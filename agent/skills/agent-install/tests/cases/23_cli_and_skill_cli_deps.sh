#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
SRC="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-cli.XXXXXX")"
trap 'rm -rf "$FAKE_HOME" "$SRC"' EXIT

# 假 Python：记录 venv / pip，写出可执行占位
mkdir -p "$SRC/bin"
cat >"$SRC/bin/python3" <<'PY'
#!/usr/bin/env bash
set -euo pipefail
LOG="${AGENT_INSTALL_TEST_LOG:?}"
if [[ "${1:-}" == -m && "${2:-}" == venv ]]; then
  venv="${3:?}"
  echo "venv $venv" >>"$LOG"
  mkdir -p "$venv/bin"
  cat >"$venv/bin/python" <<'INNER'
#!/usr/bin/env bash
set -euo pipefail
LOG="${AGENT_INSTALL_TEST_LOG:?}"
if [[ "${1:-}" == -m && "${2:-}" == pip ]]; then
  shift 2
  echo "pip $*" >>"$LOG"
  exit 0
fi
exit 0
INNER
  chmod +x "$venv/bin/python"
  ln -sf python "$venv/bin/pip"
  exit 0
fi
# 只替代外部 venv/pip 操作，计划与清单仍由真实解释器处理。
exec "$TEST_PYTHON" -B "$@"
PY
chmod +x "$SRC/bin/python3"

# CLI 包
mkdir -p "$SRC/agent/cli/demo-cli" "$SRC/agent/cli/shared-lib"
printf '[project]\nname = "demo-cli"\nversion = "0.0.1"\n' >"$SRC/agent/cli/demo-cli/pyproject.toml"
cat >"$SRC/agent/cli/demo-cli/install.yaml" <<'YAML'
packages:
  - .
  - ../shared-lib
YAML
printf '[project]\nname = "shared-lib"\nversion = "0.0.1"\n' >"$SRC/agent/cli/shared-lib/pyproject.toml"
# shared-lib 无 install.yaml（仅作依赖包）

# Skill 依赖 demo-cli
mkdir -p "$SRC/agent/skills/demo-skill"
cat >"$SRC/agent/skills/demo-skill/SKILL.md" <<'MD'
---
name: demo-skill
description: test skill with cli dep
cli:
  demo-cli: "[0.0.1, 0.0.2)"
---

# demo-skill
MD

# 安装副本入口
make_installed_entry "$FAKE_HOME"
INSTALLED="$FAKE_HOME/.agents/skills/agent-install/scripts/agent-install.sh"

run_installed() {
  local log="$1"
  shift
  AGENT_INSTALL_TEST_LOG="$log" AGENT_INSTALL_PYTHON="$SRC/bin/python3" \
    HOME="$FAKE_HOME" PATH="$SRC/bin:$PATH" \
    "${BASH:-$(command -v bash)}" "$INSTALLED" \
    --workspace "$FAKE_HOME/workspaces" "$@"
}

# 1) scope=c 只装 CLI
LOG1="$FAKE_HOME/cli-only.log"
: >"$LOG1"
run_installed "$LOG1" --scope=c --from "$SRC/agent/cli/demo-cli" --agents=cursor >/dev/null
assert_contains "venv " "$LOG1"
assert_contains ".cursor/cli/demo-cli" "$LOG1"
assert_contains "pip install " "$LOG1"
assert_contains "agent/cli/demo-cli" "$LOG1"
assert_contains "agent/cli/shared-lib" "$LOG1"
assert_dir_not_exists "$FAKE_HOME/.agents/skills/demo-skill"

# 2) scope=s 装 skill 时联动 CLI
LOG2="$FAKE_HOME/skill-cli.log"
: >"$LOG2"
run_installed "$LOG2" --scope=s --from "$SRC/agent/skills/demo-skill" --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/demo-skill/SKILL.md"
assert_contains ".codex/cli/demo-cli" "$LOG2"
assert_contains "agent/cli/demo-cli" "$LOG2"
assert_contains "agent/cli/shared-lib" "$LOG2"

# 核对包内版本，左闭右开，预览不能接受上界。
printf '[project]\nname = "demo-cli"\nversion = "0.0.2"\n' >"$SRC/agent/cli/demo-cli/pyproject.toml"
if run_installed "$LOG2" --scope=s --from "$SRC/agent/skills/demo-skill" --agents=codex --dry-run >"$SRC/error" 2>&1; then
  test_fail "CLI 上界不应通过预览"
fi
assert_contains "CLI 不匹配" "$SRC/error"

# 3) dry-run 不创建 venv
LOG3="$FAKE_HOME/dry.log"
: >"$LOG3"
rm -rf "$FAKE_HOME/.cursor/cli/other"
mkdir -p "$SRC/agent/cli/other"
printf '[project]\nname = "other"\nversion = "0.0.1"\n' >"$SRC/agent/cli/other/pyproject.toml"
printf 'packages:\n  - .\n' >"$SRC/agent/cli/other/install.yaml"
run_installed "$LOG3" --scope=c --from "$SRC/agent/cli/other" --agents=cursor --dry-run >/dev/null
assert_dir_not_exists "$FAKE_HOME/.cursor/cli/other"

pass "scope=c 安装 CLI；scope=s 按 skill cli: 联动；dry-run 不写 venv"
