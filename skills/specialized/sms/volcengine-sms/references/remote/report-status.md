# 运营商报备查询

客户给出完整范围时直接查报备。需要补齐时，用实际资源取得签名、短信类型、行业和消息组。

- 按签名用 `ListSignaturesForAgent`，传 `Signature/ExactMatch:true`，分页读取 `ChannelType/Industry/SubAccounts`。
- 按模板用 `list_templates` 及 `list_second_templates`，取得签名、类型、行业、正文和适用组。
- 多种类型或行业分别核对，按客户用途选范围，说明查到哪些，不能猜行业值。

调用 `query_sms_resources`，`request.action` 为 `AgentGetSignatureTemplateReportStatus`。
`params` 必填 `Signature`、`ChannelType`、`Industry`，类型为 `CN_OTP/CN_NTC/CN_MKT`。

| 可选参数 | 使用方式 |
| --- | --- |
| `SubAccount` | 目标消息组实际 ID，省略时按平台选取的默认组查询，要说明范围 |
| `TemplateId` | 核对特定模板的报备 |
| `Content` | 填完变量后的实际正文，同时给模板 ID 时优先于模板正文 |
| `Carrier` | `中国移动/中国联通/中国电信` 之一，省略查询三家 |

结果的 `CMCC/CUCC/CTCC` 分别为移动、联通、电信，读取 `Status/StatusDescription`。
1 为报备中、2 为报备成功、3 为过期风险；缺失或未知值保留待核实，不补成成功或失败。
这份结果是平台按当前通道计算的汇总，按本次签名、类型、行业、消息组及运营商范围展示。
签名和模板平台审核看资源记录，运营商报备看本查询，发送受理与最终送达按提交和回执分别确认。
查询组合资源报备使用 [引流资源](traffic-driving.md) 中的 `ListThirdTemplate`。
