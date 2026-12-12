# 官网整单报价

购买预算、实例加盘/带宽费用或对齐官网金额时直接从本文开始，每候选一次整单请求。
匿名 `fast_pricing.py` 仅用于明确的分项列表价比较，不作为整单前置步骤。

## 已验证依据与限制

2026-10-19 在 https://www.volcengine.com/pricing?product=ECS&tab=2 观察到：
登录态页面向 `https://console.volcengine.com/api/expense/trade/top/CalculateInCalculatorV2`
发送 POST，响应 Action 为 `CalculateV2`。包月请求在同一 `CalConfigurationList` 中分别
传 ECS、volume、EIP；每项有 Quantity、Times、Period 和 CalChargeItemList。
该网页私有接口可能变化，不能当稳定 OpenAPI。账号折扣随当前浏览器会话变化，不保存账号价格或凭证。

本文描述 ECS 路径；MySQL/SQL Server 的独立 plan 与模板校验见正文链接的 RDS 询价说明。
ECS 路径支持包月计算、基础系统盘/数据盘、EIP。镜像和额外盘性能只有明确不产生费用时
才标为 not_required；需要收费组件则使用官网界面询价，不从本脚本生成不完整总价。
按量、跨地域组件或复杂共享网络不套用本流程，RDS 不套用 ECS 六项 coverage。

## 本地直连（优先）

2026-10-19 已通过真实本地 Python 请求验证匿名入口：
`POST https://www.volcengine.com/anonymous-api/trade/price?Action=CalculateV2&Version=2020-01-01`。
请求与浏览器接口不同，必须包装为
`{"CalParams":{"CalModel":"GetPrice","CalConfigList":[...]}}`。
直接发送浏览器的内层请求会失败；禁止混用两套外层协议。

```bash
python3 scripts/calculator_quote.py --plan "$plan_json" --live
```

脚本直接联网并执行响应校验，不依赖浏览器，不携带登录 Cookie 或账号凭证。
EIP 的实际 Mbps 放入 AttrValue，由服务端处理阶梯计价；不得用 1 Mbps 费用直接乘带宽，
也不得要求价格表存在 AttrValue 等于目标 Mbps 的行。失败返回 error，不转成缺项成功。
`source=volcengine_anonymous_calculator`，`account_discount_verified=false`：此结果只能
对齐官网原价/匿名报价。即使返回 TotalDiscountAmount，也不能称为账号折后价。
需要账号专属价格时须使用已验证的账号认证询价渠道；本脚本未实现该渠道。

## 输入与执行

每个候选独立建立一个 plan；region、months、quantity 来自用户已确定的配置。
配置/计费项编码优先复用本次已核验证据。缺项先运行以下发现命令（路径相对 Skill 根目录）：

```bash
python3 scripts/ecs_catalog.py --region cn-shanghai \
  --search ecs.c3i.large --search system-EBS_ESSD_PL0 \
  --search data-EBS_ESSD_PL0 --search BGP_fixed_bandwidth \
  --cache-file /tmp/rec_example/ecs
```

脚本按 `GetNavigationV2 → ECS 的 Type=2 TemplateCode → ListTemplate` 获取组合模板，
在 `Fields` 中递归提取 ECS、volume、EIP 的编码；仅返回目标地域的 monthly、
非按用量计费项。每次任务复用一个缓存前缀，元数据存入 `.ecs-calculator` 后缀文件，
15分钟内无需重拉。`--refresh-cache` 强制刷新，不使用 Type-1 分项价格表发现整单编码。
`--search` 仅做配置码子串发现；复制返回的完整
`Product`、`ConfigurationCode`、`ChargeItemCode` 配对，不把 SKU 中的点替成下划线来猜码。
已知完整配置码时可重复传 `--configuration` 精确筛选；多个匹配按计费方式/盘角色选择，
缺任一查询项返回 `no_match` 和缺项列表，不能继续报完整总价或换猜测编码反复试错。
检查 `Unit`、`ChargeItemRange` 与实际容量/带宽一致；`AvailableZone` 仅为模板元数据，
不是库存证据。本次包月协议实测可省略 ZoneCode；有明确需要时从模板读取，禁止填占位值。

