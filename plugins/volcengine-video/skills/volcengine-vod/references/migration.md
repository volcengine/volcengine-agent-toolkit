# 文件移动与迁移

先明确源对象、目标位置、文件数量和是否覆盖。移动任务可能改变原位置可用性；预检和确认后才提交，已有任务用 QueryMoveObjectTaskInfo 查询。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `QueryMoveObjectTaskInfo` — 查询对象移动任务进度

- 功能：查询对象移动任务进度，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 QueryMoveObjectTaskInfo`；命令标识 `vod20230701.QueryMoveObjectTaskInfo`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SourceSpace`（string）、`--TargetSpace`（string）、`--TaskId`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SubmitMoveObjectTask` — 提交对象移动任务

- 功能：提交对象移动任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 SubmitMoveObjectTask`；命令标识 `vod20230701.SubmitMoveObjectTask`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SourceFileName`（string）、`--SourceSpace`（string）、`--TargetSpace`（string）。可选：`--ForceOverwrite`（boolean，可选）、`--SaveSourceObject`（boolean，可选）、`--TargetFileName`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
