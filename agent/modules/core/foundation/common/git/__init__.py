"""Local Git inspection and guarded writes."""
import os
import subprocess
from typing import Literal, NamedTuple, overload
from ..runtime import run


def inspect(repository) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")

    def query(*args, optional=False):
        result = run(["git", "-c", "core.fsmonitor=false", *args], cwd=repository, env=env)
        if optional and result.returncode == 1:
            return None
        result.check_returncode()
        return os.fsdecode(result.stdout.rstrip(b"\n"))

    root = query("rev-parse", "--show-toplevel")
    branch = query("symbolic-ref", "--quiet", "--short", "HEAD", optional=True)
    commit = query("rev-parse", "--verify", "--quiet", "HEAD", optional=True)
    names = query("remote")
    assert names is not None
    remotes = names.splitlines()
    remotes.sort(key=lambda name: name != "origin")
    remote = next((url for name in remotes
                   if (url := query("config", "--get", f"remote.{name}.url", optional=True))), None)
    status = run(["git", "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z"],
                 cwd=repository, env=env, check=True).stdout
    return dict(root=root, branch=branch, commit=commit, remote=remote, status=status)


@overload
def _query(repository, *args, optional: Literal[False] = False) -> bytes: ...


@overload
def _query(repository, *args, optional: Literal[True]) -> bytes | None: ...


def _query(repository, *args, optional=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_ALLOW_PROTOCOL="")
    result = run(["git", "-c", "core.fsmonitor=false", "--literal-pathspecs", *args],
                 cwd=repository, env=env)
    if optional and result.returncode == 1:
        return None
    result.check_returncode()
    return result.stdout


def resolve_commit(repository, revision="HEAD"):
    raw = _query(repository, "rev-parse", "--verify", "--quiet", "--end-of-options",
                 revision + "^{commit}", optional=True)
    return None if raw is None else raw.decode("ascii").strip()


def is_ancestor(repository, ancestor, descendant):
    return _query(repository, "merge-base", "--is-ancestor", "--", ancestor, descendant,
                  optional=True) is not None


def valid_branch_name(repository, name):
    if name == "HEAD" or name.startswith("-"):
        return False
    return _query(repository, "check-ref-format", "refs/heads/" + name,
                  optional=True) is not None


def current_branch(repository):
    raw = _query(repository, "symbolic-ref", "--quiet", "HEAD", optional=True)
    return None if raw is None else os.fsdecode(raw.removesuffix(b"\n")).removeprefix("refs/heads/")


