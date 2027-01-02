"""Task-local delivery history. Match records against caller-verified inputs."""
from contextlib import ExitStack
import hashlib
import json
import os
import subprocess
from pathlib import Path
import re
import sys
from uuid import uuid4

import yaml

from ..workspace import in_consensus
from .requirements import TicketLoader
from . import store


NAME = r"[\w-]{1,80}"
FIELDS = {"stage", "version", "dependencies", "result", "basis", "body"}


def register(commands):
    for action in ("evidence-read", "evidence-append", "evidence-cleanup"):
        sub = commands.add_parser(action)
        sub.add_argument("--workspace", required=True)
        target = sub.add_mutually_exclusive_group(required=True)
        target.add_argument("--task")
        if action == "evidence-append":
            target.add_argument("--new")
            sub.add_argument("--dry-run", action="store_true")
        elif action == "evidence-read":
            sub.add_argument("--current", action="store_true")
        sub.set_defaults(handler=execute, action=action)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def validate(data, *, current=False):
    def valid(value):
        return isinstance(value, str) and bool(value.strip())

    fields = {"stage", "version", "dependencies"} if current else FIELDS
    if (not isinstance(data, dict) or set(data) != fields
            or data["stage"] not in ("impact", "delivery")
            or not valid(data["version"])
            or not isinstance(data["dependencies"], dict)
            or not all(valid(k) and valid(v) for k, v in data["dependencies"].items())):
        raise ValueError("invalid evidence inputs")
    if current:
        return
    if (not valid(data["result"]) or not valid(data["body"])
            or not isinstance(data["basis"], list) or not data["basis"]
            or not all(map(valid, data["basis"]))):
        raise ValueError("invalid evidence fields")


def input_digest(data):
    inputs = {key: data[key] for key in ("stage", "version", "dependencies")}
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).digest()


def read_records(folder):
    with store.directory(folder.parent) as parent, store.directory(folder.name, parent) as fd:
        state = store.state(parent, folder, fd)
        if state.retry:
            raise ValueError(f"清理未完成: {folder}")
        receipts = state.receipts
        count = len(os.listdir(fd))
        gap = state.gap or None
        # A prepared rename may already be visible. Verify its full vector.
        if gap and not (state.writing or state.creating):
            if count == len(receipts) - 1:
                receipts.pop()
            else:
                gap = None
        if count != len(receipts):
            raise ValueError(f"unexpected evidence files: {folder}")
        records = []
        for sequence, receipt in enumerate(receipts, 1):
            path = folder / f"{sequence:08d}.md"
            content = store.verified(fd, path, receipt)
            records.append(parse_record(content, folder.name, sequence))
        return records, gap


def compliant(root, name):
    parts = Path(name).parts
    if len(parts) != 4 or parts[:2] != (".sdd", "evidence"):
        return False
    task, filename = parts[2:]
    if (not re.fullmatch(NAME + "-[0-9a-f]{32}", task)
            or not re.fullmatch(r"[0-9]{8}\.md", filename) or filename.startswith("00000000")):
        return False
    path = root / name
    try:
        if (any((root.joinpath(*parts[:n])).is_symlink() for n in range(1, 5))
                or not path.is_file() or path.stat().st_nlink != 1):
            return False
        with store.directory(path.parent.parent) as parent, store.directory(task, parent) as fd:
            receipts = store.state(parent, path.parent, fd).receipts
            sequence = int(path.stem)
            if sequence > len(receipts):
                return False
            parse_record(store.verified(fd, path, receipts[sequence-1]), task, sequence)
        return True
    except (OSError, ValueError, RecursionError):
        return False


def parse_record(content, task, sequence):
    if not content.startswith("---\n"):
        raise ValueError("missing frontmatter")
    header, body = content[4:].split("\n---\n", 1)
    try:
        record = yaml.load(header, Loader=TicketLoader)
    except yaml.YAMLError as exc:
        raise ValueError("invalid frontmatter") from exc
    if (not isinstance(record, dict) or record.get("task") != task
            or type(record.get("sequence")) is not int or record["sequence"] != sequence
            or "body" in record):
        raise ValueError("invalid task or sequence")
    record["body"] = body.removesuffix("\n")
    validate({k: v for k, v in record.items() if k not in ("task", "sequence")})
    return record


