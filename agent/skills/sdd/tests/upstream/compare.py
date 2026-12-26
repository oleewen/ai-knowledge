"""Read-only comparison of three skill directories."""
import argparse
import difflib
from pathlib import Path


def files(root):
    if not root.is_dir():
        raise NotADirectoryError(root)
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "local", "new"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    base, local, new = map(files, (args.base, args.local, args.new))
    conflicts = False
    for path in sorted(base.keys() | local.keys() | new.keys()):
        original, ours, theirs = (tree.get(path) for tree in (base, local, new))
        if original == ours == theirs:
            continue
        if ours == theirs:
            status = "identical"
        elif original == ours:
            status = "upstream"
        elif original == theirs:
            status = "local"
        else:
            status = "conflict"
            conflicts = True
        print(status, path)
        for label, content in (("local", ours), ("new", theirs)):
            if content != original:
                diff = difflib.unified_diff(
                    (original or b"").decode().splitlines(True),
                    (content or b"").decode().splitlines(True),
                    f"base/{path}", f"{label}/{path}",
                )
                for line in diff:
                    print(line.rstrip("\n"))
    return int(conflicts)


if __name__ == "__main__":
    raise SystemExit(main())
