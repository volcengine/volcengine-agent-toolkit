# 上传与上传配置

申请上传信息、实际传输文件、提交上传信息是不同阶段。URL 上传提交成功后用 QueryUploadTaskInfo 查询；不把授权签发或任务提交当作文件上传完成。上传地址和授权仅用于当前任务。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `ApplyUploadInfo` — 申请上传信息及上传授权

- 功能：申请上传信息及上传授权，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod ApplyUploadInfo`；命令标识 `vod.ApplyUploadInfo`；API 版本 vod 默认元数据版本。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--UploadHostPrefer`（string）。可选：`--FileExtension`（string，可选）、`--FileName`（string，可选）、`--FileSize`（number，可选）、`--FileType`（string，可选）、`--SessionKey`（string，可选）、`--StorageClass`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CommitUploadInfo` — 提交上传信息完成上传链路

- 功能：提交上传信息完成上传链路，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod CommitUploadInfo`；命令标识 `vod.CommitUploadInfo`；API 版本 vod 默认元数据版本。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SessionKey`（string）、`--SpaceName`（string）。可选：`--CallbackArgs`（string，可选）、`--Functions`（string，可选）、`--GetMetaMode`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateSpaceUploadConfig` — 更新空间上传配置

- 功能：更新空间上传配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod UpdateSpaceUploadConfig`；命令标识 `vod.UpdateSpaceUploadConfig`；API 版本 vod 默认元数据版本。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ConfigKey`（string）、`--ConfigValue`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `QueryUploadTaskInfo` — 查询 URL 上传任务进度

- 功能：查询 URL 上传任务进度，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 QueryUploadTaskInfo`；命令标识 `vod20200801.QueryUploadTaskInfo`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--JobIds`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UploadMediaByUrl` — 通过源 URL 创建媒资上传任务

- 功能：通过源 URL 创建媒资上传任务，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 UploadMediaByUrl`；命令标识 `vod20200801.UploadMediaByUrl`；API 版本 2020-08-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--SpaceName`（string）、`--URLSets`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DescribeUploadSpaceConfig` — 查询空间上传配置

- 功能：查询空间上传配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 DescribeUploadSpaceConfig`；命令标识 `vod20230701.DescribeUploadSpaceConfig`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UpdateUploadSpaceConfig` — 修改空间上传配置

- 功能：修改空间上传配置，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 UpdateUploadSpaceConfig`；命令标识 `vod20230701.UpdateUploadSpaceConfig`；API 版本 2023-07-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--AutoGetArchiveVideoMeta`（string，可选）、`--AutoGetIAVideoMeta`（string，可选）、`--AutoPoster`（string，可选）、`--AutoPosterCandidate`（string，可选）、`--AutoSetVideoStatus`（string，可选）、`--AutoTranscode`（string，可选）、`--CallbackReturnPlayUrl`（string，可选）、`--CallbackReturnRunId`（string，可选）、`--CustomPosterConfig.CustomTemplateStatus`（string，父级存在时必选）、`--CustomPosterConfig.PathTemplate`（string，父级存在时必选）、`--GetMetaMode`（string，可选）、`--GetPosterMode`（string，可选）、`--MetaGetMd5`（string，可选）、`--TranscodeConfig.DefaultTemplateId`（string，父级存在时必选）、`--TranscodeConfig.DefaultTemplateStatus`（string，父级存在时必选）、`--UploadOverwrite`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
