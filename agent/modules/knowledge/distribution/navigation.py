"""Project the legacy meta-repository navigation onto an empty library."""
import posixpath
import re
from urllib.parse import unquote

from modules.core.foundation.common.filesystem import transaction as tx

VIEWS = dict(business="业务", product="产品", application="应用", data="数据", technical="技术")
GENERATED = {"INDEX-GUIDE.md"}
MANAGED = GENERATED | {"DESIGN.md", "README.md", "knowledge/README.md"} | {
    f"knowledge/{view}/README.md" for view in VIEWS
}
LOCAL = {"knowledge-links.yaml", "TODO-LIST.md"}
FILES = MANAGED | LOCAL


def empty_library(layer):
    title = dict(enterprise="企业", business="业务", system="系统", application="应用")[layer]
    home = "[本层设计](DESIGN.md) · [五视角](knowledge/README.md)"
    views = "\n".join(f"- [{label}]({view}/README.md)" for view, label in VIEWS.items())
    pages = {
        "README.md": f"# {title}知识库\n\n{home} · [索引指南](INDEX-GUIDE.md)\n\n"
                     "[开放代办](TODO-LIST.md) · [建联清单](knowledge-links.yaml)\n",
        "INDEX-GUIDE.md": f"# {title}知识索引\n\n[库入口](README.md) · {home}\n\n"
                          "从五视角定位章节。验收后按同一提交生成实体、关系与索引。\n",
        "TODO-LIST.md": "# TODO-LIST\n\n## 开放代办\n",
        "knowledge-links.yaml": "links: []\n",
        "knowledge/README.md": f"# {title}知识库五视角\n\n[库入口](../README.md)\n\n{views}\n",
    }
    for view, label in VIEWS.items():
        pages[f"knowledge/{view}/README.md"] = (
            f"# {label}视角\n\n[五视角](../README.md) · [本层设计](../../DESIGN.md)\n\n"
            "有长期知识时在本视角的 chapters/ 新建主定义章节。待归档材料按需放入 knowledge/overview/。\n")
    return {name: tx.File(body.encode()) for name, body in pages.items()}


def project(files, layer, *, initialize):
    pages = empty_library(layer)
    for name, page in pages.items():
        if name not in files:
            if initialize:
                files[name] = page
            continue
        body = files[name].data.decode()
        # Legacy guides enumerate samples, sibling repositories and uninstalled chapters.
        if name in LOCAL or (body.startswith(("---\ntype: Documentation", "---\ntype: Agent Index Guide"))
                             and re.search(r"overview/|chapters/|agent/|EXAMPLE|README-s|\.\./\.\./", body)):
            files[name] = page
    return files


def validate_links(files, names):
    for name in names:
        if not name.endswith(".md"):
            continue
        body = files[name].data.decode()
        for link in re.findall(r"\]\(([^)]+)\)", body):
            if link.startswith(("https://", "http://", "mailto:")):
                continue
            path, _, anchor = unquote(link).partition("#")
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            if target not in files:
                raise ValueError(f"导航目标缺失: {name} → {link}")
            if anchor:
                headings = re.findall(r"^#+\s+(.+)$", files[target].data.decode(), re.M)
                if anchor not in {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}:
                    raise ValueError(f"导航锚点缺失: {name} → {link}")
