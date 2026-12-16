# 调查查询

按原账号和地域使用调用者权限。将已核实的对象和时段填成字面参数，每次只执行一个只读动作。权限拒绝时记下动作、过滤条件及无法确认的结论。先读取原始包络，再按产品的数组和游标字段归一化页摘要；缺少预期数组时按结构异常处理。

| 待证事实 | 可用的只读入口 | 查到什么才够 |
|---|---|---|
| 动作、执行主体、时间与结果 | `ve cloudtrail LookupEvents`，权限 `cloud_trail:LookupEvents`。 | 核对 `Result.Trails` 中的事件、身份、目标、操作结果及 `Result.NextToken`。登录类别从事件行筛选。历史权限须核对对应时点的授权记录。 |
| IAM 当前控制台与 API 访问 | 对指定用户分别调用 `ve iam GetLoginProfile`、`ve iam ListAccessKeys`、`ve iam ListAttachedUserPolicies`。核对组授权时用 `ListGroupsForUser` 和 `ListAttachedUserGroupPolicies`。 | 登录配置、凭据状态、直接和组策略分别取证。角色、临时凭据和历史活动需要各自的证据。 |
| SSO 账号访问与角色 | `ve cloudidentity ListAccountAssignments`、`ve iam GetRole`。通过公开元数据选用对应的只读权限集策略查询。 | 对齐目标账号、权限集、分配主体与组关系；核对信任和权限内容。撤销分配后，已有会话状态需要另行确认。 |
| 资源状态和费用 | `ve ecs DescribeInstances`、`ve billing ListBillDetail`。有归属疑问时按需读取 `ve organization ListAccounts` 或 `ve billing ListFinancialRelation`。 | 匹配对象 ID、地域与账号、状态时点和消费时段。账单只有账号维度时保留资源归因缺口。 |
| 通知或历史投递 | 按已获授权的产品只读接口取得可关联的通知或归档记录。 | 通知触发项及接收关系需要原始记录。基础审计查询的近 90 天之外，仅核查已获授权的历史投递与实际覆盖。 |

IAM 当前访问核查按用户名定位。登录配置返回 `LoginProfileNotExist` 时，可确认未设该用户的控制台登录配置。API 凭据状态读 `Result.AccessKeyMetadata[].Status`。从直接或组绑定的 `Result.AttachedPolicyMetadata` 取 `PolicyName`、`PolicyType` 传给 `GetPolicy`，按绑定范围和 `Result.Policy.PolicyDocument` 判断动作、资源和条件。组成员关系按 `Result.UserGroups` 和分页字段确认。

已有明确起止时间时，使用 `python3 scripts/query_scope.py window --start 2026-12-09T23:00:00+08:00 --end 2026-12-09T23:45:00+08:00`。相对时段通过 `--kind last-night` 或 `--kind last-72-hours` 选择。`--as-of` 默认取脚本执行时刻，也可传入指定参考时刻。窗口截止时间以该时刻为上限。

审计请求的 `StartTime` 和 `EndTime` 使用脚本输出的 Unix 秒。读取回包时保留 `Result.Trails[].EventTime` 的 ISO 8601 字符串，可用 `jq '.Result.Trails[] | {EventTime, EventName, UserIdentity, Resources}'` 提取原值。换算时区时按字符串自带的时区解析。沿用实际请求的账号、地域、时段及过滤条件，将上一页游标填入下一条请求的 `NextToken`。产品有自己的分页字段时按该产品返回值遍历。

带偏移的输入按原偏移解析。普通日期时间按 `--zone` 解析，省略 `--zone` 时用 UTC+08:00。夏令时切换造成时点含义不明确时，须提供明确的 UTC 偏移。

需要检查多个脱敏页时，向 `python3 scripts/query_scope.py pages` 传入 JSON 文件。文件包含 `scope` 和 `pages`。每页的 `scope` 与请求范围一致，`cursor` 和 `next_cursor` 分别为请求游标和响应游标，无游标时都用 null。成功页另带非负整数 `count`，失败页带 `error`。只在 `complete` 为 true 时报告该范围已查全。
