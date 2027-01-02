"""Local Git inspection. Does not fetch, stage, or update remotes."""
import os
from ..runtime import run


def inspect(repository):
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
    remotes = query("remote").splitlines()
    remotes.sort(key=lambda name: name != "origin")
    remote = next((url for name in remotes
                   if (url := query("config", "--get", f"remote.{name}.url", optional=True))), None)
    status = run(["git", "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z"],
                 cwd=repository, env=env, check=True).stdout
    return dict(root=root, branch=branch, commit=commit, remote=remote, status=status)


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
