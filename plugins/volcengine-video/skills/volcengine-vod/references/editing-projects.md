# 编辑工程与素材

明确用户要操作项目还是素材。SearchGlobalProject 和 SearchEditMaterial 分别搜索项目与素材，不把项目 ID、素材 ID、Vid 混用。删除前说明关联资源影响。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `CreateEditMaterial` — 创建编辑素材记录

- 功能：创建编辑素材记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 CreateEditMaterial`；命令标识 `vod20180101.CreateEditMaterial`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Name`（string）、`--ProjectId`（string）、`--Source`（string）、`--Type`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateProject` — 创建编辑项目

- 功能：创建编辑项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 CreateProject`；命令标识 `vod20180101.CreateProject`；API 版本 2018-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectName`（string）、`--ProjectType`（string）、`--Space`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteEditMaterial` — 删除编辑素材记录

- 功能：删除编辑素材记录，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 DeleteEditMaterial`；命令标识 `vod20180101.DeleteEditMaterial`；API 版本 2018-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--EditMid`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteProject` — 删除编辑项目

- 功能：删除编辑项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 DeleteProject`；命令标识 `vod20180101.DeleteProject`；API 版本 2018-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--GroupId`（string）、`--ProjectId`（array）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DescribeProject` — 查询编辑项目详情

- 功能：查询编辑项目详情，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 DescribeProject`；命令标识 `vod20180101.DescribeProject`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--GroupId`（string）、`--ProjectId`（array）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `MGetMaterial` — 批量获取素材信息

- 功能：批量获取素材信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 MGetMaterial`；命令标识 `vod20180101.MGetMaterial`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Format`（string）、`--Limit`（string）、`--Mid`（string）、`--Offset`（string）、`--Space`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SearchEditMaterial` — 搜索编辑素材

- 功能：搜索编辑素材，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SearchEditMaterial`；命令标识 `vod20180101.SearchEditMaterial`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--EditMids`（array）、`--ProjectId`（string）、`--Space`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SearchGlobalProject` — 搜索编辑项目

- 功能：搜索编辑项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SearchGlobalProject`；命令标识 `vod20180101.SearchGlobalProject`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Limit`（integer）、`--Offset`（integer）、`--SortBy`（string）、`--Space`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `SearchVideo` — 搜索编辑相关视频

- 功能：搜索编辑相关视频，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 SearchVideo`；命令标识 `vod20180101.SearchVideo`；API 版本 2018-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--AuditStatus`（string）、`--DataType`（string）、`--Limit`（string）、`--Offset`（string）、`--Order`（string）、`--PublishStatus`（string）、`--SortBy`（string）、`--Space`（string）、`--Vid`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UpdateProject` — 更新编辑项目

- 功能：更新编辑项目，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 UpdateProject`；命令标识 `vod20180101.UpdateProject`；API 版本 2018-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--GroupId`（string）、`--ProjectId`（string）。可选：`--LatestEditParam.Canvas.BackgroundColor`（string，父级存在时必选）、`--LatestEditParam.Canvas.Height`（integer，父级存在时必选）、`--LatestEditParam.Canvas.Width`（integer，父级存在时必选）、`--LatestEditParam.Output.Alpha`（boolean，父级存在时必选）、`--LatestEditParam.Output.Codec.AudioBitrate`（integer，父级存在时必选）、`--LatestEditParam.Output.Codec.AudioCodec`（string，父级存在时必选）、`--LatestEditParam.Output.Codec.Crf`（integer，父级存在时必选）、`--LatestEditParam.Output.Codec.Preset`（string，父级存在时必选）、`--LatestEditParam.Output.Codec.VideoCodec`（string，父级存在时必选）、`--LatestEditParam.Output.Cover.CoverTime`（array，父级存在时必选）、`--LatestEditParam.Output.Cover.DisableCover`（boolean，父级存在时必选）、`--LatestEditParam.Output.DisableAudio`（boolean，父级存在时必选）、`--LatestEditParam.Output.DisableVideo`（boolean，父级存在时必选）、`--LatestEditParam.Output.Format`（string，父级存在时必选）、`--LatestEditParam.Output.Fps`（integer，父级存在时必选）、`--LatestEditParam.Project.CreateTime`（integer，父级存在时必选）、`--LatestEditParam.Project.Name`（string，父级存在时必选）、`--LatestEditParam.Project.Tag`（string，父级存在时必选）、`--LatestEditParam.Project.UpdateTime`（integer，父级存在时必选）、`--LatestEditParam.Project.Version`（string，父级存在时必选）、`--LatestEditParam.Track`（array，可选）、`--LatestEditParam.Upload.FileName`（string，父级存在时必选）、`--LatestEditParam.Upload.SpaceName`（string，父级存在时必选）、`--LatestEditParam.Upload.VideoName`（string，父级存在时必选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
