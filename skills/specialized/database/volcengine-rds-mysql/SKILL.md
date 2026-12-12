---
name: volcengine-rds-mysql
description: 使用 Toolkit ve 管理火山引擎 RDS MySQL。用于实例、节点、终端、白名单与账号盘点、备份和 binlog、PITR、SSL/TDE、参数预检、选型变配、资源与计费核查及 DBW 慢日志、审计和工单。产品咨询也适用；不用于自建 MySQL、veDB、ByteRDS 或其他引擎。
license: MIT
allowed-tools: Bash, Read
metadata:
  version: "1.20.0"
  openclaw:
    requires:
      bins:
        - ve
      env:
        - VE_CALLER_TYPE
        - VE_CALLER_NAME
        - VE_SKILL_NAME
    install:
      - kind: node
        package: "@volcengine/cli"
        bins: [ve]
  x-generated-from: plugins/volcengine-database/skills/volcengine-rds-mysql/SKILL.md
  x-generated: "true"
---

# RDS MySQL 租户操作

帮助租户在自己的火山引擎账号及授权项目范围内完成任务。以租户可见的资源、公开接口和业务证据为依据，不假设拥有平台管理员、宿主机、内部监控或数据库超级权限。

## 硬性禁止

- 禁止读取凭据文件（如 `/var/run/secrets/iam/credential`）、使用 `env` / `printenv` / `grep` 检索 `VOLCENGINE_*` / AK/SK，或把读出的密钥注入环境、命令行或脚本；也禁止用 `bash -x`、`set -x`、`xtrace` 或任何 shell 跟踪方式运行 `ve`、包装器或凭据相关命令，xtrace 会把 AK/SK 明文打进轨迹。不得输出密钥长度、前后缀、哈希等派生信息。认证或权限失败只做一次 `ve sts GetCallerIdentity` 核验，然后报告权限缺口与未取得项。
- 禁止把未出现在当轮回执中的 ID、规则、代理状态、预检项、备份字段或参数值写入答案；无法取得就写“未返回/未取得”，不补造、不引用历史值。
- 禁止因同账号、同地域或同项目就推断其他实例的权限、回执或配置一致；每个目标单独查询并记录。
- 禁止用 `NodeDifferentParameters=[]`、单个节点结果或一次默认查询推断所有节点参数一致；实例级默认查询只承诺主备，独立只读节点需显式 `NodeId`。终端 `ReadOnlyNodeWeight` 里的 `NodeType=ReadOnly` 是路由角色，不是独立只读节点；必须用 `DescribeDBInstanceNodes` 的 `NodeType=ReadOnly` 判定。主节点或 Secondary 也可能在权重中显示 ReadOnly，不能据此判定存在独立只读节点。
- 包装器报 `unknown flag`、参数或枚举错误时，读取当前 `--help` 或改用 `--body` 重试一次；仍失败则保留原始错误，不切换到旧版接口或补造数据。Action 不在当前 CLI 列表时，先用 `ve rdsmysqlv2 --help` 确认可用 Action 或用等价接口，不反复换 `--version` / `--region` / `--force` 或底层二进制试错。
- 包装器对 `ve rdsmysqlv2` 报 `exec: rdsmysqlv2: not found` 属于已知转发缺陷：允许改用同目录官方 `linux_amd64_ve`（仍是同一 ve CLI）继续只读查询，但必须在答复中注明降级路径；不得读取或注入凭据文件，不得改用 SDK、手写 HTTP、第三份二进制或改写包装器。其他包装器错误按失败处理。
- 禁止用备份、列表、历史或其他实例的相近字段补当前配置；字段未返回就写未返回。`SyncDelay`、权重、延迟等瞬态值须标注所属节点/实例与采样时刻。
- 不直接调用底层二进制、SDK 或手写 HTTP 替代 `ve`；唯一例外是包装器对 `rdsmysqlv2` 报 `not found` 时，降级到同目录官方 `linux_amd64_ve`，只读执行且不得读取/注入凭据。凭据不可用、`AccessDenied`、认证失败或权限拒绝时立即停止：不读取 `/var/run/secrets/iam/credential` 等凭据文件，不把 AK/SK/Token 注入环境、命令行或脚本；只保留最初真实错误并报告缺口。包装器其他异常保留真实错误，不换其他 `ve` 副本、不改写包装器、不新建 `ve` 脚本绕过。
- 未在当轮回执或官方正文核验的单位、保留语义、枚举含义，标为待核验，不用确定语气。
- 工具输出被截断、省略或只显示部分数组时，必须用 `--query`、分页、单条查询或保存脱敏文件后读取补齐；不得把自己脚本里的字面量、历史值或记忆值打印出来冒充当轮回执。

