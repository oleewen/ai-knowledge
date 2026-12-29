# kb-reset 工作流

1. 选择 `generated` 或 `structure`，执行 `python3 -B scripts/reset.py preview --target T --level LEVEL`。
2. 核对原来源、完整提交、影响清单和保留项，确认后执行 `python3 -B scripts/reset.py apply --target T --level LEVEL --approve DIGEST`。
3. 核对补齐路径及受保护文件的字节，重复预览应无待修复项。
