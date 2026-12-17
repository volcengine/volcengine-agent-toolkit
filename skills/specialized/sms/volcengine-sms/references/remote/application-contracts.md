# 资源查询与模板申请

## 只读查询

`query_sms_resources` 的入参是 `request`，其中 `action` 为下表 Action，`params` 使用对应的原生字段。
优先限定客户给定的品牌、消息组或模板。`query_sms_resources` 用 Action 的原生字段，独立工具用其声明的参数名。
分页接口只返回当前页。按 `Total/total` 与已取记录数继续分页，查到一组适用资源即可继续。
未查全时说明范围，不能根据第一页无匹配就断言没有资源。只有业务字段明确时才解释状态。

| 目标 | 工具或 Action | 按需使用的字段 |
| --- | --- | --- |
| 启用的消息组 | `GetSubAccountListForAgent` | `pageIndex`、`pageSize`，按已知名称或 ID 传 `subAccountName` 或 `subAccount` |
| 消息组详情 | `GetSubAccountDetail` | `subAccount`；核对状态、`enabledChannelType[].value`、`channelTypeToIndustryConfig` |
| 签名及用途 | `ListSignaturesForAgent` | `Page`、`PageSize`、`SubAccounts`、`ChannelTypes`，按已知签名传 `Signature` 和 `ExactMatch`。查审核通过或免审的签名时用 `Statuses: [3, 5]` |
| 群发模板 | `ListBatchTemplatesForAgent` | `Page`、`PageSize`、`TemplateId`、`SubAccounts`、`Signatures` |
| 普通模板 | `list_templates` | `template_id`、`sub_accounts`、`signatures`、`page`、`page_size` |
| 二级模板正文及变量 | `list_second_templates` | `template_id`、`second_template_id`、`signatures`（字符串）、`project`、`sub_accounts` |
| 签名可绑定资质 | `GetApplySignatureBind` | 可选 `purpose`：1 自用、2 他用，不传或 0 不限制用途；返回已审核通过的候选数组，不分页 |
| 资质记录与审核状态 | `list_qualifications` | 优先限定资质 ID、名称或状态；默认显式传 `page_size:10`，按问题调整小页，不固定取 100 条 |
| 引流资源及正文检查 | [引流查询](traffic-driving.md) | 按链接、号码、资源 ID 或真实正文查 |
| 签名或模板报备 | [报备查询](report-status.md) | 从资源中取得短信类型和行业，分别核对运营商 |

消息组 ID 取 `subAccountId`，名称只用于展示。默认查启用组，查历史停用组时按需传 `allStatus=true`。
行业配置为空不直接推断不能发送。完整资质记录按 `auditStatus` 解释，1 审核中、2 拒绝、3 通过。
`GetApplySignatureBind` 只返回 `id/purpose/materialName/businessCertificateName`，不要求其中存在 `auditStatus/usable`。
创建签名前先查询该候选接口，在对话中推荐并请客户选定资质，再预填开表；不为准备签名拉取完整资质列表或逐条补查详情。
完整资质列表查询最多在后端取出的 500 条记录中分页，`total` 和本次范围按实际结果说明。

`ListSignaturesForAgent` 按签名、短信类型、行业、审核状态聚合，消息组在 `SubAccounts`。
完整签名用 `ExactMatch=true`，前缀检索用 false；查全部审核状态时省略 `Statuses`。
`SubAccounts=[]` 表示该行的类型和行业下全消息组适用。
常见签名状态为 1 审核中、2 拒绝、3 通过、5 免审、16 等待资质审核。沿用 `StatusDescription/AuditOpinion/Usable`，
未给原因时说明未提供。`Usable` 是平台审核维度，运营商报备和送达分别查询。

