"""Read chapter declarations from a pinned Git tree, including nested libraries."""
import json
import re
import subprocess
from pathlib import Path

from modules.core.foundation.common.markdown import parse_markdown


class GitReadError(ValueError):
    """A pinned Git object could not be read."""


def git(root, *args):
    result = subprocess.run(["git", "--no-replace-objects", "-C", root, *args], capture_output=True)
    if result.returncode:
        raise GitReadError(f"Git 读取失败 {root}: {result.stderr.decode(errors='replace')}")
    return result.stdout


def prefix(root):
    return git(root, "rev-parse", "--show-prefix").decode().rstrip("\n")


def common_dir(root):
    raw = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(raw.decode().removesuffix("\n"))


def pin(root, commit=None, branch=None):
    if branch:
        ref = "refs/heads/" + branch
        git(root, "check-ref-format", ref)
        commit = git(root, "rev-parse", "--verify", ref).decode().strip()
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("必须指定完整提交")
    if git(root, "rev-parse", "--verify", commit + "^{commit}").decode().strip() != commit:
        raise ValueError("版本不是完整提交")
    return commit


def nested(block):
    import yaml

    class Unique(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            data = super().construct_mapping(node, deep)
            if len(data) != len(node.value) or not all(isinstance(k, str) for k in data):
                raise ValueError("YAML 键重复或非字符串")
            return data

    try:
        data = yaml.load(block, Loader=Unique)
    except yaml.YAMLError as error:
        raise ValueError("局部 YAML 无效") from error
    if not isinstance(data, dict) or data.keys() - {"attributes", "relations", "bindings"}:
        raise ValueError("局部 YAML 仅支持 attributes、relations 和 bindings")
    return data


def sections(path, raw, *, preserve=False):
    parsed = parse_markdown(raw)
    if parsed["diagnostics"]:
        raise ValueError(f"{path} Markdown 未闭合")
    for section in parsed["sections"]:
        if section["level"] != 2:
            continue
        start, end = section["start_byte"], section["end_byte"]
        body = raw[start:end].decode().partition("\n")[2].strip()
        fields, extra = {}, {}
        for span in parsed["excluded"]:
            if start <= span["start_byte"] < end:
                lines = raw[span["start_byte"]:span["end_byte"]].decode().splitlines()
                if lines[0].strip() == "```yaml knowledge":
                    if extra:
                        raise ValueError("局部声明重复")
                    extra = nested("\n".join(lines[1:-1]))
        for a, b in parsed["body_regions"]:
            for line in raw[max(a, start):min(b, end)].decode().splitlines():
                pair = re.fullmatch(r"- (属性|关系) (\S+?)[:：]\s*(.+)", line)
                if pair:
                    kind, key, value = pair.groups()
                    if kind == "关系":
                        extra.setdefault("relations", {}).setdefault(key, []).append(value.strip())
                    else:
                        attrs = extra.setdefault("attributes", {})
                        if key in attrs:
                            raise ValueError(f"重复属性 {key}")
                        attrs[key] = value.strip()
                match = re.fullmatch(r"- (类型|ID|宿主)[:：]\s*(.*)", line)
                if match:
                    key, value = match.groups()
                    if key in fields or not value.strip():
                        raise ValueError(f"{path} 字段重复或为空 {key}")
                    fields[key] = value.strip()
        if not fields and not extra:
            continue
        if not section["heading"] or not {"类型", "ID"} <= fields.keys():
            raise ValueError(f"{path} 主定义缺少标题、类型或 ID")
        row = dict(type=fields["类型"], local_id=fields["ID"])
        if "宿主" in fields:
            row["host"] = fields["宿主"]
        bindings = extra.pop("bindings", [])
        if not isinstance(bindings, list) or not all(isinstance(b, dict) for b in bindings):
            raise ValueError("bindings 必须为对象列表")
        row.update(extra)
        detail = dict(chapter=path, title=section["heading"], body=body, bindings=bindings)
        if preserve:
            detail["source"] = raw[start:end].decode()
        yield row, detail


def read(root, commit, *, preserve=False):
    for entry in git(root, "ls-tree", "-rz", commit, "--", "knowledge").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        path = Path(name.decode())
        if len(path.parts) < 3 or path.parts[1] not in {
            "business", "product", "application", "technical", "data"
        } or path.parts[2] != "chapters":
            continue
        mode, _, oid = meta.split()
        if mode not in (b"100644", b"100755"):
            raise ValueError(f"章节路径不是普通文件 {path}")
        if path.suffix == ".md":
            yield from sections(str(path), git(root, "cat-file", "blob", oid), preserve=preserve)


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("重复配置键")
    return data


def evidence(root, rev, binding, repositories):
    result = dict(binding=binding, status="待核实")
    if not all(isinstance(binding.get(k), str) and binding[k].strip()
               for k in ("path", "field", "scope", "unit")):
        return result
    path = Path(binding["path"])
    if path.is_absolute() or ".." in path.parts or not path.name:
        return result
    try:
        if binding.keys() - {"repo", "commit", "scope", "path", "field", "unit", "max"}:
            return result
        if "repo" in binding or "commit" in binding:
            if not binding.get("repo"):
                return result
            source = repositories[binding["repo"]]
            if not source or prefix(source):
                return result
            commit = pin(source, binding["commit"])
            if commit != rev and common_dir(root).samefile(common_dir(source)):
                return result
            root, rev = source, commit
        raw = git(root, "cat-file", "blob", f"{rev}:./{path}")
        value = json.loads(raw, object_pairs_hook=unique)
        for key in binding["field"].split("."):
            value = value[key]
        if type(value) not in (int, float, str, bool):
            return result
        status = "已提取"
        if "max" in binding:
            if type(value) not in (int, float) or type(binding["max"]) not in (int, float):
                return result
            status = "满足" if value <= binding["max"] else "超限"
        return dict(result, value=value, status=status)
    except (ValueError, KeyError, OSError, TypeError):
        return result


def protect_staged(output, changed):
    """Do not recreate a staged deletion or overwrite work diverging from the index."""
    if not changed or not any((p / ".git").exists() for p in (output, *output.parents)):
        return
    for options in (["--cached"], []):
        names = git(output, "diff", "--relative", "--no-renames", "--name-only", "-z", *options, "--", ".")
        dirty = set(names.decode().split("\0")) & set(changed)
        if dirty:
            raise ValueError(f"派生产物有未提交修改 {sorted(dirty)}")
