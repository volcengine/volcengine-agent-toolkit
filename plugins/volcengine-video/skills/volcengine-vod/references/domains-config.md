# 域名配置与调度

按当前域名对应的版本核对配置。域名调度、播放规则、URL 鉴权与启停可能影响线上播放；先读取当前配置，再展示变化和作用范围。不要将 UpdateDomainExpire 当作通用域名续费操作。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `ListDomain` — 列出点播域名

- 功能：列出点播域名，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230101 ListDomain`；命令标识 `vod20230101.ListDomain`；API 版本 2023-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。可选：`--DomainType`（string，可选）、`--Offset`（integer，可选）、`--SourceStationType`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `CreateDomain` — 创建点播域名

- 功能：创建点播域名，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230201 CreateDomain`；命令标识 `vod20230201.CreateDomain`；API 版本 2023-02-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Area`（string）、`--Domain`（string）、`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。可选：`--Origins`（string，可选）、`--SourceStationAddressType`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateDomainExpire` — 更新域名有效期配置

- 功能：更新域名有效期配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230201 UpdateDomainExpire`；命令标识 `vod20230201.UpdateDomainExpire`；API 版本 2023-02-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SpaceName`（string）。可选：`--Expire`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `AddDomainToScheduler` — 将域名加入调度

- 功能：将域名加入调度，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 AddDomainToScheduler`；命令标识 `vod20230701.AddDomainToScheduler`；API 版本 2023-07-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteDomain` — 删除点播域名

- 功能：删除点播域名，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 DeleteDomain`；命令标识 `vod20230701.DeleteDomain`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DescribeDomainConfig` — 查询点播域名配置

- 功能：查询点播域名配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 DescribeDomainConfig`；命令标识 `vod20230701.DescribeDomainConfig`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetAvailableDomainBusinessType` — 查询域名可用业务类型

- 功能：查询域名可用业务类型，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 GetAvailableDomainBusinessType`；命令标识 `vod20230701.GetAvailableDomainBusinessType`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `RemoveDomainFromScheduler` — 将域名移出调度

- 功能：将域名移出调度，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 RemoveDomainFromScheduler`；命令标识 `vod20230701.RemoveDomainFromScheduler`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `StartDomain` — 启用点播域名

- 功能：启用点播域名，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 StartDomain`；命令标识 `vod20230701.StartDomain`；API 版本 2023-07-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `StopDomain` — 停用点播域名

- 功能：停用点播域名，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 StopDomain`；命令标识 `vod20230701.StopDomain`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SourceStationType`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateDomainConfig` — 更新点播域名配置

- 功能：更新点播域名配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 UpdateDomainConfig`；命令标识 `vod20230701.UpdateDomainConfig`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SpaceName`（string）。可选：`--Config.ResponseHeaderControl.ResponseHeader`（array，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateDomainPlayRule` — 更新域名播放规则

- 功能：更新域名播放规则，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 UpdateDomainPlayRule`；命令标识 `vod20230701.UpdateDomainPlayRule`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--DefaultDomain`（string）、`--PlayRule`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateDomainUrlAuthConfig` — 更新域名 URL 鉴权配置

- 功能：更新域名 URL 鉴权配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 UpdateDomainUrlAuthConfig`；命令标识 `vod20230701.UpdateDomainUrlAuthConfig`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Domain`（string）、`--DomainType`（string）、`--SpaceName`（string）、`--Status`（string）。可选：`--BackupKey`（string，可选）、`--MainKey`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
