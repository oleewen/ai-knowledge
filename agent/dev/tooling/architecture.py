"""兼容旧审计入口。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from dev.architecture.audit import audit_graph
finally:
    sys.path.pop(0)

__all__ = ["audit_graph"]
