# agent-publish 评测

脚本回归：

```bash
python3 -B -m unittest discover -s agent/dev/integration -p 'test_task7_agent_publish.py' -v
```

验收：变化包 Tag/制品格式、未变化包不发行、精确版本与摘要锁复现、失配零写入、未验证组合拒绝。