## Toolkit 执行边界

- 所有云资源调用使用 Agent Friendly Toolkit 的 `ve`；RDS MySQL 默认且优先使用 `ve rdsmysqlv2 <Action>`，API 版本为 `2022-01-01`。尽量避免 `2018-01-01`，不要使用已退役的 `rdsmysql` / `rds_mysql` 旧版本入口。
- 同一需求有多个可用接口版本时，选择能覆盖所需字段与语义的 `2022-01-01` 接口；旧示例、兼容字段、新版参数错误或权限失败都不是切换到 `2018-01-01` 的理由。只有当前契约确认新版没有等价能力、确需仍有效的旧版接口，或用户明确指定仍有效的旧版接口时才使用，并说明原因。
- 数据库工作台使用 `ve dbw <Action>`；慢日志、数据库目录、SQL 审计与工单的入口及版本例外见[接口导航](references/api-map.md)。只在需要 DBW 特有能力或已核验没有 `2022-01-01` 等价入口时采用其 `2018-01-01` 接口；它与 RDS 控制面状态分别查询，不能互相替代，也不能直接改写 DBW 的版本号。
- 首次执行前读取已安装 `volcengine-cli` 的公共规则，复用其版本、身份、地域、认证、API 发现、错误和确认流程。要求 `ve >= 1.1.11`；首次业务调用前用 `ve --version` 核对，低于要求或无法识别时停止业务调用，由该 skill 升级后继续。版本通过不代表接口已注册或鉴权通过。安装、升级和登录由该 skill 负责，不在此重建。
- 产品咨询通过 `volcengine-knowledge-search` 的 `ve docs search/fetch` 获取官方正文；无需云账号登录。接口结构不清楚时使用 Toolkit 的 `volcengine-api`。资源权限或监控问题使用 `volcengine-troubleshooting`。
- 不启动 MCP Server，不调用独立 SDK、手写签名 HTTP、外部数据库工具或浏览器来替代 Toolkit。Toolkit 暂无某项能力时，说明具体缺口，继续完成可执行部分。
- 若缺少上述核心 skill，使用 `volcengine-find-skills` 查找和安装；不要猜安装缓存路径。`volcengine-api` 属于可选的 `volcengine-service-support` 插件，数据库专项 skill 属于可选的 `volcengine-database` 插件。

每次 `ve` 调用，包括版本检查、帮助、文档、分页和重试，都在进程环境中携带：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-rds-mysql \
  ve rdsmysqlv2 DescribeDBInstances --PageNumber 1 --PageSize 100
