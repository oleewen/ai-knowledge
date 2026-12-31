"""Local Git snapshots for a single accepted chapter and its overview row."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

from modules.knowledge.authoring.authoring import handoff, overview
from modules.knowledge.instance import document


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Repository:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.prefix = self.git("rev-parse", "--show-prefix").decode().rstrip("\n")
        self.storage = Path(self.git("rev-parse", "--absolute-git-dir").decode().strip())
        require(not (self.storage / handoff.PLAN_DIRNAME).is_symlink(), "计划目录不能为符号链接")
        self.check_operation()
        self.branch = self.git("symbolic-ref", "HEAD").decode().strip()
        self.head = self.git("rev-parse", "HEAD").decode().strip()

    def check_operation(self):
        markers = ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD",
                   "REVERT_HEAD", "sequencer", "BISECT_START")
        require(not any((self.storage / name).exists() for name in markers)
                and not self.git("ls-files", "-u"), "Git 操作尚未完成")

    def git(self, *args, data=None, index=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        if index:
            env["GIT_INDEX_FILE"] = str(index)
        return subprocess.run(["git", "--literal-pathspecs", *args], cwd=self.root,
                              input=data, stdout=subprocess.PIPE, check=True, env=env).stdout

    def blob(self, path):
        if not self.git("ls-tree", self.head, "--", path):
            return None
        return self.git("cat-file", "blob", f"{self.head}:{self.prefix}{path}").decode()

    def clean_index(self, paths):
        require(not self.git("diff", "--cached", "--name-only", self.head, "--", *paths),
                "目标存在暂存差异，先核对归属")

    def check_snapshots(self, snapshots):
        for path, expected in snapshots.items():
            require(document.snapshot(self.root, path) == expected, f"基线变化，停止归档：{path}")

    def commit(self, changes, message, snapshots):
        # Construct the exact tree independently of both the user's index and later additions.
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index"
            self.git("read-tree", self.head, index=index)
            for path, text in changes.items():
                mode = self.git("ls-tree", self.head, "--", path)[:6] or b"100644"
                require(mode in (b"100644", b"100755"), "仅支持普通文件")
                oid = self.git("hash-object", "-w", "--stdin", data=text.encode()).decode().strip()
                self.git("update-index", "--add", "--cacheinfo", mode.decode(), oid,
                         self.prefix + path, index=index)
            tree = self.git("write-tree", index=index).decode().strip()
            commit = self.git("commit-tree", tree, "-p", self.head, "-m", message).decode().strip()
        self.check_operation()
        self.clean_index(snapshots)
        require(self.git("symbolic-ref", "HEAD").decode().strip() == self.branch, "分支变化")
        self.check_snapshots(snapshots)
        self.git("update-ref", self.branch, commit, self.head)
        # A concurrent edit after the ref moves must stop the remaining writes.
        # Leave progress at the previous HEAD so the plan cannot be replayed.
        self.check_snapshots(snapshots)
        self.git("reset", "-q", commit, "--", *changes)
        self.check_snapshots(snapshots)
        self.head = commit


def relative(root, name):
    path = Path(name)
    if path.is_absolute():
        # macOS temporary roots may be addressed through /var or /private/var.
        for parent in path.parents:
            if parent.resolve() == root:
                path = path.relative_to(parent)
                break
    path = root / path
    require(path.resolve() == path and path.suffix == ".md", "路径须为库内普通 Markdown")
    return str(path.relative_to(root))


def outside_section(content, anchor):
    """Require one real H2 and keep the rest of the accepted chapter byte-identical."""
    raw = content.encode()
    parsed = document.parse_markdown(raw)
    require(parsed["safe_eof_append"], "代码块或元数据未闭合")
    headings = []
    for start, end in parsed["body_regions"]:
        offset = start
        paragraph = []
        for line in raw[start:end].splitlines(keepends=True):
            text = line.decode().rstrip("\r\n")
            after = offset + len(line)
            atx = re.fullmatch(r" {0,3}(#{1,6})(?:[ \t]+(.*))?", text)
            underline = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", text)
            if atx:
                title = re.sub(r"[ \t]+#+[ \t]*$", "", atx[2] or "")
                headings.append((offset, after, len(atx[1]), title))
                paragraph.clear()
            elif underline:
                if paragraph:
                    require(len(paragraph) == 1, "多行 Setext 标题边界不明")
                    begin, title = paragraph[0]
                    level = 1 if underline[1].startswith("=") else 2
                    headings.append((begin, after, level, title))
                paragraph.clear()
            elif text.strip():
                paragraph.append((offset, text))
            else:
                paragraph.clear()
            offset = after

    matches = [after for _, after, level, title in headings
               if level == 2 and title.strip().lower().replace(" ", "-") == anchor]
    require(len(matches) == 1, "二级锚点不存在或重复")
    start, = matches
    end = next((begin for begin, _, level, _ in headings if begin >= start and level <= 2), len(raw))
    return raw[:start], raw[end:]


def check_models(*texts):
    for text in texts:
        if text is not None:
            document.check_write(text.encode())


def prepare(repo, args):
    root = repo.root
    path = relative(root, args.overview)
    chapter = relative(root, args.chapter)
    require(not (args.keys or args.entity_id or args.fields or args.plan_id or args.approve),
            "原文计划不接受旧键、结构化实体变更或已有计划")
    require(path != chapter and args.basis and args.basis.strip(), "须提供独立章节和验收依据")
    anchor = args.anchor.removeprefix("#")
    key = args.overview_key or os.path.relpath(chapter, Path(path).parent) + "#" + anchor
    linked_path, linked_anchor = overview.location(key)
    _, anchor = overview.location("#" + anchor)
    require(anchor and linked_anchor == anchor and not Path(linked_path).is_absolute() and
            (root / path).parent.joinpath(linked_path).resolve() == root / chapter,
            "副标题链接与章节不符")
    items = args.entry
    require(items and len(items) == len(set(items)), "须逐条选择不重复的原文")
    require(not any(item.startswith("[D]") for item in items), "废止须另行核对具体删除授权")
    snapshots = {p: document.snapshot(root, p) for p in (path, chapter)}
    repo.clean_index(snapshots)
    text = snapshots[path][1].decode()
    original = snapshots[chapter][1].decode()
    require(repo.blob(chapter) == original and not overview.linked(original),
            "章节存在未提交变化或误选了 overview")
    require(outside_section(original, anchor) == outside_section(args.content, anchor),
            "仅允许变更验收小节正文")
    pending = overview.entries(overview.target(text, key))
    require(all(pending.count(item) == 1 for item in items), "原文缺失或重复")
    batch = uuid.uuid4().hex
    base = repo.blob(path)
    projected = overview.project_snapshot(base, text, key, items)
    originals = overview.entries(overview.target(projected, key))
    require(all(originals.count(item) == 1 for item in items), "快照原文不唯一")
    check_models(original, args.content, base, text, projected)
    if projected != base:
        repo.commit({path: projected}, f"docs(overview): 保存归档前原文 {batch}", snapshots)
    change = dict(batch=batch, branch=repo.branch, start=repo.head, overview=path, key=key,
                  chapter=chapter, anchor=anchor, entries=items, basis=args.basis, content=args.content)
    plan = handoff.ChangePlan(str(root), "archive-batch", (chapter, path),
                              ((chapter, hashlib.sha256(original.encode()).hexdigest()),), (change,))
    approval = hashlib.sha256(plan.plan_id.encode()).hexdigest()
    handoff.persist_plan(repo.storage, plan, approval=approval)
    document.create(repo.storage, progress_path(plan), checkpoint(repo.head, []))
    return dict(change, plan_id=plan.plan_id, approval=approval, writes=base != repo.blob(path))


def progress_path(plan):
    return f"{handoff.PLAN_DIRNAME}/{plan.plan_id}.progress"


def checkpoint(head, done):
    return json.dumps(dict(head=head, done=done), ensure_ascii=False).encode()


def replace(root, path, snapshot, updated):
    state, raw = snapshot
    change = document.preview_body(raw.decode(), 0, len(raw), updated)
    if change.changed:
        document.apply_preview(root, path, change, state)


def finish(repo, args):
    require(args.chapter_accepted and args.authorized and args.governance_pass,
            "结清须有授权、治理通过和章节验收")
    require(not any((args.keys, args.entry, args.overview, args.overview_key, args.chapter,
                     args.anchor, args.content, args.entity_id, args.fields)), "不能覆盖已批准的计划")
    plan = handoff.load_plan(repo.storage, args.plan_id)
    require(plan.action == "archive-batch" and plan.origin == str(repo.root), "库或计划不符")
    require(args.approve == hashlib.sha256(plan.plan_id.encode()).hexdigest(), "批准摘要失配")
    change, = plan.changes
    require(change["basis"] == args.basis and change["branch"] == repo.branch, "依据或分支已变化")
    chapter, path = plan.scope
    key = change["key"]
    progress = document.snapshot(repo.storage, progress_path(plan))
    state = json.loads(progress[1])
    require(state["head"] == repo.head, "进度未知，停止写入")
    done = state["done"]
    selected = change["entries"]
    require(isinstance(done, list) and set(done) <= set(selected) and len(done) == len(set(done)),
            "结清进度异常")
    remaining = [item for item in selected if item not in done]
    require(remaining, "已完成的计划不得重放")
    repo.clean_index(plan.scope)
    snapshots = {p: document.snapshot(repo.root, p) for p in plan.scope}
    original = snapshots[chapter][1].decode()
    base = repo.blob(path)
    require(repo.blob(chapter) == original, "章节存在未提交变化")
    originals = overview.entries(overview.target(base, key))
    require(all(originals.count(item) == int(item not in done) for item in selected),
            "进度与 Git 快照不符")
    if done:
        log = repo.git("log", "-1", "--format=%B").decode().splitlines()
        require(f"Plan: {plan.plan_id}" in log and f"Start: {change['start']}" in log,
                "无法确认批次进度")
    else:
        require(repo.head == change["start"], "起点变化")
    if done or args.action == "retry-settle":
        require(original == change["content"], "仅重试结清，章节须与验收内容一致")
    anchor = overview.location(change["key"])[1]
    require(outside_section(original, anchor) == outside_section(change["content"], anchor),
            "仅允许变更验收小节正文")
    disk = snapshots[path][1].decode()
    pending = overview.entries(overview.target(disk, key))
    settle = [item for item in remaining if pending.count(item) == 1]
    require(settle, "原文缺失、改写或重复，保留复核")
    updated = overview.remove_entries(disk, key, settle)
    changes = {path: overview.remove_entries(base, key, settle)}
    if not done and original != change["content"]:
        changes[chapter] = change["content"]
    message = (f"docs(archive): 结清验收原文\n\nStart: {change['start']}\n"
               f"Plan: {plan.plan_id}\nBatch: {change['batch']}")
    check_models(original, change["content"], base, disk, updated, changes[path])
    repo.commit(changes, message, snapshots)
    # A crash before this checkpoint leaves a mismatching HEAD, never a replayable plan.
    if chapter in changes:
        replace(repo.root, chapter, snapshots[chapter], changes[chapter])
    replace(repo.root, path, snapshots[path], updated)
    done.extend(settle)
    replace(repo.storage, progress_path(plan), progress, checkpoint(repo.head, done).decode())
    return dict(writes=True, accepted=True, settled=settle, plan_id=plan.plan_id,
                remaining=[item for item in selected if item not in done], started_build=False)
