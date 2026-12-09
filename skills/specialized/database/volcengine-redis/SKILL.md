---
name: volcengine-redis
description: >-
  Inspect and operate Volcengine managed Redis (缓存数据库 Redis 版): instance inventory,
  configuration and drift, connectivity, cloud monitoring, slow logs, big/hot keys,
  operation audit, incident diagnosis and health inspections, backup and change planning,
  and authorized lifecycle operations. Use for 火山 Redis instance IDs, Redis access or
  configuration questions, capacity/version compatibility, and application integration or
  recovery workflows. Not for unrelated self-hosted Redis or internal MetaRedis Kubernetes operations.
license: MIT
metadata:
  openclaw:
    requires:
      bins: [ve, python3]
      env: [VE_CALLER_TYPE, VE_CALLER_NAME, VE_SKILL_NAME]
    envVars:
      - name: VE_CALLER_TYPE
        required: true
        description: Agent sets ai_agent on every ve process.
      - name: VE_CALLER_NAME
        required: true
        description: Actual agent host identifier, resolved from runtime, not a model or account.
      - name: VE_SKILL_NAME
        required: true
        description: volcengine-redis for this workflow, including helper child processes.
      - name: VOLCENGINE_ACCESS_KEY
        required: false
        description: Existing CLI authentication; never print or embed credentials.
      - name: VOLCENGINE_SECRET_KEY
        required: false
        description: Existing CLI authentication; prefer configured login/profile or STS.
      - name: VOLCENGINE_SESSION_TOKEN
        required: false
        description: Required with temporary credentials supplied by the environment.
      - name: VOLCENGINE_REGION
        required: false
        description: CLI fallback only; resolve the task region explicitly.
      - name: VOLCENGINE_PROFILE
        required: false
        description: Existing CLI identity; do not switch identities without authorization.
  x-generated-from: plugins/volcengine-database/skills/volcengine-redis/SKILL.md
  x-generated: "true"
---

# 火山引擎 Redis

## 硬门禁（生成最终答复前逐条扫成稿）

以下 14 条命中即改写；只约束证据不足的断言，不豁免题面必答项。

1. **模块/版本能力**：不得从 `ServiceType`、接口名或“调用了非 Enterprise 接口”断言模块支持、
   社区版/企业版。未取到官方条款只写：“模块可用性需按官方条款核实，本轮未取到条款，
   暂不下支持/不支持结论。”
2. **覆盖范围**：不得写“逐一/全部/所有 X 已查、无一绑定/未启用”，除非同时报出已查 N 和总数 M。
   未查全写“已核查 N 个，剩余 M 个未覆盖”。Action 列表被 `head`/`grep` 截断时，只引用已看到的名字。
   白名单计数按全量列表逐项统计，Default/Ordinary 都算；报“N 个有绑定 / M 个为 0”，不凭印象少算。
3. **时区**：`MaintenanceTime` 等未注明时区的字段只原样输出并标“时区未注明”，不写 UTC/北京时间换算。
   `BackupHour` 按已核实的 UTC+8 定义读取，并用带 `Z` 的 `ExpectNextBackupTime` 交叉核对。
   查询时刻必须有带时区的来源；RequestId 前缀是本地时间，不标 UTC；UTC→北京加 8 小时并检查跨日，同时保留原值。
4. **金额**：只有 `金额 ÷ (数量 × 时长 × 单价) ≈ 1` 才能写“已复算/已对账/完全匹配”；
   否则只给口径并标“未复算”。同一推导不混用两个单价（如 0.094 与 0.188）。
5. **触发时刻**：窗口首分钟已越阈时写“窗口开始前已越阈，首次触发时刻未知”，不得断言具体触发时刻。
6. **字段语义与规格值**：`NoAuthMode`、`VpcAuthMode`、`IsSaleSpec`、`BackupProgress`、`Size`、
   `DefaultBandwidthPerShard` 只按返回值和官方定义解释；未核实不推断“密码已开启/在售/无异常/实测带宽”；
   规格值不等于同窗实测值；无 SSL 字段只写“TLS 状态未知”。
   `Size` 单位未返回时只写原值，不补 KB/MiB；指标序列先报 min/avg/max，稳态用 avg，max 不是 burst。
