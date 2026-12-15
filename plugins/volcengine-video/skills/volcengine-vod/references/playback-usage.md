# 播放与流量统计

区分请求量、播放量、带宽和累计流量；统计窗口和粒度按接口定义。热门媒资榜单不能代替全量媒资列表。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `DescribeVodDomainBandwidthData` — 查询点播域名带宽统计

- 功能：查询点播域名带宽统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodDomainBandwidthData`；命令标识 `vod20200801.DescribeVodDomainBandwidthData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--Area`（string，可选）、`--BandwidthType`（string，可选）、`--DomainList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodDomainTrafficData` — 查询点播域名流量统计

- 功能：查询点播域名流量统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodDomainTrafficData`；命令标识 `vod20200801.DescribeVodDomainTrafficData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DomainList`（string，可选）、`--TrafficType`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodMostPlayedStatisData` — 查询热门播放媒资统计

- 功能：查询热门播放媒资统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodMostPlayedStatisData`；命令标识 `vod20200801.DescribeVodMostPlayedStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--Space`（string）、`--StartTime`（string）。可选：`--OrderType`（string，可选）、`--TopN`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodPlayedStatisData` — 查询媒资播放统计

- 功能：查询媒资播放统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodPlayedStatisData`；命令标识 `vod20200801.DescribeVodPlayedStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--Space`（string）、`--StartTime`（string）、`--VidList`（string）。可选：`--OrderType`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVideoStreamOutData` — 查询视频流输出数据

- 功能：查询视频流输出数据，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 DescribeVideoStreamOutData`；命令标识 `vod20210101.DescribeVideoStreamOutData`；API 版本 2021-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--TrafficType`（string）。可选：`--EndTime`（string，可选）、`--Interval`（string，可选）、`--Regions`（string，可选）、`--SpaceNames`（string，可选）、`--StartTime`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetVodMediaPlayData` — 查询媒资播放数据

- 功能：查询媒资播放数据，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 GetVodMediaPlayData`；命令标识 `vod20250303.GetVodMediaPlayData`；API 版本 2025-03-03。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--AppID`（string）、`--EndTime`（string）、`--Filter.Field`（string）、`--Filter.Filters`（array）、`--Filter.Logic`（string）、`--Filter.Op`（string）、`--Filter.Values`（array）、`--Metrics`（array）、`--Platform`（string）、`--StartTime`（string）。可选：`--Dimensions`（array，可选）、`--Granularity`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