def common_dir(repository):
    raw = _query(repository, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.fsdecode(raw.removesuffix(b"\n"))


def worktrees(repository):
    return _query(repository, "worktree", "list", "--porcelain", "-z")


def status(repository, *, paths=(), untracked=True, ignored=False, renames=True):
    if ignored and not untracked:
        raise ValueError("ignored paths require untracked files")
    return _query(repository, "status", "--porcelain=v1", "-z",
                  "--untracked-files=all" if untracked else "--untracked-files=no",
                  "--ignored" if ignored else "--ignored=no",
                  "--renames" if renames else "--no-renames", "--", *paths)


def index(repository, *, paths=(), stage=False):
    flags = ["--stage"] if stage else []
    return _query(repository, "ls-files", "-z", *flags, "--", *paths)


def diff(repository, *, paths=(), cached=False, base=None, target=None, renames=None):
    if target is not None and (base is None or cached):
        raise ValueError("target requires a base and excludes cached")
    revisions = [rev for rev in (base, target) if rev is not None]
    if any(not rev or rev.startswith("-") for rev in revisions):
        raise ValueError("expected revisions, not options")
    flags = ["--cached"] if cached else []
    if renames is not None:
        flags.append("--find-renames" if renames else "--no-renames")
    # Without a repository Git can silently switch to a filesystem comparison.
    _query(repository, "rev-parse", "--git-dir")
    return _query(repository, "diff", "--no-ext-diff", "--no-textconv", "--binary",
                  *flags, *revisions,
                  "--", *paths)


class Change(NamedTuple):
    before: tuple[str | None, str | None]
    after: tuple[str | None, str | None]


def _ref(repository, branch):
    if not valid_branch_name(repository, branch):
        raise ValueError(f"invalid branch: {branch!r}")
    return "refs/heads/" + branch


def _identity(repository):
    return current_branch(repository), resolve_commit(repository)


def _check(repository, branch, expected):
    _ref(repository, branch)
    if status(repository, ignored=True):
        raise ValueError(f"dirty worktree: {repository}")
    actual = _identity(repository)
    if not expected or actual != (branch, expected):
        raise ValueError(f"unexpected HEAD: {actual}")
    return actual


def _write(repository, before, *args, ref=None, removal=None):
    if ref is not None:
        _verify_ref(repository, *ref)
    # Separate Git processes cannot atomically guard the write syscall.
    # Concurrent changes after each observation can still race the write.
    _check(repository, *before)
    if removal is not None:
        _check(*removal)
    try:
        _query(repository, *args)
    except (subprocess.SubprocessError, OSError) as error:
        for field in ("after", "status", "worktrees"):
            setattr(error, field, None)
        try:
            setattr(error, "after", _identity(repository))
            setattr(error, "status", status(repository, ignored=True))
            setattr(error, "worktrees", worktrees(repository))
        except (subprocess.SubprocessError, OSError):
            pass  # Preserve the original failure even when inspection fails.
        raise


def create_branch(repository, target, *, branch, expected):
    ref = _ref(repository, target)
    before = _check(repository, branch, expected)
    _write(repository, before, "branch", "--no-track", "--", target, expected)
    if resolve_commit(repository, ref) != expected:
        raise RuntimeError(f"unexpected result for {ref}")
    return Change(before, _identity(repository))


def _verify_ref(repository, name, expected):
    actual = resolve_commit(repository, _ref(repository, name))
    if not expected or actual != expected:
        raise ValueError(f"unexpected {name} commit: {actual}")


def switch_branch(repository, target, *, branch, expected, target_head):
    before = _check(repository, branch, expected)
    _verify_ref(repository, target, target_head)
    _write(repository, before, "switch", "--no-guess", "--no-overwrite-ignore", "--", target,
           ref=(target, target_head))
    return Change(before, _check(repository, target, target_head))


def _roots(repository):
    return [os.fsdecode(record.split(b"\0", 1)[0].removeprefix(b"worktree "))
            for record in worktrees(repository).split(b"\0\0") if record]


def add_worktree(repository, path, target, *, branch, expected, target_head):
    if not os.path.isabs(path) or os.path.lexists(path):
        raise ValueError("expected an unused absolute path")
    before = _check(repository, branch, expected)
    _verify_ref(repository, target, target_head)
    _write(repository, before, "worktree", "add", "--", path, target,
           ref=(target, target_head))
    return Change(before, _check(path, target, target_head))


def remove_worktree(repository, path, target, *, branch, expected, target_head):
    caller = _check(repository, branch, expected)
    root = os.fspath(path)
    if (root not in _roots(repository)[1:] or os.path.realpath(root) != root
            or common_dir(root) != common_dir(repository)
            or os.path.commonpath([root, os.path.realpath(repository)]) == root):
        raise ValueError("expected another linked worktree root")
    before = _check(root, target, target_head)
    _write(repository, caller, "worktree", "remove", "--", root,
           removal=(root, target, target_head))
    if os.path.lexists(root) or root in _roots(repository):
        raise RuntimeError(f"worktree remains: {root}")
    return Change(before, _identity(repository))


def fast_forward(repository, source, *, branch, expected, source_head):
    _verify_ref(repository, source, source_head)
    if not is_ancestor(repository, expected, source_head):
        raise ValueError("not a fast-forward")
    before = _check(repository, branch, expected)
    _write(repository, before, "merge", "--ff-only", "--no-autostash", "--", source_head,
           ref=(source, source_head))
    return Change(before, _check(repository, branch, source_head))


def merge_isolated(repository, source, *, branch, expected, source_head):
    if os.path.realpath(repository) not in _roots(repository)[1:]:
        raise ValueError("merge requires a linked worktree root")
    _verify_ref(repository, source, source_head)
    before = _check(repository, branch, expected)
    _write(repository, before, "-c", "rerere.enabled=false", "merge", "--no-ff",
           "--no-edit", "--no-autostash", "--", source_head,
           ref=(source, source_head))
    head = resolve_commit(repository)
    if not is_ancestor(repository, source_head, head):
        raise RuntimeError(f"merge did not include {source_head}")
    return Change(before, _check(repository, branch, head))