以下四组真实编码均于 2026-10-20 从同一上海 Type-2 模板取得，仅为该配置的可运行示例；
其他地域/SKU/盘型应执行上述发现步骤，不能直接照搬。
`coverage` 六项必须明确；not_required 表示用户场景确实不需要该付费组件，不能表示缺价。
多个数据盘各列一项，count_per_instance 是每台相同盘的块数；组件数量由实例数乘该值。

```json
{
  "region": "cn-shanghai", "months": 1, "quantity": 1,
  "coverage": {"compute": "included", "system_disk": "included", "data_disk": "included", "public_network": "included", "image": "not_required", "disk_performance": "not_required"},
  "components": [
    {"id": "compute", "role": "compute", "product": "ECS", "configuration_code": "ecs.c3i.large.month", "charge_items": [{"code": "ecs.c3i_large_cn-shanghai", "attr_value": "1"}]},
    {"id": "system", "role": "system_disk", "product": "volume", "configuration_code": "system-EBS_ESSD_PL0.month", "charge_items": [{"code": "system-EBS_ESSD_PL0_cn-shanghai", "attr_value": "40"}]},
    {"id": "data", "role": "data_disk", "product": "volume", "configuration_code": "data-EBS_ESSD_PL0.month", "count_per_instance": 2, "charge_items": [{"code": "data-EBS_ESSD_PL0_cn-shanghai", "attr_value": "100"}]},
    {"id": "network", "role": "public_network", "product": "EIP", "configuration_code": "BGP_fixed_bandwidth", "charge_items": [{"code": "bandwidth_BGP_cn-shanghai", "attr_value": "2"}]}
  ]
}
```

示例数据盘表示每台两块 100 GiB；不需要数据盘时删除该组件并将 coverage 改为
not_required。比较 2/3 Mbps 时保持其他配置不变，只修改 EIP 的 attr_value，每个方案各请求
一次；不复查 ECS 列表价，也不通过每 Mbps 单价推算差额。不同地域必须核实对应计费项。
输出 `components[].role` 区分计算/系统盘/数据盘/公网，组件金额已包括该方案全部数量与期限。
将上述 JSON 保存为本次目录的 plan.json，再运行 `calculator_quote.py --plan ... --live`。
残留 `<...>` 等占位值会在联网前被拒绝。HTTP 失败输出 Action、状态码和有界脱敏正文，
包含服务端返回的业务错误/请求标识；400 不重试，429/5xx 最多重试一次。
根据正文定位配置或协议问题，不重复发送同一个已失败的无效请求。

若误用 fast_pricing 的 `--sku EIP`、`--sku bandwidth` 或 `--sku BGP_fixed_bandwidth`
（包括 `--fuzzy`），脚本在联网前报查询范围错误并提示本入口。不要替换关键词重试，
也不要把 ECS Type-1 表的 no_match 解释为 EIP 没有官网价格。

以下仅为需要校验已有浏览器响应时的备选流程；本地直连使用上面的 --live。

1. `python3 scripts/calculator_quote.py --plan <plan.json>`，将成功输出保存为请求 JSON。
2. 用浏览器工具检查当前页面确实使用上述端点及请求结构；通过当前授权会话发送该只读
   询价请求，检查 HTTP 成功后将 JSON 响应保存到本次运行目录。浏览器跨域限制或认证失效时
   使用官网界面恢复，不能导出 Cookie 或换匿名请求冒充账号价。未验证的端点不自动回退。
3. `python3 scripts/calculator_quote.py --plan <plan.json> --response <response.json>`。
   脚本不发网络请求；它核对业务成功状态、单候选、配置码、计费项、容量、数量、期限及
   总额一致性。对应请求和响应必须来自同一次询价，不能复用其他账号或旧响应。
4. 仅 `status=ok` 输出可用；记录实际查询时间、当前会话来源和 coverage。输出 scope 为
   declared_components，只证明所声明组件，不证明自动发现所有费用、库存或下单可用性。

## 金额规则

- TotalOriginalAmount 为原价，TotalDiscountAmount 为折后应付额，均保留服务端原字符串。
- 不再乘 Quantity、Times 或磁盘容量，不叠加分组总额和组件/计费项明细；EIP 阶梯价交给服务端。
- `display_*` 按 Decimal 的 ROUND_HALF_UP 保留两位；正数不足一分按一分，零保持零。
  预算判断使用原始总额，不用舍入后的展示值。
- 官网标注按小时/天结算的月/年估算分别按 30 天/月、365 天/年；本脚本未实现按量转换。
- 估算值，以实际使用出账为准。
