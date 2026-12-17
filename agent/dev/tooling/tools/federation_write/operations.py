"""联邦写入旧入口。

领域实现在 modules/knowledge/federation/src/operations.py。
安装树不带 modules 时，执行同目录 operations_local.py。
两边都在时，字节必须一致。本文件把实现装入自身命名空间，供既有补丁点使用。
"""
import os
from pathlib import Path


def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "modules/knowledge/federation/src/operations.py",
        "modules/knowledge/ontology/model/schemas/schema.json",
        "dev/migrations/ontology-v1/fixtures/schema.json",
    )
    for path in (cur, *cur.parents):
        if any((path / marker).is_file() for marker in markers):
            return path
        if (path / "scripts").is_dir() and (
            (path / "modules").is_dir() or (path / "dev").is_dir() or (path / "skills").is_dir()
        ):
            return path
    raise RuntimeError(f"cannot locate agent root from {cur}")


def _federation_source():
    here = Path(__file__).resolve()
    agent = _discover_agent_root(here)
    hinted = os.environ.get("KNOWLEDGE_FEDERATION_OPERATIONS", "")
    canonical = Path(hinted) if hinted else agent / "modules/knowledge/federation/src/operations.py"
    shim = here.with_name("operations_local.py")
    module_copy = agent / "modules/knowledge/federation/src/operations.py"
    if module_copy.is_file() and shim.is_file() and module_copy.read_bytes() != shim.read_bytes():
        raise ImportError(f"联邦写入垫片与模块不一致: {shim}")
    if canonical.is_file():
        return canonical
    if shim.is_file():
        return shim
    raise ImportError(f"缺少联邦写入实现: {module_copy}")


def _federation_bind():
    path = _federation_source()
    code = path.read_text(encoding="utf-8")
    exec(compile(code, str(path), "exec"), globals())


_federation_bind()
