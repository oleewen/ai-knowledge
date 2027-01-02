"""将已核对的拆票草案套入共享模板。"""
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

import yaml

from .evidence_core.requirements import _requirements
from .acceptance import feature_status
from .evidence_core.stage import unique_fields
from . import business
from .tickets import SOURCE_HEADING, Snapshot, inspect_feature, source_line
from .workspace import resolve_feature

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
try:
    from modules.core.foundation.common import filesystem
finally:
    sys.path.pop(0)

MODULE = Path(__file__).resolve().parents[2]
FIELDS = {"id", "slug", "title", "type", "blocked_by", "outcome", "criteria", "verification", "snapshot"}


PENDING = ".publish-pending.json"


def check_pending(feature):
    """无 fcntl 时只查标记存在性，不跟随链接或推断批次范围。"""
    try:
        (feature / PENDING).lstat()
    except FileNotFoundError:
        return
    raise ValueError(f"{feature} 存在未核验发布批次（范围不明），暂停新派工，核查 {PENDING}")


def require_complete(feature, *, locked=False):
    """只读方检查未完成批次，认领方须在取得 Feature 写锁后再调用。"""
    if not locked:
        from . import ownership
        with ownership.locked(feature):
            return require_complete(feature, locked=True)
    scope = "范围不明"
    try:
        _, raw = filesystem.read_identity(feature, PENDING)
        files = json.loads(raw, object_pairs_hook=unique_fields)["files"]
        if isinstance(files, dict) and files:
            scope = "、".join(sorted(files))
    except FileNotFoundError:
        return
    except (filesystem.Conflict, ValueError, TypeError, KeyError, RecursionError):
        pass
    raise ValueError(f"{feature} 存在未核验发布批次（{scope}），暂停新派工，核查 {PENDING}")


def render(ticket):
    if not isinstance(ticket, dict):
        raise ValueError("每张工单须为 JSON 对象")
    extra = ticket.keys() - FIELDS
    if extra:
        raise ValueError(f"工单 {ticket.get('id')} 不支持字段 {', '.join(sorted(extra))}")
    key, slug = ticket["id"], ticket["slug"]
    if not re.fullmatch(r"[0-9]+", key) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise ValueError("需要数字编号和小写短名")
    template = (MODULE / "assets/ticket-template.md").read_text()
    _, front, body = template.split("---", 2)
    meta = yaml.safe_load(front)
    meta.update(id=key, type=ticket["type"], blocked_by=ticket["blocked_by"])
    criteria = ticket["criteria"]
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("缺少验收条件")
    for index, value in enumerate(criteria, 1):
        if not isinstance(value, str) or not value.strip() or value.splitlines() != [value]:
            raise ValueError(f"工单 {key} 验收条件第 {index} 项须为非空单行文本，请将多项分别填入 criteria 数组")
    values = [ticket["title"], ticket["outcome"], ticket["verification"]]
    if any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError("交付内容不能为空")
    _, outcome, acceptance, verification, evidence = body.split("\n## ")
    result = ticket["outcome"]
    if "behaviors" in ticket.get("snapshot", {}):
        result += "\n\n" + business.trailer(ticket["snapshot"], result)
    elif "snapshot" in ticket:
        result += f"\n\n{SOURCE_HEADING}\n\n" + source_line(ticket["snapshot"])
    sections = [(outcome, result),
                (acceptance, "\n".join("- [ ] " + c.strip() for c in criteria)),
                (verification, ticket["verification"])]
    content = "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n\n"
    content += f"# {key} {ticket['title']}\n"
    for part, value in sections:
        content += "\n## " + part.splitlines()[0] + "\n\n" + value + "\n"
    return f"{key}-{slug}.md", content + "\n## " + evidence


def status(feature, current):
    if resolve_feature(Path.cwd(), explicit=feature, root=feature.parent) != feature:
        raise ValueError("Feature 路径变化")
    graph = inspect_feature(feature, snapshot=current)
    result = feature_status(feature, graph, snapshot=current)
    if not result["ok"]:
        raise ValueError(json.dumps(result, ensure_ascii=False))
    return result


def snapshot(issues):
    if issues.is_symlink():
        raise ValueError("工单目录不能是符号链接")
    from . import ownership
    versions = ownership.graph_snapshot(issues.parent)
    for name in ("spec.md", "design.md"):
        path = issues.parent / name
        versions[path] = ownership.snapshot(path)
    return versions


