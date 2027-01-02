"""Account-owned landing authority. Never discover grants from CLI, env or project.

The coordinator publishes a workspace-specific grant outside the checkout.
An absent grant leaves the legacy read-only preview available.
A grant attests the whole immutable claim-to-commit range, self-check, complete
writer roster and project-required check set. Withdraw it to revoke authority.
"""
import json
import os
import stat
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

from .dispatch import string_keys, unique_fields
from .recovery.baseline import git
from .workspace import snapshot, verify

GATE = "agent/dev/testing/regression.py"
PREFLIGHT = """
import sys
from contextlib import redirect_stdout
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from agent.dev.testing.regression import Gate
gate = Gate(Path.cwd())
method = "ticket_preflight" if hasattr(gate, "ticket_preflight") else "preflight"
print("Gate." + method, flush=True)
with redirect_stdout(sys.stderr):
    result = getattr(gate, method)(base=sys.argv[1])
    if result is False:
        raise ValueError("工程预检失败")
if method == "preflight":
    result = "full"
elif type(result) is not str or result not in ("affected", "full"):
    raise ValueError("工程预检未返回有效覆盖范围")
print(result)
"""


def project_checks(root, *trees):
    checks = ["diff-check"]
    if any(git(root, "--no-replace-objects", "ls-tree", tree, "--", GATE) for tree in trees):
        checks.append("preflight")
    return checks


def preflight(root, base, observed=None):
    # Only the host-approved tree and this fixed engineering entry may run.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SDD_", "GIT_", "PYTHON"))}
    proc = subprocess.run([sys.executable, "-I", "-B", "-c", PREFLIGHT, base],
                          cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True)
    lines = os.fsdecode(proc.stdout).splitlines()
    command = lines[0] if lines else "landing_host.preflight"
    if command not in ("Gate.ticket_preflight", "Gate.preflight", "landing_host.preflight"):
        raise ValueError("工程预检入口不符")
    if observed is not None:
        observed["command"] = command
    if proc.returncode:
        raise ValueError(f"{command}: {os.fsdecode(proc.stderr or proc.stdout)}")
    allowed = {"Gate.ticket_preflight": ("affected", "full"), "Gate.preflight": ("full",)}
    if len(lines) != 2 or lines[1] not in allowed.get(command, ()):
        raise ValueError(f"{command}: 工程预检未返回有效覆盖范围")
    if observed is not None:
        observed["coverage"] = lines[1]
    return True


def approval_path(main):
    try:
        import pwd
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (ImportError, KeyError) as error:
        raise ValueError("无法核实宿主账户") from error
    main = main.resolve(strict=True)
    key = sha256(os.fsencode(main)).hexdigest()
    path = home / ".sdd-host" / key / "landing.json"
    try:
        resolved = path.resolve()
    except RuntimeError as error:
        raise ValueError("宿主授权路径无效") from error
    if (not home.is_absolute() or home == home.parent or resolved != path
            or path.is_relative_to(main) or os.getuid() != os.geteuid()):
        raise ValueError("宿主授权路径无效")
    for directory in (home, path.parent.parent, path.parent):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            return None
        forbidden = 0o022 if directory == home else 0o077
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & forbidden:
            raise ValueError("宿主授权目录权限不可信")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise ValueError("宿主授权文件权限不可信")
    return path


def verify_grant(main, stamp):
    path = approval_path(main)
    if path is None:
        raise ValueError("宿主授权已撤回")
    verify(path, stamp)


