"""SDD topic journal and pinned decision references."""
import re

from .workspace import digest


def _references(expression):
    refs = {}
    for part in expression.removesuffix("（未标后缀均为 r1）").split("、"):
        match = re.fullmatch(r"D([1-9]\d*)(?:@r([1-9]\d*)|～D([1-9]\d*))?", part.strip())
        if not match:
            raise ValueError(f"无效引用 {part}")
        start, revision, end = match.groups()
        last = int(end or start)
        if last < int(start):
            raise ValueError(part)
        for number in range(int(start), last + 1):
            if number in refs:
                raise ValueError(f"重复引用 D{number}")
            refs[number] = int(revision or 1)
    return refs


def _rows(text):
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            yield [cell.strip() for cell in re.split(r"(?<!\\)\|", line[1:-1])]


def trace(text, expression):
    """Return the pinned digest and IDs whose current revision differs."""
    pinned, changed, _ = _trace(text, expression)
    return pinned, changed


def _trace(text, expression):
    refs = _references(expression)
    metadata = {}
    records = {number: {} for number in refs}
    current = {}
    formats = {}
    for cells in _rows(text):
        match = re.fullmatch(r"D(\d+)(?:@r(\d+))?(?: → r(\d+))?", cells[0])
        if not match or int(match[1]) not in refs:
            continue
        number, rev = int(match[1]), int(match[2] or 1)
        journal = len(cells) == 6
        if formats.setdefault(number, journal) != journal:
            raise ValueError(cells)
        if match[3]:
            if len(cells) != 3 or not cells[1] or int(match[3]) != rev + 1:
                raise ValueError(cells)
        elif journal:
            if cells[5] != (
                    f"D{number}@r{rev-1}" if rev > 1 else "-"):
                raise ValueError(cells)
            _validate((f"D{number}", *cells[1:5]))
            current[number] = max(rev, current.get(number, 0))
            if rev == refs[number]:
                metadata[number] = f"D{number}@r{rev}\t{cells[1]}\t{cells[3]}\t{cells[4]}\n"
            cells = cells[:3]
        elif len(cells) == 2 and number not in current:
            current[number] = rev
        else:
            raise ValueError(cells)
        if rev in records[number] or not cells[-1]:
            raise ValueError(cells)
        records[number][rev] = cells[-1]

    lines, changed = [], set()
    for number, rev in sorted(refs.items()):
        versions = records[number]
        if (rev not in versions or current.get(number) != max(versions)
                or min(versions) < 1 or len(versions) != current[number]):
            raise ValueError(f"修订缺失或冲突 D{number}")
        lines.append(f"D{number}@r{rev}\t{versions[rev]}\n")
        if current[number] != rev:
            changed.add(f"D{number}")
    details = "".join(metadata[n] for n in sorted(metadata))
    return digest("".join(lines).encode()), changed, digest(details.encode()) if details else None


_STATES = {"已确认", "否决", "延期", "未决"}
_HEADER = "| 决定 | 状态 | 正文 | 依据或修订原因 | 适用范围 | 替代 |\n| --- | --- | --- | --- | --- | --- |\n"


def _validate(item):
    key, state, *_ = item
    if (len(item) != 5 or not re.fullmatch(r"D[1-9]\d*", key) or state not in _STATES
            or any(not v or v.strip() != v or "|" in v or len(v.splitlines()) != 1
                   or not v.isprintable() for v in item)):
        raise ValueError(item)


def _journal(text, header):
    if not text.startswith(header) or not text.endswith("\n"):
        raise ValueError("主题不同或稿件格式不符")
    latest = {}
    for line in text[len(header):].splitlines():
        cells = next(_rows(line), [])
        if len(cells) != 6:
            raise ValueError(line)
        key = cells[0].partition("@")[0]
        item = (key, *cells[1:5])
        _validate(item)
        rev = latest.get(key, (0,))[0] + 1
        if cells[0] != f"{key}@r{rev}" or cells[-1] != (f"{key}@r{rev-1}" if rev > 1 else "-"):
            raise ValueError(line)
        latest[key] = rev, item
    return latest


def save(project, slug, topic, expected, items, *, sdd=False, read_only=False, no_write=False):
    """Coordinator checkpoint. Supply the version captured before deliberation."""
    if not sdd or read_only or no_write:
        return None
    from .ownership import locked, publish
    from .workspace import snapshot, verify

    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug)
            or not topic.strip() or not topic.isprintable() or topic != topic.strip()):
        raise ValueError("无效主题")
    items = [tuple(item) for item in items]
    for item in items:
        _validate(item)
    if len({item[0] for item in items}) != len(items):
        raise ValueError("重复决定")
    if expected is None and not any(item[1] != "未决" for item in items):
        return None
    directory = project.resolve() / ".sdd" / "decision-consensus"
    path = directory / f"{slug}.md"

    def guard():
        if path.resolve() != path:
            raise ValueError("拒绝重定向共识路径")
        verify(path, expected)

    guard()
    directory.mkdir(parents=True, exist_ok=True)
    header = f"# {topic}\n\n{_HEADER}"
    with locked(directory):
        guard()
        text = path.read_bytes().decode() if expected else header
        latest = _journal(text, header)
        additions = []
        for item in items:
            key = item[0]
            revision, previous = latest.get(key, (0, None))
            if previous == item:
                continue
            prior = f"{key}@r{revision}" if revision else "-"
            latest[key] = revision + 1, item
            cells = (f"{key}@r{revision+1}", *item[1:], prior)
            additions.append("| " + " | ".join(cells) + " |\n")
        guard()
        if additions:
            data = (text + "".join(additions)).encode()
            expected = publish(path, expected, data, guard)
            verify(path, expected)
        ids = [f"{key}@r{rev}" for key, (rev, _) in latest.items()]
        pending = [key for key, (_, item) in latest.items() if item[1] in ("延期", "未决")]
        return path, expected, ids, pending


def impact(decision, scope, behaviors):
    """Use coordinator-reviewed spec summaries, references and consumption evidence."""
    affected, unresolved = set(), set()
    if not re.fullmatch(r"D[1-9]\d*", decision):
        raise ValueError(decision)
    for behavior, (refs, domains, consumes) in behaviors.items():
        linked = refs and int(decision[1:]) in _references(refs)
        if consumes is True:
            affected.add(behavior)
        elif consumes is not False:
            if linked or not scope or not domains or not scope.isdisjoint(domains):
                unresolved.add(behavior)
    return affected, unresolved


def bind(spec, spec_sha256, text, *, legacy=None, previous=None):
    """Verify active design inputs without rewriting the design or archive."""
    if digest(spec) != spec_sha256 or (legacy is not None and previous is not None):
        raise ValueError("规格摘要或切换条件不符")
    rows = [row for row in _rows(spec.decode()) if row[0] == "R01"]
    if len(rows) != 1 or len(rows[0]) != 4:
        raise ValueError("需要唯一 R01")
    _, topic, refs, _ = rows[0]
    pinned, changed, details = _trace(text, refs)
    binding = dict(spec=spec_sha256, topic=topic, decisions=pinned)
    if details is not None:
        binding["journal"] = details
    if legacy is not None:
        original, expected = legacy
        if digest(original) != expected:
            raise ValueError("旧摘要不符")
        old, _, old_details = _trace(original.decode(), refs)
        if (old, old_details) != (pinned, details):
            raise ValueError("旧摘要或引用原文不符")
        binding["legacy"] = expected
    if previous is not None:
        if "legacy" in previous:
            binding["legacy"] = previous["legacy"]
        if previous != binding:
            raise ValueError("活动设计依据不符")
    return binding, changed
