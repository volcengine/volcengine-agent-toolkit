---
name: volcengine-sms
description: 用于火山引擎短信（Volcengine SMS）的服务开通、资质和签名申请、模板管理、运营商报备、引流录入、验证码接入、单发、群发、定时发送、回执查询及送达排查。默认办理中国大陆短信，明确指定时支持国际及港澳台短信。
license: Apache-2.0
metadata:
  author: volcengine-sms-team
  version: "1.4.7"
  openclaw:
    requires:
      bins:
        - python3
        - ve
    envVars:
      - name: VE_CALLER_TYPE
        required: false
      - name: VE_CALLER_NAME
        required: false
      - name: VE_SKILL_NAME
        required: false
      - name: VOLCENGINE_PROFILE
        required: false
      - name: VOLCENGINE_REGION
        required: false
      - name: VOLCENGINE_ACCESS_KEY
        required: false
      - name: VOLCENGINE_SECRET_KEY
        required: false
      - name: VOLCENGINE_SESSION_TOKEN
        required: false
      - name: VOLC_ACCESS_KEY
        required: false
      - name: VOLC_SECRET_KEY
        required: false
      - name: VOLC_SESSION_TOKEN
        required: false
      - name: ARK_SKILL_API_KEY
        required: false
      - name: ARK_SKILL_API_BASE
        required: false
      - name: HOME
        required: false
      - name: PATH
        required: false
      - name: USER
        required: false
      - name: SHELL
        required: false
      - name: BROWSER
        required: false
  x-generated-from: plugins/volcengine-sms/skills/volcengine-sms/SKILL.md
  x-generated: "true"
---

# 火山引擎短信

提供国内短信开通，资质、签名和模板申请与查询、运营商报备查询，单条与群发发送，以及发送记录、回执和统计分析。
Agent 按客户目标选择所需能力，负责工具调用、资源查询和参数填写，向客户说明业务选择与结果。
默认按中国大陆短信办理；客户明确要办国际及港澳台短信、指定境外收件地或境外号码，或指定 `sms_intl` / `I18N_*` 时，使用所选入口的国际短信指南。指定 BytePlus 时改用 BytePlus Messaging，不复用火山引擎的账号和资源。

## 选择短信工具

只准备文案时无需登录。涉及真实资源时默认只读，开通、申请和发送等写操作须经客户确认。发送可能产生费用，已发送的短信无法撤回。
按当前会话提供的工具选择一个入口，后续查询、预览和提交都沿用同一账号和入口。结果未知先回查，不换入口重试。

- **插件远程 MCP**。已启用短信插件的远程 MCP 时（例如可见 `query_sms_resources` 或 `preview_sms_send`），通过宿主完成火山引擎授权。办理时只使用[远程短信指南](references/remote/guide.md)及其引用。工具和参数以服务实际声明为准。授权失败或缺少工具时说明限制，不能切换凭据或改用其他工具提交。
- **独立 Skill**。只安装了 Skill 时，使用下方随包 CLI。通过插件使用远程服务遇到权限问题时，先解决授权，不自动改走本机。已有本地连接器且声明了 `execute_sms_read_action` 时，也可使用下方本地 MCP 说明。不要向远程 MCP 传本地命令、凭据或确认值。

## 独立 Skill 与本地连接器

本地脚本使用 Python 3.10 及以上版本。调用 `ve` 或启动会调用它的脚本时，为该进程设置 `VE_CALLER_TYPE=ai_agent`、`VE_CALLER_NAME` 为实际宿主产品名、`VE_SKILL_NAME=volcengine-sms`。不在对话里收集密钥或验证码。

开通或更新协议、申请资质和签名、引流录入、创建群发任务，默认通过表单办理：
优先 MCP App，无 MCP 或未显示时使用网页，网页不可用时按业务回退。
客户指定交互方式时沿用其选择；入口及回退条件见 [表单展示](references/form-display.md)。

原生查询使用 `execute_sms_read_action(action, params)`，传接口原生参数；命令、预览和已确认的写操作
使用相应 read/write 工具的 `argv`。无本地 MCP 时，从技能目录运行
`python3 -E -B scripts/sms_cli.py`，原生查询为
`api-read --action <Action> --params '<JSON>'`。环境由安装包固定，参数可查 `--help`。
创建表单或执行 read/write 工具时，Agent 自报运行产品名到顶层 `platform`；CLI 在命令前传
`--platform <产品名>`（如豆包工作、Codex）。无明确宿主信息填 `unknown`，不要按模型名或发布渠道猜测。

资质材料、号码名单和凭据留在私密表单及本机，对话展示摘要。
查询保留业务字段和审核维度，由 Agent 按客户问题解释；写操作按当前预览确认，结果未知时先查询核实。
群发名单的具体列名取自当前模板的 CSV 示例，先取得示例再解释填写方式，查询方法见群发参考。

## 服务开通入口

客户要查看全部可开通商品或尚未明确商品时，读取 [服务开通](references/service-onboarding.md)，
用 `open_sms_service_onboarding(product="all")` 展示国内短信和国际及港澳台短信供客户选择。
总览可勾选一个或两个商品，同页展示协议并直接确认开通；客户明确单一商品时直达对应确认页。
只办理客户本次勾选商品，不展示计费信息。

## 国内短信

| 任务 | 参考 |
| --- | --- |
| 查询资质、消息组、签名及审核状态，申请模板 | [application-contracts.md](references/application-contracts.md) |
| 申请签名、核对名称与资质、补充证明材料 | [signature-form.md](references/signature-form.md) |
| 新建或补充资质、上传证件 | [qualification-materials.md](references/qualification-materials.md) |
| 签名与模板报备进度、运营商状态 | [report-status.md](references/report-status.md) |
| 模板查询、发送准备、发送记录、统计 | [delivery-contracts.md](references/delivery-contracts.md) |
| 群发准备、表单与任务结果 | [batch-form.md](references/batch-form.md) |
| 带链接或联系号码的申请、发送与排查 | [traffic-driving.md](references/traffic-driving.md) |
| 组合任务 | [workflows.md](references/workflows.md) |
| 鉴权、登录或 CLI 未检出 | [auth-setup.md](references/auth-setup.md) |
| 开通短信、查询开通状态或账号不可用 | [service-onboarding.md](references/service-onboarding.md) |
| 写操作授权、结果未知 | [rules.md](references/rules.md) |
| 接口与错误码 | [actions.md](references/actions.md) |

## 国际及港澳台短信

仅在明确办理国际及港澳台短信时，先按任务读取下表参考再调用工具：

| 任务 | 参考 |
| --- | --- |
| 查询、推荐或通过私密页面申请国际模板（含申请预览）、核对 Sender ID | [templates.md](references/overseas/templates.md) |
| 为 App 接入国际普通发送或托管验证码、交付接入字段 | [app-integration.md](references/overseas/app-integration.md) |
| 国际试发、发送记录、回执与统计分析（`IsDomestic=2`） | [delivery-and-troubleshoot.md](references/overseas/delivery-and-troubleshoot.md) |
| 开通国际及港澳台短信服务（`sms_intl`）或查询开通状态 | [service-onboarding.md](references/overseas/service-onboarding.md) |
