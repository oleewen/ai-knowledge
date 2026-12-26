"""Application registration. Observed tips are never verification baselines."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    command = ["git", "--no-optional-locks", "-C", str(repo), *args]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{repo}: {result.stderr or args}")
    return result.stdout.strip()


def require_text(record, *keys):
    for key in keys:
        if not isinstance(record[key], str) or not record[key].strip():
            raise ValueError(f"缺少 {key}")


def validate_identity(plan):
    require_text(plan, "app", "boundary", "deployment")
    if not isinstance(plan["services"], list) or not plan["services"]:
        raise ValueError("至少需要一个 MS")
    ids = set()
    for service in plan["services"]:
        require_text(service, "id", "duty", "evidence")
        if "bc" in service:
            require_text(service, "bc")
            if not re.fullmatch(r"BC-[A-Za-z0-9][A-Za-z0-9_-]*", service["bc"]):
                raise ValueError("业务服务需唯一 BC")
            if "technical_exemption" in service:
                raise ValueError("业务服务不能同时豁免")
        if "technical_exemption" in service:
            require_text(service, "technical_exemption")
        identity = service["id"]
        if not re.fullmatch(re.escape(plan["app"]) + r"/MS-[A-Za-z0-9][A-Za-z0-9_-]*", identity):
            raise ValueError("MS 归属错误")
        if identity in ids:
            raise ValueError("重复 MS")
        ids.add(identity)


def observe(root, plan, *, require_scope=True):
    validate_identity(plan)
    sources = []
    for source in plan["sources"]:
        require_text(source, "repo", "branch", "scope")
        repo = (root / source["repo"]).resolve()
        if Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo:
            raise ValueError("需要 Git 仓根")
        ref = "refs/heads/" + source["branch"]
        git(repo, "check-ref-format", ref)
        tip = git(repo, "rev-parse", "--verify", ref + "^{commit}")
        scope = Path(source["scope"])
        if scope.is_absolute() or ".." in scope.parts or (repo / scope).resolve() != repo / scope:
            raise ValueError("范围越界")
        if require_scope:
            git(repo, "cat-file", "-e", tip + ":" + ("" if scope == Path(".") else str(scope)))
        sources.append(dict(source, root=str(repo), commit=tip))
    if not sources or sources[0]["root"] != str(root):
        raise ValueError("第一项必须定位主仓")
    ranges = []
    for source in sources:
        reserve(ranges, Path(source["root"]) / source["scope"])
    return dict(context=plan, sources=sources, upstream="待核对")


def reserve(ranges, path):
    for other in ranges:
        if path == other or path in other.parents or other in path.parents:
            raise ValueError(f"范围重叠 {path} / {other}")
    ranges.append(path)


def registration(root, app):
    if not re.fullmatch(r"APP-[A-Za-z0-9][A-Za-z0-9_-]*", app):
        raise ValueError("非法 APP")
    target = root / ".application-knowledge" / (app + ".json")
    if target.parent.is_symlink() or target.is_symlink():
        raise ValueError("登记不可使用软链")
    return target


def inspect(root, app, *, require_scope=True):
    plan = json.loads(registration(root, app).read_bytes())
    if plan["app"] != app:
        raise ValueError("登记与 APP 不符")
    return observe(root, plan, require_scope=require_scope)


def initialize(root, path, apply=None):
    import fcntl
    lock = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _initialize(root, path, apply)
    finally:
        os.close(lock)


def snapshot(path):
    stamp = path.stat().st_mtime_ns
    raw = path.read_bytes()
    if path.stat().st_mtime_ns != stamp:
        raise ValueError(f"读取期间发生变化 {path}")
    return raw, dict(mtime_ns=str(stamp), sha256=digest(raw))


def _initialize(root, path, apply):
    raw, source_state = snapshot(path)
    plan = json.loads(raw)
    report = observe(root, plan)
    target = registration(root, plan["app"])
    directory = target.parent
    occupied = [Path(s["root"]) / s["scope"] for s in report["sources"]]
    for existing in directory.glob("*.json"):
        if existing == target:
            continue
        other = json.loads(registration(root, existing.stem).read_bytes())
        if other["app"] != existing.stem:
            raise ValueError("登记与 APP 不符")
        for source in other["sources"]:
            reserve(occupied, (root / source["repo"] / source["scope"]).resolve())
    report.update(plan_snapshot=source_state, target_snapshot=None, target=str(target))
    if target.exists():
        original, report["target_snapshot"] = snapshot(target)
        if json.loads(original) != plan:
            raise ValueError("已有不同登记")
    report["token"] = digest(json.dumps(report, sort_keys=True).encode())
    if apply is None:
        return report
    if apply != report["token"]:
        raise ValueError("预览已变化")
    if report["target_snapshot"]:
        return report
    directory.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory) as pending:
        pending.write(json.dumps(plan, ensure_ascii=False, indent=2).encode() + b"\n")
        pending.flush()
        expected = snapshot(Path(pending.name))[1]
        if snapshot(path)[1] != source_state or observe(root, plan)["sources"] != report["sources"]:
            raise ValueError("来源已变化")
        os.link(pending.name, target)
        if snapshot(target)[1] != expected:
            raise ValueError("写后快照不符")
    return report


CHILD = r"(?:AS|API)-[A-Za-z0-9_-]+"
OWNER = r"APP-[A-Za-z0-9_-]+/MS-[A-Za-z0-9_-]+"


def inventory(docs, blind):
    files = {}
    excluded = {".git", ".application-knowledge", ".worktrees"}
    for base, dirs, names in os.walk(docs, onerror=lambda error: blind.append(str(error))):
        folder = Path(base)
        dirs[:] = sorted(set(dirs) - excluded)
        for name in dirs + sorted(names):
            path = folder / name
            relative = str(path.relative_to(docs))
            if path.is_symlink():
                blind.append(relative)
                continue
            if path.suffix not in {".md", ".json", ".jsonl", ".yaml", ".yml"} or not path.is_file():
                continue
            try:
                raw = path.read_bytes()
                files[relative] = raw.decode(), digest(raw)
            except (OSError, UnicodeError):
                blind.append(relative)
    return files


def impact(files, owner):
    children = set()
    ambiguous = []
    for path, (text, _) in files.items():
        children.update(re.findall(rf"(?<![\w-]){owner}/{CHILD}", text))
        legacy = re.search(rf"""(?m)^\s*id:\s*['"]?({CHILD})['"]?\s*$""", text)
        if legacy:
            relations = re.findall(r"(?m)^[ \t]*-?[ \t]*implements_to:([^\n]*)", text)
            hosts = [host for line in relations for host in
                     re.findall(rf"(?<![\w/-])({OWNER})(?![\w/-])", re.sub(r"\]\([^)]*\)", "]", line))]
            if hosts == [owner]:
                children.add(owner + "/" + legacy[1])
            elif len(hosts) != 1:
                ambiguous.append(path)
    names = {owner, owner.split("/")[-1], *(c.split("/")[-1] for c in children)}
    pattern = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, names)) + r")(?![\w-])")
    refs = {path: sha for path, (text, sha) in files.items() if pattern.search(text)}
    return dict(children=sorted(children), references=refs, unresolved=ambiguous)


