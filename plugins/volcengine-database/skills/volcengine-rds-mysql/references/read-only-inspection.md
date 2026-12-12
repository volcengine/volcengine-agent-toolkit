# 只读核验与字段解释

按当前问题读取对应部分。RDS MySQL 查询默认且优先使用 `ve rdsmysqlv2` 的 `2022-01-01` 接口；需要 `2018-01-01` 时先核验[接口导航的版本例外](api-map.md#接口版本选择)，不因查询失败自动降级。所有命令遵循主 skill 的调用方标识与作用域规则；查询配置、参数预检与准备信息均止于分析。

## 指定实例集合与结果完整性

1. 保留用户指定的实例集合、地域、项目和时间窗。为每个实例记录查询状态，字段均关联到本次返回的同一实例；缺失项留为未知。多个指定 ID 的配置盘点优先核对列表的实际字段，按 ID 本地过滤；一页已覆盖全部目标且所需字段齐全时可交付该精确集合，无需取得账号其他实例。目标未取得时继续分页或按任务路径补查属性，所需字段未返回时只补该字段来源。账号全量盘点仍须完整枚举。未经 `--help` 确认的复数/批量参数可能被静默忽略并返回未过滤列表。
2. 完整列表按唯一 ID 计数。兼容数组内容相同时只选一份；有差异时保留并核查，不能相加或静默覆盖。
3. 汇总成功且完整的子结果。部分失败时给已知小计、未知实例与缺失字段，不报告未经证实的全量合计。
4. 可靠 `Total` 可用于相同查询范围的数量，但不能替代逐记录的版本、角色、地区等分组。分页过程中集合变化时说明采集范围和不一致。个别接口（如 `DescribeBinlogFiles`）的 `Total` 只是当页条数，续查靠 `Context`，不能当全量总数。
5. 原值为 `null`、`[]`、缺失、`false`、`0` 时分别保留。成功且 `Total=0` 说明该次目录未返回记录；错误响应没有取得目录。
6. 按指定 ID 核对单个实例时优先 `DescribeDBInstanceAttribute`，从 `Result.DBInstanceAttribute` 取配置与状态。精确查询的 `InstanceNotFound`（HTTP 404）按请求失败记录并保留错误码。`DescribeDBInstances` 过滤同一 ID 的成功空列表只说明不在该筛选集合，不能替代精确查询的失败结论，也不能把失败项计入成功汇总。
7. 多实例字段表按 `(InstanceId, 字段名/ParameterName)` 逐格归属；不得把 A 的当前值、范围或备份字段写到 B，也不得因同账号/同地域推断其他实例权限与回执一致。字段为 `None` 或缺失时写未返回，不用备份 `DBEngineVersion`、历史值或旁路接口字段补实例配置。

## 实例、数据库节点与代理

- 从属性的实际配置对象读取 `InstanceName`、`DBEngineVersion`、`InstanceType`、`NodeSpec`、`StorageType`、`StorageSpace`、`InstanceStatus`、`DeletionProtection`。用版本/形态/存储字段分组，不从名字推断。旧详情仅用于明确指定或兼容核验的任务，不能要求新任务必查已弃用入口。
- `LocalSSD` 为本地盘，`CloudESSD_FlexPL` / `CloudESSD_PL0` 为云盘；保留原存储类型。规格按实例实际值比较，不因同组就假定相同。
- 数据库节点按完整节点集合中的 `(InstanceId, NodeId)` 去重。角色取真实节点记录的 `NodeType`，`Primary` / `Secondary` / `ReadOnly` 分别是主、备、独立只读节点；不用 ID 前缀、终端或代理代替拓扑。
- 节点数组的返回顺序不稳定，主节点不一定在首位。按 `NodeId` 或 `NodeType` 定位目标节点，不按位置取第一条、最后一条或推断主备顺序。
- 形态取 `InstanceType`。`DoubleNode` 增加独立只读节点后仍按该字段归类；三节点不必然是 `MultiNode`。
- 分别对每个实例取完整节点的不同 `ZoneId`；至少两个不同有效值才能确认跨可用区。缺失节点或可用区时标为无法完整判断，不能合并多个实例的可用区后替各自下结论。
- `NodeNumber` 需与真实节点集合核对，可能是字符串；数据库节点总数不含代理 CPU、读权重条目或地址。
- 生命周期不是 `Running` 时，配置中的 `NodeNumber` 不代替当前节点查询；保留配置与实际节点集合的差异。`SingleNode` 的完整集合可以仅含一个 `Primary`，不能为满足主备模板补造 `Secondary`。
- 代理状态读 `DescribeDBProxy` 的 `Result.ProxyDetail`，分别取 `DBProxyStatus`、`ProxyResourceInfo.CurrentProxyCpuNum` 与 `Charged`。`MinProxyCpuNum` / `MaxProxyCpuNum` 不是当前 CPU；实例 `Running` 不能替代代理状态，`Charged` 也不代表实际账单金额。若调用报 `unknown flag` 或参数错误，先读当前 `--help` 或改用 `--body` 重试一次；仍未取得时标未知，不补造代理状态。

## 默认终端、自定义终端与客户端地址

1. 按同实例返回的 `EndpointId` / `EndpointName` 精确查找目标，不能按名称中的 proxy、direct 或 load 推断设置。
2. 默认终端优先核对 `ConnectionInfoTags` 中的 `Default` 及终端类型。名字为空或 ID 后缀仅是线索；没有明确标记时核对详情/契约，不选择第一个自定义终端。
3. 逐项报告 `ConnectionMode`、`ReadWriteMode`、`EnableReadWriteSplitting`。代理开通不表示默认终端经过代理；`Proxy` 不自动表示读写分离开启。
4. 终端数按唯一 `EndpointId`，地址数在每个终端内统计。`Address` / `Addresses` 内容相同时只计一次；核对网络类型、域名/IP、端口及所属终端后去重。
5. 客户端连接取该终端地址记录中的 `Domain`、`IPAddress` 和 `Port`；`EndpointProxyPort` 是代理端口，不能替代客户端端口。不拼接域名，不默认固定端口，也不用 `{ID}` 之类占位符或模板代替实际取值。
6. 网络信息取该地址/所属实例实际返回的 `NetworkType`、`VpcId`、`SubnetId` 等字段，并注明来源；地址记录通常只含 `SubnetId`，`VpcId` 需从实例详情读取。只有完整地址集合无 `Public` 才能说未配置公网终端地址；配置核验不等于真实连通或认证成功。
7. 高级配置按字段分别报告 `AutoAddNewNodes`、`ConnectionPoolType`、`MultiStatementsMode`、`OverloadProtection`、`ImplicitTransSplit`、`ExplicitTransSplit`、`EnableConnectionPersistent`，按需补充 `IdleConnectionReclaim`。保留枚举与布尔类型，不将未返回补成默认值。

## 读路由、权重与复制延迟

- 完整保留 `ReadOnlyNodeWeight` 的每个条目及 `Weight`。它是读路由配置；其中的 `NodeType` 表示路由角色，不是数据库拓扑角色。主节点也可能以 `NodeType=ReadOnly` 出现在权重中，必须回到节点接口按真实 `NodeType` 判断。
- 枚举终端时逐条保留 `EndpointId`、`EndpointName`、`EndpointType`、`ConnectionMode`、`EndpointProxyPort`、`Address`/`Addresses`、`ReadWriteMode` 与 `ReadOnlyNodeWeight`；`EndpointProxyPort` 是代理端口，不等于数据库端口（如 3306）。同名终端用 `EndpointId` + 地址/`EndpointProxyPort` 区分，不能只靠名称。
- 反例：本轮 C/F 的终端权重把 Primary 或 Secondary 标成 `NodeType=ReadOnly`，但 `DescribeDBInstanceNodes` 只返回 Primary/Secondary，没有 `ReadOnly` 节点；不能因为权重里出现 `ReadOnly` 就判定存在独立只读节点。独立只读节点必须以节点接口的 `NodeType=ReadOnly` 为准。
- 将非空 `NodeId` 与同实例当轮真实节点关联。匹配到 `Secondary` 才能称备节点读路由，匹配到真实 `ReadOnly` 才能称独立只读节点；无法匹配时说明缺口。
- 空 `Primary` 条目或同一节点的多个路由角色不增加数据库节点数。不要用权重列表长度统计节点。`Weight` 是权重值而不是百分比，可能大于 100；同名 `EndpointName` 可以重复，`EndpointId` 才是唯一键，必须按 ID/端口区分。
- `Primary` 的 `Weight=0` 表示读权重为零，不表示写权重为零。`ReadWriteMode=ReadWrite` 支持写请求路由到主节点；`ReadOnly` 不支持写请求。账号权限与连接实测仍分别验证。
- `EnableReadWriteSplitting`、路由目标与权重分别核查。开关开启但只含主节点，不能断言读流量已分散到备节点；配置了路由也不证明当轮实际流量。
- 保留 `ReadOnlyNodeDistributionType`；`RoundRobinAuto` 为自动分配权重的轮询，`LoadSchedule` 为负载调度。字段未返回时不要补 `Default`。
- 读取每个实际 `Secondary` 节点的复制状态字段（如 `SlaveIORunning`、`SlaveSQLRunning`）与 `SyncDelay`；节点接口未返回复制状态时标为未知，不能补为正常或只凭 `SyncDelay` 推断复制线程状态。每个 `SyncDelay` 必须标注所属 NodeId 与采样时刻，不能把一个节点的值归到另一个节点或实例。
- `SyncDelay` 为毫秒，所属实例目标终端的 `ReadOnlyNodeMaxDelayTime` 为秒。先统一单位，再判断是否严格大于有效阈值；等于不算超过，`-1` 表示不启用该阈值，不作有限阈值比较。
- 记录本轮采样/查询时间。未查全节点不能断言无超阈值节点；一次正常不能保证以后无延迟，也不能承诺节点一定不会被摘除。

## 管理目录与关联白名单

- RDS `DescribeDatabases` / `DescribeDBAccounts` 返回的是 RDS 管理目录，不是所有 MySQL 系统库、系统账号的全集。分别按完整成功结果计数。
- `DescribeDatabases --DBName` 是子串匹配（传 `asd` 会同时返回 `asd` 与 `asd1`），判断库是否存在或某库授权时必须对返回的 `DBName` 做全等比较，不能只看 `Total`。
- 账号/库的 `null` 与 `[]` 分开：`root` 的 `AccountPrivileges=null` 但 `AccountPrivilegesSQL` 仍有 `*.*` 授权；`DatabasePrivileges=null` 只表示无库级记录，不能补造成无权限或 0。`CreateDBAccount` 的 `AccountType=Super/Normal`、`Host` 与 `AccountPrivilegesSQL` 一起读。
- 准备只读账号时，`GrantDBAccountPrivilege` 是“重置账号授权信息”语义，会覆盖既有授权；对既有账号不要使用，增量授权优先 `GrantDatabasePrivilege`。RDS 的 `ReadOnly` 预置可能含 `SHOW VIEW`，严格只 `SELECT` 需用 `Custom`/`AccountPrivilegeDetail`，并确认 Host 已加入目标白名单。
- 用户要求 `Total`、`Databases`、`DatabasesInfo` 原值时逐项报告，即使一个为 `null`、另一个为 `[]`。不要将 `null` 判为调用失败，也不要将失败补为零。
- DBW 目录通过数据库连接查询，与 RDS 管理目录具有不同前提与口径。要求比较时逐实例分别执行两种接口，成功、失败及记录数独立报告。
- 白名单须限定目标 `InstanceId`、业务 `RegionId` 与项目；读取实际规则再核查 IP/CIDR、`0.0.0.0/0` 和来源匹配。缺业务 `RegionId` 时 `DescribeAllowLists` 可能返回空数组，空数组不能当作无白名单。判断同子网/不同子网必须有实际 `CidrBlock` 或 `SubnetId`；未取得 G 的子网 CIDR 时只能写“未知”，不得用 IP 前三段或 `/24` 断言 `192.168.2.10` 与 `192.168.0.205` 不同子网。
- 成功空列表先保留为该请求未返回关联记录，核对契约、地域、项目和目标。可选参数是否影响结果先用一个同作用域请求验证；没有证实原因时不对所有实例再做一轮试参。确有绑定证据与返回不一致时，针对该绑定核查详情和权限，不用地域全量规则替目标实例作答。
- 可用 `DescribeAllowListDetail` 的 `AssociatedInstances` 反查白名单绑定实例，作为实例关联查询的交叉核对；对已知绑定实例做对照查询可验证 `InstanceId` 过滤确实生效。
- 逐实例关联条数之和与按 `AllowListId` 去重的唯一列表数分别给出。共享白名单关联多个实例时，每个实例的关联均应计入。
- 没有关联允许规则时，只能说来源没有匹配到已返回规则；规则未取得或查询失败时无法判断。规则匹配不等于网络可达或数据库登录成功。
- 账号级 `DescribeAllowLists`（不传 `InstanceId`）与实例关联查询是两个集合：前者一次返回 `AllowLists` 数组且当前没有 `Total`（本次观察最多返回 100 条），不能据此声称账号全量；后者按 `InstanceId` 只返回绑定列表，成功空集合不代表账号没有规则、来源不匹配或网络不可达。
- 账号级列表可能包含未绑定任何实例的 `0.0.0.0/0`（`AssociatedInstanceNum=0`）。用 `DescribeAllowListDetail.AssociatedInstances` 反查绑定；未绑定不能当作对目标实例开放。需要验证 `InstanceId` 过滤是否生效时，可用一个已知绑定实例做一次只读对照，不据此扩大变更范围。
- 账号级 `AllowLists` 返回可能被截断或只展示部分记录；只能引用回执中实际出现的 `AllowListId`、名称与规则，不得补造未展示的列表，也不得把截断结果称为账号全量。
- 同一实例可以关联多条白名单，其中可能包含 `0.0.0.0/0`；不能把其他实例的空关联结果推广为全部实例为空。实例已存在更宽规则时，再追加较小网段不降低现有暴露，应指出而不是当作安全改进。共享列表（如 `all` 同时绑定多个实例）的增删改会影响所有 `AssociatedInstances`，准备变更时列出其他受影响实例，优先建议单独新建并只绑定目标实例；只改 G 的规则时不要默认改共享列表。

## 参数值、合法性预检与单位

1. 对每个目标实例/节点读取 `ParameterValue`、`CheckingCode`、`ForceRestart`，按需保留 `ParameterDefaultValue` / `ParameterDescription`。默认值不替代当前值，主备值不替代独立只读节点值。`Expression` 是表达式元数据，不是当前运行值；保留原值，不执行或自行计算来覆盖 `ParameterValue`。
2. 根据当轮 `CheckingCode` 的范围、枚举或明确约束分别判断每个候选值。保留小数精度，不能用 MySQL 通用范围代替云服务限制。混合约束如 `[0|100-200000]` 表示离散值 0 或区间 100～200000，不能误读成连续的 0～200000；约束格式无法确定时继续查契约或标明不能判定。
3. “预检，暂不修改”仅查询元数据并比较。范围内/枚举内合法不表示服务端所有校验通过、已提交或已生效，不调用 `ModifyDBInstanceParameters`、重启或不存在的通用 dry-run。
4. `ForceRestart` 是变更的重启需求标记，不是重启历史；未返回不能补 `false`。
5. 指定 `NodeId` 时，参数响应的 `Result.InstanceId` 实测可能返回该节点 ID。用请求的 `(InstanceId, NodeId)` 及同实例节点清单核验归属，分别保留请求实例和返回标识；不能仅因返回值不等于根实例 ID 就判定查询了错误实例，也不能放过与请求节点及实例均无关联的标识。
6. `ParameterName` 查询是包含匹配，先检查返回的每个记录名；请求 `connection` 可以同时返回 `max_connections` 与 `max_user_connections`。前者是实例连接数上限，后者是每个账号连接数上限，各自使用自己的当前值和约束，不能合并成一个参数。
7. `DescribeDBNodeParameterDifferences` 返回空数组只说明该次查询未返回差异，不能证明所有节点参数一致；默认查询只承诺主备，独立只读节点需显式 `NodeId`，不能由空差异或单节点结果外推全部节点。
7. 其他实例的节点不能替代目标节点。请求明确给出不属于该实例的 `NodeId` 时，保留原请求和实际错误；不能删除节点条件或换实例后声称已完成原查询。

| 参数 | 单位与解释边界 |
| --- | --- |
| `slow_query_log` | 日志开关；开启不证明存在慢 SQL，空慢日志也不能证明开关关闭 |
| `long_query_time` | 秒；合法范围取当轮 `CheckingCode`，不按毫秒解释 |
| `max_connections` | 同时客户端连接数上限；不表示当前实际连接数或保证稳定承载这么多活跃连接 |
| `innodb_buffer_pool_size` | 字节；MiB = 字节 / 1048576，是配置大小而非内存使用率 |
| `character_set_server` | 服务器默认字符集；保留 `utf8` / `utf8mb3` / `utf8mb4` 原值，不替换命名，不推断已有库表字符集 |
| `lower_case_table_names` | 参数接口缺项时查属性 `LowerCaseTableNames`，以属性值补全并标注来源；两者都缺失才标未知 |

- `character_set_server` 的 `CheckingCode` 随版本不同：本次观察 MySQL 5.7 为 `[utf8|latin1|gbk|gb18030|utf8mb4]`，MySQL 8.0/8.4 为 `[utf8mb3|latin1|gbk|gb18030|utf8mb4]`。`utf8` 与 `utf8mb3` 不能视为同一合法值或互换，候选值必须按实例版本判断。
- `lower_case_table_names` 等参数可能只在部分版本返回（本次观察 5.7 参数接口返回、8.x 未返回）。未返回时先查属性接口的 `LowerCaseTableNames`：属性有值时以属性为准并标注来源（本次五实例均为 1）；只有参数与属性都缺失才标未知，不得判 0，也不用默认值或其他版本的值补齐。
- `max_user_connections` 的 `CheckingCode` 可能是 `[0|100-200000]`：0 是合法离散值，不代表 100 以下所有值都合法；99 非法、100 合法。该范围与 `max_connections` 分别使用。
- `max_connections` 的上限可能随实例版本/规格不同（本次观察见过 100000 与 200000）。逐实例读取 `CheckingCode`，不把一台实例的范围套到另一台。

改变服务器默认字符集不会自动转换已有库表的数据和字符集；已有对象须独立检查及转换，查询/预检不授权这类变更。

## 标签、参数模板与非白会话

- 标签按 `(InstanceId, Key)` 关联并保留实际值，不能把同一键在不同实例上的标签合并。用该接口自己的 `PageNumber` / `PageSize` 遍历；稳定集合中已取得的唯一记录达到 `Total`，或成功空页，才支持本次范围完整。`Total` 变化或分页失败时说明已知部分。
- 模板候选的版本与引擎必须来自目标实例当轮证据：先读 `DescribeDBInstanceAttribute` 的 `DBEngineVersion` 与 `EngineType`（或等价字段），再按该值限定或核对 `TemplateTypeVersion` / `EngineType`；不用题面版本、实例名称或历史值代替。用户要求“按当前版本和引擎”时，答案与轨迹都要指明这两个值的当轮来源。
- 模板列表逐条保留 `TemplateId`、`TemplateName`、`TemplateCategory`、`TemplateSource`、`ParameterNum` 等本题要求的字段；回执已返回的字段不得省略，缺失项单独说明。模板用 `Limit` / `Offset` 分页，保持类型、引擎、项目和其他过滤条件；按 `TemplateId` 去重。`Datas` / `TemplateInfos` 相同内容只计一次，数量与 `Total` 分别核对。用户要完整清单时继续获取后续页，不能只报告全量 `Total` 却把首屏当完整明细。
- 模板列表中的 `ParameterNum` 表示参数数量；`TemplateParams=[]` 可以表示列表未展开参数明细，不能据此将非零 `ParameterNum` 改为零。需要具体参数内容时另查 `DescribeParameterTemplate`，保留来源差异。
- 数据库类型的大小写只适用于具体字段。`ListParameterTemplates.TemplateType` 使用 `Mysql`；DBW 的 `InstanceType` / `DSType` 使用 `MySQL`。错误值返回请求失败时不得解释为没有模板或慢日志。
- 非白会话使用 `TotalCount`，原样保留 `NonWhiteSessions=null`。成功计数 0 只说明本轮没有返回会话记录，不证明没有数据库连接、白名单配置正确或业务连接健康；不得调用清理接口或执行 `KILL`。

## 备份候选、状态与策略

- 备份总数按完整集合中的 `(InstanceId, BackupId)` 去重，兼容 `Backups` / `BackupsInfo` 不相加；按实际 `BackupRegion`、`BackupType`、`CreateType` 分组。
- 找最新成功全量备份时，先限定目标实例和用户地域，筛选 `BackupStatus=Success`、`BackupType=Full`，再比较 `BackupEndTime`。接口默认按开始时间排序，不能直接取第一条；并列最新可一起报告。
- `DescribeBackups` 的地域筛选需核对记录的 `BackupRegion`，不能只凭请求地域认为全部是本地备份。分页或排序不能排除更晚候选时继续读取。
- 所有输出字段来自同一选中记录。`BackupFileSize` 为 Byte；`BackupMethod`、`BackupStatus`、`DownloadStatus` 和 `IsEncrypted` 分开读取。快照大小零不证明内容为空，`NotDownload` 不代表备份失败。已删除备份口径（`Option.ResultFilter=DeletedInstanceBackupOnly`）的 `DownloadStatus` 可能统一返回 `Success`（本轮抽样 1000/1000），不能当作真实下载状态；需要真实下载状态时用实例级查询，并保留两口径差异。
- 反例：同一 `DescribeBackups` 响应里的 `Backups` 与 `BackupsInfo` 是同一集合的兼容字段，不是“已删除口径 vs 实例级口径”；两个口径必须分别发起 `ResultFilter=DeletedInstanceBackupOnly` 与 `InstanceId` 查询。本轮 b0fe 同一 BackupId 在已删除口径为 `DownloadStatus=Success`、`ConsistentTime=""`、无 `ExpiredTime/CanDelete`，实例级为 `NotDownload`、`ConsistentTime=2026-12-10T16:26:15Z`、`CanDelete=true`，不能把同一响应的两个数组当成两口径，也不能互相覆盖。
- 指定 `BackupId` 时精确查询，不以最新备份替代。记录存在才报告 `CanDelete`、`IsExpired`、`ExpiredTime`；`CanDelete=false` 表示当前不可删除，不等于已过期或备份不可用；`ExpiredTime` 在未来且 `IsExpired=false` 时不能称已过期。完整查询未返回仅说明未取得，不用历史时间推算并冒充当前标记。
- 已删除实例备份按 `Option.ResultFilter=DeletedInstanceBackupOnly` 查询；省略实例 ID 时说明地域及项目范围，按 `instanceInfo.InstanceId` 关联归属。该对象内的回收状态、规格、节点数和存储类型可能与属性接口的保留配置不同，不能用它替代运行中实例拓扑或配置；同时取得属性、节点与备份 `instanceInfo` 时，逐字段列出形态、存储类型、`NodeNumber`、`NodeSpec` 的差异，不能只呈现其中一份。
- 全量周期 `DataFullBackupPeriods` 与 UTC 窗口 `DataFullBackupTime` 分别报告；同时返回 `DataFullBackupStartUTCHour` 时按该接口契约的有效优先级解释，不忽略字段冲突。
- 跨地域备份单独读取 `DescribeCrossBackupPolicy` 的 `BackupEnabled` / `LogBackupEnabled` / `CrossBackupAllRetention`；账号级 `DescribeCrossRegionBackupDBInstances` 按源地域分区、包含历史开启实例，且 `PageNumber` 可能不推进（翻页返回同一批），不能当全账号全集或单实例状态。判断目标实例必须用实例级策略，可用 `--InstanceId` 过滤的列表 `Total=0` 做交叉核对。可用目的地域查 `DescribeAvailableCrossRegion`（本次 cn-beijing 返回 cn-shanghai、cn-guangzhou）。
- 数据/日志保留天数取 `DataBackupRetentionDay` / `LogBackupRetentionDay`，全部保留开关取 `DataBackupAllRetention` / `BinlogBackupAllRetention`，每小时增量开关取 `HourlyIncrBackupEnable`；开关与天数不互相替代。
- 本地 binlog 保留为 `BinlogLocalRetentionHour` 小时。分别读取 `BinlogBackupEnabled`、`BinlogFileCountsEnable` + `BinlogLimitCount`、`BinlogSpaceLimitEnable` + `BinlogStoragePercentage`；开关关闭时不能将返回阈值称为已启用限制。
- 数据/日志备份加密开关取 `DataBackupEncryptionEnabled` / `BinlogBackupEncryptionEnabled`，具体备份加密取其 `IsEncrypted`；当前策略不证明所有历史备份的加密状态。
- `PublicDownloadEnable` 是备份公网下载开关，不是数据库公网终端配置。只核查配置时不生成下载链接、不读取解密密钥、不下载文件。
- 释放后策略 `DataKeepPolicyAfterReleased` 的 `Last` / `All` / `None` 分别为保留最后一个/所有/不保留备份；另读 `DataKeepDaysAfterReleased` 与 `KeepCrossBackupEnableAfterReleased`。它们不是当前常规保留策略，也不证明实例已释放。

## 回收站、已删除备份与跨来源生命周期

- `DescribeDeletedDBInstances` 是账号级回收站列表，使用 `PageNumber` / `PageSize`，集合为 `Datas`，配合 `Total`；按 `InstanceId` 去重。`InstanceStatus` 可能是 `Recycled` 或 `Released`，两者都不是运行中；`BackupExpirationTime` 是备份保留到期时间，不是实例可恢复或可删除时间。
- 回收站列表中的 `InstanceType` 枚举可能与运行态属性不同（本次观察 `HA` 对应属性 `DoubleNode`；备份 `instanceInfo` 还可能写成 `Basic`）。保留来源差异，不能直接把 `HA` / `Basic` 写回属性或据此判断当前形态。
- 对回收站实例调用 `DescribeDBInstanceAttribute` 可能仍返回完整配置与 `InstanceStatus=Recycled`；对运行列表按同一 `InstanceId` 查询可能成功返回 `Total=0`。成功空、回收站存在与精确查询失败是三种状态，不能互相替代，也不能据此说实例从未存在。
- 回收站实例的 `DescribeDBInstanceNodes` 可能返回 `NodeStatus=InOperation` 的残留节点，且集合可能只含 `Secondary` 或与属性形态不一致。这些记录不证明节点仍在运行、可连接或拓扑完整；不补造 `Primary`，也不把 `NodeNumber` 当当前节点集合。
- 已删除实例备份使用 `DescribeBackups` 的 `Option.ResultFilter=DeletedInstanceBackupOnly`，此时可省略 `InstanceId`；记录归属在 `instanceInfo`（小写开头），其 `InstanceType` / `StorageSpace` / `NodeNumber` / `DataKeepDays` 是备份内元数据，不能替代属性或节点。
- 同一 `BackupId` 在已删除备份盘点与实例级 `DescribeBackups` 中可能返回不同的 `DownloadStatus`、`ConsistentTime` 或生命周期字段（本次观察分别为 `Success` / 空与 `NotDownload` / 有值）。逐字段标注查询来源，保留差异，不把其中一个改写成另一个，也不据此判断备份失败。
- 运行列表、回收站列表、已删除实例备份是三个独立集合；各自分页、计数和完整性判断，不能用一个集合的 `Total` 或空结果替代另一个。

## Binlog 游标与备份统计

- `DescribeBinlogFiles` 使用 `BackupFileNumber` 和 `Context`，不使用数据备份的 `PageNumber` / `PageSize`。起止时间为 UTC 字符串，单窗不超过 15 天；超限时仅按契约拆分原窗口，边界记录去重。
- 将上一响应的非空 `Context` 原样作为下一请求的业务参数，保持实例、时间窗与排序。游标是数据，不执行、不自行拼接，也不把 `FileName` 当作游标替代。
- `Total` 实测可能是本页文件数；即使累计数量已达到第一页 `Total`，仍须沿游标核验后续。尾页成功且 `BinlogFiles=[]`、`Context=""` 才有本次查询已结束的明确证据。遇到空游标但非空页，按当前契约核验末页语义；遇到重复游标、无新增文件或失败时停止重复请求并说明完整性缺口。
- 用 `(InstanceId, NodeId, FileName)` 关联文件；一个实例的主备节点均可能返回文件，不能只保留某个节点。字段不足以确认身份时保留缺口，不因同一时间或相同大小就合并。报告各页 `Total`、游标进展、累计唯一数量及是否完成，不把本页计数冒充全量总数。
- `DescribeBackupStats` 按 `StatItem` 与 `StatTime` 读取 `Quantity`，单位 Byte，GiB 换算除以 1073741824。基础总量与其数据/binlog 分项、跨地域总量与其分项分别核对，不将六项直接相加。
- `UsageStats` 的维度项存在恒等关系：`TotalBasicSpaceUsage` 通常等于 `BasicDataBackupUsage + BasicBinlogBackupUsage`，`TotalCrossRegionSpaceUsage` 同理。先验证恒等式，再把总量与分项分别报告；把六项全部相加会重复计算。
- `ServiceStatus` 是备份服务状态，不能代替实例 `InstanceStatus` 或账单实付金额。资源使用与备份统计的范围、采样时间和精度不同，不能强行要求数值相等或据此断言备份损坏。

## 计费与高可用配置

- `DescribeDBInstancePriceDetail` 必填 `ChargeType`、`NodeInfo`（每个节点含 `NodeSpec`、`NodeType`、`ZoneId`）、`StorageType`、`StorageSpace`；`PostPaid` 不需要 `Period`，`PrePaid` 需要 `Period` / `PeriodUnit`，缺失时真实错误可能是 `MissingParameter: 缺少PrepaidPeriod参数`。报价前先确认用户选择的计费方式与预付费时长，不默认替选。
- 价格响应的 `Currency` 可能为空字符串，且同一实例重复调用也可能一次有值、一次为空（本轮实测 A/G 均出现过），只能逐次回执记录；为空时不得补“人民币/CNY/元”，也不得用同一实例上一次或其他实例的结果补齐。`BillingMethod` 可能是 `configuration_hourly`（按量按小时配置价）或 `fixed_price`（预付费固定价）；`ChargeItemPrices` 分项、顶层 `PayablePrice` 与 `DescribeDBInstancePriceDetailStr` 是同一报价的不同表达，不能重复累计；`UnitPrice=0` 不表示免费。报价是单实例、指定配置与时长的估算，不是账单。
- `DescribeDBInstanceChargeDetail` 的结果在 `Result.ChargeDetail`。逐项保留 `ChargeType`、`ChargeStatus`、`AutoRenew`、周期及起止/欠费时间；按量实例的 `Period=0` 或空 `ChargeEndTime` 不能解释为已过期、免费或未计费，`AutoRenew=false` 不能当作停机状态。`OverdueReclaimTime` 可能是远未来占位（本次观察 `2200-01-15`），不能当作真实回收时间。
- 计费配置、实时价格估算、实际账单是不同证据。计费详情不返回实付金额时直接说明；不要用规格价格、`Charged` 或备份服务状态代替账单。
- 代理价格单独查询 `DescribeDBProxyPriceDetail`（必填 `InstanceId`，`ProxyNodeCustom.CpuNum` 可选但服务端要求合法值）。实测 2 CPU 为 0 元免费档，3 CPU 起才有金额；`Charged=true` 只表示代理计费标记，不等于当前价格大于 0，也不等于功能或账单状态。代理价格的 `Currency` 与实例报价相互独立，不能互借。
- `DescribeDBInstanceHAConfig` 分别读取 `DataSyncMode`、`Nodes`、`AutoStorageScalingConfig`、`AutoSpecScalingConfig` 与 `TemporaryLocalSpec`。按节点 ID 关联角色和 `SyncDelay`，保留各接口的采样时间与缺失字段。
- `SupportScaling` / `SupportCloudDiskAutoScaling` 是支持能力，不能当作已启用开关。`EnableStorageAutoScale=false` 时仍原样报告阈值、上限与检测节点，但不能称自动扩容已生效；自动规格扩容缺少实际启用字段时标为未返回，不以支持标记补齐。

## 维护、任务与历史窗口

- 维护窗口保留 `DayKind`、维护日、`MaintenanceTime` 与实例 `TimeZone` 原值。带 `Z` 的时间为 UTC，不因实例时区为 UTC+08:00 就当成本地时间。
- 换算到 UTC+08:00 时加八小时，跨午夜须顺延维护日；不能只换小时而保留错误星期。其他时区按用户目标换算。
- 任务使用 `CreationStartTime` / `CreationEndTime`，参数历史使用 `StartTime` / `EndTime`，切换日志使用空格分隔的 UTC 时间及 `Offset` / `Limit`；精确格式按接口导航与当前契约核验。
- 切换日志的时间语义要按实测核验：`DescribeFailoverLogs` 的 `StartTime` / `EndTime` 与返回 `ChangeTime` 在本次实例上按本地 UTC+8 解释（文档写 UTC）；用 `Details.prob_info.*.data_disk_state.timestamp`（带 +08:00）与 `master_meta_data.timestamp`（Unix 秒）互证，UTC 边界窗口查不到、本地边界窗口能查到。与 `DescribePlannedEvents` / `DescribeTasks` 的 Z 时间比较前先统一时区，不能把 06:00:29 当 UTC。
- `DescribeFailoverLogs` 没有 7 天限制（本次 344 天窗口成功），7 天限制属于 `DescribeTasks`；`Datas` 与 `FailoverQueryInfos` 内容重复，只计一次。外层 `OldMaster` / `NewMaster` 可能与 `Details` 内 old/new 不一致，以内层 `Details` 为准并保留外层差异。
- 本次实测：`DescribeTasks` 单窗超过 7 天返回 `InvalidParameter`，`DescribeBinlogFiles` 单窗超过 15 天返回 `InvalidParameter`。超过限制时按契约拆分原窗口并去重边界记录；历史超出可查询范围时报告限制，不擅自缩短或改成“最近七天”后声称完成原窗口。
- 任务是滚动窗口：同一实例不同起止的 7 天窗口结果可能不同（本轮 G 在 `12-04T00:00Z~12-11T00:00Z` 为 0 条，在 `12-04T06:00Z~12-11T06:00Z` 为 4 条参数修改任务）。报告必须带精确窗口与采样时刻，空结果只对该窗口成立。
- `DescribePlannedEvents` 的 `Status=Success` 只描述该历史事件的执行结果，不证明当前内核已是最新；用同轮 `CurrentKernelVersion` 与可升级小版本比对。计划时间可能早于当前（本轮事件在 2026-02），按时间判断过去/未来，不把过去事件写成待执行；`JobParams.NowVersionSetID` 与 `NewVersionSetID` 相同表示该事件未体现版本集变化。`PlannedSwitchBeginTime` / `EndTime` 可与维护窗口对照，确认切换窗口是否落在维护时段；但 `MaintenanceWindow.DayOfWeek` 与 `MaintenanceTime` 的时区语义必须先确认，UTC 星期转本地会顺延，不能把本地周一与 UTC 周一混用；无法确认时并列 UTC 与本地两种解释，标待核验，不单方断言匹配。
- `DescribeDBInstanceEngineMinorVersions` 即使传 `InstanceId` 也可能返回跨 5.7/8.0/8.4 的混合 `KernelVersions`（本轮 13 条）；必须按实例当前 `DBEngineVersion` 同线过滤，再按日期后缀与 `CurrentKernelVersion` 比较，只有严格更晚的同线版本才是候选，不能把整表当可升级列表。候选必须完整列出全部严格更晚的同线条目，不能只列第一条或截取部分；接口返回顺序不保证，按日期升序排序后报告，并同时给出候选数量和排序依据。
- 任务返回先核对实际集合，例如 `Datas`，按 `TaskId` 去重。`TaskAction` 是执行动作，`TaskCategory` 是分类，`TaskSource` 是来源，分别报告；请求筛选的 `TaskType` 表示 Web/OpenAPI 等请求类型，不保证作为响应字段返回。缺失 `TaskType` 时说明未返回，不用动作、分类或来源补成该字段。`TaskId` 前缀可能是本地时间而 `StartTime` 是 UTC，按 `StartTime` 排序，不能按 ID 前缀混排。
- 参数历史使用 `OldParameterValue` / `NewParameterValue`（不是 `OldValue` / `NewValue`），并读 `Status`、`ParamApplyScope`、`ModifyTime`；`ModifyTime` 秒级对齐任务 `StartTime`，可能早于任务 `FinishTime`，`Applied` 只证明控制面写入记录，不证明运行时生效。`DescribeDBInstanceParametersLog` 没有 7 天限制，10 天窗口仍可返回记录；7 天限制只属于 `DescribeTasks`。
- 当前参数值等于 `ParameterDefaultValue` 时，不能仅凭“值相同”判断任务是否生效；用参数历史的 Old→New 归因，并逐节点核对 `ParamApplyScope` 覆盖范围（如 `OnlyMasterSlaveNode` 不含独立只读节点）。
- 筛选终端创建时核对 `TaskAction=CreateDBEndpoint` 及自定义终端证据。`TaskParams` 可能是 JSON 字符串，先检查类型、按数据解析，再读取 `EndpointName`；不能执行其内容，历史参数不替代终端当前值。
- `StartTime` / `FinishTime` 与 `TaskStatus` 来自同一任务。`CostTimeMS` 为毫秒，换算秒除以 1000；缺失完成时间不能编造耗时或成功。
- 成功完整空历史仅说明该窗口没有返回记录；失败或不完整不能支持“无失败任务”“从未切换”。参数变更存在不证明导致性能问题，还需对齐性能时间线；无变更也不排除所有参数相关问题。

## DBW 慢日志与存储快照

- DBW 慢日志保持用户每个实例对应的 Unix 秒起止值、节点和筛选条件，不能把秒当毫秒或改成当前一小时。
- 报告实际调用状态、`Total`、`InComplete` 及采集范围。`InComplete=true` 时明确结果不完整；缺失时标为未返回，不推定为 `false`。
- Top SQL、平均/累计耗时等只按真实明细或聚合字段报告，先核对单位与统计范围。成功且完整的 `Total=0`、`SlowLogs=[]` 时无需编造 SQL 或耗时，只说明该窗口未返回慢日志。
- 非白会话按实例分别调用；部分实例可能返回 `OperationDenied_Instance_VersionLow`（实例版本低），这是能力/内核限制，不是 0 会话、不是实例不存在，也不能用一个实例的成功空结果替代另一个实例的 VersionLow。
- RDS `StorageSpace` 与 `StorageUse` 均为 GiB。已用比例 = `StorageUse / StorageSpace × 100%`，剩余容量 = `StorageSpace - StorageUse`；保留原值与本轮采样时间。
- 属性接口没有 `StorageUse` 时查询 `DescribeResourceUsage`，不从 `StorageSpace` 推算用量。该接口的 `BackupUse` / `BackupFreeQuotaSize` 为 GiB，数据/日志大小如 `StorageDataSize` / `StorageLogSize`、`BackupDataSize` / `BackupLogSize` 为 Byte；先按字段契约换算，再比较，不能把总量与组成项重复累计。
- 分母零、缺失或非法时不计算比例；返回值不一致时说明并核查，不能把 `StorageUse` 当百分比或自动修正异常值。
- 单点容量不能确定增长速率或磁盘满日期。只有实际趋势证据才能按采样跨度、增长率和假设估算，不能由快照给出确定的扩容值。