def execute(args):
    root = Path(args.workspace).resolve(strict=True)
    if in_consensus(root):
        raise ValueError("共识目录不能用作任务证据工作区")
    task = args.task
    if task is None:
        if not re.fullmatch(NAME, args.new):
            raise ValueError("invalid task name")
        task = f"{args.new}-{uuid4().hex}"
    elif not re.fullmatch(NAME + "-[0-9a-f]{32}", task):
        raise ValueError("invalid task id")
    folder = root / ".sdd" / "evidence" / task
    if args.action != "evidence-read" and Path.cwd() != root:
        raise ValueError("write from the original coordinator workspace")
    for directory in (root / ".sdd", folder.parent, folder):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"unsafe evidence directory: {directory}")
    if args.action == "evidence-read" or getattr(args, "dry_run", False):
        return process(args, folder)
    from ..ownership import locked
    if args.action == "evidence-append" and not args.task:
        folder.parent.mkdir(parents=True, exist_ok=True)
    with locked(folder.parent):
        if args.action == "evidence-cleanup":
            return cleanup(folder)
        return process(args, folder)


def process(args, folder, *, data=None):
    task = folder.name
    records, gap = read_records(folder) if args.task else ([], None)
    if args.action == "evidence-read":
        response = dict(ok=True, task=task, records=records)
        if gap:
            response["incomplete"] = True
        if args.current:
            inputs = json.load(sys.stdin, object_pairs_hook=unique_fields)
            validate(inputs, current=True)
            response["latest"] = None if gap else next(
                (record for record in reversed(records)
                 if all(record[key] == value for key, value in inputs.items())), None)
        return response

    if data is None:
        data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    validate(data)
    if gap and gap != input_digest(data):
        raise ValueError("请先核实并补录中断的阶段输入")
    if not args.dry_run and data["stage"] == "delivery" and data["result"] == "completed":
        from ..closeout import complete
        return complete(args, folder, data, records, gap)
    return append(args, folder, data, records, gap)


def append(args, folder, data, records, gap):
    task = folder.name
    sequence = len(records) + 1
    body = data.pop("body")
    header = yaml.safe_dump(dict(task=task, sequence=sequence, **data), allow_unicode=True)
    path = folder / f"{sequence:08d}.md"
    if not args.dry_run:
        try:
            if not args.task:
                folder.mkdir(parents=True)
            content = f"---\n{header}---\n{body}\n".encode()
            with (store.directory(folder.parent) as parent,
                  store.directory(task, parent) as fd):
                prior = store.state(parent, folder, fd) if args.task else None
                prefix = prior.vector[:32 * sequence] if prior else store.identity(folder, os.fstat(fd))
                temp = ".pending-" + hashlib.sha256(task.encode()).hexdigest()
                if prior and prior.nonce:
                    temp = ".pending-" + prior.nonce.hex()
                if gap and not prior.creating and temp in os.listdir(parent):
                    if prior.writing:
                        store.retire_partial(parent, temp, path, prior.writing, content)
                    else:
                        store.verified(parent, path, prior.receipts[-1], source=temp, remove=True)
                # Reserve the gap before creation. Never reuse a name whose
                # file identity was not recorded before an interruption.
                nonce = os.urandom(32)
                digest = input_digest(data)
                store.attribute(parent, task, prefix + nonce + digest + b"+")
                temp = ".pending-" + nonce.hex()
                opened = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
                try:
                    written = 0
                    try:
                        intent = store.identity(path, os.fstat(opened)) + hashlib.sha256(content).digest()
                        store.attribute(parent, task, prefix + nonce + intent + digest + b"w")
                        written = os.write(opened, content)
                        if written != len(content):
                            raise OSError("short evidence write")
                        receipt = store.fingerprint(path, os.fstat(opened), content)
                        vector = prefix + receipt
                        store.attribute(parent, task, vector + nonce + digest + b"p")
                        os.fsync(opened)
                        store.move_exclusive(parent, fd, temp, path.name, opened=opened)
                    except (OSError, ValueError):
                        # Bind cleanup to the still-open file and bytes we wrote.
                        partial = store.fingerprint(path, os.fstat(opened), content[:written])
                        store.verified(parent, path, partial, source=temp, remove=True)
                        raise
                finally:
                    os.close(opened)
                store.verified(fd, path, receipt)
                store.attribute(parent, task, vector)
        except OSError as exc:
            raise ValueError(
                f"暂停后续操作，报告已生效项和记录缺口。核实现场并复读 {task}，"
                f"仅补录缺项，禁止重放。{path}: {exc}") from exc
    return dict(ok=True, task=task, sequence=sequence, path=str(path),
                written=not args.dry_run)


