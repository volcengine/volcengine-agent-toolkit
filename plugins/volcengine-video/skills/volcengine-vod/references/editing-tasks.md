# 编辑与创意任务

先确定同步、异步、直接编辑或创意任务的具体类型。创建与提交可能产生处理费用；查询已有任务使用实际任务标识。同一任务的查询和提交不是互相替代操作。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `AsyncVCreativeTask` — 提交异步视频创意处理任务

- 功能：提交异步视频创意处理任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 AsyncVCreativeTask`；命令标识 `vod20180101.AsyncVCreativeTask`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--CallbackArgs`（string）、`--Scene`（string）、`--Uploader`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CancelDirectEditTask` — 取消直接编辑任务

- 功能：取消直接编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 CancelDirectEditTask`；命令标识 `vod20180101.CancelDirectEditTask`；API 版本 2018-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ReqId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteTask` — 删除编辑任务

- 功能：删除编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 DeleteTask`；命令标识 `vod20180101.DeleteTask`；API 版本 2018-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--TaskId`（string）、`--Type`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetDirectEditProgress` — 查询直接编辑任务进度

- 功能：查询直接编辑任务进度，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetDirectEditProgress`；命令标识 `vod20180101.GetDirectEditProgress`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--ReqId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetDirectEditResult` — 获取直接编辑任务结果

- 功能：获取直接编辑任务结果，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetDirectEditResult`；命令标识 `vod20180101.GetDirectEditResult`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--ReqIds`（array）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetEffectList` — 查询编辑可用效果列表

- 功能：查询编辑可用效果列表，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetEffectList`；命令标识 `vod20180101.GetEffectList`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Panel`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetTaskList` — 列出编辑任务

- 功能：列出编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetTaskList`；命令标识 `vod20180101.GetTaskList`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Action`（string）、`--Limit`（string）、`--Offset`（string）、`--Space`（string）、`--Type`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetVCreativeTaskResult` — 获取视频创意任务结果

- 功能：获取视频创意任务结果，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetVCreativeTaskResult`；命令标识 `vod20180101.GetVCreativeTaskResult`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--VCreativeId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetVcreativeResources` — 查询视频创意资源

- 功能：查询视频创意资源，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetVcreativeResources`；命令标识 `vod20180101.GetVcreativeResources`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Panel`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SubmitDirectEditTaskAsync` — 异步提交直接编辑任务

- 功能：异步提交直接编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SubmitDirectEditTaskAsync`；命令标识 `vod20180101.SubmitDirectEditTaskAsync`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Application`（string）、`--Uploader`（string）。可选：`--CallbackArgs`（string，可选）、`--Priority`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitDirectEditTaskSync` — 同步提交直接编辑任务

- 功能：同步提交直接编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SubmitDirectEditTaskSync`；命令标识 `vod20180101.SubmitDirectEditTaskSync`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Application`（string）、`--Uploader`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitEditTaskAsync` — 异步提交编辑任务

- 功能：异步提交编辑任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SubmitEditTaskAsync`；命令标识 `vod20180101.SubmitEditTaskAsync`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--EditParam.Canvas.BackgroundColor`（string）、`--EditParam.Canvas.Height`（integer）、`--EditParam.Canvas.Width`（integer）、`--EditParam.Output.Alpha`（boolean）、`--EditParam.Output.Codec.AudioBitrate`（integer）、`--EditParam.Output.Codec.AudioCodec`（string）、`--EditParam.Output.Codec.Crf`（integer）、`--EditParam.Output.Codec.Preset`（string）、`--EditParam.Output.Codec.VideoCodec`（string）、`--EditParam.Output.Cover.CoverTime`（array）、`--EditParam.Output.Cover.DisableCover`（boolean）、`--EditParam.Output.DisableAudio`（boolean）、`--EditParam.Output.DisableVideo`（boolean）、`--EditParam.Output.Format`（string）、`--EditParam.Output.Fps`（integer）、`--EditParam.Project.CreateTime`（integer）、`--EditParam.Project.Name`（string）、`--EditParam.Project.Tag`（string）、`--EditParam.Project.UpdateTime`（integer）、`--EditParam.Project.Version`（string）、`--EditParam.Track`（array）、`--EditParam.Upload.FileName`（string）、`--EditParam.Upload.SpaceName`（string）、`--EditParam.Upload.VideoName`（string）、`--GroupId`（string）、`--ProjectId`（string）、`--ProjectType`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
