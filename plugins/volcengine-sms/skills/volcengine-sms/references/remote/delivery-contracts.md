# 单条发送、验证码与发送查询

## 模板选择

按客户文案、签名和消息组用 `list_templates` 查候选，必要时用 `list_second_templates` 取得完整正文、变量和适用行业。
按实际总数分页，已知模板 ID 时优先精确查询。模板有多条二级记录时逐条核对，不能把不同正文混成一份预览。
用实际变量填出完整短信，核对正文、发送类型、签名和适用消息组。只有名称相似或平台审核通过不足以确认本次可复用。
资源范围为 `All/*` 时选实际启用组。模板标记 `BatchOnly=true` 时走 [群发任务](batch-form.md)。
普通模板的非敏感变量先在对话中确定并作为 `templateParams` 传给单发预览；敏感值只在宿主支持私密输入时处理。`ValidateBatchTaskContentForAgent` 仅用于群发模板明确声明的任务级 `TaskFields` 正文，
不能作为普通单发的通用文案预检或发送前置条件。当前任务需要这类任务级正文时，按群发流程准备。
按实际查询结果匹配，说明完整查询、部分覆盖和多候选。

## 普通单条发送

用于客户明确要发送的短信。准备与提交沿用同一签名、模板和消息组，按需用 `query_sms_resources` 的 `GetSubAccountDetail` 核对启用状态与适用类型。
变量名和数量与实际模板一致，每个值用原始字符串。含链接或联系号码时按 [引流资源](traffic-driving.md) 检查实际正文。
收件人只取客户明确授权用于本次发送的号码，不能从样例、历史记录或其他用途的文件补出名单。

先在对话确定本次内容、收件范围和非敏感变量，给出适用签名、模板与消息组的推荐，请客户选定关键配置；已明确的选择不重复问。
调用 `preview_sms_send`，传入已确定且核实的 `subAccount`、`signature`、`templateId`、单个 `mobiles` 号码和 `templateParams`。
向客户展示工具返回的掩码号码、渲染正文、短信类型和预计拆分条数，请客户明确确认本次预览。
客户确认后把完全相同的 `request` 和预览返回的 `confirmation` 交给 `send_sms`。不得自行构造确认值，也不得省略预览直接发送。
提交会重新查询模板和消息组；参数、账号或资源状态变化导致确认失效时，重新预览并再次取得客户确认。

自然语言单发一次只允许 1 个国内号码。多个号码、定时发送或每人内容不同均走群发页面，不自动拆分成多次收费发送。
`BatchOnly=true` 或声明 `TaskFields` 的模板不能普通单发。返回 Message ID 只说明受理，按同一编号回查，未知结果不自动再发。

## 为 App 接入登录验证码

这是用户登录时由 App 后端发码和验码的接入任务，按验证码类型 `CN_OTP` 准备。
未说明境外收件地时，直接按国内验证码接入准备。客户已明确给港澳台或海外用户发码时，使用国际指南。
为实际接入检查资源时，同时沿用客户已给的 App 名称及希望显示的签名，只补问缺少的业务信息。
按 [资源查询与准备](application-contracts.md) 核对消息组、签名和审核通过的验证码模板，告诉客户哪些已具备、哪些还要办理。

资源齐备后，说明 App 负责接收用户填写的手机号和验证码。使用火山生成验证码时，
由 App 后端调用 [SendSmsVerifyCode](https://docs.volcengine.com/docs/6361/171579) 发码，再调用
[CheckSmsVerifyCode](https://docs.volcengine.com/docs/6361/171580) 验码，通过后由后端完成登录。
密钥保留在后端。送审文案的验证码用变量，签名单独选择，文案里的有效期与实际设置一致。
还在讨论开发接入时，提供配置准备和接口步骤即可。
资质页面内部发码与验码使用已有业务场景配置，由页面负责，模型不可调用。
这两个内部接口为 `SendSmsVerifyCodeByMobile/CheckSmsVerifyCodeByMobile`，不能替客户新 App 猜测配置或当作上述登录接口调用。

## 查询发送与送达

核对具体一条用 `list_send_logs`，按 `message_id` 和本次发送时段定位，按需传 `mobile/template_id/signature/sub_account`。
请求的 `from_time/to_time` 为 Unix 秒，返回 `SendTime/ReceiptTime` 为 Unix 毫秒。
默认查询当前授权主账号全部消息组，客户明确指定范围时才传 `sub_account`。
`page/page_size` 只控制当前页，按返回总数继续分页，缺失数量保持未知。
回执 `Status` 为 1 等待回执、2 失败、3 成功回执。缺失状态保留未知，保留失败码、说明和时间。
手机号和正文按隐私要求只交接必要摘要，空列表不能作为再次发送的依据。

## 汇总统计与失败分析

用 `get_send_statistics` 查用户指定范围，优先直接用聚合结果，消息级细节再查日志。

| 工具参数 | 使用方式 |
| --- | --- |
| `start_time/end_time` | Unix 秒，单次最多 90 天，相对时间按北京时间转成具体范围 |
| `sub_account/project` | 客户明确限定时填写，省略查询当前账号全量 |
| `channel_type/signature/template_id` | 可传单值或数组，按实际筛选条件查询 |
| `standard_error_codes` | 失败码数组，不传空字符串或成功码 `0` |
| `not_split` | false 按拆分后条数，true 按未拆分条数，展示所用口径 |
| `date_group/sms_account_group/channel_group/signature_group/template_id_group/standard_error_code_group` | 对应维度传 1 开启分组，按客户问题选择 |

当前日和昨日的实时数据使用 `[start_time,end_time)`。更早数据为日粒度，整日查询使用首日零点至末日 23:59:59。
跨实时与历史范围时分别说明覆盖区间。用户问小时或非完整历史日期时说明实际可得粒度，不假称精确到小时。
直接读取 `DataPoints/DataPointsByDate` 和总量汇总，按错误码或模板分析时使用对应分组参数。

- 提交成功率为 `TotalSendSuccessCount / TotalAllSendCount`。
- 回执成功率为 `TotalReceiptSuccessCount / TotalSendSuccessCount`。
- `TotalSendCount/TotalNoReceipt72HourCount` 按接口含义单列，保留拆分口径。

说明分子和分母，分母为零、字段缺失或分页不全时保留无法计算，不能补成 0% 或 100%。
聚合计费条数和消息记录数分别说明。资源审核、请求受理、任务完成和最终送达分别按各自证据回答。
