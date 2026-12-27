"""仅供隔离切换演练。来源表与目标表均按链接定位，不以行号或章节标题合并。"""
import re
from contextlib import contextmanager
from hashlib import sha256
from itertools import count

from modules.knowledge.federation.identity_migration import archive_rows


def migrate_archive(source, template, mapping):
    routes = re.findall(r"^\| ([^|]+) \| `([\w-]+\.md)` \| ([^|]+) \| "
                        r"\[([^]]+)\]\(\.\./(\w+)/chapters/([\w-]+\.md)#([^)\n]+)\) \|$", mapping, re.M)
    old = list(archive_rows("source", source))
    new = list(archive_rows("target", template))
    if len(routes) != 73 or len(old) != 73:
        raise ValueError("原表与对照必须各有 73 行")

    def find(rows, title, view, file, heading, anchor):
        page = f"../{view}/chapters/{file}"
        key = f"[{title}]({page})", f"[{heading}]({page}#{anchor})"
        hits = [r for r in rows if (r["title"], r["subtitle"]) == key]
        if len(hits) != 1:
            raise ValueError(f"归档行缺失或重复 {key}")
        rows.remove(hits[0])
        return hits[0]

    lines = template.splitlines(keepends=True)
    for title, file, target, heading, view, dest, anchor in routes:
        delta = find(old, title, view, file, heading, anchor)["delta"]
        row = find(new, target, view, dest, heading, anchor)
        if delta in ("", "—") or delta == row["delta"]:
            continue
        if row["delta"] not in ("", "—"):
            raise ValueError(f"已有不同增量 {dest}#{anchor}")
        index = row["line"] - 1
        lines[index] = lines[index].rsplit("|", 2)[0] + f"| {delta} |\n"
    return "".join(lines)


@contextmanager
def switch(before, after, history, protected):
    """仅对临时副本应用已核对的差异。退出异常时按相反顺序恢复本批文件。"""
    history.mkdir()
    written = {}

    def matches(path, expected):
        if path.is_symlink():
            return False
        if expected is None:
            return not path.exists()
        return path.is_file() and sha256(path.read_bytes()).digest() == sha256(expected).digest()

    retired = count()

    def put(path, raw):
        if raw is None:
            path.rename(history / str(next(retired)))
        else:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)

    # 两阶段共用原快照。重复写同一文件时，仅更新本批最后一次写后值。
    current = before

    def advance(candidate):
        nonlocal current
        for path in sorted(current.keys() | candidate.keys()):
            old, new = current.get(path), candidate.get(path)
            if not matches(path, old):
                raise ValueError(f"切换前外改 {path}")
            if old != new:
                put(path, new)
                written[path] = new
                if not matches(path, new):
                    raise ValueError(f"写入摘要不符 {path}")
        current = candidate

    try:
        advance(after)
        yield advance
        for path, raw in written.items():
            if not matches(path, raw):
                raise ValueError(f"切换后外改 {path}")
    except BaseException:
        for path, raw in reversed(written.items()):
            if not matches(path, raw):
                protected.append(path)
                continue
            put(path, before.get(path))
            if not matches(path, before.get(path)):
                protected.append(path)
        raise