模板按 `ChannelType`、正文、变量、签名和适用消息组核对。必要时查二级记录的 `content/templateParams/industry/reviewStatus/reason`。
同一模板多个二级记录分别解释。正文或变量不同先核对，不能仅凭模板名称相似复用。
模板范围为 `All` 或 `*` 时选择查到的实际启用组。运营商进度按相关资源单列，最终受理由业务接口判断。

## 申请与补缺

客户明确要办理某项资源时，围绕该项目先在对话中确定关键参数，再预填开表。比如申请新的店名签名时，已有其他签名不替代本次申请。
为发送做准备时，先核实能否复用已有资源，只引导本次缺项。

- 资质用 [资质表单](qualification-materials.md)，签名用 [签名表单](signature-form.md)。
- 链接或联系号码按 [引流资源](traffic-driving.md) 查询、录入；后续绑定需要资源 ID 时再按需查询。
- 模板按下面的准备流程打开模板申请表单。
- 资料由客户在对应表单核对并提交，完成后重新查询状态并恢复原来的任务。

字段名以连接器当前工具定义为准。工具未声明 `prefill` 时传 `{}`；已有业务信息应预填，敏感项和可选项可留在页面。
个人材料由客户在私密表单补齐；不要在普通对话索取证件、验证码或附件内容。

## 模板申请

调用 `open_template_form`，用 `prefill` 预填已核实的信息，不提交业务 `request`。按正文完整目的选择 `CN_OTP` 验证码、`CN_NTC` 事务通知或 `CN_MKT` 营销。
先拟稿并核对签名及适用消息组，内容仅使用客户给定或已核实的事实。

| 参数 | 准备规则 |
| --- | --- |
| `name/content/channelType/area` | 名称、正文、短信类型必填；国内使用 `area: "cn"` |
| `signatures/subAccounts` | 使用已核实的签名和消息组字符串数组，展示实际适用范围 |
| `templateParams` | 每个 `${name}` 对应一项 `{name, paramType}`，同名定义一次；无变量传 `[]` |
| `templateTrafficDriving` | 链接或号码变量按 [引流绑定](traffic-driving.md#模板绑定与正文检查) 传二维数组 |
| `project/desc/shortUrlConfig` | 按客户已确认的项目、用途及短链配置填写；短链字段以工具 schema 为准 |

变量类型 1 普通、2 链接、3 号码、4 Path、5 超级变量。变量名用英文、数字及下划线。
名称最多 50 字符且不超过 100 字节，`desc` 最多 300 字符。验证码模板用一个普通变量和验证码用途文案。
通知和营销占位符用文字或标点分隔，最多出现 10 次。
提交前用 `CheckTrafficDrivingExist` 对待送审的原始 `content` 查询固定引流项，
`useVolcLink` 与本次 `shortUrlConfig.isEnabled` 是否为字符串 `"1"` 一致。
固定项的 `isExist` 必须明确为 true，缺少资源先录入并回查，查询失败或结果不完整时先核实。
固定内容和变量合计，链接、号码、Path 数量分别最多 1、2、1。
验证码模板不能包含固定链接、联系号码或引流变量，火山短链仅用于营销短信。
申请带变量的通知或营销模板时，按需用 `get_account_information` 读取 `userType/mktParam` 业务能力，
这项查询用于模板参数准备。`userType="smb"` 的小微账号通知使用无变量方案，营销变量要求整数 `mktParam=1`。
所需字段未返回或含义不明时先核实，不能据此确认当前带变量方案可提交。
营销准入、退订格式及最终审核以服务端为准。不要为了通过校验自动改文案或删变量。

准备名称、用途、完整正文、变量说明、签名、消息组和相关引流资源，交给模板表单预填。
页面显示完整预览、允许修改，客户点击确认提交后才申请审核。模型只读取结果，不再次调用提交工具。
返回 `templateId` 说明申请受理，随后用 `list_templates` 查审核，必要时 `list_second_templates` 查正文和范围。
换签名或调整正文后重新预览。失败与未知结果按 [确认与结果](rules.md) 核实。