def publish_new(directory, name, data, guard, on_link):
    """临时文件、排他链接和清理始终使用同一目录。链接成功后即进入待核实清单。"""
    from . import ownership
    temp = ".publish-" + secrets.token_hex(16)
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as out:
        try:
            if callable(data):
                data = data(os.fstat(fd))
            out.write(data)
            out.flush()
            os.fsync(fd)
            info = os.fstat(fd)
            version = info.st_ino, info.st_mtime_ns, ownership.digest(data)
            guard()
            os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory,
                    follow_symlinks=False)
            on_link()
            target = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not os.path.samestat(info, target):
                raise ValueError(f"发布文件被替换 {name}")
            return version
        finally:
            try:
                current = os.stat(temp, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if not os.path.samestat(current, os.fstat(fd)):
                    raise ValueError(f"临时文件被替换，保留现场 {temp}")
                os.unlink(temp, dir_fd=directory)


def check_scope(data, rows, current):
    if not isinstance(rows, list):
        raise ValueError("工单须为数组")
    if isinstance(data, list):
        if any("snapshot" in row for row in rows) or (current.feature / "design.md").exists():
            raise ValueError("有设计时须提供交付单元、快照及确认范围")
        return True
    if "batch_version" in data:
        if (data.keys() != {"batch_version", "tickets", "confirmed"}
                or type(data["batch_version"]) is not int or data["batch_version"] != 2):
            raise ValueError("业务批次字段或版本错误")
        if any(row["type"] != "task" or "behaviors" not in row.get("snapshot", {}) for row in rows):
            raise ValueError("业务批次仅允许带 v2 快照的实施票")
        return data["confirmed"] is not None
    if data.keys() != {"tickets", "units", "confirmed"} or not isinstance(data["units"], dict):
        raise ValueError("设计批次须列出工单、交付单元及确认范围")
    units, confirmed = data["units"], data["confirmed"]
    if (not isinstance(confirmed, list) or len(set(confirmed)) != len(confirmed)
            or not set(confirmed) <= units.keys()):
        raise ValueError("确认范围重复或越界")
    mapping = {}
    for row in rows:
        if row["type"] != "task":
            raise ValueError("设计单元须对应实施票")
        mapping[row["snapshot"]["unit"]] = [row["id"], row["blocked_by"]]
    if len(mapping) != len(rows) or mapping != units:
        raise ValueError("交付单元、票号或依赖与发布范围不符")
    return len(confirmed) == len(units)


def verify_batch(view, rows):
    seen, shared = set(), {}
    for ticket in view.tickets.values():
        source = ticket.snapshot
        if source is None or "behaviors" in source:
            continue
        unit = source["unit"]
        if unit in seen:
            raise ValueError(f"重复设计单元 {unit}")
        seen.add(unit)
        for key, value in source["shared"].items():
            identifier, version = key.split()
            if shared.setdefault(identifier, (version, value)) != (version, value):
                raise ValueError(f"共享约束冲突 {key}")
    for row in rows:
        ticket = view.get(view.resolve(row["id"]))
        deps = [ref.removeprefix(view.feature.name + "#") for ref in row["blocked_by"]]
        if ticket.snapshot != row.get("snapshot") or ticket.header["blocked_by"] != deps:
            raise ValueError("快照或依赖回读不符")


def publish_batch(feature, files, expected, rows):
    from . import ownership
    issues = feature / "issues"
    written = []
    pending = [name for name, _ in files]
    uncertain = []
    directory = None

    def guard():
        if directory is not None and not os.path.samestat(os.fstat(directory), issues.lstat()):
            raise ValueError("工单目录变化，停止发布")
        if feature.resolve() != feature or snapshot(issues) != expected:
            raise ValueError("工单外改，停止发布")

    def linked():
        uncertain.append(pending.pop(0))

    try:
        with ownership.locked(feature), ExitStack() as stack:
            require_complete(feature, locked=True)
            guard()
            issues.mkdir(exist_ok=True)
            directory = os.open(issues, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, directory)
            for name, content in files:
                guard()
                expected[issues / name] = publish_new(directory, name, content.encode(), guard, linked)
                guard()
                written.append(uncertain.pop())
            view = Snapshot(feature)
            result = status(feature, view)
            verify_batch(view, rows)
            guard()
            return result
    except (ValueError, OSError) as error:
        raise ValueError(f"{error}；已写 {written}；待核实 {uncertain}；未写 {pending}") from error


def approval_digest(current, files, target=None):
    graph, _ = _requirements(current, None, include_evidence=False)
    payload = [str(target or current.feature), graph, files]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def scoped_digest(feature, expected, current, files, data):
    from . import ownership
    digest = approval_digest(current, files, feature)
    if isinstance(data, dict):
        sources = [expected[feature / name] for name in ("spec.md", "design.md")]
        hashes = [version[-1] if version else None for version in sources]
        scope = data["confirmed"] if "batch_version" in data else sorted(data["confirmed"])
        digest = ownership.digest(json.dumps([digest, scope, hashes], sort_keys=True).encode())
    elif spec := expected[feature / "spec.md"]:
        digest = ownership.digest(json.dumps([digest, spec[-1]]).encode())
    return digest


def validate_batch(view, rows, confirmed):
    result = status(view.feature, view)
    if any(row["id"] in view.legacy_consumers for row in rows):
        raise ValueError("新票须使用当前共享约束版本")
    verify_batch(view, rows)
    if confirmed is not None:
        result["coverage"] = business.coverage(
            confirmed, view.tickets.values(), {row["id"] for row in rows}, view.legacy_consumers)
    return result


def arguments(parser):
    parser.add_argument("feature", type=Path)
    parser.add_argument("--approved", metavar="DIGEST")
    parser.add_argument("--authorized", action="store_true", help="已独立核实本次 v2 发布写权")


def command(args):
    try:
        return execute(args)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"草案字段错误 {exc}") from exc


