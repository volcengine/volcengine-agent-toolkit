# 回调与订阅

确认回调地址和事件范围，先核对现有配置。AddCallbackSubscription 存在多个版本，按用户目标和该版本参数选择；不得假定两个版本载荷相同。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `SetCallbackEvent` — 设置点播回调事件

- 功能：设置点播回调事件，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod SetCallbackEvent`；命令标识 `vod.SetCallbackEvent`；API 版本 vod 默认元数据版本。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--AuthEnabled`（string）、`--Events`（string）、`--SpaceName`（string）。可选：`--PrivateKey`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `AddCallbackSubscription` — 添加点播回调订阅

- 功能：添加点播回调订阅，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20211201 AddCallbackSubscription`；命令标识 `vod20211201.AddCallbackSubscription`；API 版本 2021-12-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--Url`（string）。可选：`--ContentType`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `AddCallbackSubscription` — 添加点播回调订阅

- 功能：添加点播回调订阅，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 AddCallbackSubscription`；命令标识 `vod20230701.AddCallbackSubscription`；API 版本 2023-07-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
