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
