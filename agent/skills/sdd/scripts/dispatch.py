"""旧调度命令兼容入口。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.lib.dispatch import execute, unique_fields


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    except ValueError as exc:
        result = dict(batch=[], error=f"调度输入必须为有效 JSON，{exc}")
    else:
        try:
            args = sys.argv[1:]
            if args == ["--accept"]:
                raise ValueError("--accept 须由协调者指定原批准记录路径")
            if len(args) == 2 and args[0] == "--accept":
                result = execute(data, approval=args[1])
            elif args in ([], ["--preflight"]):
                result = execute(data, preflight=bool(args))
            else:
                raise ValueError("未知调度模式")
        except (OSError, ValueError, RuntimeError) as exc:
            result = dict(batch=[], error=str(exc))
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(int("error" in result))
