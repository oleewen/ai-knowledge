"""B27 explicit offline rehearsal. Run from the repository with PYTHONPATH=agent:agent/dev/integration.

python -B agent/dev/integration/fixtures/distribution_01/rehearse.py
Requires the local c548dc7f Git object, PyYAML and Bash 5. No target argument.
The printed temporary directory retains both trees, the approved plan and journal.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from replay import BASE, BASH, Fixture, ROOT, snapshot

from dev.tooling.offline_distribution import Rehearsal
from modules.platform.distribution.installation import managed


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def audit(home, expected, config):
    # Read raw disk evidence independently of managed.read and the planner.
    record = json.loads((home / managed.STATE).read_bytes())
    raw = (home / managed.LOCK).read_bytes()
    check(record["schema"] == 2 and record["lock_sha256"] == sha256(raw).hexdigest(), "lock")
    check(record["lock"] == json.loads(raw), "records")
    check({r["name"] for r in record["lock"]["roots"]} == expected, "roots")
    check((home / managed.CONFIG).read_bytes() == config, "config")
    for prefix, files in record["files"].items():
        for name, info in files.items():
            path = home / prefix / name
            check(not path.is_symlink() and sha256(path.read_bytes()).hexdigest() == info["sha256"], path)
            check(path.stat().st_mode & 0o777 == info["mode"], path)
    for name, target in record["links"].items():
        check(os.readlink(home / name) == target and (home / name).exists(), name)


def run(fixture, packages):
    book = Rehearsal(fixture.tmp)
    fixture.env["HOME"] = str(book.home)
    shell = "skills/agent-install/scripts/agent-install.sh"
    args = [BASH, fixture.agent / shell, "--meta", fixture.repo, "--scope=s",
            "--agents=codex", "--workspace", book.home / "ws"]
    if packages:
        args.extend(["--packages", ",".join(packages)])
    fixture.run(args)
    before = snapshot(book.home)
    config = (book.home / managed.CONFIG).read_bytes()
    baseline = json.loads(Path(__file__).with_name("baseline.json").read_bytes())
    defaults = set(baseline["inventory"]["default"]["requested"])
    check(set(before["roots"]) == (set(packages) or defaults), "legacy roots")
    expected = set(packages) or (defaults - {"agent-repair"}) | {
        "core/engineering/contracts", "core/writing", "core/foundation/scripts/lib"}
    if not packages:
        route = book.home / managed.ROUTING
        original = route.read_bytes()
        route.write_bytes(b"external")
        try:
            book.prepare(ROOT, archive=fixture.agent, defaults=defaults)
        except ValueError as error:
            check("routing.md" in str(error) and not book.new.exists(), error)
            check(route.read_bytes() == b"external", "external routing overwritten")
        else:
            raise RuntimeError("accepted external routing")
        route.write_bytes(original)
    approval = book.prepare(ROOT, archive=fixture.agent, defaults=defaults if not packages else None)
    if packages:
        def reject(home):
            audit(home, expected, config)
            raise InterruptedError("injected acceptance failure")

        try:
            book.switch(approval, verify=reject)
        except InterruptedError as error:
            check(str(error) == "injected acceptance failure", error)
        else:
            raise RuntimeError("failure was ignored")
        check(book.home == book.old and snapshot(book.home) == before, "automatic rollback")
    book.switch(approval, verify=lambda home: audit(home, expected, config))
    check(managed.read(book.home) == managed.read(book.root / "replay"), "reinstall")
    for tree in (book.home, book.root / "replay"):
        route = tree / managed.ROUTING
        if packages:
            check(not os.path.lexists(route), "unexpected explicit routing")
        else:
            check(route.read_bytes() == (ROOT / "agent/skills/routing.md").read_bytes(), route)
    book.restore()
    check(snapshot(book.home) == before, "restore")
    fixture.run([BASH, book.home / ".agents" / shell, "--help"])
    check(snapshot(book.home) == before, "old tool")
    print(book.root, len(before["roots"]), "->", len(expected), approval, flush=True)


if __name__ == "__main__":
    tmp = Path(tempfile.mkdtemp(prefix="distribution-15-")).resolve()
    print(BASE, tmp, flush=True)
    fx = Fixture(tmp)
    run(fx, ("agent-install", "sdd"))
    run(fx, ())
