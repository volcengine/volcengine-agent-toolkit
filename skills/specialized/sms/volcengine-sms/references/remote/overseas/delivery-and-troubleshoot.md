# 国际/港澳台短信试发与查询排障

## 客户要求测试发送

收件号码采用 E.164 格式，包含国际区号。`00` 国际前缀会转换为 `+`，中国大陆号码（`+86`）走国内短信流程。

- 国际单发底层调用 `SendSms`，不依赖国内签名审批：
  - `from` 是客户指定的已报备 Sender ID，可省略。
  - `sign`（可选）：按业务需要附带的品牌签名。
- **火山国内站不支持国际群发任务（`SetBatchTask`）**；国际同步发送单次最多支持 200 个去重后的 E.164 号码。如客户要创建大批量国际群发任务，如实说明当前不支持。
- 收件号码只取客户明确授权用于本次发送的号码，不从样例或历史记录编造。

发送步骤：
1. 调用 `preview_overseas_sms_send`，传入 `request`（`subAccount`、`templateId`、`mobiles`、`templateParams`，可选 `from`、`sign`）。
2. 展示掩码收件人和渲染后的正文，取得客户对本次预览的明确确认。
3. 取得明确确认后，将完全相同的 `request` 与预览返回的 `confirmation` 交给 `send_overseas_sms`。不得自行构造确认值，确认过期或参数/模板变化时必须重新预览。
4. 返回 `MessageID` 仅表示接口受理，不等于短信送达；若响应丢失或超时，先用 `list_send_logs` 按已知消息 ID 或消息组和时间窗对账，禁止自动重发。

## 发送记录与错误码排障

按消息 ID 调用 `list_send_logs` 查回执，已知发送时间时用 `from_time` 和 `to_time` 传覆盖该时刻的 Unix 秒时间窗。未给时间时查最近 24 小时。空结果只表示本次未命中。

客户提供消息组、模板、签名或收件号码时，也可用相应条件分页核对。分页和 `Total` 沿用接口回包，同一页可能包含国内与国际短信。按每条 `ChannelType` 识别 `I18N_OTP` 和 `I18N_MKT`。明细接口不支持按国家或运营商筛选，分国家或运营商的汇总见下节统计。

- 上行记录（MO）与发送记录离线导出不在当前支持范围。

## 发送统计分析（`get_send_statistics`，固定 `is_domestic=2`）

国际/港澳台短信与国内短信复用 `get_send_statistics`，查询国际数据时**必须传 `is_domestic=2`**（国内为 `1`，国际/港澳台为 `2`）：

| 参数 | 使用方式 |
| --- | --- |
| `start_time` / `end_time` | Unix 秒，单次最多 90 天 |
| `is_domestic` | **国际/港澳台固定传 `2`** |
| `channel_type` | 可选 `I18N_OTP` / `I18N_MKT`（单值或数组），不得与国内 `CN_*` 混传 |
| `iso_code` | 按目标国家/地区 ISO 码筛选（单值或数组） |
| `carrier` | 按单个运营商名称字符串筛选（不可传数组）；需比较多家运营商请用 `carrier_group=1` |
| `iso_code_group` / `carrier_group` | 传 `1` 开启按国家/地区或运营商分组统计 |
| `date_group` / `sms_account_group` / `channel_group` / `template_id_group` / `standard_error_code_group` | 对应维度传 `1` 开启分组 |
| `not_split` | `false` 按拆分后条数，`true` 按未拆分条数，回答时注明口径 |

- 提交成功率 = `TotalSendSuccessCount / TotalAllSendCount`，回执成功率 = `TotalReceiptSuccessCount / TotalSendSuccessCount`；分母为零或字段缺失时保留无法计算，不补 0% 或 100%。
- 只问提交量和成功回执时，以指定时段、`is_domestic=2` 返回的 `TotalAllSendCount`、`TotalReceiptSuccessCount` 为准。字段齐全就答复，0 也是有效合计。扩展到国内、其他日期或单条明细须有客户提出的排查目标。
