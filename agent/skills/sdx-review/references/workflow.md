# sdx-review 工作流

1. 指定产物集合、交接目标和基线
2. `python3 -B scripts/review.py review --handoff-target T --artifact NAME=PATH --required A,B --baseline BASELINE.json --decisions ADR_DIR --library LIB`
3. 输出报告，不写文件。缺基线或决策检查列为未完成。决策冲突记入 `conflicts`，不得判定就绪。
