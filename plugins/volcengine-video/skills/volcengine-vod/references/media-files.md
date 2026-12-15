# 媒资与文件

GetMediaList 用于列表，GetMediaInfos 用于已知标识的详情。发布状态变更先查现状，目标已一致则不写入。删除原文件、转码文件和媒资记录的对象不同，必须说明具体影响。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `GetURLsByStoreURIs` — 根据存储 URI 获取访问地址

- 功能：根据存储 URI 获取访问地址，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20180101 GetURLsByStoreURIs`；命令标识 `vod20180101.GetURLsByStoreURIs`；API 版本 2018-01-01。
- 风险：只读敏感访问；可能返回临时访问地址，限制在当前授权任务使用，不保存到复用样本。
- 关键参数：必填：`--Space`（string）、`--StoreType`（string）、`--StoreURIs`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `DeleteMedia` — 删除指定媒资

- 功能：删除指定媒资，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DeleteMedia`；命令标识 `vod20200801.DeleteMedia`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Vids`（string）。可选：`--CallbackArgs`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteTranscodes` — 删除指定媒资的转码文件

- 功能：删除指定媒资的转码文件，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 DeleteTranscodes`；命令标识 `vod20200801.DeleteTranscodes`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Vid`（string）。可选：`--CallbackArgs`（string，可选）、`--FileIds`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateMediaInfo` — 更新媒资信息

- 功能：更新媒资信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 UpdateMediaInfo`；命令标识 `vod20200801.UpdateMediaInfo`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Vid`（string）。可选：`--ClassificationId`（integer，可选）、`--Description`（string，可选）、`--PosterUri`（string，可选）、`--Tags`（string，可选）、`--Title`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateMediaPublishStatus` — 更新媒资发布状态

- 功能：更新媒资发布状态，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20200801 UpdateMediaPublishStatus`；命令标识 `vod20200801.UpdateMediaPublishStatus`；API 版本 2020-08-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Status`（string）、`--Vid`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteMediaTosFile` — 删除媒资关联的 TOS 文件

- 功能：删除媒资关联的 TOS 文件，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 DeleteMediaTosFile`；命令标识 `vod20221201.DeleteMediaTosFile`；API 版本 2022-12-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--FileNames`（string）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetMediaInfos` — 查询指定媒资的详细信息

- 功能：查询指定媒资的详细信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 GetMediaInfos`；命令标识 `vod20221201.GetMediaInfos`；API 版本 2022-12-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Vids`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetMediaList` — 按条件分页查询媒资列表

- 功能：按条件分页查询媒资列表，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 GetMediaList`；命令标识 `vod20221201.GetMediaList`；API 版本 2022-12-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。可选：`--ClassificationIds`（string，可选）、`--EndTime`（string，可选）、`--Offset`（string，可选）、`--Order`（string，可选）、`--PageSize`（string，可选）、`--StartTime`（string，可选）、`--Status`（string，可选）、`--Tags`（string，可选）、`--Title`（string，可选）、`--TosStorageClasses`（string，可选）、`--Vid`（string，可选）、`--VodUploadSources`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UpdateMediaStorageClass` — 更新媒资存储类型

- 功能：更新媒资存储类型，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20221201 UpdateMediaStorageClass`；命令标识 `vod20221201.UpdateMediaStorageClass`；API 版本 2022-12-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--StorageClass`（string）、`--Vids`（string）。可选：`--CallbackArgs`（string，可选）、`--FileIds`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `GetFileInfos` — 查询指定文件信息

- 功能：查询指定文件信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 GetFileInfos`；命令标识 `vod20230701.GetFileInfos`；API 版本 2023-07-01。
- 风险：只读敏感访问；可返回下载地址，NeedDownloadUrl 和过期配置按帮助处理，不将地址保存到复用样本。
- 关键参数：必填：`--DownloadUrlExpire`（string）、`--DownloadUrlNetworkType`（string）、`--EncodedFileNames`（string）、`--NeedDownloadUrl`（boolean）、`--SpaceName`（string）。可选：`--BucketName`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `GetMediaInfos` — 查询指定媒资的详细信息

- 功能：查询指定媒资的详细信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 GetMediaInfos`；命令标识 `vod20230701.GetMediaInfos`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--Vids`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListFileMetaInfosByFileNames` — 按文件名查询文件元信息

- 功能：按文件名查询文件元信息，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20230701 ListFileMetaInfosByFileNames`；命令标识 `vod20230701.ListFileMetaInfosByFileNames`；API 版本 2023-07-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。可选：`--BucketName`（string，可选）、`--FileNameEncodeds`（string，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。
