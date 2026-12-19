"""按清单名解析包内导出，并识别 Markdown 正文区域。

resolve_export 每次从传入的根重新扫描 modules/ 与 skills/，不缓存跨根路径。
包位置由 manifest.yaml 的 name 决定，不按固定父目录层数猜测。
导出的真实路径必须留在该清单所在目录内，且留在传入根的真实路径内；指向包外或另一安装的软链拒绝。
根上的 modules 或 skills 本身是软链时不进入。读不了的相邻清单跳过，不挡住有效包。
body_regions 保持索引脚本原有返回结构。
"""
from __future__ import annotations

from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location

_spec = spec_from_file_location("foundation_resources", Path(__file__).resolve().parents[1]
                                / "agent/resources/__init__.py")
_resources = module_from_spec(_spec)
_spec.loader.exec_module(_resources)
ExportResolveError = _resources.ExportResolveError
resolve_export = _resources.resolve_export


def body_regions(content: bytes):
    """旧路径调用者继续使用同一份 Markdown 解析实现。"""
    path = Path(__file__).resolve().parents[1] / "common/markdown/__init__.py"
    spec = spec_from_file_location("foundation_markdown", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.body_regions(content)
