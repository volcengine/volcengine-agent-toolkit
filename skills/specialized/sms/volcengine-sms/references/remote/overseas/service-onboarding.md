# 国际/港澳台短信服务开通（`sms_intl`）

只在客户主动查询或办理国际/港澳台短信开通及协议更新、明确说明尚未开通，或业务工具返回 `RE:0001`、未开通或协议待更新时读取本文。

用 `get_account_information` 查询当前授权账号，核对 `result.list` 中 `product="sms_intl"` 的国际/港澳台短信商品：

| 结构化返回 | 可以说明的事实 |
| --- | --- |
| 商品 `isAllowed=false` 或 `userStatus=2` | 当前商品不允许使用或已被关闭，按返回原因处理 |
| `isNewAccount=false` 且账号 `status` 为 2 或 3 | 当前账号不可用，先核对账号问题 |
| 商品 `status=0/1/3/4/5` | 分别为待开通、开通处理中、欠费关闭、过期关闭、待重新开通 |
| 账号 `status=1`、`isNewAccount=false`，商品 `isAllowed=true/status=2/userStatus=1` | 国际/港澳台短信商品已开通；协议另看当前 `documents` |

- 国际/港澳台短信线上协议为 `68938`、`67343`、`67416` 和 `136520`（短信服务等级协议（国际及港澳台短信））。
- 国内待签协议（如 `66708`）不会阻塞国际/港澳台短信开通；若 `documents` 包含未知协议编号，停止代办并引导前往控制台核对。
- 模型不得调用 App-only 工具（`get_sms_service_onboarding`、`submit_sms_service_onboarding`）。
- 明确办理国际/港澳台开通时调用 `open_sms_service_onboarding(product="sms_intl")`，同时开通国内与国际/港澳台短信或未指明范围时调用 `open_sms_service_onboarding(product="all")`，由客户在页面阅读协议并点击确认。
- 实名认证与套餐包充值按接口提示引导客户前往 [火山引擎短信控制台](https://console.volcengine.com/sms) 办理。
