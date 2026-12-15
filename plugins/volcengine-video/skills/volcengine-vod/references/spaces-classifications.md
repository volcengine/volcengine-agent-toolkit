# 空间与视频分类

查询空间使用 ListSpace；详情按真实 SpaceName 获取。SpaceId 仅从返回字段读取，不由名称推导。分类变更先核对已有分类及关联对象。
以下关键参数来自 VE 2.0.6 的详细帮助。每次执行使用当前 `ve <service> <Action> --help --detail` 和官方 API 文档核对完整描述、枚举、默认值及依赖。下列命令路径需追加顶层规定的调用方标识及真实参数。

### `GetSpaceDetail` — 查询指定点播空间详情

- 功能：查询指定点播空间详情，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod GetSpaceDetail`；命令标识 `vod.GetSpaceDetail`；API 版本 vod 默认元数据版本。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `CreateSpace` — 创建点播空间

- 功能：创建点播空间，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 CreateSpace`；命令标识 `vod20210101.CreateSpace`；API 版本 2021-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--ProjectName`（string）、`--Region`（string）、`--SpaceName`（string）、`--UserName`（string）。可选：`--Description`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `CreateVideoClassification` — 创建视频分类

- 功能：创建视频分类，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 CreateVideoClassification`；命令标识 `vod20210101.CreateVideoClassification`；API 版本 2021-01-01。
- 风险：有副作用；核对参数、目标资源、费用和影响，满足授权及必要确认后执行。
- 关键参数：必填：`--Classification`（string）、`--Level`（integer）、`--SpaceName`（string）。可选：`--ParentId`（integer，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `DeleteVideoClassification` — 删除视频分类

- 功能：删除视频分类，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 DeleteVideoClassification`；命令标识 `vod20210101.DeleteVideoClassification`；API 版本 2021-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--ClassificationId`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `ListSpace` — 列出账号下的点播空间

- 功能：列出账号下的点播空间，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 ListSpace`；命令标识 `vod20210101.ListSpace`；API 版本 2021-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：帮助未标记顶层必填项，仍须核对嵌套或互斥要求。可选：`--Limit`（number，可选）、`--Offset`（number，可选）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `ListVideoClassifications` — 列出视频分类

- 功能：列出视频分类，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 ListVideoClassifications`；命令标识 `vod20210101.ListVideoClassifications`；API 版本 2021-01-01。
- 风险：只读；按真实参数执行查询，分页和错误处理遵循公共规范。
- 关键参数：必填：`--ClassificationId`（integer）、`--SpaceName`（string）。
- 主要输出：以真实响应的结果字段为准；帮助不提供完整输出 Schema，不承诺未证实的字段名。

### `UpdateSpace` — 更新点播空间属性

- 功能：更新点播空间属性，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 UpdateSpace`；命令标识 `vod20210101.UpdateSpace`；API 版本 2021-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--SpaceName`（string）。可选：`--Description`（string，可选）、`--SourceProjectName`（string，可选）、`--TargetProjectName`（string，可选）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。

### `UpdateVideoClassification` — 更新视频分类

- 功能：更新视频分类，用于该业务对象的对应操作；具体行为边界以此版本官方定义为准。
- 命令：`ve vod20210101 UpdateVideoClassification`；命令标识 `vod20210101.UpdateVideoClassification`；API 版本 2021-01-01。
- 风险：高风险变更；核对参数、当前状态和影响，取得针对当前目标与参数的明确确认后执行。
- 关键参数：必填：`--Classification`（string）、`--ClassificationId`（integer）、`--SpaceName`（string）。
- 主要输出：按真实响应核对资源或任务；提交成功不等于处理完成。
