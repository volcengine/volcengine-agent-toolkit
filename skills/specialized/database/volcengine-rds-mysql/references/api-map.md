# Toolkit MySQL 接口导航

默认且优先使用 `ve rdsmysqlv2 <Action>`，API `2022-01-01`；尽量避免 `2018-01-01`。本表未单独标注服务的接口均按 RDS MySQL `2022-01-01` 发现和调用。本表帮助按任务发现接口，不承诺每个版本、地域、存储类型或账号都开放全部功能。执行前用当前 `--help --detail` 验证，遇到差异以当前契约和公开文档为准。不要把 Action 名中的“诊断”“预检查”自动理解为只读。

所有调用遵循主 skill 的调用方标识、作用域与确认规则。此处集中输入契约与返回位置；字段含义、单位、去重与完整性见主文链接的只读核验，失败处理见排障文档。

- 以 PascalCase 传业务字段，以小写传系统选项。`--body` 的 JSON 不能混用其他 API 业务参数，可以同时传系统选项。数组参数用 JSON 数组，如 `--InstanceIds '["mysql-<id>"]'`；逗号分隔字符串会报 `expected JSON for array`。仅在接口注册对应字段时使用，不把数组语法当作支持批量过滤的证据。

## 接口版本选择

- 有 `2022-01-01` 同名或替代接口且覆盖任务所需字段、过滤和结果语义时，优先使用新版；替代接口的参数、时间格式、分页和返回路径须重新核验，不能照搬旧版契约。
- 新版 Action 未注册时先查其公开接口与 Toolkit 扩展能力；参数、鉴权、地域或安全策略错误按对应错误处理，不通过切换到 `2018-01-01` 重试。
- `2018-01-01` 仅保留给已确认没有新版等价能力且任务确需的有效接口，或用户明确指定的有效旧版接口。保留所用 Service、Action、Version 和原因；已退役入口不在此例外内。
- Action 弃用与 API 版本不同：旧聚合详情的兼容查询也先核验 `rdsmysqlv2`，不能仅因 Action 较旧就选择 `2018-01-01`。

## 输入与返回的易错点