def execute(args, *, authorize=None):
    if args.feature.is_symlink():
        raise ValueError("Feature 不能是符号链接")
    feature = args.feature.resolve()
    if feature.parent.name == "archive":
        raise ValueError("不能向归档目录发布")
    issues = feature / "issues"
    expected = snapshot(issues)
    current = Snapshot(feature)
    data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    rows = data["tickets"] if isinstance(data, dict) else data
    files = [render(t) for t in rows]
    if not files:
        raise ValueError("草案为空")
    publishable = check_scope(data, rows, current)
    business_batch = isinstance(data, dict) and "batch_version" in data
    if business_batch and args.approved is not None:
        if authorize is None:
            if not args.authorized:
                raise ValueError("须独立核实本次发布写权并传入 --authorized")
            authorize = publication_authority(current, expected)
        if data["confirmed"] is None:
            raise ValueError("业务范围尚未确认")
        try:
            return _publish_business(feature, expected, data, files, args.approved, authorize)
        except (filesystem.Conflict, filesystem.Unverified) as exc:
            raise ValueError(f"发布冲突，保留现场 {exc}") from exc
    if feature.exists() or args.approved is not None:
        require_complete(feature)
        status(feature, current)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp).resolve() / feature.name
        target = stage / "issues"
        target.mkdir(parents=True)
        for path in expected:
            if path.parent == issues:
                (target / path.name).write_bytes(path.read_bytes())
        for name, content in files:
            with (target / name).open("x") as output:
                output.write(content)
        confirmed = data["confirmed"] if business_batch else None
        design = feature / "design.md"
        if expected[design]:
            (stage / design.name).write_bytes(design.read_bytes())
        result = validate_batch(Snapshot(stage), rows, confirmed)
        report = {"coverage": result["coverage"]} if confirmed is not None else {}
    digest = scoped_digest(feature, expected, current, files, data)
    if snapshot(issues) != expected:
        raise ValueError("工单外改，请重新预览")
    if args.approved is None:
        return dict(ok=True, approval=digest, files=dict(files), written=False, publishable=publishable, **report)
    if not publishable:
        raise ValueError("交付单元尚未全部确认")
    if args.approved != digest:
        raise ValueError("批准摘要不匹配，请重新预览并确认")
    return dict(publish_batch(feature, files, expected, rows), approval=digest, written=True)


def publication_authority(current, expected):
    """固定本次授权对应的占用，在每个写入点重验。"""
    from . import ownership
    from .recovery.baseline import instance
    from .recovery.transfer import require_idle
    from .tickets import execution_records

    feature = current.feature
    lease = feature / ".sdd-owner"
    version = ownership.snapshot(lease)
    owner = ownership.read_record(lease, version)
    has_active = any(current.get(p).header["status"] in ("claimed", "implemented", "integrated")
                     for p in expected if p.parent == feature / "issues")
    if owner:
        writer = Path(owner["workspace"]) / ".sdd-writer"
        stamp = ownership.snapshot(writer)

    def authorize(target, _approved):
        require_idle(target)
        ownership.verify(lease, version)
        if not owner:
            return target == feature and not has_active
        token = os.environ.get("SDD_TOKEN", "")
        return (owner.get("mode") == "dispatch" and owner["feature"] == str(target)
                and bool(token) and secrets.compare_digest(owner["proof"], ownership.digest(token.encode()))
                and ownership.read_record(writer, stamp) == owner
                and instance(owner) not in execution_records(target))

    return authorize


