"""Shared write guards for OKF governance files."""
from pathlib import Path


def check_output(path: Path, bundle_root: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"refuse-output-symlink: {path}")
    if not path.parent.resolve().is_relative_to(bundle_root.resolve()):
        raise ValueError(f"output-outside-bundle: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"output-not-file: {path}")
