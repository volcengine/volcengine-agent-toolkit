# 处理与存储用量

用量查询不是创建处理任务。时间、地域、空间及粒度由当前接口定义确定。保留响应原单位；无法确认指标单位或统计边界时明确说明。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `DescribeVodEnhanceImageData` — 查询画质增强处理统计

- 功能：查询画质增强处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodEnhanceImageData`；命令标识 `vod20200801.DescribeVodEnhanceImageData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Aggregation`（integer）、`--EndTime`（string）、`--StartTime`（string）。可选：`--SpaceList`（string，可选）、`--TaskStageList`（string，可选）、`--TaskTypeList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSnapshotData` — 查询截图处理统计

- 功能：查询截图处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSnapshotData`；命令标识 `vod20200801.DescribeVodSnapshotData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Aggregation`（integer）、`--EndTime`（string）、`--StartTime`（string）。可选：`--DetailFieldList`（string，可选）、`--SnapshotType`（string，可选）、`--SpaceList`（string，可选）、`--TaskStageList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceAIStatisData` — 查询空间 AI 处理统计

- 功能：查询空间 AI 处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceAIStatisData`；命令标识 `vod20200801.DescribeVodSpaceAIStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DetailFieldList`（string，可选）、`--MediaAiType`（string，可选）、`--SpaceList`（string，可选）、`--TaskStageList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceDetectStatisData` — 查询空间检测处理统计

- 功能：查询空间检测处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceDetectStatisData`；命令标识 `vod20200801.DescribeVodSpaceDetectStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DetailFieldList`（string，可选）、`--DetectType`（string，可选）、`--SpaceList`（string，可选）、`--TaskStageList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceEditStatisData` — 查询空间编辑处理统计

- 功能：查询空间编辑处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceEditStatisData`；命令标识 `vod20200801.DescribeVodSpaceEditStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DetailFieldList`（string，可选）、`--SpaceList`（string，可选）、`--Specification`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceStorageData` — 查询空间存储统计

- 功能：查询空间存储统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceStorageData`；命令标识 `vod20200801.DescribeVodSpaceStorageData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--SpaceList`（string，可选）、`--Type`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceSubtitleStatisData` — 查询空间字幕处理统计

- 功能：查询空间字幕处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceSubtitleStatisData`；命令标识 `vod20200801.DescribeVodSpaceSubtitleStatisData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DetailFieldList`（string，可选）、`--SpaceList`（string，可选）、`--SubtitleType`（string，可选）、`--TaskStageList`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceTranscodeData` — 查询空间转码处理统计

- 功能：查询空间转码处理统计，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DescribeVodSpaceTranscodeData`；命令标识 `vod20200801.DescribeVodSpaceTranscodeData`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--StartTime`（string）。可选：`--Aggregation`（integer，可选）、`--DetailFieldList`（string，可选）、`--SpaceList`（string，可选）、`--Specification`（string，可选）、`--TaskStageList`（string，可选）、`--TranscodeType`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceEditDetailData` — 查询空间编辑处理明细

- 功能：查询空间编辑处理明细，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 DescribeVodSpaceEditDetailData`；命令标识 `vod20221201.DescribeVodSpaceEditDetailData`；API 版本 2022-12-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--Region`（string）、`--Space`（string）、`--StartTime`（string）。可选：`--PageNum`（integer，可选）、`--PageSize`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DescribeVodSpaceWorkflowDetailData` — 查询空间工作流处理明细

- 功能：查询空间工作流处理明细，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 DescribeVodSpaceWorkflowDetailData`；命令标识 `vod20221201.DescribeVodSpaceWorkflowDetailData`；API 版本 2022-12-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EndTime`（string）、`--Region`（string）、`--Space`（string）、`--StartTime`（string）。可选：`--PageNum`（integer，可选）、`--PageSize`（integer，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
