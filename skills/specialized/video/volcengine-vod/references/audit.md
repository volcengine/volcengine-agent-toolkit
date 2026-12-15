# 审核信息

查询已有审核信息，不代表发起审核或改变审核状态。GetInnerAuditURLs 的名称包含内部用途，必须核对公开帮助、账号权限及用途；不能用它绕过媒资访问控制。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `GetAdAuditResultByVid` — 根据 Vid 获取广告审核结果

- 功能：根据 Vid 获取广告审核结果，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 GetAdAuditResultByVid`；命令标识 `vod20230701.GetAdAuditResultByVid`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--FileIds`（array）、`--SpaceName`（string）、`--Vid`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetInnerAuditURLs` — 获取内部审核用途的访问地址

- 功能：获取内部审核用途的访问地址，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 GetInnerAuditURLs`；命令标识 `vod20230701.GetInnerAuditURLs`；API 版本 2023-07-01。
- 风险：只读敏感访问；可能返回临时访问地址，限制在当前授权任务使用，不保存到复用样本。
- 关键参数：必填：`--FileNames`（array）、`--SpaceName`（string）、`--Vid`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
