# 引流资源

正文包含链接或联系号码时，按实际内容查询已有资源。已有合适的签名和模板可复用。
录入、模板审核、运营商报备和送达按各自结果说明。缺项补齐后恢复原来的模板或发送任务。

## 查询

下表均通过 `query_sms_resources({"request": {"action": ..., "params": {...}}})` 调用。

| 目标 | Action | 原生参数 |
| --- | --- | --- |
| 链接和备案信息 | `GetTobTrafficDrivingLinkListForAgent` | `id`、`link`、`jumpLink`、`useVolcLink` 按需填写 |
| 号码与所属主体 | `GetTobTrafficDrivingPhoneListForAgent` | `id` 或 `number` |
| 按引流资源找模板 | `ListRelationTemplateForAgent` | `signature/number/link/jumpLink` 至少一项非空 |
| 检查实际正文 | `CheckTrafficDrivingExist` | `content` 为填完变量的原文，`useVolcLink` 取模板配置 |
| 组合模板报备 | `ListThirdTemplate` | `secondTemplateId`，可选 `phoneId/linkId/subContentId` |

查询用于本次客户目标，按真实链接、号码、资源 ID 或模板限定范围。
关联模板查到后继续核对正文、变量、类型和消息组，不能直接视为可发送。
结果为空、查询失败及未查全分别说明。三网汇总状态按 [报备查询](report-status.md) 处理。

## 录入与预填

先在对话确定要录入的资源类型、业务链接或公开经营电话，补齐可公开核实的备案信息，再调用 `open_traffic_form` 预填。
个人手机号、所属人证件及其他敏感信息留在私密页面，不在普通对话索取。`kind` 为 `link` 或 `phone`，`data` 为已核实的对象数组。

| 类型 | 每条可预填字段 |
| --- | --- |
| 自有链接 | `useVolcLink:false`、`protocol`、`link`、`linkDomainIcp`、`linkDomainIcpBody` |
| 火山短链 | `useVolcLink:true`、`jumpLink`、`jumpLinkDomainIcp`、`jumpLinkDomainIcpBody` |
| 联系号码 | `numberType`、`number`、`company`、`numberProvince`、`numberCity` |

`protocol` 为 `http/https/缺省`，与客户链接一致，保留路径、大小写和查询参数。
`numberType` 为 1 手机、2 400、3 700、4 800、5 95/96、6 12、7 固定电话；省市选填。
手机号所属人和证件放在私密页面，其他号码填写所属企业，不能用脱敏号码录入。
火山短链的对外文案链接以实际返回为准，不编造短链。

备案按域名核对，优先查 [工信部备案](https://beian.miit.gov.cn/) 的网站备案，
也可复用已核实的同域名记录。访问受限时参考官网渲染页脚和备案链接并注明来源。
网站、App 和公安备案分别处理，主办单位使用实际完整名称，不能用当前账号主体代替。
搜索无结果不证明未备案；未查到、冲突或受限的字段留给客户补齐。

客户在页面核对并提交，回传 `state="accepted"` 表示短信接口已受理。
后续绑定确实需要资源 ID 时，再按对应链接或号码查询；不为补齐 ID 自动逐条回查整批资源，也不重复录入。
提交不明按 [确认与结果](rules.md) 处理，关闭卡片不删除已录入资源。

## 模板绑定与正文检查

申请模板时，固定链接和号码按实际值查询；链接和号码变量的 `paramType` 分别为 2、3。
`templateTrafficDriving` 使用二维数组，每项带变量 `name/paramType` 及资源 `id` 或完整 `content`。
例如 `[[{"name":"url","paramType":2,"id":123}]]`，这里的示例 ID 只能替换成实际查询值。
同时给 ID 和内容时必须一致，火山短链核对跳转链接。保留完整原值，脱敏值不能用于绑定。
变量变化后重新核对绑定和预览。模板申请见 [资源查询与模板申请](application-contracts.md)。

发送前用已填变量的实际正文调用 `CheckTrafficDrivingExist`。模板使用火山短链时沿用其配置，未知配置先核对。
群发可以在 `open_batch_task_form` 的 `prefill` 中开启 `checkTraffic:true`，页面逐行渲染并展示检查范围。
当前 Remote 检查有正文数量与时间限制，按返回覆盖范围报告，部分覆盖不能说全部号码都通过。
名单校验与引流检查由页面通过 App 专用的 `complete_recipients_upload` 一次完成；模型不直接调用，不把客户名单放进普通对话。