def cleanup(folder):
    pending = []
    delivered = False
    try:
        with (store.directory(".sdd") as base, store.directory("evidence", base) as parent,
              ExitStack() as stack):
            try:
                fd = stack.enter_context(store.directory(folder.name, parent))
            except FileNotFoundError:
                # Only the final removal marker authorizes an absent task.
                state = store.state(parent, folder, None)
                delivered = True
                store.retire_directory(parent, folder, state, remaining=pending)
                store.attribute(parent, folder.name, b"")
                return dict(ok=True, task=folder.name, delivered=True, remaining=[], preserved=[])
            state = store.state(parent, folder, fd)
            if state.writing or state.creating:
                raise ValueError(f"记录未完成: {folder}")
            retry = state.retry
            delivered = retry
            receipts = state.receipts
            names = set(os.listdir(fd))
            paths = [folder / f"{i:08d}.md" for i in range(1, len(receipts) + 1)]
            isolated = [name for name in names if name.startswith(".cleanup-")]
            if isolated and (not retry or len(isolated) != 1
                             or not re.fullmatch(r"\.cleanup-[a-f0-9]{32}", isolated[0])):
                raise ValueError(f"未知隔离现场: {folder}")
            if any((root / ".git").exists() for root in (Path.cwd(), *Path.cwd().parents)):
                tracked = subprocess.check_output(
                    ["git", "ls-files", "-z", "--", str(folder)],
                    env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
                if tracked:
                    raise ValueError("tracked evidence")
            if isolated:
                pending = [folder / isolated[0]]
                store.recover(fd, folder, isolated[0], paths, receipts)
                names = set(os.listdir(fd))
                if any(name.startswith(".cleanup-") for name in names):
                    raise ValueError(f"检查隔离残留: {folder}")
            pending = [path for path in paths if path.name in names]
            unknown = names - {path.name for path in paths}
            if any(re.fullmatch(r"[0-9]{8}\.md", name) for name in unknown):
                raise ValueError(f"unexpected sequence: {folder}")
            # A partial run removes a prefix. Never infer success from a gap.
            first = len(paths) - len(pending)
            if (first and not retry) or pending != paths[first:]:
                raise ValueError(f"missing evidence: {folder}")
            for i, path in enumerate(pending, first):
                content = store.verified(fd, path, receipts[i])
                last = parse_record(content, folder.name, i + 1)
            if pending and (last["stage"] != "delivery" or last["result"] != "completed"):
                raise ValueError("delivery incomplete")
            delivered = True
            if not retry:
                # Keep the original receipts until directory removal also succeeds.
                store.attribute(parent, folder.name, state.vector + b"!")
            while pending:
                i = len(receipts) - len(pending)
                store.discard(fd, pending, receipts[i])
            current = os.stat(folder.name, dir_fd=parent, follow_symlinks=False)
            if not os.path.samestat(os.fstat(fd), current):
                raise ValueError(f"任务目录被替换: {folder}")
            if any(name.startswith(".cleanup-") for name in os.listdir(fd)):
                raise ValueError(f"检查隔离残留: {folder}")
            if not unknown:
                binding = store.identity(folder, os.fstat(parent))
                store.attribute(parent, folder.name, state.vector + binding + b"-")
                store.retire_directory(parent, folder, state, fd, remaining=pending)
            store.attribute(parent, folder.name, b"")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        return dict(ok=False, task=folder.name, delivered=delivered,
                    remaining=list(map(str, pending or [folder])),
                    errors=[dict(code="cleanup", message=f"{folder}: {exc}")])
    return dict(ok=True, task=folder.name, delivered=True, remaining=[],
                preserved=[str(folder / name) for name in sorted(unknown)])