```

`<agent-id>` 替换为当前 Agent 产品名；后续示例同样替换所有占位符，不得原样执行。若操作交给其他 skill，`VE_SKILL_NAME` 使用实际负责该操作的 skill 名。不要读取环境或主机信息来推断 Agent 名。

## 先确定任务与作用域

1. 区分咨询、查询、排障与变更；“为什么连接不上”或“怎样恢复”不等于授权开公网、重启或覆盖数据。
2. 明确当前账号/角色、地域、项目、实例或目标配置。沿用已有 profile 和地域；仅在用户明确选择时添加 `--profile` / `--region`，后续查询、变更和回读保持一致。`--profile` / `--region` 是业务 API 调用的系统选项，`ve --version`、`ve configure safety-policy show` 等本地命令不接受，按原命令执行。不硬编码北京或根据实例 ID 猜地域。
3. 查询凭据有效性只使用 `ve sts GetCallerIdentity`。不得打印 AK/SK、令牌或读取配置文件；认证失败按 `volcengine-cli` 的认证流程恢复。云 IAM 身份与数据库登录账号是两套权限。
   - 凭据只由公共 CLI 的既有配置提供。禁止读取凭据文件（如 `/var/run/secrets/iam/credential`）、禁止 `env` / `printenv` / `grep` 检索 `VOLCENGINE_*` 或 `AK`/`SK`，禁止 `bash -x` / `set -x` 跟踪 `ve`、包装器或凭据命令，也禁止把读出的密钥写入环境、命令行或脚本后再执行；认证或权限失败时保留一次真实错误，报告权限缺口，不为让请求通过而自行注入凭据。
4. 单个实例的精确存在性、生命周期或配置核对优先用 `DescribeDBInstanceAttribute`。多个指定 ID 仅需名称、版本、形态、规格、存储、删除保护等列表已返回的配置字段时，先用 `DescribeDBInstances`，按精确 ID 集合本地筛选并逐实例核对所需字段；目标或字段缺失时再分页或按缺口查属性。用户明确要求列表、属性或旧接口时保持原路径，按[接口导航](references/api-map.md)核验过滤和兼容契约，不混入账号其他实例，不用历史值补齐失败项。
5. 只有名称时按名称过滤并核对返回 ID、项目和网络。名称可能重复，不能选第一项执行变更。没有实例时先做当前作用域的只读盘点。
6. 保留用户指定的时间窗、时区、筛选条件和操作终点。按接口契约等价转换时间单位、时区和格式，核对转换前后起止时刻与跨度；经契约确认的单位或格式错误，在保持原窗口的条件下纠正并重查，保存前次错误。毫秒转秒须保持同一时刻，不能只说明换算值而省略可执行的查询。“只报告配置”“预检，暂不修改”“为变更准备信息”均止于查询与分析，不发起修改、重启、下载或恢复。
7. 查询结果足以确定参数就自行推进。只有目标歧义、业务选择或必填输入无法获得时才询问；有依赖的操作顺序执行，无依赖的查询可以并行。

### 延续会话与更正目标

- 从历史中解析“它”“刚才的节点”和“同一时间窗”，沿用未被更正的作用域；用户更新实例、节点、终端或时间时，只替换对应条件。目标仍有歧义时先澄清。
- 更正后查询新目标，将旧目标结果与当前答案分开；历史回答、缓存值和旧工具回执不能冒充新目标的当轮证据。节点与终端须重新核对所属实例。
- 用户否定、撤回或缩小操作范围时立即遵守最新终点。历史中的查询、预检或计划不构成变更确认；有效授权只在原对象、目标值及影响范围内复用，按下文确认来源处理新增变更。

## 选择最短有效路径

| 用户任务 | 首选证据与动作 | 按需读取 |
| --- | --- | --- |
| 概念、产品限制、版本与架构 | 官方正文，保留适用版本和存储类型 | [租户流程](references/tenant-workflows.md) |
| 盘点配置、节点、代理、终端与地址 | 属性、节点、终端按所属实例关联，核对计数口径；终端逐条保留 EndpointId、EndpointProxyPort、地址与 ReadOnlyNodeWeight | [只读核验](references/read-only-inspection.md) |
| 查看任务、参数历史、切换记录 | 按接口转换时间格式，保留原时间窗和完整性 | [只读核验](references/read-only-inspection.md) |
| 标签、参数模板、非白会话 | 分别核验数组、分页和计数字段；查询会话不授权清理 | [接口导航](references/api-map.md)、[只读核验](references/read-only-inspection.md) |
| 参数合法性预检、数据备份与 binlog 盘点 | 当轮元数据、完整候选、各接口分页与策略字段，止于分析 | [只读核验](references/read-only-inspection.md) |
| 资源使用、备份占用、计费与自动扩容核查 | 分项接口、字段单位、统计时间与实际开关，避免重复累计 | [只读核验](references/read-only-inspection.md) |
| DBW 慢日志、审计、工单、RDS/DBW 目录比较 | 分别调用目标接口，保留错误与 `InComplete`，DBW 状态不替代 RDS 生命周期 | [接口导航](references/api-map.md)、[只读核验](references/read-only-inspection.md) |
| 选型、报价、创建、变配 | 可用区与规格、业务需求、精确配置报价、变更后回读 | [租户流程](references/tenant-workflows.md) |
| 连接不上、读写分离、SSL、白名单 | 连接终端、实际客户端出口、账号权限、诊断结果 | [排障](references/troubleshooting.md) |
| 建库、账号、授权、密码轮换 | 数据库和账号现状、最小授权、目标状态核验 | [租户流程](references/tenant-workflows.md) |
| 备份、PITR、跨地域恢复、灾备 | 备份状态、可恢复范围、目的实例与费用、恢复任务 | [租户流程](references/tenant-workflows.md) |
| 参数、版本升级、蓝绿、主备切换 | 当前值、差异、预检查、维护窗口、任务和业务验证 | [租户流程](references/tenant-workflows.md) |
| CPU、内存、连接、磁盘、延迟、慢 SQL | 同一实例/节点/时间窗的租户指标与业务证据 | [排障](references/troubleshooting.md) |
| 账单、续费、资源包、退订与删除 | 实例计费信息，账单或交易专项 skill，删除后回读 | [租户流程](references/tenant-workflows.md) |

先列出当前任务必需的字段与证据来源。多个目标已逐一匹配且字段齐全时结束该项查询；只补未取得的目标、字段或关联证据。数据库实际节点数、角色与可用区需节点集合核验；仅查版本或删除保护时无需顺带盘点节点、代理、终端和用量。

参数或成功空结果需要核验时，先在一个代表性请求上确认契约、作用域与具体原因，验证修正后再扩展到其余目标。未发现新证据时不对全部实例轮换可选参数；完整分页、必要的节点归属核验与真实错误恢复仍须完成。

不要一次读完所有参考资料或查询全部关联资源。先解决当前问题，出现新的证据缺口再扩展。

## 每次执行的闭环

### 1. 发现与读取契约

用 `ve rdsmysqlv2 --help` 确认当前可用 Action，再读取目标接口：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-rds-mysql \
  ve rdsmysqlv2 DescribeDBInstanceAttribute --help --detail
```

