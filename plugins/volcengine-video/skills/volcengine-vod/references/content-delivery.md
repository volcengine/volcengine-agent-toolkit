# 内容刷新、预热与封禁

刷新、预热、封禁和解封是不同操作。明确 URL 或目录、数量、任务类型和影响；预热可能产生回源流量。先查询配额和已有任务，提交后查询状态，不重复创建。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `ListCDNTasks` — 查询 CDN 内容任务

- 功能：查询 CDN 内容任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ListCDNTasks`；命令标识 `vod.ListCDNTasks`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。可选：`--DomainName`（string，可选）、`--EndTimestamp`（integer，可选）、`--PageNum`（integer，可选）、`--PageSize`（integer，可选）、`--StartTimestamp`（integer，可选）、`--Status`（string，可选）、`--TaskId`（string，可选）、`--TaskType`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `CreateCDNPreloadTask` — 创建 CDN 内容预热任务

- 功能：创建 CDN 内容预热任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 CreateCDNPreloadTask`；命令标识 `vod20210101.CreateCDNPreloadTask`；API 版本 2021-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--Urls`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateCDNRefreshTask` — 创建 CDN 内容刷新任务

- 功能：创建 CDN 内容刷新任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 CreateCDNRefreshTask`；命令标识 `vod20210101.CreateCDNRefreshTask`；API 版本 2021-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--Type`（string）、`--Urls`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DescribeVodContentQuota` — 查询内容操作配额

- 功能：查询内容操作配额，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 DescribeVodContentQuota`；命令标识 `vod20260101.DescribeVodContentQuota`；API 版本 2026-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：帮助未标记顶层必填项，仍须核对嵌套或互斥要求。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodContentTasks` — 查询点播内容操作任务

- 功能：查询点播内容操作任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 DescribeVodContentTasks`；命令标识 `vod20260101.DescribeVodContentTasks`；API 版本 2026-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--DescribeContentTasksParam.TaskType`（string）、`--SpaceName`（string）。可选：`--DescribeContentTasksParam.DomainName`（string，可选）、`--DescribeContentTasksParam.EndTime`（integer，可选）、`--DescribeContentTasksParam.PageNum`（integer，可选）、`--DescribeContentTasksParam.PageSize`（integer，可选）、`--DescribeContentTasksParam.Remark`（string，可选）、`--DescribeContentTasksParam.StartTime`（integer，可选）、`--DescribeContentTasksParam.Status`（string，可选）、`--DescribeContentTasksParam.TaskID`（string，可选）、`--DescribeContentTasksParam.Url`（string，可选）、`--DescribeContentTasksParam.UrlList`（array，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetContentBlockTasks` — 查询内容封禁任务

- 功能：查询内容封禁任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 GetContentBlockTasks`；命令标识 `vod20260101.GetContentBlockTasks`；API 版本 2026-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--TaskType`（string）。可选：`--Domain`（string，可选）、`--EndTime`（integer，可选）、`--PageNum`（integer，可选）、`--PageSize`（integer，可选）、`--StartTime`（integer，可选）、`--Status`（string，可选）、`--TaskID`（string，可选）、`--Url`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SubmitVodPreloadTask` — 提交点播内容预热任务

- 功能：提交点播内容预热任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 SubmitVodPreloadTask`；命令标识 `vod20260101.SubmitVodPreloadTask`；API 版本 2026-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--SubmitPreloadTaskParam.Area`（string，可选）、`--SubmitPreloadTaskParam.ConcurrentLimit`（integer，可选）、`--SubmitPreloadTaskParam.Deduplicate`（boolean，可选）、`--SubmitPreloadTaskParam.Isp`（string，可选）、`--SubmitPreloadTaskParam.Layer`（string，可选）、`--SubmitPreloadTaskParam.Region`（string，可选）、`--SubmitPreloadTaskParam.RequestHeaderInstances`（array，可选）、`--SubmitPreloadTaskParam.SubArea`（string，可选）、`--SubmitPreloadTaskParam.UrlList`（array，可选）、`--SubmitPreloadTaskParam.Urls`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitVodRefreshTask` — 提交点播内容刷新任务

- 功能：提交点播内容刷新任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 SubmitVodRefreshTask`；命令标识 `vod20260101.SubmitVodRefreshTask`；API 版本 2026-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--SubmitRefreshTaskParam.CacheShared`（boolean，可选）、`--SubmitRefreshTaskParam.Delete`（boolean，可选）、`--SubmitRefreshTaskParam.Prefix`（boolean，可选）、`--SubmitRefreshTaskParam.RequestHeaderInstances`（array，可选）、`--SubmitRefreshTaskParam.Type`（string，可选）、`--SubmitRefreshTaskParam.UrlList`（array，可选）、`--SubmitRefreshTaskParam.Urls`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitVodUrlBlockTask` — 提交点播 URL 封禁任务

- 功能：提交点播 URL 封禁任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 SubmitVodUrlBlockTask`；命令标识 `vod20260101.SubmitVodUrlBlockTask`；API 版本 2026-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--SubmitUrlBlockTaskParam.BlockRegion`（string，可选）、`--SubmitUrlBlockTaskParam.Type`（string，可选）、`--SubmitUrlBlockTaskParam.UrlList`（array，可选）、`--SubmitUrlBlockTaskParam.Urls`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitVodUrlUnblockTask` — 提交点播 URL 解封任务

- 功能：提交点播 URL 解封任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20260101 SubmitVodUrlUnblockTask`；命令标识 `vod20260101.SubmitVodUrlUnblockTask`；API 版本 2026-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--SubmitUrlUnblockTaskParam.Type`（string，可选）、`--SubmitUrlUnblockTaskParam.UrlList`（array，可选）、`--SubmitUrlUnblockTaskParam.Urls`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
