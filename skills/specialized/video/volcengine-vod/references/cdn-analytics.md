# CDN 日志与分发统计

访问日志接口不是实时日志投递配置。明确时间窗口、域名、粒度和单位；按实际分页遍历。日志业务流量与本机下载量分别统计。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `DescribeIpInfo` — 查询访问 IP 信息

- 功能：查询访问 IP 信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod DescribeIpInfo`；命令标识 `vod.DescribeIpInfo`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Ips`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnAccessLog` — 查询 CDN 访问日志

- 功能：查询 CDN 访问日志，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCdnAccessLog`；命令标识 `vod.ListCdnAccessLog`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Domains`（string）、`--SpaceName`（string）。可选：`--EndTimestamp`（integer，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnHitrateData` — 查询 CDN 命中率统计

- 功能：查询 CDN 命中率统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCdnHitrateData`；命令标识 `vod.ListCdnHitrateData`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Domains`（string）、`--Interval`（string）、`--Metric`（string）。可选：`--EndTimestamp`（integer，可选）、`--NeedDetail`（boolean，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnPvData` — 查询 CDN 请求量统计

- 功能：查询 CDN 请求量统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCdnPvData`；命令标识 `vod.ListCdnPvData`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--DataType`（string）、`--Domains`（string）、`--Interval`（string）。可选：`--EndTimestamp`（integer，可选）、`--NeedDetail`（boolean，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnStatusData` — 查询 CDN 状态码统计

- 功能：查询 CDN 状态码统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCdnStatusData`；命令标识 `vod.ListCdnStatusData`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--DataType`（string）、`--Domains`（string）、`--Interval`（string）、`--Metric`（string）。可选：`--EndTimestamp`（integer，可选）、`--NeedDetail`（boolean，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnTopAccessUrl` — 查询访问量靠前的 URL

- 功能：查询访问量靠前的 URL，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCdnTopAccessUrl`；命令标识 `vod.ListCdnTopAccessUrl`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Domains`（string）、`--SpaceName`（string）。可选：`--EndTimestamp`（integer，可选）、`--SortType`（string，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListCdnUsageData` — 查询 CDN 用量统计

- 功能：查询 CDN 用量统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 ListCdnUsageData`；命令标识 `vod20221201.ListCdnUsageData`；API 版本 2022-12-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--DataType`（string）、`--Domains`（string）、`--Interval`（string）、`--Metric`（string）。可选：`--Area`（string，可选）、`--BillingRegion`（string，可选）、`--EndTimestamp`（integer，可选）、`--IpVersion`（string，可选）、`--Isp`（string，可选）、`--NeedDetail`（boolean，可选）、`--Protocol`（string，可选）、`--Region`（string，可选）、`--StartTimestamp`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