def recovery(repo):
    head = git(repo, "rev-parse", "--verify", "HEAD^{commit}")
    return dict(root=str(repo), head=head, clean=not git(repo, "status", "--porcelain"))


def federate(root, app, docs, review_path):
    """Compare a system owner's reviewed export. Never performs a migration."""
    report = inspect(root, app)
    local = report["context"]
    docs = (root / docs).resolve()
    if not docs.is_relative_to(root) or not docs.is_dir():
        raise ValueError("文档范围越界或不可读")
    raw, report["review_snapshot"] = snapshot(review_path)
    review = json.loads(raw)
    blockers = []
    blind = []
    repos = list(dict.fromkeys(s["root"] for s in report["sources"]))
    if not isinstance(review.get("enterprise"), str) or not review["enterprise"].strip():
        blockers.append("企业前提待核实")
    parent = None
    if not isinstance(review["systems"], list) or len(review["systems"]) != 1:
        blockers.append("需要唯一系统父库")
    else:
        parent = (root / review["systems"][0]).resolve()
        if str(parent) in repos or not parent.is_dir():
            blockers.append("系统父库不可用")
        else:
            repos.append(str(parent))
    versions = []
    for repo in repos:
        try:
            if Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != Path(repo):
                raise ValueError("非仓根")
            versions.append(recovery(repo))
        except ValueError:
            blockers.append(f"无法核实回退提交 {repo}")
    registered = registration(root, app)
    if not git(root, "ls-files", "--", str(registered.relative_to(root))):
        blockers.append("预登记未纳入版本管理")
    if any(not r["clean"] for r in versions):
        blockers.append("工作树存在未提交内容，回退待核实")
    files = inventory(docs, blind)
    links = files.get("knowledge-links.yaml", ("", None))
    report["rollback"] = dict(repositories=versions, registration=links[0], sha256=links[1])
    if links[0]:
        try:
            import yaml
        except ImportError as error:
            raise ValueError("读取 knowledge-links.yaml 需要 PyYAML") from error
        try:
            entries = yaml.safe_load(links[0]) or {}
            parents = [item for item in entries["links"] if item["type"] == "parent"]
            if len(parents) > 1 or (parents and (
                    not parents[0].get("path") or
                    (docs / os.path.expandvars(parents[0]["path"])).resolve() != parent)):
                blockers.append("现有父库登记冲突")
        except (yaml.YAMLError, KeyError, TypeError):
            blockers.append("登记不可解析")
    if blind:
        blockers.append("文档扫描不完整")
    blind.extend(["未扫描外部消费者、二进制索引和未声明仓", "企业依据与 AC 承接须独立核实"])
    apps = review["applications"]
    same = [a for a in apps if a["app"] == app]
    matched = [a for a in apps if all(a[k] == local[k] for k in ("boundary", "deployment"))]
    if len(same) != 1 or matched != same:
        blockers.append("APP 身份、工程或部署边界不一致")
    report["application_mapping"] = dict(old=app, candidates=[a["app"] for a in matched])
    rows = []
    for service in local["services"]:
        owner = service["id"]
        candidates = [s["id"] for a in matched for s in a["services"]
                      if s["duty"] == service["duty"]]
        row = impact(files, owner)
        exact = [s for a in apps for s in a["services"] if s["id"] == owner]
        reasons = []
        if len(exact) != 1 or candidates != [owner] or not same or exact[0] not in same[0]["services"]:
            reasons.append("同名异责、同责异名或身份不唯一")
        elif service.get("bc") != exact[0].get("bc"):
            reasons.append("BC 归属不一致")
        elif not service.get("bc") and not (
                service.get("technical_exemption") and
                service["technical_exemption"] == exact[0].get("technical_exemption")):
            reasons.append("BC 或技术豁免依据待核实")
        if row["unresolved"]:
            reasons.append("旧身份宿主不明确")
        status = "blocked" if reasons else ("candidate" if blockers else "reuse")
        row.update(old=owner, candidates=candidates, status=status, reasons=reasons)
        rows.append(row)
    report.update(mappings=rows, blockers=blockers, blind_spots=blind,
                  blocked=bool(blockers) or any(row["reasons"] for row in rows))
    return report
