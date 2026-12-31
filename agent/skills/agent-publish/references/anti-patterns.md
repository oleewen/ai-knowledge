# agent-publish 反模式

| 误用 | 正确落点 |
| --- | --- |
| 把知识库维护并入 Agent 包发布 | kb-init、kb-link 或 kb-migrate |
| 运行第三方技能更新 | agent-upgrade |
| 发布未验证组合 | 先完成组合验收并记录范围 |
| 锁失配后继续写入 | 停止并按精确锁重新预览 |