def identity(path):
    info = path.lstat()
    return [info.st_dev, info.st_ino]


def _publish_business(feature, expected, data, files, approved, authorize):
    """持锁复核写权，按原批准清单排他新增或补发。"""
    from . import ownership
    issues = feature / "issues"
    rows = data["tickets"]
    hashes = {name: ownership.digest(body.encode()) for name, body in files}
    roots = identity(feature), identity(issues) if issues.exists() else None

    def read_marker():
        try:
            return filesystem.read_identity(feature, PENDING)
        except FileNotFoundError:
            return None, None

    version, saved = read_marker()

    def guard():
        if authorize(feature, approved) is not True:
            raise ValueError("未获发布写权")
        if (resolve_feature(Path.cwd(), explicit=feature, root=feature.parent) != feature
                or identity(feature) != roots[0]
                or (identity(issues) if issues.exists() else None) != roots[1]
                or snapshot(issues) != expected):
            raise ValueError("发布目录或原图变化，保留现场")
        if read_marker()[0] != version:
            raise ValueError("发布标记被替换，保留现场")

    with ownership.locked(feature), ExitStack() as stack:
        guard()
        present = {name for name in hashes if issues / name in expected}
        if present and not version and present != hashes.keys():
            raise ValueError("缺少发布标记，不能补发")
        for name in present:
            if expected[issues / name][-1] != hashes[name]:
                raise ValueError(f"已写文件变化 {name}")
        # 半批本身可能缺少前置，分别验证原图与完整候选图。
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve() / feature.name
            target = stage / "issues"
            target.mkdir(parents=True)
            for path in expected:
                if path.parent == issues and path.name not in present:
                    (target / path.name).write_bytes(path.read_bytes())
            design = feature / "design.md"
            if expected[design]:
                (stage / design.name).write_bytes(design.read_bytes())
            execution = feature / "execution.yaml"
            if expected[execution]:
                (stage / execution.name).write_bytes(execution.read_bytes())
            original = Snapshot(stage)
            status(stage, original)
            if approved != scoped_digest(feature, expected, original, files, data):
                raise ValueError("原批准摘要不匹配")
            for name, content in files:
                with (target / name).open("x") as out:
                    out.write(content)
            validate_batch(Snapshot(stage), rows, data["confirmed"])
        guard()
        if not version and present:
            result = validate_batch(Snapshot(feature), rows, data["confirmed"])
            guard()
            return dict(result, approval=approved, written=False)
        if not roots[1]:
            if version:
                raise ValueError("发布目录缺失")
            issues.mkdir()
            roots = roots[0], identity(issues)
        record = dict(version=1, feature=str(feature), directories=roots, approval=approved,
                      original={str(p.relative_to(feature)): v for p, v in expected.items()
                                if p.parent != issues or p.name not in present},
                      files=hashes, input=data)

        def encode(device, inode):
            return json.dumps(dict(record, marker=[device, inode]), sort_keys=True).encode()

        def prepare(info):
            return encode(info.st_dev, info.st_ino)

        root = os.open(feature, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, root)
        directory = os.open(issues, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, directory)

        def verify_directories():
            if (not os.path.samestat(os.fstat(root), feature.lstat())
                    or not os.path.samestat(os.fstat(directory), issues.lstat())):
                raise ValueError("发布目录被替换")

        verify_directories()
        guard()
        if version:
            if saved != encode(version.device, version.inode):
                raise ValueError("发布标记与原批准输入不符")
        else:
            created = publish_new(root, PENDING, prepare, guard, lambda: None)
            version, saved = read_marker()
            if version is None or version[1:] != created:
                raise ValueError("发布标记变化，保留现场")
        os.fsync(root)
        for name, body in files:
            if name not in present:
                guard()
                expected[issues / name] = publish_new(
                    directory, name, body.encode(), guard, lambda: None)
                os.fsync(directory)
        if len(present) == len(files):
            os.fsync(directory)
        guard()
        result = validate_batch(Snapshot(feature), rows, data["confirmed"])
        guard()
        verify_directories()
        os.unlink(PENDING, dir_fd=root)
        os.fsync(root)
        return dict(result, approval=approved, written=len(present) < len(files))
