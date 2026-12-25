"""Environment selector resolves shared dependency roots from linked worktrees."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTING = Path(__file__).resolve().parents[1]
ENV_SCRIPT = TESTING / "env.sh"


class EnvironmentSelectionTests(unittest.TestCase):
    def test_linked_worktree_reuses_main_checkout_virtualenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            main = base / "main"
            worktree = base / "worktree"
            script_src = ENV_SCRIPT.read_text(encoding="utf-8")
            (main / "agent/dev/testing").mkdir(parents=True)
            (main / "agent/dev/testing/env.sh").write_text(script_src, encoding="utf-8")
            git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
            git_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            subprocess.run(["git", "init", "-q", str(main)], check=True, env=git_env)
            subprocess.run(["git", "-C", str(main), "config", "user.name", "test"], check=True, env=git_env)
            subprocess.run(["git", "-C", str(main), "config", "user.email", "test@example.com"], check=True, env=git_env)
            (main / "seed").write_text("seed\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(main), "add", "seed"], check=True, env=git_env)
            subprocess.run(["git", "-C", str(main), "commit", "-qm", "seed"], check=True, env=git_env)
            subprocess.run(
                ["git", "-C", str(main), "worktree", "add", "-q", "--detach", str(worktree)],
                check=True,
                env=git_env,
            )
            (worktree / "agent/dev/testing").mkdir(parents=True)
            (worktree / "agent/dev/testing/env.sh").write_text(script_src, encoding="utf-8")
            (main / ".venv/bin").mkdir(parents=True)
            venv_python = main / ".venv/bin/python"
            real_python = Path(os.path.realpath(os.sys.executable))
            venv_python.write_text(
                "#!/bin/sh\n"
                f'if [ "$#" -eq 0 ]; then exec "{real_python}"; fi\n'
                f'if [ "$1" = "-" ]; then shift; exec "{real_python}" - "$@"; fi\n'
                f'exec "{real_python}" "$@"\n',
                encoding="utf-8",
            )
            venv_python.chmod(0o755)
            env = dict(git_env)
            for key in ("ROOT", "KNOWLEDGE_PYTHON", "TEST_PYTHON"):
                env.pop(key, None)
            result = subprocess.run(
                ["bash", str(worktree / "agent/dev/testing/env.sh"), "--python"],
                cwd=worktree,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(Path(result.stdout.strip()).resolve(), venv_python.resolve())


if __name__ == "__main__":
    unittest.main()