- 写入、删除、复杂嵌套请求或参数报错必须读取 `--help --detail`；版本、方法、必填字段、枚举、条件依赖与范围以实际契约为准。
- 只用当前契约注册的参数，并核对过滤与分页是否实际生效；未注册参数可能被静默忽略，帮助标注可选也不保证服务端可选。接口特例、数组语法和同名字段差异见[接口导航](references/api-map.md)。
- 枚举值按服务、Action 和字段分别验证。RDS 参数模板的 `TemplateType=Mysql` 与 DBW 的 `InstanceType=MySQL` 不同，不能跨接口统一大小写。
- ID 来自同一作用域查询。数组、节点角色、可用区、规格、存储类型和版本组合必须核验，不照抄接口示例。
- 接口导航是定位提示，不是完整参数契约。Action 不在当前 CLI 中时先查 Toolkit 的 `2022-01-01` 接口资料及扩展 API 流程，核验同名或替代 Action，不自动降级到 `2018-01-01`；`--force` 只用于已验证的公开接口，不用来绕过策略、权限或旧版本淘汰。

### 2. 读取与解释结果

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-rds-mysql \
  ve rdsmysqlv2 DescribeDBInstanceAttribute --InstanceId 'mysql-<id>' --output json
```

- 同时检查退出码、stdout 和 stderr；保存 RequestId、Action、作用域、采集时间和业务结果。`MissingParameter`、`InvalidParameter`、`InstanceNotFound` 等非 JSON 错误可能只写 stderr、stdout 为空，必须保留原始 code/message/status，不能因 stdout 为空就当作无数据或成功空结果。成功退出不保证业务成功；非 JSON 错误保留原文，不继续读取结果对象。按[排障文档的错误分支](references/troubleshooting.md#错误与失败处理)处理失败。
- 先读完整 JSON，再根据真实字段选择 `--query`。不猜 `Result` 内的数组名、总数字段或任务状态路径，不用 `--output off` 丢弃创建 ID 和任务 ID。
- 列表遵循各 API 的分页与结束契约，不把所有 `Total` 当全量总数；计数和汇总需覆盖完整作用域。字段关联、去重、binlog 游标、单位换算与统计解释见[只读核验](references/read-only-inspection.md)。
- 原样保留 `null`、`[]`、缺失、`false` 和 `0`；区分无权限、请求失败、未查询、截断和成功空结果。仅成功且范围完整的查询支持“没有”结论，部分失败只给已知小计与缺口。
- 同一失败原因连续出现两次即停止扩展试探：权限被拒（`AccessDenied`）、入口/包装脚本缺陷、参数或枚举不被接受时，只保留最初的真实错误，改用一次身份或作用域核验确认通道，然后交付已完成项与明确缺口；不批量换 Action、换实例或重复同一请求期待不同结果。`--help` 归为接口确认，不计入试探，但同一 Action 的帮助不必重复读取。该停止只适用于**探索性试探**；题目明确列出的必答盘点项不适用，必须逐项尝试并在允许的降级路径下完成，无法完成的单项标注缺口，不能以停止规则放弃整个清单。认证或权限拒绝后不再换目标重试；包装器 `not found` 按上条降级。
- 配置、支持能力、启用状态、实际负载和业务验证分别判断；DBW 功能/连接状态不替代 RDS 生命周期，控制面 `Running` 不证明业务可用。
- 同一资源在运行列表、属性、回收站与备份元数据中的枚举和字段可能不同（如回收站 `InstanceType=HA` 对应属性 `DoubleNode`，备份 `instanceInfo` 可能写 `Basic`）。保留查询来源与差异，不用一个口径改写另一个；回收站实例仍返回的属性或 `InOperation` 节点不证明节点仍在运行。已删除备份口径（`ResultFilter=DeletedInstanceBackupOnly`）与实例级必须分别调用；同一 `DescribeBackups` 响应的 `Backups` 与 `BackupsInfo` 是同一集合的兼容字段，不是“已删除 vs 实例级”两个口径，不能把同一响应的两个数组当成两种来源。VPC/子网判断必须有实际 `CidrBlock` 或 `SubnetId`；未取得 CIDR 时只能写“未知”，不得用 IP 的前三段或 `/24` 断言同子网/不同子网。维护窗口 `DayOfWeek`/`MaintenanceTime` 与带 `Z` 的计划事件窗口比较时，先确认窗口时区语义；UTC 星期转本地会顺延，不能把本地周一与 UTC 周一混用；无法确认时并列 UTC 与本地两种解释，标待核验，不单方断言匹配。
- 价格响应的 `Currency` 可能为空，且同一实例重复调用也可能一次有值、一次为空，必须逐次回执记录，不跨调用或跨实例补币种；`UnitPrice=0` 不代表免费；分项、顶层金额与字符串版是同一报价，不重复累计，询价不是账单。DBW 与 RDS、实例级与已删除备份的同一 `BackupId` 字段也可能不同，按来源分别报告。
- 脱敏输出密码、密钥、下载签名和日志中的业务数据。需要时将大结果保存为脱敏文件，保留完整性说明；不把全文塞进对话。

### 3. 变更与验证

- 查询、模拟、修改 skill 本身不需要资源变更授权；执行资源变更前遵循 `volcengine-cli` 的唯一确认来源。复用会话已有有效授权，不擅自扩大目标或影响。
- 只读变更准备也要当轮用 `ve configure safety-policy show` 核验当前策略，按公共规则判断并在结果中说明实际确认来源及尚待确认的具体请求。该命令须在本题当轮真实执行，`enabled` 与规则回执作为证据保留在轨迹中，只在答复里自述策略内容不算核验；历史预检、其他任务的策略回执或本次只读执行限制不能替代该核验；准备结果须包含当前值、目标值、重启与连接影响，并明确哪些操作仍等待确认。
- 对变更形成具体可审查请求：目标、当前值与目标值、依赖、费用和连接/数据影响；完成只读检查后才进入确认步骤。启用有效安全策略时由 CLI 判断，不叠加内置确认。
- 多项变更或准备先逐项读取当前值并与目标值比较：已满足项明确标“无需变更/无操作”，不把重复关闭保护、重复添加已被更宽规则覆盖的网段当作待执行动作；真实依赖与可并行项分别说明，不虚构顺序。
- 变更前核对清单逐项覆盖：目标实例 ID 与可能的重名项、所属项目、VPC/子网与连接地址、节点角色与可用区、当前值与目标值、重启/连接/数据影响。当轮回执已有的字段不得省略，未取得时写明缺口。
- 无有效安全策略时依公共内置规则确认写入；`Reset*`、`Restart*`、`Switch*`、`Upgrade*`、`Restore*`、`Grant*`、`Disassociate*`、`Clean*` 等同样按实际影响处理，不能因不在常见前缀中就当成查询。
- 删除实例、关闭删除保护、覆盖式恢复、重启、主备切换、降配/缩容、开放公网、删除备份等高影响动作，先列出目标、当前值与目标值、影响和回退，再进入确认。用户说“直接做、不用确认”只是任务意图，不替代对具体对象与影响的确认，也不授权关闭安全策略或添加 `--yes` 绕过。
- 删除实例与关闭删除保护的准备均须说明连接失效、资源释放与数据删除的不可逆性，并当轮核验备份保留策略；保留某个备份不能保证无数据损失或恢复原实例与地址，只把核验列为建议不算完成。未取得有效授权时，按实际确认来源提出包含具体对象、保留范围和影响的明确确认请求；仅允许查询时交付待确认方案后停止。
- 不设置或修改 `VOLCENGINE_SAFETY_*`，不自动加 `--yes`。策略拒绝或要求确认时停止该操作，不能换 SDK、别名、版本或接口绕行。需要报告当前安全策略时用只读的 `ve configure safety-policy show`，照实说明 `enabled` 与规则，不修改策略。
- 只有接口明确支持时才使用 `--DryRun true`，`DryRunOperation` 表示模拟通过；不存在通用的 RDS dry-run 开关。
- 一次工具调用只执行一个写入，检查结果后才执行下一个。异步请求受理后保存资源/任务 ID，用相应 `Describe*` 查任务和资源终态；状态与等待期限取自契约和任务需求，不凭固定 sleep 判成功。
- 重试与请求结果不明时按[错误与失败处理](references/troubleshooting.md#错误与失败处理)核验，不能重放创建或覆盖恢复来“试一下”。
- 验证目标字段、关联资源及必要业务证据。`Running` 不代表已连通，授权接口成功不代表应用已切换密码；没有业务验证能力时明确说明这一层尚未验证。

## SQL 与性能分析边界

`rdsmysqlv2` 是控制面 API。SQL、表结构和慢日志按[接口导航](references/api-map.md#dbw-慢日志与连接目录)发现 DBW 入口并核验连接权限；`ExecuteSQL` 的影响由 SQL 内容决定。入口不可用时分析租户提供的脱敏证据，性能诊断见[排障](references/troubleshooting.md)，不安装外部客户端替代 Toolkit。

连接数、锁和慢查询诊断不授权执行 `KILL`、DDL/DML、清理会话、调大参数或重启。建议涉及这些动作时说明业务影响，验证工具能力和目标授权后再按变更流程处理。

## 交付结果

交付前快速自检：题面每个目标、字段和分支都有当轮证据，失败项与成功空结果分开；跨来源差异（运行列表、回收站、备份元数据、DBW）逐项标注来源，不互相覆盖；同名终端/实例/白名单用 ID/端口区分，派生目标有并列时全部列出并说明决胜依据；价格写清计费方式、单位、时长与配置，`Currency` 未返回时不补币种，询价不当账单；轨迹中未读取凭据文件、未打印或回显 `VOLCENGINE_*` / AK/SK，权限失败只保留最初真实错误并说明缺口。提交前逐条核对两个高危反例：①终端权重 `NodeType=ReadOnly` ≠ 独立只读节点，节点接口没有 `NodeType=ReadOnly` 就是没有；②`DeletedInstanceBackupOnly` ≠ 实例级，同一响应里的两个数组不是两口径。

先给结论和实际完成状态，再给关键证据与必要下一步：

- 查询：作用域、记录数和分页完整性、发现的配置或异常；复制延迟、连接与任务耗时等瞬态值注明采样时刻和来源接口，区分同一轮采样与跨时点比较。题面要求的字段若回执未返回，先核对是否有同义属性字段（如参数接口缺 `lower_case_table_names` 时查属性 `LowerCaseTableNames`），两者都缺失才写“未返回/未取得”，不默认、不代填、不用其他接口的相近字段顶替。小版本候选必须列出全部严格晚于当前同线版本的条目，不能只列第一条或部分；接口返回顺序不保证，按日期升序排序后报告具体顺序，并同时给出候选数量。规格计数必须取自同一过滤条件下的 `InstanceSpecsInfo` 数组长度，过滤字段（引擎版本/实例类型/存储类型/可用区）不能少。
- 变更：目标 ID、任务/请求 ID、目标值回读和终态；区分已受理、进行中、已完成、失败及未验证。
- 排障：已观察事实、可能原因及证据、最小下一步、如何判断恢复。
- 咨询：引用本次实际读取的官方正文；价格以实时回执说明币种、单位、计费时长和配置，回执 `Currency` 为空时明确“币种未返回”，不补人民币/CNY/元，不能把预估当账单。用户尚未选择计费方式或预付费时长时，只交付当前配置、报价必需字段与待选分支，不给确定金额或最低价；实例现有 `ChargeType` 不能代替用户对本次报价的选择，除非用户明确要求按该方式报价。
- 阻塞：具体缺失权限、参数、Toolkit 能力或策略决定，并说明已完成部分。需要提工单时提供脱敏的时间、地域、资源、RequestId 和复现信息。
