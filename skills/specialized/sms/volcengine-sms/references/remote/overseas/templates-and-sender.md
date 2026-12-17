# 国际/港澳台短信模板与 Sender ID

国际/港澳台短信（`area="overseas"`）与国内短信规则不同：
- **没有国际签名审批流程**，也**不需要**国内实名资质、三网运营商报备或国内引流链接/号码报备。
- 通道类型固定为两类：`I18N_OTP`（国际验证码短信）和 `I18N_MKT`（国际营销短信）。

需要给开发者交付接入参数时读[App 接入清单](app-integration.md)。

## 资源查询

消息组用 `query_sms_resources` 查 `GetSubAccountListForAgent`，指定消息组详情和实际启用类型查 `GetSubAccountDetail` 的 `enabledChannelType`。

模板统一用 `list_templates`，传 `area="overseas"`，可按 `sub_accounts`（单个消息组 ID）、`template_id`、`name`、`channel_type`、`page`、`page_size` 筛选和翻页。

- 传单个消息组 `sub_accounts` 时先查本组自建模板。完整列举可按 `nextPageIndex` 续查，自建末页的 `nextSource=public` 表示下一页进入公共目录。`totalKnown=false` 表示目录总数未知。省略消息组可直接查当前账号的公共模板。
- 记录的 `source` 标明自建或公共，变量名可从 `variableNames` 或正文读取。本组自建正式模板（`isOrder=false`、`status=3` 通过或 `5` 免审）排在最前。审核中的申请为 `isOrder=true`、`status=1`。有适用的自建模板就结束推荐。需要公共模板时，用同一入口省略消息组查询，选到合适的即可结束。
- 按 `template_id` 查来源未知的编号时，自建未命中会补查公共目录。公共模板按账号可见性选用。`needWhitelist=true` 表示模板要求白名单，`currentAccountInWhitelist=true` 表示当前账号命中该模板的白名单。
- 可选的 `From` 使用客户指定且已报备的 Sender ID。本 Skill 无法从国内签名、资质或消息组核实目的地登记状态。没有回执时引导客户向原登记渠道查证；仅引用已核实的办理途径。[官方 SID 申请指南](https://docs.volcengine.com/docs/sms-service/s-id-application-guide?lang=zh)
- 新增消息组、删除或撤回模板可前往[火山引擎短信控制台](https://console.volcengine.com/sms)。

## 申请国际模板（表单确认）

国际模板申请仅需核心业务字段（**无需签名**）：
- `subAccount`：已核实的启用消息组 ID（必填）
- `name`：模板名称，不超过 50 个字符 / 100 字节（必填）
- `channelType`：`I18N_OTP` 或 `I18N_MKT`（必填）
- `content`：模板正文，变量格式 `${name}`，变量名仅支持英文、数字和下划线（必填）
- `desc`：模板用途（可选，最多 300 字符）

按官网说明，长度含签名。纯英文单条最多 160 个字符，超出后每条 153 个。非纯英文单条最多 70 个字符，超出后每条 67 个。[火山引擎国际及港澳台短信计费说明](https://docs.volcengine.com/docs/sms-service/international-and-hong-kong-macao-and-taiwan-sms?lang=zh)

办理步骤：
1. 在对话中核实可用消息组并确定模板名称、类型、正文与用途。
2. 调用 `open_overseas_template_form(prefill={...})` 打开单页国际模板创建页面（同页提供短信实时预览，不展示短链配置），只传已确定字段，不传提交结果。
3. 客户在页面核对或编辑内容后点击“确定”，页面直接调用 App-only `submit_overseas_template`（后台先校验参数与消息组状态，再调用 `ApplySmsTemplate`，固定 `area="overseas"`），无额外核对页或勾选框。
4. 成功回执展示 `templateId` 时，可在页面点击「刷新审核状态」或用 `list_templates` 传 `custom_only=true`、原消息组和模板编号查审核。提交结果待核实时，页面保留已填内容并锁定提交，可点击「查询同名记录」按原消息组和模板名称核对。
