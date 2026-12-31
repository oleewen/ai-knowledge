# 关系门禁

轻流程 C/M/S/F。C 仅在用户明确确认本次关系写入后执行；M 修改参数后重新预览，S 跳过当前操作，F 在已确认前提下补齐剩余同类项，不扩大授权范围。撤回授权立即停止。

- view：只读，无需批准。
- link、reparent、unlink、reference-add、reference-remove：先预览差异与双方写入范围，再凭原 approval 单独确认。
- 默认双方授权；只写一侧须显式 `--side child`、`--side parent` 或变更归属时的 `--side child`。不得因另一侧不可写而静默降级。
- 引用只写消费库；不要求对方登记，不建软链接。范围、身份或文件变化后旧 approval 失效，必须重新预览。
