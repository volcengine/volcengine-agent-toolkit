# CLI 询价与账本

查所需小节：[取价](#取价)、[批量计划](#批量计划与执行)、[账本](#费用账本)。

## 取价

复用已确认的账号/profile、地域和工作目录，用只读身份查询防止混账。ve 调用设 `VE_CALLER_TYPE=ai_agent`、`VE_CALLER_NAME=<当前 Agent 产品名>`、`VE_SKILL_NAME=volcengine-calculator-cost`。账号不可用时保留错误证据并继续公开核价，不切账号、不读取凭据。

| 缺什么 | 查什么 |
| --- | --- |
| 计费规则 | `ve docs search` 找正文；`ve docs fetch <URL>` 读取，优先有数字文章 ID 的链接。截断时按偏移继续。示例金额不当现价。 |
| SKU、商品或计费绑定 | 查[产品路由](product-routing.md)，按 `ve billing ListProduct --Product <Code>`、`ListProductStructure --Product <Code> --RegionCode <地域>` 核对，单位不明再用 `ListElement`。有 `NextToken` 翻页。已有有效绑定直接询价；目录空走公开模板/产品接口，不猜 Code。 |
| 按量/预付现价 | `ve billing QueryPriceForPayAsYouGo` / `QueryPriceForSubscription`，传 `--profile`、`--region`、`--output json`、`--body`。一个请求一个商品、同付费方式及窗口。多项用下方批量计划。 |
| 续费 | 只有用户需要、已有目标实例并核实续费契约后，才用只读 `QueryPriceForRenew`。 |
| 结果缺项 | 查 [补价指引](product-routing.md#调查与补价)。校正参数或遇瞬态故障可重试一次；同请求空结果换来源。 |

新购请求结构（值是占位，不是预算默认值）：

```json
{
  "Product": "<实际商品编码>",
  "ConfigList": [{
    "ConfigurationCode": "<已核验配置编码>",
    "ChargeItemCode": "<已核验计费项编码>",
    "Quantity": 1,
    "Count": "1",
    "UseDuration": 1
  }]
}
```

`Quantity`、字符串 `Count` 与 `UseDuration` 按计费项确认，不能重复计数量/容量/期限。小时计费传完整预算小时；流量按计费 GB 查，不能再乘小时。保存原始输入、换算公式和规则。不要把未知用量或非法输入改成 1。

检查退出码、业务错误、RequestId、响应配置和覆盖项；掩码/空金额不能入账。原样保留 `Currency`、`TotalOriginalAmount`、`TotalDiscountAmount`，核对产品专属字段语义。原价可作官方基准，证实适用的公开优惠才计入公开折后价；账号折后值只适用于证据覆盖的账号条件。整批与分项不重复加总。保留脱敏请求、响应、取价时间和归列依据。子用户需具备相应费用中心权限。

官方契约：[按量](https://api.volcengine.com/api-docs/view?action=QueryPriceForPayAsYouGo&serviceCode=billing&version=2022-01-01) · [预付](https://api.volcengine.com/api-docs/view?action=QueryPriceForSubscription&serviceCode=billing&version=2022-01-01) · [商品结构](https://api.volcengine.com/api-docs/view?action=ListProductStructure&serviceCode=billing&version=2022-01-01)。

## 原价、折后金额与优惠差额

适用于 `QueryPriceForPayAsYouGo` 和 `QueryPriceForSubscription`。官方响应定义 `TotalOriginalAmount` 为“总刊例价”，`TotalDiscountAmount` 为“总折扣价”。2026-12-04 已对照同账号、同地域、同规格、同期限的官网计算器与 CLI：CLI 的 ECS 和系统盘折后金额之和等于官网预估费用，原价合计减折后合计等于官网“已省”。此核验确认字段含义，不固定任何账号折扣或价格；日常询价继续直接用 CLI，无需重复打开浏览器。

| 字段 | 含义与使用方式 |
| --- | --- |
| `TotalOriginalAmount` | 请求覆盖各项的原价总金额。 |
| `TotalDiscountAmount` | 请求覆盖各项的折后总金额，直接计入账号方案；不是减免额。 |
| `ConfigList[].OriginalAmount` | 对应计费项的原价金额。 |
| `ConfigList[].DiscountAmount` | 对应计费项的折后金额，拆分资源行时使用。 |
| `ConfigList[].Price` | 原价单价，不能当作折后单价。 |
| `DiscountDetail` | 折扣明细；`DiscountPrice` 结合 `DiscountType` 解读，不能一律作为折扣系数。 |

**账号报价 = 返回的折后金额；优惠节省额 = 原价金额 − 折后金额。不得用原价减 `TotalDiscountAmount` 或分项 `DiscountAmount` 作为应付报价，也不得在已折后金额上再次应用同一折扣。原价与折后价相等代表无价差，不能解释为全额减免；只有成功响应明确返回折后金额为零、且配置与覆盖完整时，才可计为零费用。**

请求已含数量、容量、期限时不再乘一次。拆行使用分项折后金额，合计使用对应总折后金额，两者不重复入账；按接口精度及舍入规则核对总额与分项之和。遇金额与已确认的计费单位、折扣类型或请求用量不一致，先检查请求与业务错误，再定向补查，不从字段名猜语义，不自行交换原价、折后价或将差额当价格。产品专属接口按各自契约映射，不能套用同名字段。账号价与公开价的差异不能自动认定为所有账号都享有的公开折扣。

## 批量计划与执行

`scripts/batch_quote.py` 接收单一方案、账号、地域和窗口的计划，只执行已核验的预付/后付新购询价。示例：

```json
{
  "scenario_id": "<本方案>",
  "profile": "<已就绪profile>",
  "expected_account_id": 123,
  "region": "<地域>",
  "caller_name": "<当前Agent产品名>",
  "context": {
    "currency": "CNY",
    "window_id": "<预算窗口>",
    "price_basis": "account",
    "discount_context": "<当前账号优惠口径>",
    "tax_basis": "unknown"
  },
  "items": [{
    "id": "<费用行>",
    "resource_id": "<物理资源>",
    "covers": ["<资源:计费项:时间片>"],
    "product": "<实际商品编码>",
    "payment_method": "pay_as_you_go",
    "configuration_code": "<核验后的配置编码>",
    "charge_item_code": "<核验后的计费项编码>",
    "quantity": 1,
    "count": "1",
    "count_unit": "<核验后的Count单位>",
    "use_duration": 1,
    "duration_unit": "<核验后的期限单位>",
    "binding_verified": true,
    "source_urls": ["https://api.volcengine.com/api-docs/view?action=ListProductStructure&serviceCode=billing&version=2022-01-01"]
  }]
}
```

| 操作 | 说明 |
| --- | --- |
| `python3 scripts/batch_quote.py --plan <计划> --dry-run` | 只校验覆盖和分组。 |
| `python3 scripts/batch_quote.py --plan <计划> --run-dir <证据目录>` | 先验账号再取价。已确认账号填 `expected_account_id`。同商品及付费方式合批，预付每批 20、后付 50，最多 4 并发、每秒最多 8 次启动。超时 30 秒，不自动重试。`profile=CLI-default` 时保留现有 CLI 默认登录，不显式传 Profile。 |
| 复用最近响应 | `--prior-manifest <此前manifest>` 只复用同账号、地域、Profile、口径且仍在 TTL 内的成功批次。脚本校验保存响应的 SHA-256 后才复用，计划新增规格时仅查询新增部分。 |
| 缓存和响应 | 指定目录内默认 900 秒，可用 `--ttl` 缩短或 `--refresh` 刷新。按账号、地域、请求、口径和覆盖区分，不缓存失败。请求、响应、错误和 manifest 保留原始时间；0/2/1 分别为成功、批次失败、参数或身份错误。按量和包月是独立比较场景，可复用同一覆盖键；同一场景内仍不得重复计费。 |

## 费用账本

账本和汇总脚本保留原始金额精度，用于核对官方回执及计算。面向用户的报价页面、费用总结与回复统一按[两位小数展示规则](../SKILL.md#报价流程)格式化；先按完整精度求合计，再对每个展示金额分别四舍五入，不能以展示金额重新累计。

[CLI 账本样例](../assets/cli-ledger.example.json)展示结构，样例故意缺价。按实际证据替换后运行：

```bash
python3 scripts/summarize_cli_cost.py --input <账本> --output <结果>
```

| 部分 | 字段或约束 |
| --- | --- |
| 顶层 | `schema_version=1`、`scenario_id`、带时区 `as_of`、`freshness_seconds`（默认 900，上限 3600）、`coverage_reviewed`、`required_coverage`、`lines`。 |
| 上下文 | `currency`、`price_basis`（public/account）、`discount_context`、`tax_basis`（inclusive/exclusive/unknown）、`window_id`、`regions`。已知行按样例复用口径。 |
| 每条费用 | `id`、`resource_id`、`product`、`role`、`region`、`payment_method`、`cashflow`（upfront/usage/one_off）、`covers`、`kind`。同一覆盖键只出现一次，整单已含项不再相加。 |
| 已知费用证据 | 补上 `context`、`source_urls`、`retrieved_at`、`evidence_ref`、`config` 和 `account_discount_verified`。账号口径为 true，公开口径为 false。config 留真实用量、单位换算、金额字段、折扣和覆盖，证据文件需脱敏。 |
| 核算结果 | 0 完整、2 缺项、1 校验失败。缺项保持 `full_total=null`，`known_subtotal` 只算可证实项；有条件参考项可另给参考合计。按预付、按量、一次性拆分，不把摊销当现金费用。 |

| kind | 金额字段与规则 |
| --- | --- |
| `server_amount` / `calculator_display` | `amount`、`amount_field`；前者按实返总额，后者记录展示精度。仅已核验的按小时 RDS 按量费可增加 `budget_multiplier` 折算到当前预算窗口，其它已含期限或用量的回执金额不得再乘。 |
| `linear_estimate` | `rate × usage ÷ divisor`；同单位 `rate_unit`、`usage_unit`，加 `rule_url`、`assumptions`。每万次 divisor=10000，TOS 月单价转 GiB 小时 divisor=720。阶梯或抵扣先拆实际计费量。 |
| `verified_zero` / `unknown` / `excluded` | 填 `reason`；零费需官方规则和成立条件，未知不当零，排除需用户确认且 `confirmed=true`。 |

金额、rate、usage、divisor 都用非负十进制字符串，divisor 大于零。默认关闭且未选择的可选项写预算边界。必须项未核实继续保留覆盖键；不能用公开补价冒充已核实账号整单。

仅在明确要求网页计算器时用[独立格式](../assets/quote-ledger.example.json)和 `scripts/summarize_cost.py`。上下文增加 `pricing_channel=public_calculator`，仅允许公开价，已知行需真实 `/pricing` 证据，API 金额与创建页独有项另留证据。切换配置后核对重置字段，避免改动历史清单。
