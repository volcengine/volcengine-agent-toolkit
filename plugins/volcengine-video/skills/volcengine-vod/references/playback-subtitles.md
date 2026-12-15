# 播放、封面与字幕

播放地址取得不等于视频下载完成。GetPlayInfo 的 Vid 必填；Definition、Codec、FileType、Format 的组合按详细帮助约束。字幕查询和修改分开处理，返回的签名地址不写入复用样本。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `GetVideoPlayInfo` — 查询编辑相关视频的播放信息

- 功能：查询编辑相关视频的播放信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetVideoPlayInfo`；命令标识 `vod20180101.GetVideoPlayInfo`；API 版本 2018-01-01。
- 风险：只读敏感访问；可能返回临时访问地址，限制在当前授权任务使用，不保存到复用样本。
- 关键参数：必填：`--DataType`（string）、`--OutputType`（string）、`--Space`（string）、`--Vid`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetPlayInfo` — 获取媒资的播放信息和播放地址

- 功能：获取媒资的播放信息和播放地址，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 GetPlayInfo`；命令标识 `vod20200801.GetPlayInfo`；API 版本 2020-08-01。
- 风险：只读敏感访问；可能返回临时访问地址，限制在当前授权任务使用，不保存到复用样本。
- 关键参数：必填：`--Vid`（string）。可选：`--Codec`（string，可选）、`--Definition`（string，可选）、`--DrmExpireTimestamp`（string，可选）、`--FileType`（string，可选）、`--ForceExpire`（string，可选）、`--Format`（string，可选）、`--HDRDefinition`（string，可选）、`--LogoType`（string，可选）、`--NeedBarrageMask`（string，可选）、`--NeedOriginal`（string，可选）、`--NeedThumbs`（string，可选）、`--PlayConfig`（string，可选）、`--PlayScene`（string，可选）、`--Quality`（string，可选）、`--Ssl`（string，可选）、`--UnionInfo`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetRecommendedPoster` — 获取推荐视频封面

- 功能：获取推荐视频封面，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 GetRecommendedPoster`；命令标识 `vod20200801.GetRecommendedPoster`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Vids`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetSubtitleInfoList` — 查询视频字幕信息列表

- 功能：查询视频字幕信息列表，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 GetSubtitleInfoList`；命令标识 `vod20200801.GetSubtitleInfoList`；API 版本 2020-08-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Vid`（string）。可选：`--FileIds`（string，可选）、`--Formats`（string，可选）、`--LanguageIds`（string，可选）、`--Languages`（string，可选）、`--Offset`（string，可选）、`--PageSize`（string，可选）、`--Ssl`（string，可选）、`--Status`（string，可选）、`--SubtitleIds`（string，可选）、`--Tag`（string，可选）、`--Title`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UpdateSubtitleInfo` — 更新字幕信息

- 功能：更新字幕信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 UpdateSubtitleInfo`；命令标识 `vod20200801.UpdateSubtitleInfo`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--FileId`（string）、`--Format`（string）、`--Language`（string）、`--Vid`（string）。可选：`--Tag`（string，可选）、`--Title`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateSubtitleStatus` — 更新字幕状态

- 功能：更新字幕状态，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 UpdateSubtitleStatus`；命令标识 `vod20200801.UpdateSubtitleStatus`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Status`（string）、`--Vid`（string）。可选：`--FileIds`（string，可选）、`--Formats`（string，可选）、`--Languages`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `ListSnapshots` — 列出视频截图信息

- 功能：列出视频截图信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 ListSnapshots`；命令标识 `vod20210101.ListSnapshots`；API 版本 2021-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Vid`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
