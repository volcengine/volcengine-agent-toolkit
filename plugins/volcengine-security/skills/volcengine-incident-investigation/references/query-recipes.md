# 调查查询参数与事件清单

## 目录

- [现成只读查询入口](#现成只读查询入口)
- [哪些参数固定，哪些来自证据](#哪些参数固定哪些来自证据)
- [按调查问题选择 EventSource 和 EventName](#按调查问题选择-eventsource-和-eventname)
- [IAM 用户当前权限与访问入口](#iam-用户当前权限与访问入口)
- [控制台配置事件](#控制台配置事件)
- [从线索组装下一轮查询](#从线索组装下一轮查询)
- [统一调用方式](#统一调用方式)
- [资源与费用关联](#资源与费用关联)
- [完整性与历史记录](#完整性与历史记录)
- [核实依据](#核实依据)

## 现成只读查询入口

按下表直接选取与客户问题相关的查询，不逐案跑完整清单。IAM 用户的详细权限查询见后文；下表补齐身份定位、角色、SSO、组织、消息中心、资源和费用入口。CLI 接口及参数已按 `ve` 帮助核实，消息中心接口已按 OpenAPI 路由、请求结构和处理逻辑核实，正常调用无需重新发现接口。

普通接口使用 CLI 已登记的入口；消息中心五个查询接口使用本节给出的固定命令及 `--force`。其他接口未登记时，已有对应 API/MCP 工具就直接使用，均不可用时才结束该分支。不通过检索文档寻找替代接口，不换服务名、接口名、版本或 endpoint。`--force` 不用于表外接口或接口发现。表外产品只复用宿主已有产品技能提供的具体只读查询流程；没有现成查询流程就不展开。API/MCP 工具采用宿主已经提供的等价查询能力及参数，不要求与本仓技能同名。

### 身份定位与角色权限

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 当前调用身份与账号 | `ve sts GetCallerIdentity` | 无业务参数；使用当前或已有授权 profile | 核对账号、主体与身份类型，限制后续查询范围 |
| 定位 IAM 子用户 | `ve iam ListUsers` | `Offset=0`、`Limit=100`；`Query` 仅在已有名称线索时传入 | 读 `Result.UserMetadata[]`，找目标用户 ID、UserName、创建时间；最近创建的用户仍须与客户异常匹配 |
| 定位角色 | `ve iam ListRoles` | `Offset=0`、`Limit=100`；已知 `VolcSSOReserved` 前缀时可固定 `Query=VolcSSOReserved` | 读 `Result.RoleMetadata[]`，取得 RoleName、角色 ID、创建时间；按实际目标回读 |
| 角色当前状态与信任关系 | `ve iam GetRole` | `RoleName=<已确认角色名>` | 读 `Result.Role`，取信任主体、状态和角色标识，不从信任配置推断实际扮演者 |
| 角色当前策略 | `ve iam ListAttachedRolePolicies` | `RoleName=<已确认角色名>` | 读 `Result.AttachedPolicyMetadata[]`，对每项 PolicyName、PolicyType 调用 `ve iam GetPolicy` 读取实际权限 |
| AK 最近使用 | `ve iam GetAccessKeyLastUsed` | `AccessKeyId=<ListAccessKeys 返回的 AK ID>`；同时传已确认的 `UserName` | 读取最近使用时间、服务、地域；具体调用仍由审计核对 |
| 用户登录安全配置 | `ve iam GetSecurityConfig` | `UserName=<目标 IAM 用户名>` | 核查该用户安全配置；这是用户级查询，不作为主账号全局安全配置 |
| SAML 身份提供商 | `ve iam ListSAMLProviders`、`ve iam GetSAMLProvider` | 列表 `Offset=0`、`Limit=100`；详情 `SAMLProviderName=<列表或信任策略中的名称>` | 核查角色信任的提供商，不能只凭提供商名称判定访问正常 |

### SSO 当前身份与授权

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 服务启用状态 | `ve cloudidentity GetServiceStatus` | 无业务参数 | 读取当前查询账号可见的服务状态，与已有角色和实际访问分别核对 |
| 定位 SSO 用户 | `ve cloudidentity ListUsers`、`ve cloudidentity GetUser` | 列表 `PageNumber=1`、`PageSize=100`；已知名称传 `UserName`；详情传返回的 `UserId` | 取得云身份中心用户 ID，不能当作 IAM 用户 ID |
| 用户组与组成员 | `ve cloudidentity ListGroups`、`ve cloudidentity ListGroupMembers` | `PageNumber=1`、`PageSize=100`；成员查询传返回的 `GroupId` | 沿实际组成员关系核对组授权 |
| 权限集与具体权限 | `ve cloudidentity ListPermissionSets`、`ve cloudidentity GetPermissionSet`、`ve cloudidentity ListPermissionPoliciesInPermissionSet` | 列表 `PageNumber=1`、`PageSize=100`；详情和策略传 `PermissionSetId`；策略列表先不限定 `PermissionPolicyType` | 同时保留系统策略与内联策略；目标账号角色的生效权限继续沿 IAM 角色查询链核实 |
| 谁被授权访问哪个账号 | `ve cloudidentity ListAccountAssignments` | `PageNumber=1`、`PageSize=100`；只传已确认的 `PrincipalId`、`PrincipalType`、`PermissionSetId`、`TargetId` 线索 | 核对主体、权限集与目标账号四者的对应关系，再关联实际会话与操作 |

SSO 查询链：用户或组 ID → 账号分配 → 权限集 → 目标账号角色与绑定策略 → 审计中的实际登录、角色会话和资源操作。仅在已有授权范围内查询目标账号，不主动调用 `sts AssumeRole` 获取新发现账号的凭据。

### 组织与财务关系

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 当前组织及管理账号 | `ve organization DescribeOrganization` | 无业务参数 | 识别组织 ID、管理账号与当前账号所处位置 |
| 成员列表与详情 | `ve organization ListAccounts`、`ve organization DescribeAccount` | 列表 `Offset=0`、`Limit=100`；详情 `AccountId=<已确认成员 ID>` | 核对成员身份、加入信息和当前状态；历史创建或邀请者由审计确认 |
| 当前财务关系 | `ve billing ListFinancialRelation` | `Offset=0`、`Limit=100`；按已确认账号传 `AccountIDSearchList` 数组；首轮不限定 `Relation`、`Status` | 读取关系类型、双方账号和状态，结合建立/解除审计确定付款区间 |

组织与财务分别查询。没有组织管理权限时，保留已查明的管理账号和权限错误，继续当前账号可查的访问与资源；不从 IAM 用户列表推断组织成员增减。

### 消息中心、账号安全联系信息与费用告警

消息中心以下五个查询接口已通过真实 `ve` 调用验证：服务固定为 `consolemessage`，版本 `2024-05-01`，接入地址 `open.volcengineapi.com`，使用 POST JSON 请求。该服务未在当前 CLI 元数据中登记，调用这五个接口时固定传 `--force`，无需先查服务帮助或寻找其他入口。账号保持为本轮已授权账号。以下接口用于直接查询配置和通知，再关联变更审计。

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 当前消息联系人 | `ve consolemessage ListIdentity` | `Limit=100`、`IdentityTypes=[1,3]`；需要查子账号联系人时加入 `2`；`Name` 仅在已有精确名称时传入；按返回的 `NextToken` 翻页 | 读取 `Result.List` 中联系人 `ID`、`Type`、`UserId`、`Name`、`Email`、`EmailVerify`、`UpdatedTime`，定位被修改的联系人 |
| 消息类别与二级类别 ID | `ve consolemessage ListPrimeMsgType` | `Limit=100`、`Offset=0`，按返回分页信息查完 | 从 `Result.List[].MsgSubTypeDBList` 取得实际二级类别 `ID`，按类别名称选择本次涉及的通知类别 |
| 某类消息当前发给谁 | `ve consolemessage ListMsgContact` | `SubTypeIds=<二级类别 ID 的逗号分隔字符串>` 必填；`Type=0` 固定为基本接收配置 | `Result` 为二级类别 ID 到联系人列表的映射；核对接收人的联系人 ID、类型、邮箱及 `IsEmailUnsubscribed` |
| 定位客户收到的提醒 | `ve consolemessage ListInMail` | `Limit=100`、`ReadStatus=-1`；已知标题传 `Title`，已知类别传 `PrimeTypeId` / `SubTypeId`；按返回的 `NextToken` 翻页；不传 `DataScope` | 读取 `Result.List` 中 `ID`、`AccountId`、`Title`、`CreatedTime`、`Content`，与客户现象和本轮时间窗口匹配 |
| 提醒完整内容与目标 | `ve consolemessage GetInMailInfo` | `ID=<ListInMail 返回的通知 ID>` 必填 | 核对 `Result` 中 `AccountId`、`Title`、`Content`、`CreatedTime`、`Target`，再关联登录、资源或费用事件 |
| 组织成员的安全联系信息 | `ve organization GetAccountSecureContactInfo` | `AccountId=<已确认成员账号 ID>` 必填 | 读取该成员账号安全联系信息，与消息中心联系人分别核对 |
| 费用告警接收人 | `ve billing ListRecipientInformation` | `Limit=100`、`Offset=0` | 读取费用告警接收配置，仅用于涉及费用告警收件人的问题 |

联系人类型 `1` 是主账号联系人，`2` 是子账号联系人，`3` 是消息接收人；`ListMsgContact.Type=0` 表示基本接收关系，和 `ListIdentity.IdentityTypes` 的联系人类型是两类参数。`ListIdentity` 翻页须保留原 `IdentityTypes`、`Name` 和 `Limit`。邮箱由接口脱敏返回，按联系人 ID 和审计中的实际变更字段关联，不从掩码还原完整邮箱。

使用以下完整命令，只替换由上一条查询或已有证据取得的 ID；所有业务参数放入 `--body`，不再同时传其他业务参数：

```bash
ve consolemessage ListIdentity --version 2024-05-01 --endpoint open.volcengineapi.com --method POST --force --body '{"Limit":100,"IdentityTypes":[1,3]}'
ve consolemessage ListPrimeMsgType --version 2024-05-01 --endpoint open.volcengineapi.com --method POST --force --body '{"Limit":100,"Offset":0}'
ve consolemessage ListMsgContact --version 2024-05-01 --endpoint open.volcengineapi.com --method POST --force --body '{"SubTypeIds":"<sub-type-ids>","Type":0}'
ve consolemessage ListInMail --version 2024-05-01 --endpoint open.volcengineapi.com --method POST --force --body '{"Limit":100,"ReadStatus":-1}'
ve consolemessage GetInMailInfo --version 2024-05-01 --endpoint open.volcengineapi.com --method POST --force --body '{"ID":<in-mail-id>}'
```

当前线上接口不接受 `DataScope=All`，已实际返回 `InvalidParamError`；按上面的已验证调用省略该参数。不要根据尚未部署的源码参数切换版本或探测其他取值。

`ListMsgContact` 对没有独立接收人配置的消息类别会返回主账号联系人作为默认接收人。按返回的实际接收结果描述，不把该默认结果写成有人新增了接收关系。`ListInMail` 没有 `StartTime` / `EndTime` 参数；使用返回的 `CreatedTime` 核对调查窗口，翻页保留相同筛选，不添加未定义的时间参数。

通知邮箱查询链：`ListIdentity` 定位联系人 → `ListPrimeMsgType` 取得相关类别 ID → `ListMsgContact` 确认接收配置 → 沿联系人 ID 和已知身份、IP、时段查创建、邮箱更新或接收关系变更 → 核对变更请求、结果与当前配置。需要匹配具体提醒时补充 `ListInMail → GetInMailInfo`。当前邮箱和更新时间用于定位对象；修改者、前后值及修改成功由对应审计确认。

账号安全邮箱涉及组织成员时，另查 `GetAccountSecureContactInfo` 并追查 `ChangeAccountSecureContactInfo` 的实际请求和结果；其范围为组织成员安全联系信息。消息联系人、成员安全联系信息和费用告警接收人不相互代替。查完已有工具和线索仍有直接影响定位的缺口时，只补问必要的客户信息。

### 资源状态与提额

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 产品或资源类型尚未定位 | `ve resourcecenter SearchResources` | `MaxResults=100`；首轮不构造未知 `Filter` | 从返回结果取得资源标识、类型和地域，再回读相关对象 |
| 通用资源详情 | `ve resourcecenter GetResourceDescription` | `Identifier`、`TypeName` 取资源查询结果；`Region` 取该对象实际地域 | 读取具体配置与状态，资源中心不可用时转下列已知产品查询 |
| ECS 支持的地域 | `ve ecs DescribeRegions` | `MaxResults=100` | 跨地域查询范围取返回的真实 RegionId，不猜地域名 |
| ECS 当前状态 | `ve ecs DescribeInstances` | `MaxResults=100`；目标明确时传 `InstanceIds.1=<实例 ID>`；`--region=<已确认地域>` | 核对目标状态与关联配置；空列表不单独证明已释放 |
| EIP 当前状态 | `ve vpc DescribeEipAddresses` | `MaxResults=100`；传已确认的 `AllocationIds.1` 或 `AssociatedInstanceId`；地域取关联资源 | 核对 EIP、绑定对象和计费状态 |
| 带宽包当前状态 | `ve vpc DescribeBandwidthPackages` | `MaxResults=100`；`BandwidthPackageIds.1=<已确认带宽包 ID>`；地域取关联资源 | 核对带宽包及关联计费项，仅在与本次操作有关时查询 |
| 提额申请及当前配额 | `ve quota ListQuotaApplications`、`ve quota GetQuotaApplication`、`ve quota GetProductQuota` | 申请列表 `MaxResults=100`，按已确认的 `ProviderCode`、`QuotaCode` 筛选；申请详情传 `ApplicationID`；配额详情传原记录中的 `ProviderCode`、`QuotaCode`、`Dimensions` | 仅在提额线索出现时回读申请状态和配额；维度参数从原请求取值，不造默认值 |

资源查询链：审计或资源清单中的资源 ID、地域 → 当前资源详情 → 关联磁盘、EIP、带宽包等本次相关对象 → 对应订单或账单。只查询会影响本次结论和处理建议的资源。

### 账单与订单

| 查询目的 | 直接调用 | 固定参数 / 从证据取值 | 结果用途 |
| --- | --- | --- | --- |
| 当前余额与欠费快照 | `ve billing QueryBalanceAcct` | 无业务参数 | 与付款账号、财务关系分别核对，不直接当作某次操作产生的损失 |
| 原始账单明细 | `ve billing ListBillDetail` | `Limit=100`、`Offset=0`、`BillPeriod=YYYY-MM`；有目标时传 `InstanceNo`；`Product`、`OwnerID`、`PayerID` 按返回代码或账号 ID 传数组 | 按问题涉及月份查询，关联资源、消费时间与付款主体 |
| 创建或退订订单 | `ve billing ListOrders`、`ve billing GetOrder`、`ve billing ListOrderProductDetails` | 列表 `MaxResults=100`，`CreateTimeStart`、`CreateTimeEnd` 取调查区间；首轮不限定 `Status`、`OrderType`；详情和商品明细传正式 `OrderID` | 找到对应购买、退订、退款及关联商品，区分预下单与最终结果 |
| 可用计费实例清单 | `ve billing ListAvailableInstances` | `MaxResults=100`；`Product`、`InstanceIDs`、开始/到期时间仅在有明确筛选依据时传入 | 仅在需要这类计费实例清单时查询；常规退订调查直接查订单与 ECS 状态，不默认扫此列表 |

正式订单 ID 取自订单查询结果或审计中的正式下单响应。预订单 ID（例如 `BO...`）先通过订单列表关联正式订单，不直接传给 `GetOrder`。费用、订单已定位时只回读相关对象，不把全账号产品费用混入客户回复。

### 分页与调用参数

- `Offset` / `Limit` 类接口从 `Offset=0`、`Limit=100` 开始，结合返回总数与分页信息查完；SSO 列表从 `PageNumber=1`、`PageSize=100` 开始继续翻页。
- `NextToken` 类接口保留相同账号、地域和筛选条件，原样传上一页返回的 token。不要把 ClientToken、会话 token、脱敏占位符或其他查询的 cursor 当作 NextToken。
- 普通接口省略 `--version`、`--endpoint`、`--method`，使用 `ve` 的现成元数据；消息中心五个接口固定使用前文给出的版本、接入地址、POST 和 `--force`。沿用当前或已有授权 profile，不切换默认 profile。
- 审计查询通过随包 `incident_query.py lookup` 执行，底层接口为 `ve cloudtrail LookupEvents`。后文中的 `CreateUser`、`DeleteInstances`、`AssumeRole` 等均是要检索的历史事件名，不是本轮要执行的业务操作。

## 哪些参数固定，哪些来自证据

使用 `ve` 时，优先在当前 Skill 目录运行随包的 `scripts/incident_query.py`，统一时间转换、账号校验、原始事件解析和分页。其他审计技能或 API/MCP 工具按同样的账号、时间、操作者、目标及过滤语义查询。

```bash
python3 scripts/incident_query.py window --period yesterday-night
python3 scripts/incident_query.py lookup --expected-account-id '<account-id>' --start-time '<start-rfc3339>' --end-time '<end-rfc3339>' --condition EventSource=signin --condition EventName=ConsoleSignIn
python3 scripts/incident_query.py lookup --expected-account-id '<account-id>' --start-time '<start-rfc3339>' --end-time '<end-rfc3339>' --condition EventSource=iam --condition EventName=CreateUser --match-target '<user-name>'
```

将 `window` 返回的 `Start` / `End` 原样传给后续查询。脚本返回 `Events` 的 `EventDetail`、`RequestParameters`、`ResponseElements` 已解析为对象，原始身份、AK ID 和资源 ID 保留原值；`Window` 是实际查询范围，`Count` 是返回的命中数。读取 `Status` 和 `Complete` 后再解释结果：失败不作空记录，未取完的分页不作全量无活动结论。客户回复仍按原有回复规则组织，不输出整份脚本 JSON 或查询记录。

| 参数 | 何时固定 / 如何取值 | 对调查的作用 |
| --- | --- | --- |
| 预期账号、StartTime、EndTime | 由客户范围和已核实身份确定；原始 `LookupEvents` 接口使用 Unix 秒整数；先读取当前时间，EndTime 不晚于该时刻，本轮固定；扩展窗口时另记新范围 | 不混入其他账号；分页与多事件查询使用同一窗口 |
| EventSource、EventName | 查某类行为时直接使用下表中的具体值 | 同名事件用事件源区分，例如 `iam.CreateUser` 与 `cloudidentity.CreateUser` |
| SourceIPAddress | 使用客户给出的 IP 或原始事件的来源 IP，单个完整 IPv4 / IPv6 值 | 以 IP 为入口时先不限定事件名，发现身份后移除 IP 条件继续追查 |
| AccessKeyID | 使用已确认的云账号 AK ID 或事件中的凭据标识 | 查该凭据执行过的操作；新 AK 的创建者使用的是另一凭据，查创建事件时不限定为新 AK |
| IdentityType、IdentityName | 已知 IAM 调用者可固定 `IdentityType=IAMUser`，名字取已解析的 IAM 用户名 | 筛选的是操作者；数字用户 ID 先解析，目标用户不能直接填成调用者 |
| ResourceID、ReadOnly | 资源 ID 来自线索或上一轮事件；只查资源变更时固定 `ReadOnly=false` | 查读取/调用行为时去掉写操作限制；身份对象是否支持 ResourceID 以实际记录为准 |
| EventID、RequestID | 使用原始事件的标识或客户给定且已确认类型的标识 | 精确回查事件；不要使用本次 LookupEvents 自己的请求 ID 替代业务事件 RequestID |
| Region、ErrorCode | 仅在客户范围或待验证问题要求时加上 | 首轮不固定某地域、成功或失败，保留跨地域活动与失败尝试 |

**按当前问题只选必要条件。** `LookupConditions` 按 AND 组合；表内同一行的多个 EventName 要分别查询，不能用逗号拼成一个值，也不能重复 EventName 表达 OR。查某身份的全部活动时不限定事件名；查谁创建/授权目标对象时，使用行为事件再核对目标字段。

### 原始 LookupEvents 的时间与回包

直接调用 `ve cloudtrail LookupEvents` 时，`StartTime`、`EndTime` 使用 **Unix 秒**，可由带时区时间通过 `int(datetime.timestamp())` 转换。毫秒值会把查询区间推到未来；即使接口返回成功和空数组，也不能用该结果判断没有活动。

首轮按客户时段或最近 3 天查询，不机械查询 90 天。服务端按收到请求时的当前时间检查最近 90 天边界，事先计算的“恰好 90 天前”可能在执行时已超出范围。使用支持时间窗口校验的审计实现；本仓 `events lookup --lookback-days 90` 已处理边界。原始调用遇到 `InvalidParameterStartTime` 时重新读取当前时间、核对实际查询日期，并建立合法的新窗口重查；保持秒单位，不改成毫秒试探，也不携带旧窗口的翻页 token。

原始成功响应的事件数组位于 **`Result.Trails`**，每条事件的 `EventDetail` 是完整事件 JSON。包装工具输出的 `Events` 按其文档读取，不把原始响应投影为 `Result.Events`。错误回包、解析失败、错误字段的空投影和无效时间范围都不是“未查到事件”；先修正调用或记录实际阻塞，再交付结论。

`DescribeTrails` 查询的是跟踪配置，返回空不能用于判断审计事件不存在，也不作为 `LookupEvents` 的前置条件。SSO 访问同时核查 `signin / ConsoleSignIn` 及对应角色的后续操作，不仅查询 `AssumeRoleWithSAML` 后就判断无人登录。

下表“详情中核对”列中的 `UserName`、`PrincipalId`、`TargetId` 等是业务请求/响应字段，**不加入 LookupConditions**。在完整事件的请求、响应与身份字段中读取它们；未记录的字段标为缺口。

## 按调查问题选择 EventSource 和 EventName

命中一个调查问题时使用对应行。首轮查核心事件；有撤销、清理或配置变化线索时再查同一行的变更事件，不对每个案件机械跑完整张表。

### 登录、IAM 身份与凭据

| 调查问题 | 固定 EventSource | 固定 EventName | 详情中核对 / 下一轮关联 |
| --- | --- | --- | --- |
| 是否通过控制台登录 | `signin` | `ConsoleSignIn` | 登录身份、来源 IP、登录方式、结果；无登录记录仍查 API 活动 |
| 何时登出 | `signin` | `ConsoleSignOut` | 与登录主体和会话关联；登出后仍查其他凭据 |
| 谁创建/变更 IAM 用户 | `iam` | `CreateUser`、`UpdateUser`、`DeleteUser` | 目标 `UserName`、响应中的用户 ID、调用者；用户 ID 串联后续操作 |
| 谁建立/修改控制台访问 | `iam` | `CreateLoginProfile`、`UpdateLoginProfile`、`DeleteLoginProfile` | 目标 `UserName`、`LoginAllowed`、密码重置/安全认证相关配置；不展示密码 |
| 谁创建/禁用/删除 AK | `iam` | `CreateAccessKey`、`UpdateAccessKey`、`DeleteAccessKey` | 目标 `UserName`，新建响应中的 AK ID；更新/删除请求的 `AccessKeyId`、更新后的 `Status`。业务字段 `AccessKeyId` 与查询键 `AccessKeyID` 大小写不同 |
| 谁给用户提权 | `iam` | `AttachUserPolicy`、`DetachUserPolicy` | `UserName`、`PolicyName`、`PolicyType`；结合策略内容和作用范围判断权限 |
| 谁通过用户组赋权 | `iam` | `AddUserToGroup`、`RemoveUserFromGroup`、`AttachUserGroupPolicy`、`DetachUserGroupPolicy` | 目标用户、用户组、策略；继续沿组成员关系查实际受影响身份 |
| 谁建立/变更角色入口 | `iam` | `CreateRole`、`UpdateRole`、`DeleteRole` | `RoleName`、`TrustPolicyDocument`、`MaxSessionDuration`（配置上限）及返回的角色 ID；信任主体与有效会话 |
| 谁给角色提权 | `iam` | `AttachRolePolicy`、`DetachRolePolicy` | `RoleName`、`PolicyName`、`PolicyType`；将调用者与被授权角色分开 |
| 已绑定策略是否被改写 | `iam` | `CreatePolicy`、`UpdatePolicy`、`DeletePolicy` | 策略标识、策略文档；`UpdatePolicy` 重点看 `NewPolicyDocument`，追查受该策略影响的身份 |
| 角色会话由谁签发 | `sts` | `AssumeRole` | `RoleTrn`、`RoleSessionName`、调用身份、会话返回标识；向后关联资源操作，未记录签发链时保留缺口 |

云产品 API Key 的调用日志走对应产品能力，不能将其当作云账号 AK 填入 `AccessKeyID`。角色或 SSO 会话的身份类型、名称取实际事件，不套用 `IdentityType=IAMUser`。

### IAM 用户当前权限与访问入口

火山 [IAM 策略](https://docs.volcengine.com/docs/6257/64963)分为系统预设策略（System）和自定义策略（Custom），均通过关联策略赋权；用户还会继承所在用户组的策略。创建和授权事件说明历史变化，当前绑定权限按下表参数直接查询，沿用已确认账号与 profile。

| 要回答的问题 | Action | 参数取值 | 读取结果 / 下一步 |
| --- | --- | --- | --- |
| 目标用户是谁 | `ve iam GetUser` | `UserName=<目标用户名>`；只有数字 ID 时使用 `ID=<用户 ID>`，二者选一 | 读 `Result.User`，取用户 ID、UserName、状态和创建时间；后续 UserName 使用解析后的目标用户名 |
| 直接绑定了哪些策略 | `ve iam ListAttachedUserPolicies` | `UserName=<目标用户名>` | 读 `Result.AttachedPolicyMetadata[]`，每项 PolicyName、PolicyType、PolicyScope；System 与 Custom 均保留 |
| 属于哪些用户组 | `ve iam ListGroupsForUser` | `UserName=<目标用户名>`、`Offset=0`、`Limit=100`，不加模糊 Query | 读 `Result.UserGroups[]`，取回全部用户组；组列表为空时结束此分支 |
| 用户组带来哪些策略 | `ve iam ListAttachedUserGroupPolicies` | 对每个已查到的组传 `UserGroupName=<组名>` | 读 `Result.AttachedPolicyMetadata[]`，记录组与策略的关联、策略类型及作用范围 |
| 每条策略具体允许或拒绝什么 | `ve iam GetPolicy` | `PolicyName`、`PolicyType` 均取绑定结果，不把类型固定为 System | 读 `Result.Policy`，取策略文档的 Effect、Action、Resource、Condition（若有），结合绑定范围解释权限；多策略合并时考虑显式 Deny |
| 是否有控制台入口或 AK | `ve iam GetLoginProfile`、`ve iam ListAccessKeys` | 均显式传 `UserName=<目标用户名>` | 分别读 `Result.LoginProfile` 和 `Result.AccessKeyMetadata[]`，取 LoginAllowed 和凭据状态；与权限来源分开记录，不输出密码或密钥秘密值 |

上表字段名以当前 CLI 实际返回为准。解析前先 `jq 'keys'` 或打印顶层键确认字段名，再写投影；投影结果为空时先核对字段名和 `ResponseMetadata.Error`，不把字段名猜错导致的空结果写成“没有权限/没有凭据”。`AttachedPolicyMetadata` 不是 `AttachedPolicies`，`UserMetadata` 不是 `Users`。

先完成“用户直接策略 → 用户组及组策略 → 策略内容”这条查询链，再报告当前绑定权限。历史授权人由前表的审计事件确认，不用当前策略反推历史权限，也不用窗口内无策略创建事件证明当前无权限。

本表查完且没有新的授权线索时，交付直接策略、用户组策略和策略内容的结论，不另外探测权限机制或接口。已有查询路径失败或未覆盖时，写明具体影响，只对完整查证的路径给出“无”结论。云身份中心权限集的查询入口已在前文列出，仅在 SSO 线索下展开。

### 云身份中心（SSO）

| 调查问题 | 固定 EventSource | 固定 EventName | 详情中核对 / 下一轮关联 |
| --- | --- | --- | --- |
| 谁开通/关闭云身份中心 | `cloudidentity` | `EnableService`、`DisableService` | 调用者、开通/关闭时间及结果；继续查同窗口的新用户和分配 |
| 谁建立/变更 SSO 用户 | `cloudidentity` | `CreateUser`、`UpdateUser`、`DeleteUser`、`ResetPassword` | 用户名和用户 ID、变更类型；与 IAM 用户分开记录 |
| 谁定义权限集 | `cloudidentity` | `CreatePermissionSet`、`UpdatePermissionSet`、`DeletePermissionSet` | 权限集 ID、`Name`、`SessionDuration`（配置时长）；名字不能替代实际权限内容 |
| 权限集包含什么权限 | `cloudidentity` | `AddSystemPolicyToPermissionSet`、`AddInlinePolicyToPermissionSet`、`UpdateInlinePolicyToPermissionSet`、`RemovePermissionPolicyFromPermissionSet` | `PermissionSetId`、系统策略名 `PermissionPolicyName` 或内联策略内容 |
| 权限被授予谁、在哪个账号使用 | `cloudidentity` | `CreateAccountAssignment`、`DeleteAccountAssignment` | **`PrincipalType`、`PrincipalId`、`PermissionSetId`、`TargetId`**；四者共同确定授权边，返回 `TaskId` 时继续核对最终生效情况 |
| 权限集是否部署到目标账号 | `cloudidentity` | `ProvisionPermissionSet`、`DeprovisionPermissionSet` | `PermissionSetId`、`TargetId`、任务结果和目标账号实际角色/权限 |
| 用户通过组得到哪些权限 | `cloudidentity` | `AddUserToGroup`、`RemoveUserFromGroup` | 用户 ID、组 ID，再关联 `PrincipalType` 为组的账号分配 |

典型追溯顺序：`CreateUser` 的用户 ID → `CreateAccountAssignment.PrincipalId` → `PermissionSetId` 对应的策略内容 → `TargetId` 对应账号 → 该账号角色会话和资源操作。同名 SSO 用户、权限集、角色之间依靠 ID 和会话映射关联。

### 企业组织与财务关系

| 调查问题 | 固定 EventSource | 固定 EventName | 详情中核对 / 下一轮关联 |
| --- | --- | --- | --- |
| 谁建立组织或成员 | `organization` | `CreateOrganization`、`CreateAccount` | 创建者；`CreateAccount` 请求的 `AccountName`、`OrgUnitId`，响应中的成员账号 ID；记录管理账号与成员账号 |
| 已有账号如何加入 | `organization` | `InviteAccount`、`AcceptInvitation` | 被邀请 `AccountId`、邀请和接受记录的关联标识及结果 |
| 成员何时退出/被移除 | `organization` | `QuitOrganization`、`AcceptQuitApplication`、`RemoveAccount` | 目标成员 ID、申请与处理结果；保留已经退出成员的历史资源和费用 |
| 成员登录是否被打开/关闭 | `organization` | `EnableConsoleLogin`、`DisableConsoleLogin` | 目标 `AccountId`、调用者、结果；继续核查 SSO/角色/AK 入口 |
| 谁建立/解除财务关系 | `billing` | `CreateFinancialRelation`、`DeleteFinancialRelation` | `SubAccountID`、`Relation`，删除时的 `RelationID`；建立与解除时间、付款主体、结果；不要把它当作组织退出或访问撤销 |

财务关系类型取事件中的实际 `Relation`，按对应关系的生效区间关联付款主体和费用。资源是否仍运行、访问是否仍有效分别核查。

### 资源侧的常见落点

| 调查问题 | 固定 EventSource | 固定 EventName | 详情中核对 / 下一轮关联 |
| --- | --- | --- | --- |
| 谁创建计算资源 | `ecs` | `RunInstances` | 返回的实例 ID、数量、地域、规格及调用身份，按实例 ID 追后续状态和费用 |
| 实例何时删除 | `ecs` | `DeleteInstances` | 目标实例 ID、操作结果、异步终态；继续核查关联资源和费用 |

资源种类已知且只需还原该资源的完整变更时，优先 `ResourceID=<resource-id>` 加 `ReadOnly=false`，不限制为上述两种事件；数据访问调查按产品实际日志覆盖补查读取和调用。发现其他行为时，从实际返回的审计记录取 EventSource、EventName 继续查询，不寻找或调用同名业务接口。

## 控制台配置事件

以下具体 EventName 是需要关注的控制台/历史行为。先按 **EventName + 已确定账号/窗口** 查询，从命中记录读取 EventSource 后再限定来源；不根据界面所属产品猜来源。这些是审计检索条件，不要求 CLI 提供同名业务调用。

| 固定 EventName | 关注内容 |
| --- | --- |
| `UpdateFinancialRelation` | 财务关系变更；读取目标成员、关系类型、变更动作和结果，不能仅凭事件名认定解除托管 |
| `UpdateMFASettings` | MFA 状态与 `SkipLoginMFAInSso` 等实际变更字段，确认是否降低登录保护 |
| `UpdateUnifiedSettings`、`UpdateUserUnifiedSettings` | 设置更新的实际请求字段；请求参数为空时只能确认调用发生，具体配置变更待查 |
| `CreateInstanceTerminatePreOrder` | 退订预下单中的实例、镜像、云盘及预订单标识；随后回读正式订单，预下单不作为退款完成证据 |
| `AsyncCreateOrder` | 预订单转为正式订单的请求与响应，读取实际正式订单 ID，再通过订单接口核对状态 |

消息中心关注 `AddIdentity`、`UpdateIdentity`、`DeleteIdentity` 以及 `AddMsgContact`、`UpdateMsgContactByMsg`、`UpdateMsgContactByContact`、`DeleteMsgContact` 的历史审计。用联系人 `ID`、目标类别和请求字段匹配，`EventSource` 取该账号实际事件中的值；已知身份/IP/时段时先查询其相关活动，再核对这些动作。这些是要检索的历史行为，不在调查中执行修改。通知发送、邮箱验证、联系人邮箱更新和接收关系变更分别判断。

## 从线索组装下一轮查询

| 已有线索 | 第一条查询的条件 | 命中后如何继续 |
| --- | --- | --- |
| 可疑 IP | `SourceIPAddress=<ip>`，不限定 EventName | 提取 IAM/角色/AK；按身份或 AK 查其他来源的活动，避免被原 IP 条件截断 |
| 陌生 IAM 用户 | `EventSource=iam`、`EventName=CreateUser`；在详情匹配目标用户名/ID | 从创建者向前追；查 `CreateAccessKey`、`CreateLoginProfile`、`AttachUserPolicy`，再按新用户身份查其全部活动 |
| 陌生 SSO 用户 | `EventSource=cloudidentity`、`EventName=CreateUser`；在详情匹配用户 ID | 按 `CreateAccountAssignment.PrincipalId` 找授权，读取权限集策略，再去 `TargetId` 账号查实际操作 |
| 陌生成员 | `EventSource=organization`、`EventName=CreateAccount`；在响应匹配成员 ID | 查创建者、SSO 分配、成员登录开关和财务关系；非创建加入则查邀请/接受；成员内活动用该成员授权身份查询 |
| 可疑 AK | `AccessKeyID=<access-key-id>`，不限定 EventName | 向后看全部活动；向前另查 `iam.CreateAccessKey` 并匹配创建响应里的 AK ID |
| 被滥用角色 | `EventSource=iam`、`EventName=AttachRolePolicy`；在详情匹配 `RoleName` | 查 `UpdateRole` 信任变化、`sts.AssumeRole` 签发和该角色会话的后续操作 |
| 资源/费用异常 | 已知资源用 `ResourceID`；仅有费用先定位产品、地域、时间和资源 | 提取创建/变更事件中的调用者，再追凭据、权限及其他资源 |

例如调查陌生成员：先查 `organization.CreateAccount` 确认成员 ID 与创建者，再查 `cloudidentity.CreateAccountAssignment` 中 `TargetId` 为该成员的记录；用同条记录的 `PrincipalId` 与 `PermissionSetId` 找到被授权身份和权限。进入该成员账号后沿会话查资源操作。`TargetId` 在返回详情中匹配，不把它作为 LookupEvents 条件，也不把成员 ID 填成创建者 `IdentityName`。

## 统一调用方式

以下命令针对本仓 `volcengine-cloud-trail` 实现，在宿主实际定位到的技能目录运行，沿用其工具版本、账号校验和 Agent 来源标识要求。使用其他审计实现时，依其说明完成等价查询，不假设存在同名脚本或选项。以“谁获得了目标账号的 SSO 访问权限”为例：

```bash
python3 scripts/cloud_trail.py --expected-account-id '<account-id>' events lookup --event-source cloudidentity --event-name CreateAccountAssignment --start-time '<start-rfc3339>' --end-time '<end-rfc3339>' --fetch-all --raw
```

使用本仓脚本查询其他问题时，只替换上表确定的条件；IP、AK、事件 ID 等使用 `--condition 'Key=Value'`。使用其他实现时，将这些条件映射到它的参数，保留相同筛选语义。本轮账号和起止时间保持不变。先读完整事件里的四个授权字段，再形成下一条查询。

## 资源与费用关联

- 有费用线索时，复用选中的费用分析及账单查询能力；本仓费用分析实现为 `volcengine-billing-and-cost-management`。查询产品、计费项、用量、单价和金额构成，按实际可用维度定位账号、地域、资源和时间；费用分析与原始账单查询分属不同技能时组合使用。同时沿已知资源和账号查询创建、变更及调用身份，不等待取得提醒原文或逐资源账单。费用归因接口不承担逐资源原始账单查询。
- 结合本次已关联操作、资源/订单/用量关联键、消费区间和付款主体核对影响；对照托管生效区间和正常业务基线。聚合账单只归因到已有粒度。
- 当前不存在的成员和资源仍查历史创建/删除、订单和账单记录。欠费提醒是余额快照，不累加成损失，也不把余额差直接归因给某次操作。

## 完整性与历史记录

所有实现都须检查查询覆盖和完整分页，取得影响结论的完整事件。以下选项、返回标识和导出限制针对本仓审计实现；使用其他技能或工具时，依其真实协议检查相同要求，不假设返回字段和数据格式一致。

- `--fetch-all` 有页数上限，检查 `Complete`、`HasMore`、`PageCount`；达到上限时继续分页或转已有 TLS 日志。`--all` 只取一页。多事件分别查询时记录每个条件的完成情况。
- 完整事件使用 `--raw`，输出为带注释的 JSONC，不直接交给 `json.loads`；保存原始查询范围、条件、`ResolvedWindow`、`QueryFingerprint` 和查询 RequestIds。
- 超过近 90 天或需要复杂检索时，按 CloudTrail 的历史/TLS/TOS 参考核对既有日志覆盖；创建跟踪、索引或补投需要对应写授权。基础导出上限 200 条，超限按其 `result-export.md` 处理。
- 查不到已知操作时核对账号、时间、时区、来源和接入范围，有 RequestID 优先精确定位。分支缺权限或记录时保留内部待查项，继续其他可查分支；交付只保留直接影响客户所问结论的缺口。

## 核实依据

- [IAM 基本概念](https://docs.volcengine.com/docs/6257/64963)、[ListAttachedUserPolicies](https://docs.volcengine.com/docs/6257/65032)、[ListAttachedUserGroupPolicies](https://docs.volcengine.com/docs/6257/1157769)：核对系统/自定义策略、用户组继承及实际绑定查询；本节只读 Action 与参数已逐项用 `ve iam <Action> --help --detail` 核实。
- [支持操作审计的产品](https://www.volcengine.com/docs/7015/1142171)：核对事件源；管控面 API 事件使用对应 API Action。本表查询接口已按 `ve` 元数据核实；其他历史行为从实际审计记录识别，不在运行时探索新的业务接口。
- [CreateAccountAssignment](https://www.volcengine.com/docs/7165/1505236)：核对四个授权字段与返回的 TaskId，区分请求受理和实际生效。
- [财务托管概述](https://www.volcengine.com/docs/6269/110617)：核对付款主体和托管期间的费用关系。
- 消息中心 OpenAPI `2024-05-01`：`consolemessage` 服务的五个只读接口已通过固定 `ve --force` 命令实际调用成功，账号与联系方式不写入技能。参数、联系人类型、默认接收关系与分页同时按实际路由、请求结构和响应处理核对；`ListInMail` 使用线上已接受的参数。
