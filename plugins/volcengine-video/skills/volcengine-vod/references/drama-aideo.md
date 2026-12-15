# 短剧与 Aideo 任务

这里覆盖已有任务查询和异步任务接口，不提供 Agent 对话或 SSE 会话能力。短剧剧本和短剧解说分开路由，提交后的任务标识以真实返回为准。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `CreateDramaRecapTask` — 创建短剧解说任务

- 功能：创建短剧解说任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 CreateDramaRecapTask`；命令标识 `vod20250303.CreateDramaRecapTask`；API 版本 2025-03-03。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--BatchGenerateCount`（integer，可选）、`--DramaRecapConfig.AllowRepeatMatch`（boolean，可选）、`--DramaRecapConfig.AutoGenerateRecapText`（boolean，可选）、`--DramaRecapConfig.PauseTime`（integer，可选）、`--DramaRecapConfig.RecapStyle`（string，可选）、`--DramaRecapConfig.RecapTextLength`（integer，可选）、`--DramaRecapConfig.RecapTextSpeed`（number，可选）、`--DramaScriptTaskId`（string，可选）、`--FontConfig.AlignType`（integer，可选）、`--FontConfig.Alpha`（number，可选）、`--FontConfig.BackgroundBorderSize`（number，可选）、`--FontConfig.BackgroundColor`（string，可选）、`--FontConfig.BorderColor`（string，可选）、`--FontConfig.BorderWidth`（integer，可选）、`--FontConfig.FontColor`（string，可选）、`--FontConfig.FontSize`（integer，可选）、`--FontConfig.FontType`（string，可选）、`--FontConfig.Height`（integer，可选）、`--FontConfig.LineMaxWidth`（number，可选）、`--FontConfig.NoSubtitle`（boolean，可选）、`--FontConfig.PosX`（integer，可选）、`--FontConfig.PosY`（integer，可选）、`--FontConfig.TextRes`（string，可选）、`--FontConfig.Typesetting`（integer，可选）、`--FontConfig.Width`（integer，可选）、`--IsEraseSubtitle`（boolean，可选）、`--RecapText`（string，可选）、`--SpeakerConfig.AppId`（string，可选）、`--SpeakerConfig.Cluster`（string，可选）、`--SpeakerConfig.VoiceType`（string，可选）、`--Vids`（array，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateDramaScriptTask` — 创建短剧剧本任务

- 功能：创建短剧剧本任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 CreateDramaScriptTask`；命令标识 `vod20250303.CreateDramaScriptTask`；API 版本 2025-03-03。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--ClientToken`（string，可选）、`--Vids`（array，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetAideoTaskResult` — 获取 Aideo 异步任务结果

- 功能：获取 Aideo 异步任务结果，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 GetAideoTaskResult`；命令标识 `vod20250303.GetAideoTaskResult`；API 版本 2025-03-03。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）、`--TaskId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `QueryDramaRecapTask` — 查询短剧解说任务

- 功能：查询短剧解说任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 QueryDramaRecapTask`；命令标识 `vod20250303.QueryDramaRecapTask`；API 版本 2025-03-03。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）、`--TaskId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `QueryDramaScriptTask` — 查询短剧剧本任务

- 功能：查询短剧剧本任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 QueryDramaScriptTask`；命令标识 `vod20250303.QueryDramaScriptTask`；API 版本 2025-03-03。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）、`--TaskId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SubmitAideoTaskAsync` — 提交 Aideo 异步处理任务

- 功能：提交 Aideo 异步处理任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250303 SubmitAideoTaskAsync`；命令标识 `vod20250303.SubmitAideoTaskAsync`；API 版本 2025-03-03。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--MultiInputs`（array）、`--SpaceName`（string）。可选：`--Prompt`（string，可选）、`--SkillParams`（string，可选）、`--SkillType`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
