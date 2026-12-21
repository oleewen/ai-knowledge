"""Private evidence and process boundary shared by both evaluation modes."""
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


EXECUTION_ERRORS = frozenset({"timeout", "executor unavailable", "executor failed",
                              "missing output", "unparsed output"})


def execution_error(error):
    """执行器实际故障与未取得运行条件分开。"""
    if not error or not any(error.startswith(prefix) for prefix in EXECUTION_ERRORS):
        return None
    return error


def batch(parser, args):
    os.umask(0o077)
    run_id = uuid.uuid4().hex
    root = args.results_dir or Path(tempfile.gettempdir()) / ('evaluation-' + run_id)
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    except OSError:
        parser.error("results-dir must be new and writable")
    return root.resolve(), run_id


def invoke(work, role, prompt, timeout, model, adapter, sandbox="read-only"):
    work.mkdir(mode=0o700, exist_ok=True)
    home = work / (role + '-home')
    home.mkdir(mode=0o700)
    env = {"PATH": os.environ["PATH"], "HOME": str(home),
           "CODEX_HOME": str(home / ".codex"), "TMPDIR": str(home)}
    output = work / (role + '-output.txt')
    if adapter:
        cmd = [str(adapter.resolve()), role]
    elif os.getenv("CODEX_API_KEY"):
        env["CODEX_API_KEY"] = os.environ["CODEX_API_KEY"]
        cmd = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
               "--skip-git-repo-check", "--sandbox", sandbox, "--cd", str(work),
               "--model", model, "--color", "never", "--json", "--output-last-message", str(output)]
    else:
        return "CODEX_API_KEY missing"
    try:
        proc = subprocess.run(cmd, cwd=work, env=env, input=prompt, text=True,
                              capture_output=True, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "executor unavailable"
    (work / (role + "-events.jsonl")).write_text(proc.stdout)
    (work / (role + "-events-stderr.log")).write_text(proc.stderr)
    if proc.returncode:
        return "executor failed"
    if adapter:
        output.write_text(proc.stdout)
    return "" if output.is_file() else f"{role}: missing output"


def publish(parser, args, root, text):
    (root / 'report.json').write_text(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        try:
            with args.out.open('x') as stream:
                stream.write(text)
        except FileExistsError:
            parser.error("out already exists")