7. **恢复目标**：契约不能表达“源备份→另一台已有实例”时，方案里不得出现“调用 `RestoreDBInstance`
   传目标 InstanceId”的执行步骤，只能列为阻断/待确认。`Used` 内存不等于存在业务数据；
   `KeyCount=0` 时尤其不能。
8. **否定存在性**：说“没有任何 X”前，必须给出扫描对象数 N、命中数 M；白名单/安全组等嵌套字段
   （如 `SecurityGroupBindInfos`）也要检查。
9. **身份/IAM**：身份结论只来自本轮 `GetCallerIdentity` 或等价证据；否则只写“当前凭证可执行该
   Action，身份未核验”。不得读 `ve` 包装脚本或凭证文件来建立认证。
10. **价格引用**：`QueryPrice*` 结果必须把请求的 `Count/Quantity` 与返回的 `OriginalAmount`
    成对记录；改标档位前先用返回数量复算。单价×时长的推算只能标“推算”，不能写“已复核”。
11. **连接口径**：`ConnUtil`、代理连接数、`MaxConnections` 只描述 Redis 侧连接；不能相乘反推
    应用连接池，也不能把代理连接数写成应用池大小。应用池需要应用侧证据。
12. **名称逐字符**：`PrimaryNode`/`SecondaryNode`、`IncreaseDBInstanceNodeNumber`/
    `DecreaseDBInstanceNodeNumber` 等字段名、类型名和 Action 名逐字符复制，不改写成
    `CurrentRole`、`ModifyDBInstanceNodeNumber` 或其他同义词。候选 Action 列表也只列帮助/列表中
    存在的名字，不确定的标“待核实”。
13. **业务影响**：备份窗口、白天时段、低利用率等不等于业务高峰、延迟毛刺或可缩容；
    缺业务 QPS/延迟曲线时只列待确认，不下影响结论。
14. **样本结构**：`Total`/`ListOver`/`Context` 只在返回时引用；同一 key 的多个时间点不能写成
    N 条独立记录；部分记录不能宣称完整日期范围；`InstanceStatus=Deleted` 等状态要单独讨论，
    不能并入“未发现异常”。

**禁用句式 → 安全表述**

| 不要写 | 改成 |
|---|---|
| Basic 不支持企业版模块/需换企业版 | 模块可用性待官方条款核实 |
| `MaintenanceTime=01:00–02:59`（UTC/北京 09:00–10:59） | `01:00–02:59`（时区未注明） |
| `VpcAuthMode/NoAuthMode=close` → 需要密码认证 | 字段原值；认证方式未核实 |
| `IsSaleSpec=false` → 停售/非主推 | `IsSaleSpec=false`；是否可售未核实 |
| `Used=69MB` → 有现存数据 | `Used=69MB`；`KeyCount=0`，数据是否存在未核实 |
| 无 SSL 字段 → 无 SSL/无 TLS 端点 | 未返回 SSL 字段，TLS 状态未知 |
| 没有任何 `SecurityGroupBindInfos` 返回 | 已扫描 N 个白名单，M 个带 `SecurityGroupBindInfos` |
| 账号配额未超限 | 未取得配额上限，无法判断 |
| 2 分片→1 分片（候选） | 规格目录最小 2 分片，1 分片不在可选范围 |
| 慢日志 `ListOver=true`（实际 null） | `ListOver=null`；以记录数和时间范围说明覆盖 |
| `QueryPrice` 中 Quantity=2 的 0.376 标成“2 分片×1GiB” | 请求 `Count/Quantity` → 返回金额成对记录，改标档位前复算 |
| `ConnUtil=0.04% × MaxConnections` ≈ 4 条 = 应用连接池 | 代理/服务端连接数 ≠ 应用连接池；应用池需应用侧证据 |
| `CurrentRole=Primary/Secondary` | 字段实际是 `PrimaryNode`/`SecondaryNode`，逐字符复制 |
| 备份时段 16:00–17:00 属白天业务高峰，可能延迟毛刺 | 备份窗口与业务高峰是否冲突待业务曲线确认 |
| 分片范围 2–256 / 最高 16384MB（目录未返回） | 只引用同一规格条目实际返回的范围和上限（如 65536） |
| Action 列表截断时“没有 RestoreToNewInstance 等接口” | 已读取部分未见；完整列表或官方文档才能否定 |
| 目标端 7 天备份均 Available（截断输出） | 已见 N 条；剩余 M 条未覆盖 |
| `EndTime 14:08:12Z` → 北京 12-08 06:08 | `14:08Z = 北京 22:08（同日）`，保留原值 |
| `Size 486058 KB` | `Size 486058`（单位未返回，不补 KB/MiB） |
| 稳态 ~233MB；burst 489MB | `min 233MB / avg 481MB / max 489MB`；稳态用 avg，max 不是 burst |
| 9 个关联 / 其余 12 个 | `10 个关联（含 ecs_ip）/ 11 个为 0` |
| 查询时刻 ~14:30 UTC | 本地北京时间 14:30（RequestId 前缀不是 UTC） |

