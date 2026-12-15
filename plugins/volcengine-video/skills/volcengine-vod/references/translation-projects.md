# AI 翻译项目与工作流

区分编辑项目与 AI 翻译项目，参数以当前版本为准。查询现有项目优先用 GetAITranslationProject/ListAITranslationProject；继续、刷新、提交和配置更新按副作用处理，并先说明费用和当前状态。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `ContinueAITranslationWorkflow` — 继续 AI 翻译工作流

- 功能：继续 AI 翻译工作流，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 ContinueAITranslationWorkflow`；命令标识 `vod20250101.ContinueAITranslationWorkflow`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetAITranslationProject` — 查询 AI 翻译项目详情

- 功能：查询 AI 翻译项目详情，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 GetAITranslationProject`；命令标识 `vod20250101.GetAITranslationProject`；API 版本 2025-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）。可选：`--Additions`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListAITranslationProject` — 列出 AI 翻译项目

- 功能：列出 AI 翻译项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 ListAITranslationProject`；命令标识 `vod20250101.ListAITranslationProject`；API 版本 2025-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。可选：`--PageNumber`（integer，可选）、`--PageSize`（string，可选）、`--ProjectIdOrTitleFilter`（string，可选）、`--StatusFilter`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `RefreshAITranslationProject` — 刷新 AI 翻译项目

- 功能：刷新 AI 翻译项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 RefreshAITranslationProject`；命令标识 `vod20250101.RefreshAITranslationProject`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--RefreshType`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `SubmitAITranslationWorkflow` — 提交 AI 翻译工作流

- 功能：提交 AI 翻译工作流，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 SubmitAITranslationWorkflow`；命令标识 `vod20250101.SubmitAITranslationWorkflow`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--TranslationConfig.SourceLanguage`（string）、`--TranslationConfig.TargetLanguage`（string）、`--TranslationConfig.TranslationTypeList`（array）、`--Vid`（string）。可选：`--OperatorConfig.SubtitleRecognitionConfig.BilingualSubtitleFileName`（string，可选）、`--OperatorConfig.SubtitleRecognitionConfig.IsVision`（boolean，可选）、`--OperatorConfig.SubtitleRecognitionConfig.RecognitionType`（string，父级存在时必选）、`--OperatorConfig.SubtitleRecognitionConfig.SourceSubtitleFileName`（string，可选）、`--OperatorConfig.SubtitleRecognitionConfig.SubtitleFileName`（string，可选）、`--OperatorConfig.SubtitleRecognitionConfig.TargetSubtitleFileName`（string，可选）、`--OperatorConfig.VoiceCloneConfig.BackgroundVolume`（integer，可选）、`--ProcessConfig.DisableCloneVoiceByScene`（boolean，可选）、`--ProcessConfig.DisableSmartSubtitleRewrite`（boolean，可选）、`--ProcessConfig.DisableSubtitlePunctSplit`（boolean，可选）、`--ProcessConfig.SuspensionStageList`（array，可选）、`--SubtitleConfig.FontSize`（integer，可选）、`--SubtitleConfig.IsEraseSource`（boolean，父级存在时必选）、`--SubtitleConfig.IsHardSubtitle`（boolean，父级存在时必选）、`--SubtitleConfig.MarginL`（number，可选）、`--SubtitleConfig.MarginR`（number，可选）、`--SubtitleConfig.MarginV`（number，可选）、`--SubtitleConfig.ShowLines`（integer，可选）、`--TranslationConfig.TermbaseConfig.TranslationTermbaseIds`（array，父级存在时必选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateAITranslationProjectConfig` — 更新 AI 翻译项目配置

- 功能：更新 AI 翻译项目配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 UpdateAITranslationProjectConfig`；命令标识 `vod20250101.UpdateAITranslationProjectConfig`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--UpdateConfigType`（string）。可选：`--ProcessConfig.DisableSmartSubtitleRewrite`（boolean，可选）、`--ProcessConfig.DisableSubtitlePunctSplit`（boolean，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