- `DescribeAllowLists` 的业务字段 `RegionId` 与 CLI 系统选项 `--region` 分别处理。当前契约说明未传 `RegionId` 会返回空列表；查询某地域的白名单时两者使用用户已选择的同一地域，并核对项目权限。该接口当前没有分页参数和 `Total`，账号级查询一次返回 `AllowLists` 集合，按数组长度统计并说明范围；一次返回可能已达到上限（本次观察 100 条），不能仅凭该数组声称账号全量。
- 核查实例关联白名单时传 `InstanceId`；需要匹配 IP/CIDR 或查全网规则时传 `WithIpList=true`，或再查列表详情。未返回规则不能判断来源是否匹配。
- 指定 `InstanceId` 只返回该实例绑定的列表；实例未绑定时返回空集合，不能回退为地域全量列表来推断实例关联，也不能用地域列表中的规则替实例作答。
- 官方[详情接口说明](https://docs.volcengine.com/docs/6313/170653)已将 `DescribeDBInstanceDetail` 标记弃用。新任务按字段使用 `DescribeDBInstanceAttribute`、`DescribeDBInstanceNodes`、`DescribeDBInstanceEndpoints`、`DescribeResourceUsage`、`DescribeDBInstanceChargeDetail`、`DescribeDBInstanceHAConfig` 或 `DescribeDBProxy`；不要把旧聚合详情设为必经步骤。明确要求旧接口的任务保留原请求及实际结果，不把仍可调用理解为未弃用。
- `DescribeDBInstances` 只接受单数 `InstanceId`。按多个 ID 核对时逐个传 `InstanceId`，或先完整枚举再按 ID 本地过滤；`InstanceIds` 等未注册参数可能被静默忽略并返回未过滤列表（exit 0），不能当作批量精确过滤。
- 对回收站实例按 `InstanceId` 调 `DescribeDBInstances` 可能成功返回 `Total=0`；同一 ID 的 `DescribeDBInstanceAttribute` 仍可能返回 `InstanceStatus=Recycled` 与保留配置。成功空、回收站存在与精确查询失败是三种状态，不能互相替代。
- 回收站实例的 `DescribeDBInstanceNodes` 可能返回 `NodeStatus=InOperation` 的残留节点，且只含 `Secondary` 或与属性形态不一致；这些记录不证明节点仍在运行。已删除实例备份的归属在 `instanceInfo`（小写开头），其 `InstanceType` 可能是 `Basic` / `HA`，与属性枚举不同；同一 `BackupId` 的 `DownloadStatus` / `ConsistentTime` 也可能因查询范围不同而不同，按来源分别保留。
- 响应可能同时包含兼容字段，例如 `Instances` / `InstancesInfo`、`Accounts` / `AccountsInfo`、`Databases` / `DatabasesInfo`、`Backups` / `BackupsInfo`、`InstanceParameters` / `Parameters`。先检查类型和内容，确定为同一集合后只选一份统计；不要相加。字段为空、类型不同或内容不一致时保留差异，不强行当作别名。
- 实例详情可能同时返回 `ConnectionInfo` / `Endpoints` 和 `NodeDetailInfo` / `Nodes`。同样按内容核验，不能将兼容字段重复计为更多终端或节点。
- 报价响应可能同时返回数值字段和 `DescribeDBInstancePriceDetailStr` 中的字符串金额。它们是同一报价的不同表达，不能重复累计；结合 `BillingMethod`、币种、数量和 `PayablePrice` 解释价格，不因明细 `UnitPrice` 为零或为空就认定整单免费。`Currency` 可能为空字符串，未返回时不得补“人民币/CNY/元”。
- `DescribeDBInstancePriceDetail` 的 `PostPaid` 不要求 `Period`，`PrePaid` 要求 `Period` / `PeriodUnit`；缺时长时真实错误可能是 `MissingParameter: 缺少PrepaidPeriod参数`，不要默认按月或按年报价。
- 查询过程中资源可能被其他操作释放。列表、属性和节点状态不一致时，用同一 ID 回读并保留采集时间；列表不再返回而属性为 `Released` / `Recycled` 时，按当轮生命周期说明。属性仍可能保留规格、节点数与存储配置，这些不证明节点仍存在或实例仍可用。
- `rdsmysqlv2` 的成功响应可能标记 `ResponseMetadata.Service=rds_mysql`、`Version=2022-01-01`。这是当前服务的响应标识，不是使用退役的 `2018-01-01` CLI 入口的理由。

## 常用只读契约

以下差异已由 Toolkit CLI 详细帮助核验；执行时仍以当前契约为准，不将分页字段移植到其他接口。

规格接口对 MySQL 8.4 的业务值 `DBEngineVersion=MySQL_8_4` 已实测；帮助中的显示文案 `MySQL 8.4` 不应直接当枚举值。使用实例实际返回的版本并核验规格记录的 `DBEngineVersion`，不要依显示名称自行改写。

参数字段定义见[官方说明](https://docs.volcengine.com/docs/6313/170691)，节点标识与候选值判定集中在只读核验的“参数元数据与合法性预检”。

| 接口 | 关键输入与读取范围 |
| --- | --- |
| `DescribeDBInstanceAttribute` | `InstanceId`；属性在 `Result.DBInstanceAttribute`，核对实例 ID、状态及配置；不包含 `StorageUse` 时另查资源使用，不补零 |
| `DescribeDBInstanceDetail` | 已弃用的兼容入口；`InstanceId`，配置通常在 `Result.BasicInfo`，另有节点、终端和代理信息；用于明确指定的历史任务 |
| `DescribeDBInstances` | 单数 `InstanceId` 或 `InstanceName` / `InstanceStatus` 等过滤，`PageNumber` / `PageSize`；集合为 `Instances` / `InstancesInfo` 并配合 `Total`；不带过滤时是当前地域列表，不是题面指定集合 |
| `DescribeDBInstanceNodes` | `InstanceId`；实际返回先检查 `Result.NodeInfos`，核对 `NodeId`、`NodeType`、`ZoneId` 和复制字段 |
| `DescribeDBInstanceEndpoints` | `InstanceId`；按完整终端记录查找目标 ID、名称与默认标记 |
| `DescribeDBInstanceParameters` | `InstanceId`、可选 `ParameterName` / `NodeId`；`ParameterName` 为包含匹配，例如 `connection` 会同时命中 `max_connections` 与 `max_user_connections`，按精确 `ParameterName` 筛选后再取值；未指定节点时契约只承诺主备参数，不代表所有独立只读节点 |
| `DescribeTagsByResource` | 必填 `InstanceIds` JSON 数组、`PageNumber` / `PageSize`（1～100）；集合为 `TagResources`，计数为 `Total`；逐记录核对 `InstanceId`，多标签实例不能只取首屏就宣称完整 |
| `ListParameterTemplates` | `Limit`（1～100，默认 10）/ `Offset`（从 0 起）分页，不接受实例列表的分页语义；类型字段为 `TemplateType=Mysql`，不是 DBW 的 `MySQL`；兼容集合为 `Datas` / `TemplateInfos`，配合 `Total`，按 `TemplateId` 去重；列表的 `ParameterNum` 与 `TemplateParams` 分别解释 |
| `DescribeNonWhiteSessionList` | 必填 `InstanceIds` JSON 数组，最多 10 个实例；结果为 `NonWhiteSessions` 与 `TotalCount`，没有 `Total`；该接口没有分页字段，成功 `null` 与计数 0 分别保留；查询不授权调用 `CleanNonWhiteSession` |
| `DescribeDBProxy` | `InstanceId`；结果在 `Result.ProxyDetail`，读取其中 `DBProxyStatus`、`Charged`、`ProxyResourceInfo.CurrentProxyCpuNum` / `MinProxyCpuNum` / `MaxProxyCpuNum`；代理关闭时为 `Shutdown` 且当前 CPU 为 0 |
| `DescribeBackups` | 常规查询必填 `InstanceId`，缺省返回 `MissingParameter`；仅 `Option.ResultFilter=DeletedInstanceBackupOnly` 时允许省略，并可用 `ProjectName` 限定已删除实例备份。可选 `BackupId` / `BackupStatus` / `BackupType` / `BackupMethod` / `CreateType`，`PageNumber` / `PageSize`（1～1000）；默认按开始时间排序，不是完成时间。`BackupId` 与 `InstanceId` 不匹配时可成功返回 `Total=0` 且不返回数组，不能跨实例取备份；无效实例 ID 的错误与成功空结果分别记录。已删除备份口径的 `DownloadStatus` 可能统一为 `Success`（本轮 1000/1000），不能当真实下载状态；账号级 `Total` 会随备份增长（本轮 1033→1035），页数按当轮 Total 计算 |
| `DescribeTasks` | `TaskId` 或 `CreationStartTime` + `CreationEndTime` 二选一；时间为 UTC `yyyy-MM-ddTHH:mm:ssZ`，单窗跨度不超过 7 天（超过返回 `InvalidParameter`）；`PageNumber` 与 `PageSize` 均必填（缺任一返回 `MissingParameter`）；集合字段为 `Datas`；`DescribeTaskDetail` 结果在 `Result.TaskInfo`；`DescribePlannedEvents` 返回 `PlannedEvents` + `Total`。任务是滚动窗口，同一实例不同起止的 7 天窗口结果可能不同，空结果必须带精确窗口；`TaskId` 前缀可能是本地时间，排序用 `StartTime`（UTC），不能按 ID 前缀混排 |
| `DescribeDBInstanceParametersLog` | `InstanceId`、`StartTime` / `EndTime` 为 UTC `yyyy-MM-ddTHH:mm:ssZ`；使用 `PageNumber` / `PageSize`；集合字段为 `ParameterChangeLogs`，值字段为 `OldParameterValue` / `NewParameterValue`（不是 `OldValue` / `NewValue`），另有 `Status`、`ParamApplyScope`、`ModifyTime`（秒级，可能早于对应任务 `FinishTime`）；该接口没有 7 天限制，7 天限制只属于 `DescribeTasks` |
| `DescribeFailoverLogs` | `InstanceId`、`StartTime` / `EndTime` 为空格分隔 `yyyy-MM-dd HH:mm:ss`（文档写 UTC，本次实例实测按本地 UTC+8 解释，需用 `Details` 内 +08:00 时间戳与 Unix 秒核验）、`Offset` / `Limit`；无 7 天限制；`Datas` 与 `FailoverQueryInfos` 内容重复只计一次；外层 `OldMaster` / `NewMaster` 可能与 `Details` 内 old/new 不一致，以内层为准 |
| `DescribeDBInstanceSpecs` | 可选 `DBEngineVersion`（不传默认 `MySQL_5_7`）、`InstanceType`、`StorageType`、`SpecCode`；规格数组为 `Result.InstanceSpecsInfo`，读取 `SpecCode` 与 `SpecStatus`（见过 `Normal` / `Soldout`）等可用性字段；`SpecStatus` 是当轮可用性，不保证购买或变配成功；无分页参数，一次返回完整数组，不要传 `PageSize` 后假定已分页。计数必须取同一过滤条件下的 `InstanceSpecsInfo` 数组长度；实例为 `LocalSSD` 时必须带 `StorageType=LocalSSD`，少传会混入云盘规格（本轮 8.0/MultiNode/cn-beijing-a 带 `LocalSSD` 为 54 条，Normal 34/Soldout 20；不带存储类型为 153 条，不能混用） |
| `DescribeDeletedDBInstances` | 账号级回收站列表，集合字段为 `Datas`，配合 `Total` 与 `PageNumber` / `PageSize`；`InstanceStatus` 可为 `Recycled` / `Released`，`InstanceType` 可能是 `HA` 等与运行态不同的枚举，`BackupExpirationTime` 是备份保留到期而非实例可恢复时间；与运行中实例列表是两个集合，首屏不含某 ID 不能断言未删除 |
| `DescribeDBInstancePriceDetail` | 必填 `ChargeType`、`NodeInfo[]`（`NodeSpec` / `NodeType` / `ZoneId`）、`StorageType`、`StorageSpace`；`PostPaid` 不需周期，`PrePaid` 需 `Period` / `PeriodUnit`（缺失报 `MissingParameter`，错误可能显示 `PrepaidPeriod`）；结果含 `BillingMethod`（`configuration_hourly` / `fixed_price`）、`ChargeItemPrices`、顶层 `PayablePrice` 与 `DescribeDBInstancePriceDetailStr`；`Currency` 可能为空且同一实例重复调用可能变化，逐次记录，不能补币种 |
| `DescribeDBProxyPriceDetail` | `InstanceId` 必填，`ProxyNodeCustom.CpuNum` 服务端要求合法值；返回 `ChargeItemPrices`（Proxy）与顶层金额、`Currency`。实测 2 CPU 为 0 元免费档，3/4 CPU 才有金额；`Charged=true` 不等于价格大于 0，代理价格与实例报价的币种相互独立 |
| `DescribeDBInstanceEngineMinorVersions` | `InstanceId` / `InstanceIds` 可选；只返回 `KernelVersions` 数组，无分页与 `Total`。即使传 `InstanceId` 也可能混有 5.7/8.0/8.4 条目（本轮 13 条），必须按当前 `DBEngineVersion` 同线过滤并与 `CurrentKernelVersion` 比较 |
| `DescribeReadOnlyNodeDelay` | `InstanceId` 与 `NodeId` 均必填（目标为独立只读节点）；缺 `NodeId` 或传 Secondary NodeId 返回 `InvalidParameter`；只返回 `DelayReplicationTime` 与 `NodeId`，`DelayReplicationTime` 单位为秒、范围 0~604800，0 表示关闭延迟复制（来自 Modify 接口帮助）；这是配置，不是实际复制延迟指标；实际延迟取 `DescribeDBInstanceNodes` 的 `SyncDelay`（毫秒） |
| `DescribeBinlogFiles` | `InstanceId` + `StartTime` + `EndTime` 必填（UTC，单窗不超过 15 天）；可选 `BackupFileNumber`（默认 10，最大 250）与 `Context`（从指定文件的下一条续查）；集合为 `BinlogFiles` + `Context` + `Total`。实测两页各返回一个不同文件且 `Total` 均为 1，尾页为空且 `Context=""`、`Total=0`；不能将首屏 `Total` 当全量终止条件 |

已实测的其他结果容器（按需读取，不复制契约全文）：

- `DescribeDBInstanceAttribute` 的属性对象可含 `HasDisasterRecoveryInstances`、`HasGreenInstance` 等标记，先核对实际字段位置，不在 `Result` 顶层补齐。
- `DescribeDBInstanceChargeDetail` → `Result.ChargeDetail`（`ChargeType`、`ChargeStatus`、`AutoRenew`、`ChargeStartTime`、`ChargeEndTime`、`Period`、`PeriodUnit`、`OverdueReclaimTime` 等）。
- `DescribeDBInstanceHAConfig` → `Result.DataSyncMode` 与 `Result.Nodes[]`（节点含 `SyncDelay`、`DelayReplicationTime`），另有 `AutoStorageScalingConfig` / `AutoSpecScalingConfig` / `TemporaryLocalSpec`。
- `DescribeRecoverableTime` → `Result.RecoverableTimeInfo[]`（`EarliestRecoverableTime` / `LatestRecoverableTime`）。可恢复范围以该接口当日返回为准，不按备份保留天数推算“过去 N 天任意时间点可恢复”。
- `DescribeDBInstanceSSL` → `SSLEnable`、`TLSVersion`、`SSLExpireTime`、`IsValid`；`DescribeDBInstanceTDE` → `TDEStatus`。SSL 未开启时 `SSLEnable=false`、`IsValid=false`、`TLSVersion` / `SSLExpireTime` 为空；`IsValid=false` 不等于证书过期，未开启时没有证书有效期。`TDEStatus=Disable` 只说明 TDE 未开启，不能推断数据未加密或存储层无加密。
- `DescribeDiagnosticsInfos` → `DiagnosticsInfos`、`DiagnosticsTaskStatus`、`LastDiagnosticsTime`、`Total`。
- `DescribeParameterTemplate` → `Result.TemplateInfo`；`DescribeApplyParameterTemplate` → `Result.Parameters[]`（`Name` / `OldValue` / `NewValue` / `NodeIds` / `Restart`）；`DescribeDBNodeParameterDifferences` → `Result.NodeDifferentParameters`；`ListResourcePackages` → `Result.ResourcePackages`。
- `DescribeResourceUsage` → 扁平统计字段，单位见[官方字段说明](https://docs.volcengine.com/docs/6313/1749088)及只读核验的存储快照部分。
- `DescribeBackupStats` → `Result.UsageStats[]`（`StatItem` / `Quantity` / `StatTime`）与 `ServiceStatus`，统计口径见[官方说明](https://docs.volcengine.com/docs/6313/1359340)及只读核验的备份统计部分。

## DBW 慢日志与连接目录

以下已验证入口为 `ve dbw`，API 版本为 `2018-01-01`，作为必要的版本例外保留。任务可由已核验的 `2022-01-01` 等价接口完成时优先使用新版；明确查询 DBW 目录、审计、工单等特有信息，或新版没有等价能力时再使用下表。DBW 是独立服务，不能直接把这些调用的版本改为 `2022-01-01`，也不能用 RDS 控制面字段替代 DBW 状态。

| 任务 | Toolkit 接口与关键差异 |
| --- | --- |
| 慢日志明细 | `ve dbw DescribeSlowLogs`；`InstanceId`、`RegionId`、`StartTime`、`EndTime`，时间为 Unix **秒**；`InstanceType=MySQL` 在 `--help` 中标注可选，但服务端实际必填（缺失返回 `ParamError: instanceType must be set`）；按当前页码契约查询 |
| 慢日志聚合 | `ve dbw DescribeAggregateSlowLogs`；必填 `InstanceId`、`RegionId`、`EndTime`，`StartTime` / `EndTime` 同为 Unix **秒**；`InstanceType=MySQL` 同样服务端必填（帮助标注可选，缺失报 `ParamError`）；集合为 `AggregateSlowLogs` + `InComplete` + `Total`；可用 `NodeId` / `NodeType`（默认 `MySQLServer`）与 `SearchParam.MinQueryTime` / `MaxQueryTime`（秒）过滤；不把明细的排序、筛选或聚合字段直接套用 |
| 数据库连接目录 | `ve dbw ListDatabases`；必填字段是 **`InstanceID`** 和 `InstanceType`，不是 RDS 的 `InstanceId`；`PageNumber` / `PageSize` 按契约处理 |
| 表元数据 | `ve dbw ListTables` / `GetTableInfo`；必填 `InstanceID`、`InstanceType`、`Database`，`GetTableInfo` 另需 `Table`；连接身份不可用时返回 `CheckRDSConnectionFailed`，不当作空表 |
| SQL 执行 | `ve dbw ExecuteSQL`；必填 `Commands`（SQL 脚本）、`Database`、`InstanceID`、`InstanceType`，可选 `TimeOutSeconds`；先核验 SQL 内容、权限和影响，查询目录或慢日志不授权执行 SQL |
| SQL 审计状态 | `ve dbw DescribeSqlAuditStatus`；必填 `DSType=MySQL`、`FollowInstanceID`、`RegionId`；读 `BusinessStatus`、`InstanceStatus`、`SqlAnalysisFunStatus`、`funcStatus`。`InstanceBusinessOffDuty` / `InstanceStatusPending` / 空 `InstanceID` 是 DBW 侧状态，不等于 RDS 实例停机或不存在 |
| 全量 SQL 状态 | `ve dbw DescribeFullSqlStatus`；必填 `DSType`、`FollowInstanceID`、`RegionId`；读 `DetailStatus`、`SqlRetentionDay`。`CLOSE` 与 `0` 表示功能未开启，不代表没有 SQL 或没有负载 |
| 审计配置 | `ve dbw DescribeAuditLogConfig`；`InstanceId`、`InstanceType=MySQL`；未开启审计时返回 `AuditLogDisabled`（HTTP 400、非 0 退出），属于功能状态，不是权限或参数错误 |
| 审计日志明细 | `ve dbw DescribeAuditLogDetail`；`InstanceId`、`InstanceType`、`RegionId`、秒级 `StartTime` / `EndTime`、`MaxResults` / `NextToken`；审计未开启或 DBW 未联动时可能对已存在实例返回 `InstanceNotFound`（404），不能据此推断 RDS 实例不存在，须回读 RDS 详情 |
| 审计盘点（多入口） | 按任务范围分别核验审计状态、全量 SQL 状态、审计配置与审计明细四类入口；缺任一类时说明未调用及原因，不以其中一类的结果替代其余入口。功能未开启（`CLOSE`、`AuditLogDisabled`）只表示对应功能状态，不等于无 SQL 或无负载 |
| SQL 工单 | `ve dbw DescribeTickets` / `DescribeTicketDetail` / `DescribeWorkflow`；`ListType=All` / `CreatedByMe` / `ApprovedByMe`；只读查询，不审批、不执行工单。工单列表是 DBW 账号/项目范围，不等于目标实例的变更历史，按工单详情中的实例/对象核对后再引用 |
| 慢查询建议 | `ve dbw ListSlowQueryAdviceApi` / `SlowQueryAdviceTaskHistoryApi`；需 `SummaryId` 等参数；当前契约未完整核验，先读 `--help --detail`，不猜参数 |

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-rds-mysql \
  ve dbw DescribeSlowLogs --InstanceId 'mysql-<id>' --InstanceType MySQL \
  --RegionId '<region-id>' --StartTime <unix-start-seconds> --EndTime <unix-end-seconds> \
  --PageNumber 1 --PageSize 100 --output json

VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME=volcengine-rds-mysql \
  ve dbw ListDatabases --InstanceID 'mysql-<id>' --InstanceType MySQL \
  --PageNumber 1 --PageSize 20 --output json
```

地域/profile 沿用主 skill 已确定的作用域；若用户明确选择了系统选项，后续 DBW 与 RDS 调用也保持一致。`RegionId` 业务参数不会替代系统选项或切换账号。

DBW 的数据库类型枚举区分大小写：`InstanceType=MySQL`、`DSType=MySQL`；写成 `Mysql` 会返回 `ParamError`。

## 资源与生命周期

| 任务 | 查询 | 有状态动作 |
| --- | --- | --- |
| 地域、可用区与规格 | `DescribeRegions`、`DescribeAvailabilityZones`、`DescribeDBInstanceSpecs` | 无 |
| 实例与节点 | `DescribeDBInstances`、`DescribeDBInstanceDetail`、`DescribeDBInstanceAttribute`、`DescribeDBInstanceNodes` | `CreateDBInstance`、`CreateDBNodes`、`DeleteDBNodes`、`ModifyDBInstanceName` |
| 变配与扩容 | 实例/节点详情、支持的规格、价格接口 | `ModifyDBInstanceSpec`、`ModifyDBNodeSpec`、`ModifyDBNodeTemporarySpec`、`ModifyDBInstanceType` |
| 启停与删除 | `DescribeDeletedDBInstances`、实例详情、备份与计费 | `StartDBInstance`、`StopDBInstance`、`RestartDBInstance`、`DeleteDBInstance`、`ModifyDBInstanceDeletionProtectionPolicy` |
| 任务与维护 | `DescribeTasks`、`DescribeTaskDetail`、`DescribePlannedEvents` | `ModifyTask`、`ModifyPlannedEventExecuteTime`、`ModifyDBInstanceMaintenanceWindow` |
| 项目与标签 | `DescribeTagsByResource`（必填 `InstanceIds` JSON 数组与 `PageNumber` / `PageSize`；返回 `TagResources`），实例列表的项目/标签过滤 | `AddTagsToResource`、`RemoveTagsFromResource` |

## 网络与访问

| 任务 | 查询 | 有状态动作 |
| --- | --- | --- |
| 连接终端与地址 | `DescribeDBInstanceEndpoints` | `CreateDBEndpoint`、`ModifyDBEndpoint`、`ModifyDBEndpointAddress`、`ModifyDBEndpointDNS`、`ModifyDBEndpointConnectionMode`、`DeleteDBEndpoint` |
| 公网地址 | 连接终端查询 | `CreateDBEndpointPublicAddress`、`DeleteDBEndpointPublicAddress` |
| 白名单 | `DescribeAllowLists`、`DescribeAllowListDetail` | `CreateAllowList`、`ModifyAllowList`、`AssociateAllowList`、`DisassociateAllowList`、`DeleteAllowList`、`SyncAllowList`、`UpgradeAllowListVersion` |
| SSL 与 TDE | `DescribeDBInstanceSSL`、`DescribeDBInstanceTDE` | `ModifyDBInstanceSSL`、`DownloadSSLCertificate`、`ModifyDBInstanceTDE` |
| 连接诊断 | `DescribeDiagnosticsInfos` | `CreateDiagnosticsTask`、`AddDiagnosticsEntity`、`RemoveDiagnosticsEntity` |
| 数据库代理 | `DescribeDBProxy`、`DescribeDBProxyConfig`、`DescribeDBProxyPriceDetail`（需 `ProxyNodeCustom.CpuNum` 等计费配置） | `ModifyDBProxy`、`ModifyDBProxyConfig`、`ModifyDBProxySpec` |

VPC/子网信息通过 Toolkit 的 `ve vpc` 发现 `DescribeVpcs`、`DescribeSubnets` 等接口后查询；`DescribeSubnets` 的数组参数使用 `--SubnetIds.N <id>` 形式。返回的 `CidrBlock`、`VpcId`、`ZoneId` 只能证明地址归属，不能证明白名单匹配、路由可达或数据库登录成功；不要把 RDS 白名单、VPC 安全组、数据库账号 Host 限制当成同一项配置。

## 数据库与账号

| 任务 | 查询 | 有状态动作 |
| --- | --- | --- |
| 数据库 | `DescribeDatabases` | `CreateDatabase`、`ModifyDatabaseDescription`、`DeleteDatabase` |
| 登录账号 | `DescribeDBAccounts` | `CreateDBAccount`、`ResetDBAccount`、`ModifyDBAccountDescription`、`ModifyDBAccountHost`、`DeleteDBAccount` |
| 权限 | 账号/数据库列表、`DescribeDbAccountTableColumnInfo` | `GrantDBAccountPrivilege`、`GrantDatabasePrivilege`、`RevokeDBAccountPrivilege`、`RevokeDatabasePrivilege` |

`DescribeDatabases` 是库清单，不是表数据查询；`DescribeDbAccountTableColumnInfo` 是权限信息接口，不是任意 SQL 或完整 schema 导出接口。授权接口的作用对象和权限枚举分别读取，不能混用请求体。

## 备份与恢复

| 任务 | 查询 | 有状态动作 |
| --- | --- | --- |
| 数据/日志备份 | `DescribeBackupPolicy`、`DescribeBackups`、`DescribeBackupStats`、`DescribeBinlogFiles` | `CreateBackup`、`CreateBinlogBackup`、`ModifyBackupPolicy`、`ModifyBackupName`、`DeleteDataBackup` |
| PITR 与恢复 | `DescribeRecoverableTime`、备份状态、目标实例详情 | `RestoreToNewInstance`、`RestoreToExistedInstance`、`RebuildDBInstance` |
| 跨地域备份 | `DescribeAvailableCrossRegion`（必填业务 `RegionId`，返回 `Regions` 数组，本次 cn-beijing 为 cn-shanghai/cn-guangzhou）、`DescribeCrossBackupPolicy`（实例级，返回扁平 `BackupEnabled` / `LogBackupEnabled` / `CrossBackupAllRetention`）、`DescribeCrossRegionBackupDBInstances`（账号级但按源地域分区、含历史实例，`PageNumber` 可能不推进，需按 InstanceId 去重；可用 `--InstanceId` 过滤做单实例交叉核对） | `ModifyCrossBackupPolicy`、`RestoreToCrossRegionInstance` |
| 下载与加密 | `DescribeBackupEncryptionStatus`（返回 `DataEncryptionStatus` / `LogEncryptionStatus`）、`DescribeBackupDecryptionKey`、`GetBackupDownloadLink` | `ModifyBackupEncryptionPolicy`、`ModifyBackupPublicAccessPolicy`、`DownloadBackup` |

查询解密密钥与生成下载链接会返回敏感内容，不属于普通盘点所需证据。只在用户明确需要时使用，不输出密钥、签名 URL 或访问令牌。禁止将备份明文或含业务数据的文件提交进仓库。

## 参数、版本与高可用

| 任务 | 查询 | 有状态动作 |
| --- | --- | --- |
| 参数与模板 | `DescribeDBInstanceParameters`、`DescribeDBInstanceParametersLog`、`ListParameterTemplates`（`Limit` / `Offset` 分页，不是 `PageNumber` / `PageSize`；兼容集合 `Datas` / `TemplateInfos` + `Total`，不重复计数）、`DescribeParameterTemplate`、`DescribeApplyParameterTemplate`、`DescribeDBNodeParameterDifferences` | `ModifyDBInstanceParameters`、`CreateParameterTemplate`、`ModifyParameterTemplate`、`CopyParameterTemplate`、`SaveAsParameterTemplate`、`DeleteParameterTemplate` |
| 引擎升级 | `DescribeDBInstanceEngineMinorVersions`（`KernelVersions`，可能混跨大版本，需按当前同线过滤）、`DescribeUpgradeEngineMajorVersionPrecheckResult`（`PrecheckResults`） | `UpgradeDBInstanceEngineMajorVersionPrecheck`、`UpgradeDBInstanceEngineMajorVersion`、`UpgradeDBInstanceEngineMinorVersion`、`ModifyDBInstanceAutoUpgradeEngineMinorVersion` |
| 高可用与复制 | `DescribeDBInstanceHAConfig`、`DescribeFailoverLogs`、`DescribeReadOnlyNodeDelay` | `SwitchDBInstanceHA`、`ModifyDBInstanceSyncMode`、`ModifyReadOnlyNodeDelayReplicationTime`、`MigrateToOtherZone`、`ModifyDBInstanceGlobalReadOnly` |
| 蓝绿部署 | `DescribeDBBlueGreenInstance`、`DescribeDBBlueGreenDifferences`、`DescribeDBSwitchBlueGreenPrecheck` | `CreateDBBlueGreenInstance`、`RebuildDBGreenInstance`、`SwitchDBPrecheckBlueGreen`、`SwitchDBBlueGreen`、`DeleteDBBlueGreenRelation` |
| 灾备 | `DescribeDisasterRecoveryRegions`（返回 `Regions` 对象数组）、`DescribeDBDisasterRecoveryInstances`（必填 `InstanceId`） | `CreateDrDBInstance`、`RebuildDrInstance`、`SwitchDrInstanceToMaster` |

`DescribeDBBlueGreenInstance` / `DescribeDBDisasterRecoveryInstances` 在无蓝绿关系或未配置灾备时可能返回空 `Result` 对象；`DescribeUpgradeEngineMajorVersionPrecheckResult` 的 `PrecheckResults` 可能为 `null`。空对象、`null` 与接口失败分别表述，不能据此断言实例异常。

`DescribePlannedEvents` 的 `Status=Success` 只描述该历史事件的执行结果，不证明当前内核已是最新；`JobParams.NowVersionSetID` 与 `NewVersionSetID` 相同表示该事件未体现版本集变化；计划时间可能早于当前，按时间判断过去/未来，不把过去事件写成待执行。

参数接口未返回 `lower_case_table_names` 时，先查属性接口的 `LowerCaseTableNames`；属性有值时以属性为准并标注来源，两者都缺失才标未知，不能判 0。

用户要“切换预检查结果/兼容性阻塞项”时，即使尚未确认存在蓝绿关系，也要实际调用 `DescribeDBSwitchBlueGreenPrecheck` 并保留其原始回执或真实错误分支；`DescribeDBBlueGreenInstance` 只给关系与状态，不能替代预检查结果。`SwitchDBPrecheckBlueGreen` 是会创建任务的有状态动作，与只读预检查分开，未授权不调用。

## 资源使用与费用

| 任务 | 接口或 Toolkit 分工 |
| --- | --- |
| 资源用量 | `DescribeResourceUsage`；指标序列和告警由 Toolkit 监控/排障能力按实际元数据发现 |
| 特定非白会话 | `DescribeNonWhiteSessionList`（必填 `InstanceIds` 数组，JSON 数组语法；返回 `NonWhiteSessions` 与 `TotalCount`）；`CleanNonWhiteSession` 是会话清理变更，不能代替通用 processlist 或锁诊断 |
| 实例价格与当前计费 | `DescribeDBInstancePriceDetail`、`DescribeDBInstanceChargeDetail` |
| 代理与资源包价格 | `DescribeDBProxyPriceDetail`、`DescribeResourcePackagePrice`、`DescribeResourcePackageSpec`（返回 `PackageSpecs` / `PackagePriceDetails`） |
| 资源包盘点/购买 | `ListResourcePackages`、`DescribeResourcePackageDetail` / `CreateResourcePackage` |
| 计费方式 | `ModifyDBInstanceChargeType` |
| 实际账单、余额、优惠与抵扣 | `volcengine-billing-and-cost-management` |
| 购买、交易询价、预付费退订 | `volcengine-sale`；数据库实例删除不自动等同于交易退订或退款 |

## 发现缺失能力

1. 在当前 `ve rdsmysqlv2 --help` 中找 Action，再查其详细契约。
2. CLI 缺失但公开 API 可能存在时，使用 Toolkit 的 API Explorer/接口查找能力，优先查 `2022-01-01` 的同名或替代接口，验证 Service、Action、Version、方法和结构；未注册不表示必须使用 `2018-01-01`。
3. 仅在公开接口已验证且公共 CLI 扩展流程适用时使用 Toolkit 扩展调用。不要靠猜 `ExecuteSQL`、`DescribeSlowLogs` 或内部 Action 尝试。
4. 已确认无 Toolkit 可调用入口时，明确说明不能自动执行什么，继续使用已有查询和租户提供证据分析。
