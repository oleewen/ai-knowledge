# doc-merge 工作流

1. `python3 -B scripts/merge.py preview --source S --target T --resolutions 0:adopt,1:skip`
2. 核对采纳、跳过、冲突和基线。
3. 授权后 `apply --authorized --approve DIGEST`。受管目标另附 `--gate-record`。
4. 复验源未变、未采纳内容未进入目标。