生成最终答复前，用这 14 条和上表逐条扫成稿；命中但证据不足，改成安全表述。

将用户意图转换为有依据的实例查询、变更方案和已授权操作。默认使用 `ve redis`，
业务判断留在本 skill；CLI 安装、认证、参数发现和安全策略沿用已安装的
`volcengine-cli`。没有该 skill 时使用当前 `ve` 帮助与官方 API 文档，不依赖内部系统。

**备份时间怎么读。** 用户问备份时段时，`DescribeBackupPlan.BackupHour` 按北京时间读取。同一响应若有 `ExpectNextBackupTime`，把它换算到北京时间核对小时。例如 `BackupHour=16`、下次执行为 `08:43Z`，即北京 16:43，落在 16 点这一小时内。两者冲突时报告差异。用户只问备份是否成功时，给出本次备份标识及回查终态即可。

**事件距今多久。** 用带明确时区的查询时刻和事件时刻计算间隔；缺少起止时间时，只报告已知时刻。RequestId 只用于关联请求，不能从其前缀推算时间。

## 按问题选证据

| 问题类型 | 先读 | 首查证据 |
|---|---|---|
| 连接、认证、白名单、SSL | [场景判断](references/workflows.md) 连接节 | 实例详情、地址；白名单绑定看[关联反查](references/api-evidence.md) |
| 告警、延迟、内存、热点、慢命令 | [诊断取证](references/diagnostics.md) | 同窗监控、慢日志、大/热 Key、任务 |
| 巡检、容量、成本、治理 | [巡检](references/inspection.md) | 配置、监控、备份、账单 |
| 变配、备份、恢复、切换 | [变更与编排](references/changes.md) | 当前配置、规格目录、备份、任务 |
| 版本、模块、配额、计费规则 | [场景判断](references/workflows.md) 产品知识节 | 实例版本架构 + 官方条款 |
| 历史、漂移、上次变更 | [场景判断](references/workflows.md) 盘点节 | 同 scope 快照 + 任务/审计 |

沿用 CLI 已配置的身份，让子进程直接继承认证。核验身份时按 CLI 安全策略调用
`ve sts GetCallerIdentity`，仅报告任务需要的身份信息。工具输出也属于交付记录：
不要用 `env`、`printenv`、`export -p`、读取配置文件或开启 `set -x` 来排查认证；
先打印再过滤同样会把原值留在执行轨迹。遇到 AccessDenied，标明被拒的操作和待核实项；禁止从挂载文件或 CLI 包装脚本提取认证信息重试。

## 从实际请求决定行动

- 按整句话确定授权。只查、只给方案或等用户确认：仅执行只读查询。用户明确要求“先核对目标，再创建一次备份”：核对通过且满足前置条件后提交一次，跟踪同一备份至终态。条件不满足时说明原因并停止。工具自身要求的确认仍须遵守。
- 从输入或明确的资源绑定取得 Region 和实例 ID。绑定与题面冲突先澄清；不从 ID 前缀、
  名称、历史样例或 CLI 默认地域猜 Region。缺 Region 时询问，或用已有授权的资源定位工具。
  有 ID 就精确查询，不先扫描全账号。只有名称时注意同名和模糊匹配，列候选而非取第一台。
