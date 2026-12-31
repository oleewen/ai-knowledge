"""兼容旧发布命令及排程预览。"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.lib import publish


def main():
    if sys.argv[1:2] == ["--analyze-schedule"]:
        return publish.analyze_schedule()
    parser = argparse.ArgumentParser()
    publish.arguments(parser)
    result = publish.command(parser.parse_args())
    if result.pop("written"):
        result.pop("approval")
        print(json.dumps(result, ensure_ascii=False))
    else:
        print("approval:", result["approval"])
        for name, content in result["files"].items():
            print(name, content, sep="\n", end="")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as error:
        sys.exit(str(error))
