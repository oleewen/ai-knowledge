"""Keep CLI environments at their final absolute paths through cutover."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import migration_cutover


def fingerprint(root):
    digest = hashlib.sha256()
    for path in [root, *sorted(root.rglob("*"))]:
        stat = path.lstat()
        digest.update(repr((str(path.relative_to(root)), stat.st_mode, stat.st_size,
                            stat.st_mtime_ns, stat.st_ino)).encode())
        if path.is_symlink():
            digest.update(os.fsencode(os.readlink(path)))
        elif path.is_file():
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def guard(root):
    if root.name in ("", "..") or any(p.is_symlink() for p in (root, root.parent, root.parent.parent)):
        raise ValueError(f"unsafe CLI path: {root}")


def restore(root, backup, *, preserve_failed=False):
    guard(root)
    if not backup.is_dir() or backup.is_symlink():
        raise RuntimeError(f"missing CLI backup: {backup}")
    if root.exists():
        root.rename(backup / "failed")
    if (backup / "original").exists():
        (backup / "original").rename(root)
    failed = backup / "failed"
    if preserve_failed and failed.exists():
        # No trusted post-pip fingerprint exists. Keep all unclassified writes.
        try:
            outside = Path(tempfile.mkdtemp(prefix=".cli-failed-", dir=Path.home()))
            failed = failed.rename(outside / root.name)
        except OSError as error:
            print(f"CLI rollback conflict: {error}", file=sys.stderr)
        print(f"CLI rollback preserved: {failed}", file=sys.stderr)
        if failed.parent == backup:
            return
    shutil.rmtree(backup)


def remove_empty_parents(paths):
    for path in sorted(paths, reverse=True):
        if path.is_dir() and not path.is_symlink() and not any(path.iterdir()):
            path.rmdir()


def install(root, relative, python, *packages):
    directory = Path(os.environ.pop("AM_CLI_JOURNAL"))
    interpreter = root / relative
    guard(root)
    created = [str(p) for p in (root.parent, root.parent.parent) if not p.exists()]
    root.parent.mkdir(parents=True, exist_ok=True)
    before = fingerprint(root) if root.exists() else None
    # Keep the backup on the same filesystem for rename-based restoration.
    backup = Path(tempfile.mkdtemp(prefix=".cli-backup-", dir=root.parent))
    original = backup / "original"
    if before is not None:
        try:
            root.rename(original)
        except OSError:
            backup.rmdir()
            raise
    try:
        if before is not None:
            shutil.copytree(original, root, symlinks=True)
            if fingerprint(original) != before:
                raise RuntimeError(f"CLI changed during backup: {root}")
        if not os.access(interpreter, os.X_OK):
            subprocess.run([python, "-m", "venv", root], check=True)
        pip = [interpreter, "-m", "pip", "install"]
        subprocess.run([*pip, "--upgrade", "pip"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([*pip, *packages], check=True)
        # Only successful installs need to survive until the outer transaction ends.
        (directory / backup.name).write_text(json.dumps([str(root), created, fingerprint(root), before]))
    except BaseException:
        restore(root, backup, preserve_failed=True)
        remove_empty_parents(map(Path, created))
        raise


def finish(directory, success):
    parents = set()
    for entry in directory.iterdir():
        try:
            name, created, expected, before = json.loads(entry.read_text())
            root = Path(name)
            guard(root)
            backup = root.parent / entry.name
            if success:
                # Open descriptors still refer to the renamed original.
                original = backup / "original"
                current = fingerprint(original) if original.exists() else None
                if original.is_symlink() or current != before:
                    print(f"CLI backup conflict: {original}", file=sys.stderr)
                    continue
                shutil.rmtree(backup)
            elif fingerprint(root) == expected:
                restore(root, backup)
                parents.update(map(Path, created))
            else:
                raise RuntimeError(f"CLI rollback conflict: {root}, backup: {backup}")
        except (OSError, ValueError, RuntimeError) as error:
            print(f"CLI transaction: {entry.name}: {error}", file=sys.stderr)
    remove_empty_parents(parents)


def cutover():
    args = migration_cutover.parse_args()
    if args.dry_run:
        return migration_cutover.main(args)
    with tempfile.TemporaryDirectory() as directory:
        os.environ["AM_CLI_JOURNAL"] = directory
        success = False
        try:
            status = migration_cutover.main(args)
            success = status == 0
            return status
        finally:
            finish(Path(directory), success)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "--install":
            install(Path(sys.argv[2]), *sys.argv[3:])
        else:
            sys.exit(cutover())
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"migration: {error}")