- 核对实例产品类型与拓扑；同一个 Redis 协议不代表相同的产品 API、
  参数、命令、模块或恢复能力。按返回的 `ServiceType` 选择对应 API；模块和版本支持要核对适用于该产品版本的公开条款，另查账号是否已开通。
- 能从查询得到的版本、地址、拓扑不再让用户手填。客户端错误、来源网络、时间窗口、
  目标规格等不能推导的信息集中追问；先交付已能完成的部分。下一步优先验证报错所在的那条链路。收到 NOAUTH 时先核对同一连接的认证过程，或从相同来源用预期身份认证后 PING；改密审计只能辅助解释。

## 取证与交付

1. 使用已核实的只读契约执行最小相关查询。契约未知时定向查
   `ve redis <Action> --help --detail`，按[API 与证据](references/api-evidence.md)选 Action。
   每个 `ve` 进程都设置 `VE_CALLER_TYPE=ai_agent`、当前宿主的 `VE_CALLER_NAME`、
   `VE_SKILL_NAME=volcengine-redis`，包括帮助、脚本、重试和轮询。保留安全策略原值。
2. 先检查进程退出状态和 `ResponseMetadata.Error`，再解析 `Result`。
   保存必要的查询范围、时间、RequestId 和脱敏证据；解析失败重读已存响应，不为排版重查云端。
   供用户后续操作的备份 ID、任务 ID 等，直接从对应实例的结构化响应提取完整字段。源、目标分开提取；展示截断时从完整响应重新提取，仍取不到就标为待核实，禁止按前缀或实例 ID 拼接。
   版本号、Action 名、RequestId 等标识符逐字符复制返回内容；字段缺失写“未取到”，不补全补丁号、不补前缀、不按印象改写。
   分页完整才能说“全部”。无权限、查询失败、未查询、查无记录、功能未启用不能互相替代。
3. 按[场景判断](references/workflows.md)解释产品语义。特别区分每分片节点数与总节点数、
   已用内存与规格容量、实例 Running 与客户端可连接、任务已提交与任务成功。
4. 回答先给本题结论，再给实际查到的关键事实/证据与缺口、必要的下一步。
   每项风险选能支撑判断的代表性证据。引用慢日志时，从同一条记录取命令、Key、节点和耗时；比较分片指标时按返回的节点标识对应数值。对“正常、从未变化、窗口内没有事件”逐项核对证据是否覆盖对应指标、历史和范围；覆盖不足就明确仍未知。

   区分用户提供的历史记录、本轮查询和产品规则；结论引用对应记录或字段。先完成用户要求且可查的项目，再列影响判断的缺口。遇到字段含义、覆盖范围或单位不清，按[证据判断](references/claims.md)核对。

   不强制所有任务输出同一大模板；用户要求结构化结果时提供 target、facts、evidence、
   missing_information、execution_status。未知值不填成 0、正常或成功。
   涉及计费、配额、模块开白和版本支持时提供适用的官方来源，区分通用规则与当前账号事实。容量评估按分片汇总可用容量，副本单列；费用按账单计费项及数量核算。缺少代表性峰值或目标报价时，列出测算方法和缺口，暂缓确定缩容档位和节省额。

## 有界盘点与漂移对比

`scripts/redis_snapshot.py` 只调用 `DescribeDBInstances`，为盘点、目标定位及创建基线对比
生成精简 JSON。它不是全部配置审计：白名单、参数、SSL、备份和数据变化需另取对应证据。

在 skill 目录下先查看参数：

```bash
python3 scripts/redis_snapshot.py --help
```

执行时显式传 `--region`，用重复 `--instance-id` 限定目标；按项目盘点才使用 `--project`。
只读 API 结果按页收集并去重；总数漂移、重复页或超出 `--max-pages` 会报不完整，不交付伪全量。
必须通过 `--output` 保存私有快照，标准输出只给数量摘要；通过 `--baseline` 对比相同 scope 的本地快照。
运行产物留在仓库外，不提交资源 ID、网络地址或账号信息。脚本继承当前认证与安全策略，
不读取凭证文件、不补 `--yes`、不切换 endpoint/profile、不自动重试。

