# Platform 平台模块（6 包）

> **定位**：统一校验（Validation 3 包）与包分发（Distribution 3 包），[分发组](distribution/README.md)负责 Agent 包，[知识库分发](../knowledge/distribution/README.md)独立管理库版本。根 `platform/` 仅导航不计数。
> **边界**：不持有领域规则与业务事实；Validation 只读调度领域检查器，Distribution 只负责包生命周期，不替代领域兼容/迁移判断。

## 独立包与分层关系

| 组 | 包 | 职责 | 关键边界 |
| --- | --- | --- | --- |
| Validation（3） | `contracts` | 检查器注册协议、请求/结果/覆盖 Schema、兼容与示例契约 | 定义公开协议；不执行检查；不复制领域规则 |
| Validation（3） | `engine` | 公共发现、场景/范围解析、调度、执行、聚合与退出码 | 从已激活安装清单构建注册表；只读执行；缺必需项记未完成；缺失/不可循环调度 |
| Validation（3） | `reporting` | 标准结果离线消费与报告渲染/比较（JSON/终端/Markdown/HTML） | 只依赖 contracts 与基础能力；展示筛选不改变原结论；隐私最小披露 |
| Distribution（3） | `resolution` | 多根需求统一求解、能力闭包、版本约束、精确锁、策略与冲突解释 | 核验正式来源和候选摘要；单环境单版本；frozen 失配即停、selective 最小解锁 |
| Distribution（3） | `installation` | 环境/布局/平台映射、文件归属、不可变计划、暂存激活、事务恢复与卸载 | 预览与执行共用计划；零写入预览；文件/入口/配置/锁/归属整批恢复 |
| Distribution（3） | `publishing` | 有效变化包识别、版本、可复现构建、制品摘要与 Tag、Bundle 与 releases 记录 | 单包发行独立验证组合；数字不可变；部分远程失败保留证据 |

## 文件级目标目录树

```text
agent/modules/platform/
├── README.md                 # 平台全景、包清单与边界
├── validation/               # 校验组（3 独立包）
│   ├── README.md             # 组导航、架构、依赖与接入说明
│   ├── contracts/            # [1/6] registration/identity/request/result/coverage/invocation/compatibility
│   ├── engine/               # [2/6] discovery/scenarios/scope/planning/execution/adapters/results/coverage
│   ├── reporting/            # [3/6] inputs/views/selection/formats/{terminal,json,markdown,html}/privacy/output
│   └── contracts/quality.md  # 现有契约（已落地，不作为独立包）
└── distribution/             # 分发组（3 独立包）
    ├── README.md             # 组导航、生命周期、职责与依赖矩阵
    ├── resolution/           # [4/6] 来源、求解、锁与复现
    ├── installation/         # [5/6] 制品、事务、恢复与卸载
    └── publishing/           # [6/6] 构建、组合验收与发行记录
```

## 平台级约束

- Validation 退出码固定 `0` 通过、`1` 失败、`2` 未完成；失败与缺项并存返回 `1` 且报告保留两者；缺必需项报告检查项与原因；影响结论的不可读依赖计未完成；范围外覆盖缺口单列；`validate` 全程只读。
- Distribution 复用 `Development Packaging` 的身份/清单/能力/版本契约与 Foundation 环境/文件/摘要/Git/资源定位；外部输入只产出需求，预览与执行共用精确计划；缺失必需能力或基线失配在写入前阻断，变化部分重新预览授权。
- 统一 `agent` 命令命名空间由 Foundation Agent CLI 提供（Distribution 不另发 CLI 包）；目标技能按安装与重装、升级、离线卸载、发行意图分别编排，模块不回调 Skill 私有脚本；跨包验收归 `agent/dev/integration/`。
- 可点击链接仅指向现存 `validation/contracts/quality.md` 等文件；未落地目录以文本说明。

## 验收范围

- 独立安装与契约兼容、缺失输入、基线漂移、跨库同号、替代循环、台账重建。
- Validation：公开检查器发现/调度/聚合、报告离线比较、缺包/来源不可读、旧入口兼容；Distribution：空环境自举、按锁复现、单包升级、离线零联网、HOME 隔离、多平台入口、写入失败回滚后重试、共享资源卸载、同目标仅重试知识库、部分发布失败与显式接续。
