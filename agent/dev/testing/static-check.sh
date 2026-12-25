#!/usr/bin/env bash
# 轻量静态门禁：Bash 语法、Python 语法和受管 YAML。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT/agent/dev/testing/env.sh"
BASH5="$(env_select_bash5)" || { echo '[FAIL] 需要 Bash 5+' >&2; exit 1; }
PYTHON="$(env_select_python)" || { echo '[FAIL] 需要 Python 3.10+' >&2; exit 1; }

status=0
while IFS= read -r -d '' file; do
  [[ "$file" == */.superpowers/* || "$file" == */__pycache__/* ]] && continue
  if ! "$BASH5" -n "$file"; then
    printf '[FAIL] Bash syntax: %s\n' "$file" >&2
    status=1
  fi
done < <(find "$ROOT" -path "$ROOT/.git" -prune -o -path "$ROOT/.superpowers" -prune -o -type f -name '*.sh' -print0)

if ! "$PYTHON" - "$ROOT" <<'PY'
import pathlib, sys
root = pathlib.Path(sys.argv[1])
failed = []
for path in sorted((root / "agent").rglob("*.py")):
    if ".superpowers" in path.parts or "__pycache__" in path.parts:
        continue
    try:
        compile(path.read_bytes(), str(path), "exec")
    except (SyntaxError, ValueError) as exc:
        failed.append(f"{path}: {exc}")
if failed:
    print("\n".join(failed), file=sys.stderr)
    raise SystemExit(1)
PY
then
  printf '[FAIL] Python syntax\n' >&2
  status=1
fi

if ! "$PYTHON" - "$ROOT" <<'PY'
import pathlib, sys
try:
    import yaml
except ImportError as exc:
    print(
        f"[FAIL] 缺少 Python 模块 yaml（{exc}）；"
        "请运行 bash agent/dev/testing/bootstrap-env.sh 后重试。",
        file=sys.stderr,
    )
    raise SystemExit(1)
root = pathlib.Path(sys.argv[1])
failed = []
for path in sorted(list((root / ".github" / "workflows").glob("*.yml")) + list((root / "agent").rglob("*.yaml"))):
    try:
        yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        failed.append(f"{path}: {exc}")
if failed:
    print("\n".join(failed), file=sys.stderr)
    raise SystemExit(1)
PY
then
  printf '[FAIL] YAML syntax\n' >&2
  status=1
fi

if ((status != 0)); then
  exit 1
fi
printf '[OK] static checks\n'
