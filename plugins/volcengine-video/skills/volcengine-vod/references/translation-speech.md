# AI 翻译语音与句子

ProjectId、SpeakerId、SpeechId、UtteranceId 不互换。新增记录、修改记录与生成音频的结果不同；音频生成可能产生费用。批量更新必须明确全部目标和规模。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `CreateAITranslationSpeaker` — 创建 AI 翻译说话人

- 功能：创建 AI 翻译说话人，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 CreateAITranslationSpeaker`；命令标识 `vod20250101.CreateAITranslationSpeaker`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--SpeakerName`（string）、`--Voice`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateAITranslationSpeech` — 创建 AI 翻译语音记录

- 功能：创建 AI 翻译语音记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 CreateAITranslationSpeech`；命令标识 `vod20250101.CreateAITranslationSpeech`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--AudioFileName`（string）、`--SourceLanguage`（string）、`--SpaceName`（string）、`--SpeechName`（string）、`--TargetLanguage`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateAITranslationUtterance` — 创建 AI 翻译句子记录

- 功能：创建 AI 翻译句子记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 CreateAITranslationUtterance`；命令标识 `vod20250101.CreateAITranslationUtterance`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--EndTime`（integer）、`--ProjectId`（string）、`--SpaceName`（string）、`--SpeakerId`（string）、`--StartTime`（integer）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteAITranslationSpeech` — 删除 AI 翻译语音记录

- 功能：删除 AI 翻译语音记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 DeleteAITranslationSpeech`；命令标识 `vod20250101.DeleteAITranslationSpeech`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--SpeechId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GenerateAITranslationUtteranceAudio` — 生成 AI 翻译句子的音频

- 功能：生成 AI 翻译句子的音频，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 GenerateAITranslationUtteranceAudio`；命令标识 `vod20250101.GenerateAITranslationUtteranceAudio`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--UtteranceId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `ListAITranslationSpeech` — 列出 AI 翻译语音记录

- 功能：列出 AI 翻译语音记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 ListAITranslationSpeech`；命令标识 `vod20250101.ListAITranslationSpeech`；API 版本 2025-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Language`（string）、`--SpaceName`（string）、`--SpeechTypeFilter`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `RemoveAITranslationUtterance` — 移除 AI 翻译句子

- 功能：移除 AI 翻译句子，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 RemoveAITranslationUtterance`；命令标识 `vod20250101.RemoveAITranslationUtterance`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--UtteranceId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateAITranslationSpeakers` — 更新 AI 翻译说话人

- 功能：更新 AI 翻译说话人，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 UpdateAITranslationSpeakers`；命令标识 `vod20250101.UpdateAITranslationSpeakers`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--Speakers`（array）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateAITranslationSpeeches` — 更新 AI 翻译语音记录

- 功能：更新 AI 翻译语音记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 UpdateAITranslationSpeeches`；命令标识 `vod20250101.UpdateAITranslationSpeeches`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--Speeches`（array）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateAITranslationUtterances` — 更新 AI 翻译句子记录

- 功能：更新 AI 翻译句子记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 UpdateAITranslationUtterances`；命令标识 `vod20250101.UpdateAITranslationUtterances`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ProjectId`（string）、`--SpaceName`（string）、`--UpdateType`（string）。可选：`--BilingualSubtitleFileName`（string，可选）、`--InputSubtitleFileName`（string，可选）、`--OutputSubtitleFileName`（string，可选）、`--Utterances`（array，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