def bind(issue, claim, main, target, data, ticket):
    approval = approval_path(main)
    if approval is None:
        return None
    stamp = snapshot(approval)
    if not stamp:
        return None
    verify_grant(main, stamp)
    grant = json.loads(approval.read_bytes(), object_pairs_hook=unique_fields)
    verify_grant(main, stamp)
    expected = dict(issue=issue, ticket=list(ticket), claim=claim["signature"], target=target,
                    **{k: data.get(k) for k in ("commit", "expected_head", "self_check")})
    cross = claim["branch"] != target
    extra = {"trial", "branch", "tree"} if cross else set()
    if (not isinstance(grant, dict) or grant.keys() != expected.keys() | {
            "source", "scope", "writers", "returned", "checks", "sync"} | extra
            or any(grant[k] != v for k, v in expected.items())
            or not isinstance(grant["sync"], dict)
            or not string_keys([grant["source"]])
            or not cross and (grant["source"] != str(main) or grant["sync"])
            or cross and not string_keys([grant["trial"], grant["branch"], grant["tree"]])
            or not string_keys([grant["scope"]])):
        raise ValueError("宿主未批准本次提交范围")
    writers, returned = grant["writers"], grant["returned"]
    if (not string_keys(writers) or not string_keys(returned) or claim["worker"] not in writers
            or len(set(writers)) != len(writers) or sorted(writers) != sorted(returned)):
        raise ValueError("协作者未全部交回")
    # Do not pass caller-supplied revisions to Git before the atomic SHA checks.
    if grant["checks"] not in (["diff-check"], ["diff-check", "preflight"]):
        raise ValueError("项目必检缺失或不受支持")
    if (GATE in git(main, "ls-tree", "HEAD", "--", GATE)
            and "preflight" not in grant["checks"]):
        raise ValueError("项目必检缺失或不受支持")
    if cross:
        for name in ("source", "trial"):
            path = Path(grant[name])
            if not path.is_absolute() or path.resolve() != path or not path.is_dir() or approval.is_relative_to(path):
                raise ValueError("未核实隔离工作区")
    if git(main, "for-each-ref", "--format=%(refname)", "refs/replace/"):
        raise ValueError("无法核实替换后的提交归属")
    return Authority(grant, stamp, main)


class Authority:
    def __init__(self, grant, stamp, main):
        self.main = main
        self.grant = grant
        self.stamp = stamp

    def validate(self):
        verify_grant(self.main, self.stamp)

    def cross(self):
        self.validate()
        if "trial" in self.grant:
            return dict(review=self.review, **{k: self.grant[k] for k in
                        ("source", "trial", "branch", "target", "sync")})

    def review(self, landing):
        self.validate()
        grant = self.grant
        root = Path(landing["workspace"])
        start, end = landing["base"], landing["head"]
        expected = self.main
        if "trial" in grant:
            start = grant["expected_head"]
            if landing["phase"] == "trial":
                expected = Path(grant["trial"])
            if (landing["expected"] != start or landing["source"] != grant["commit"]
                    or git(root, "--no-replace-objects", "rev-parse", end + "^{tree}") != grant["tree"]):
                raise ValueError("试合并净差异未经批准")
        elif end != grant["commit"]:
            raise ValueError("串行提交未经批准")
        if landing["claim"] != grant["claim"] or root != expected:
            raise ValueError("落地与宿主授权不符")

        if project_checks(root, start, end) != grant["checks"]:
            raise ValueError("项目必检与落地版本不符")

        def run():
            self.validate()
            git(root, "--no-replace-objects", "diff", "--no-ext-diff", "--no-textconv",
                "--check", start, end, "--")
            return True

        check = dict(command="diff-check", inputs=f"{start}..{end}", coverage="git diff --check",
                     dependencies=git(root, "--version"), environment=str(root), run=run)
        checks = [check]
        if "preflight" in grant["checks"]:
            path = root / GATE
            if path.resolve() != path or not path.is_file():
                raise ValueError("工程预检入口不可用")

            observed = {}

            def run_gate():
                self.validate()
                if (git(root, "rev-parse", "HEAD") != end
                        or git(root, "status", "--porcelain", "-z", "--ignored", "--untracked-files=all")
                        not in ("", "?? .sdd-writer\0", "!! .sdd-writer\0")):
                    raise ValueError("工程预检候选变化")
                return preflight(root, start, observed)

            checks.append(dict(check, command="landing_host.preflight", coverage="project", observed=observed,
                               dependencies=snapshot(path)[2], run=run_gate))
        return dict(claim=landing["claim"], commits=landing["commits"], diff=landing["diff"],
                    trace=landing.get("trace"), scope=grant["scope"],
                    handback=json.dumps(grant["returned"]), checks=checks,
                    authority=self.stamp[2])
