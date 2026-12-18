# catalog · 来源、候选与缓存（目标态）

> **定位**：可信来源、候选快照、精确制品、离线缓存与访问。`model/ sources/ providers/{local,git,release,archive,external}/ discovery/ index/ artifacts/ trust/ cache/ access/ interfaces/ tests/`。
> **边界**：先取元数据再按需取制品；候选按 `kind,name,version` 定位；运行/研发/平台制品分别描述；相同制品内容一致才合并镜像，同版本冲突阻断；分支/Tag 固定到提交，分别核验清单/制品/源码/目录快照摘要。

## 公开接口与策略

- 公开来源、包、能力、候选、快照、精确获取、核验、离线可用性与缓存接口；默认显式本地来源 + 内存缓存；支持 `local`、`offline`、`prefer-cache`、`refresh`。
- 持久缓存显式启用：元数据按时效刷新，制品按摘要寻址，临时写入后互斥核验并原子发布；清理先预览并保护在用/恢复资源。
- 按来源、包范围、用途和操作核对授权/身份/可信发布依据；正式制品要求可信摘要，签名按策略验证，凭证只引用；备用来源须获准且内容一致，记录原始与实际来源；仅有限重试暂时性异常；损坏内容隔离；报告候选覆盖缺口；离线禁止隐式联网。

## 文件级目标目录树

```text
agent/modules/platform/distribution/catalog/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 来源/候选/制品/快照/缓存实体
├── sources/         # 来源信任与授权依据
├── providers/       # local/git/release/archive/external 适配
├── discovery/       # 发现与索引
├── index/           # 候选定位（kind/name/version）与覆盖
├── artifacts/       # 精确制品获取与摘要核验
├── trust/           # 可信来源/签名/摘要策略
├── cache/           # 内存/持久缓存、TTL、清理预览
├── access/          # 来源/范围/用途/操作授权核对
├── interfaces/      # 公开接口
└── tests/           # 来源切换、缓存模式、并发/损坏、离线、摘要冲突
```

## 依赖与验收

- 依赖 Development Packaging 契约与 Foundation（Filesystem/摘要/Git/资源定位）；不依赖 Resolution/Installation/Skill/`dev/`。
- 验收：可信来源与候选快照、精确获取与摘要核验、缓存有效性、离线可用性边界；同版本内容冲突阻断；报告覆盖缺口；可点击链接仅指向现存文件。

## 公开输入输出

- 输入：显式来源配置（local/git/release/archive/external）、来源授权/身份/可信依据、`kind/name/version` 候选查询、元数据/制品需求、缓存模式（local/offline/prefer-cache/refresh）与缓存/清理参数。
- 输出：候选快照（来源、摘要、平台/能力、离线可用性）、精确制品路径/摘要与核验结果、清单/源码/目录快照摘要、缓存状态与清理预览、覆盖缺口/损坏隔离/同版本冲突诊断；离线禁止隐式联网。
