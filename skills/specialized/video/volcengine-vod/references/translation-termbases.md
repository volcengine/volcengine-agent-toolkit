# AI 翻译术语库

区分术语库与库内条目；先查询目标术语库。SetAITermItem 可能覆盖已有条目，必须核对当前值和变更范围。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `CreateAITermbase` — 创建 AI 翻译术语库

- 功能：创建 AI 翻译术语库，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 CreateAITermbase`；命令标识 `vod20250101.CreateAITermbase`；API 版本 2025-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Name`（string）、`--Scenario`（string）、`--SourceLanguage`（string）、`--SpaceName`（string）。可选：`--Description`（string，可选）、`--TargetLanguage`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteAITermItem` — 删除 AI 术语条目

- 功能：删除 AI 术语条目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 DeleteAITermItem`；命令标识 `vod20250101.DeleteAITermItem`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--TermItemSourceTexts`（array）、`--TermbaseId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteAITermbase` — 删除 AI 翻译术语库

- 功能：删除 AI 翻译术语库，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 DeleteAITermbase`；命令标识 `vod20250101.DeleteAITermbase`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--TermbaseId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetAITermbase` — 查询 AI 翻译术语库

- 功能：查询 AI 翻译术语库，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 GetAITermbase`；命令标识 `vod20250101.GetAITermbase`；API 版本 2025-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）、`--TermbaseId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListAITermbase` — 列出 AI 翻译术语库

- 功能：列出 AI 翻译术语库，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 ListAITermbase`；命令标识 `vod20250101.ListAITermbase`；API 版本 2025-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SetAITermItem` — 设置 AI 术语条目

- 功能：设置 AI 术语条目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 SetAITermItem`；命令标识 `vod20250101.SetAITermItem`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--TermItems`（array）、`--TermbaseId`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateAITermbase` — 更新 AI 翻译术语库

- 功能：更新 AI 翻译术语库，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20250101 UpdateAITermbase`；命令标识 `vod20250101.UpdateAITermbase`；API 版本 2025-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--TermbaseId`（string）。可选：`--Description`（string，可选）、`--Name`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
