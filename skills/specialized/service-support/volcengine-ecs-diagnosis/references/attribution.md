# 标签与归属漂移诊断

## Table of Contents

- [这类问题的形态](#这类问题的形态)
- [取证三层](#取证三层)
- [标签查询](#标签查询)
- [项目归属](#项目归属)
- [操作审计](#操作审计)
- [结论写法](#结论写法)

## 这类问题的形态

用户描述通常是"批量治理之后还有资源归属错乱""这批资源标签不对"。
核心任务是回答三个问题：

1. 哪几个对象真的异常（不是全部对象都异常）
2. 异常是怎么产生的（谁、什么时候、做了什么）
3. 每一层排查的结论（标签层、项目层、权限层、审计层）

**判定基准必须来自用户给出的规则**，例如"本批次统一 cost-center=platform"。
没有基准时先追问，不要自己挑一个标签当标准。

## 取证三层

按顺序取证，每层给出"命中 / 排除 / 待验证"三种结论之一：

| 层 | 查什么 | 能得出的结论 |
| --- | --- | --- |
| 标签层 | 目标对象的当前标签与期望基准的差异 | 哪个对象标签偏离、偏离成什么 |
| 项目层 | 对象的 `ProjectName` 是否与预期一致 | 项目归属是否异常；项目一致只能排除"项目属性被改"，不能排除权限策略变化 |
| 审计层 | 时间窗内针对该对象的标签/项目变更事件 | 谁在什么时候改的、改成了什么 |

权限策略层如果没有采集证据，结论只能写"待验证"，不能写"已排除"。

## 标签查询

| 命令 | 关键字段 | 判读 |
| --- | --- | --- |
| `diag_ve ecs ListTagsForResources --ResourceType instance --ResourceIds.1 "$diag_instance"` | `Result.ResourceTags[]` 的 `ResourceId/TagKey/TagValue` | 当前标签快照 |
| `diag_ve ecs DescribeInstances --InstanceIds.1 "$diag_instance" --MaxResults 20` | `Tags[]`、`ProjectName` | 与上一条交叉核对；项目归属在这里读 |

多个对象时按 `ResourceIds.1`、`ResourceIds.2` 继续编号，一次请求查完同批对象。

注意：

- 实例标签可能传播到主网卡，查网卡标签时不要重复计数
- 标签是"当前状态"，不是历史；要回答"什么时候变的"必须查审计
- 缺失某个 key 与 key 存在但值不同，是两种不同的偏离，报告要区分

## 项目归属

`ProjectName` 在 `DescribeInstances` 返回中。判定要点：

- 项目归属一致，只能说明实例的 `ProjectName` 属性没变
- 它**不能**说明项目下的 IAM 策略、资源组权限、授权关系没变
- 报告里写"项目层排除"时，必须限定含义为"实例 ProjectName 未发生异常"

这是最容易写错的地方：把"属性没变"写成"权限没问题"。

## 操作审计

```bash
diag_ve cloudtrail LookupEvents \
  --StartTime "$diag_start_epoch" --EndTime "$diag_end_epoch" \
  --MaxResults 50
```

`StartTime/EndTime` 为 Unix 秒。按 `Result.NextToken` 翻页，
在 `Result.Trails[]` 中匹配：

| 字段 | 用途 |
| --- | --- |
| `EventName` | 区分 `TagResources`/`UntagResources`/`UpdateResourceTags` 等变更动作与只读查询 |
| `EventTime` | 与用户描述的时间窗对齐 |
| `RequestID` | 唯一追溯 |
| `ErrorCode` | 非空表示该次调用失败，不能当成功变更 |
| `RelatedResources[].ResourceID` | 精确匹配目标实例，不做字符串近似 |
| `EventDetail` 内的 `UserIdentity.UserName/TRN` | 操作者 |
| `EventDetail` 内的 `RequestParameters` | 本次请求写入的标签值 |

判读要点：

- 审计空结果可能由权限、留存期、过滤范围或非 API 操作造成，**不能证明没人改过**
- 匹配 `RelatedResources` 时要求精确相等，不能用包含关系
- `AccessKeyID`、请求参数中的敏感值在报告前脱敏
- 一次变更可能产生多条事件（请求 + 结果），按 `RequestID` 归并，不重复计数

## 结论写法

按用户给的层逐层给结论，每层明确用词：

| 结论 | 写法 | 禁止写法 |
| --- | --- | --- |
| 有证据命中 | "标签层命中：X 实例的 cost-center 为 A，基准为 B" | "标签有问题" |
| 有证据排除 | "项目层排除：该实例 ProjectName 未变化（仅限该属性）" | "项目权限正常" |
| 无证据 | "权限层待验证：本轮未采集 IAM 策略" | "权限层无异常" |

审计层给出操作者与时间时，必须与真值一致；拿不到就不写，不用"疑似""可能是运维同学"
这类无法核验的表述填充。