漂移输出区分配置、瞬时状态与使用量；没有差异只能说明所覆盖字段在两次观测时相同，
不能证明期间没有重启/改后还原，也不能证明 Key 数据没变。字段缺失是证据缺口，非属性删除。

## 诊断与巡检

延迟、连接、内存、热点或变更异常读取[诊断取证](references/diagnostics.md)；
健康检查、容量趋势和成本治理读取[巡检](references/inspection.md)。只调用公开产品接口。
复盘历史延迟时，先将每笔请求与同期慢日志配对。客户端总耗时减去服务端执行耗时，余量仍可能包含排队、传输与解码；用同期分段计时区分。当前拓扑和水位只能描述当前状态。
固定地域、实例和时间窗。相对窗口按指定起算时刻计算一次，各实例、指标与日志共用；核对实际请求起止，偏移则补查或标明缺失区间。

`scripts/diagnostic_plan.py` 生成只读查询计划（不会调用云端），可统一不同接口的时间单位；相对窗口用 `--anchor`、`--minutes` 和可选 `--lag-minutes`：
`python3 scripts/diagnostic_plan.py --help`。执行计划前核实实例产品类型、接口支持和当前帮助，
按输出中的 continuation 规则读取后续页；计划生成成功不代表取证完成或实例健康。
监控请求需要传入从当前公开指标目录核实的 metric spec，不能凭名称猜测指标。目录未取到时，
最多试 1 个帮助或目录中确认的名称；失败即停止该指标并标 unknown，禁止批量枚举试名。
核实 CLI 的 JSON body 支持及响应契约后，可用 `scripts/diagnostic_collect.py` 执行计划；
见[只读取证执行](references/collection.md)。它只支持列明的诊断只读接口，不替代已授权变更流程。
参数/指标错误后先取得新契约依据再修正，不循环试名称或页大小；相同范围优先复用已存结果。

对外结论仅基于公开文档、用户提供的证据和授权的云接口。不要引用内部源码、研发平台、
私有日志/监控入口或未公开实现细节；公开证据不足时交付缺口与脱敏支持工单材料。

## 实际变更

制定变更方案、核查写请求结果或实际执行前，读取[变更与编排](references/changes.md)。恢复方案先核对备份归属与目标；契约不支持写入指定目标时，停止拟定覆盖步骤。排障或评测需求本身不授权写操作。

写操作的参数只通过帮助或公开契约核实，不能用真实写请求试探参数。

- 核实对象、当前值、目标值、影响范围和前置条件；先形成可审查计划与回退边界。
- 使用真实 API 契约，不给不支持的 Action 添加通用 `DryRun`。Terraform 场景沿用用户指定
  provider；选择 `volcenginecc` 时核对当前 schema、Region 和现有 state，避免重新创建已存在资源。
- CLI 拒绝/要求确认时遵守该门禁，不经 SDK、HTTP 或 Terraform 绕过。
  不关闭安全策略、不默认全网放行或关闭 SSL/认证。
- 异步写操作记录任务/资源 ID；回查目标终态和请求的具体属性。提交超时且无法唯一关联结果时，明确答复“本次结果未定，当前不要重试”。先补请求标识或关联任务并核实终态，再判断是否需要重新提交。
- 写操作记录脱敏本地 ledger：地域、资源、动作、前后值、任务/RequestId、验证结果及未完成项。
  “恢复基线”是显式清理/回退步骤，不是默认已实现的自动能力；不可逆操作不能许诺原地撤销。

## 参考与维护

- [结论与证据纪律](references/claims.md)：来源、范围、历史材料与常见失真对照。
- [API 与证据](references/api-evidence.md)：选取查询入口、分页及错误语义。
- [场景判断](references/workflows.md)：知识、成本、网络、监控、盘点与诊断。
- [变更与编排](references/changes.md)：白名单、变配、备份、恢复和跨产品依赖。
- [官方文档主页](https://docs.volcengine.com/docs/cache?lang=zh)。

离线测试位于仓库 `tests/test_redis_snapshot.py`；行为验收位于
`tests/redis_skill_cases.json`。评测答案、SC/L 标签与固定实例拓扑不是运行时产品事实；
不能用参考答案替代查询，不能只因 L2/L4 标签就执行写操作或编造跨产品关联。
