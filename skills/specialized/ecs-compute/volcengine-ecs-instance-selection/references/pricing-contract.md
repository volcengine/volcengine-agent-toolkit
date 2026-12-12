# 询价契约

仅在实际询价或制定询价执行计划时读取；只选规格族不加载。

## 执行准备

以 Skill 目录为基准执行 scripts；生成任务唯一 run_id 和实际宿主 caller_name，复用已确认的账号/profile。

```bash
run_dir="/tmp/rec_${run_id:?}"
mkdir -m 700 "${run_dir}"
export VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="${caller_name:?}"
export VE_SKILL_NAME=volcengine-ecs-instance-selection
```

所有 ve 调用含 help/version/重试继承上述标识，不因失败切换身份；临时文件只放本次私有目录。
消费脚本标准 JSON，不预读源码、不另写解析器。检查退出码、业务状态与字段，partial 仅消费独立成功项。
瞬态故障最多重试一次（含脚本内部重试），认证/参数错误先纠正，缺价保留未知。

## 选择入口与处理结果

先按费用范围选入口，不能先查分项表再发现需要整单：

| 费用范围 | 入口 |
| --- | --- |
| 包月 ECS 方案预算、实例加盘/公网、对齐官网总额 | 直接 `calculator_quote.py --plan <ecs-plan.json> --live` |
| 明确只比 ECS 计算规格列表价或磁盘每 GiB 单价 | `fast_pricing.py`，仅查询 ECS Type-1 表内配置码 |
| RDS、账号正式询价、未支持的按量整单 | 使用下文对应路径，不套用 ECS 包月计划 |

整单先读 [整单报价流程](calculator-quote.md)。每候选一份计划，把计算 `ECS`、
系统盘/数据盘 `volume`、公网带宽 `EIP` 同放 `components`，一次 CalculateV2 返回各项
与总额，不再先查 fast_pricing 或把组件拆成独立网络请求。`coverage` 明确所需项；
盘传实际 GiB，EIP 传实际 Mbps，服务端处理容量和阶梯价，不本地线性推算带宽。
配置码与计费项复用本次已核验证据，只补缺失项，不从 SKU 或地域拼码。
按 `components[].role` 分列计算、系统盘、数据盘和公网费用；总额已经含数量/期限/容量，
原样保留，`display_*` 仅展示，预算比较用原始金额。
匿名整单 `account_discount_verified=false`，不能冒充登录账号折后价；缺项/业务错误
停止完整总价输出。已有同次响应用 `--response` 校验；付费镜像、额外盘性能及按量整单
走官网实际界面，不猜请求结构、不导出 Cookie。

`--sku` 匹配 `ConfigurationCode`，不是商品名或关键词；禁止用 EIP、bandwidth、
BGP_fixed_bandwidth 或 bandwidth_BGP_* 在 ECS 表中试探（含 `--fuzzy`）。
误用时直接切到整单入口，不能换关键词重试。合法查询的 `no_match` 仅表示当前 ECS 表和
过滤条件无匹配，不表示官网没有该产品价格。

仅分项列表价比较走以下命令，同口径候选批量传入并复用一个任务缓存：

```bash
cache_file="${run_dir}/ecs-pricing-table.json"
python3 scripts/fast_pricing.py --region "${region:?}" \
  --sku "${id1:?}.month" --sku "${id2:?}.month" --period monthly --cache-file "${cache_file}"
```

- 已知购买期限时传 `--times <月数>`，只取精确期限，无匹配不插值或乘算其他期限；
  不传仅用于发现所有期限，不能直接当指定期限报价。
- 包月用 `.month` + `monthly`；按量用裸 SKU + `hourly`，不以月价除小时数。
- 冷缓存仅一次 `GetNavigationV2` → 一次 `GetTable`，全部候选从同表过滤；TTL 默认 900 秒。
  过期/损坏/产品不符/显式刷新回源，不用旧表兜底、不缓存 CalculateV2。
- 精确匹配配置码与地域后缀；`--fuzzy` 只用于发现，多配置歧义不擅选最低价。
  单 SKU 输出顶层 `status/matches`；多 SKU 读取 `results[].status/matches`，`partial` 仅消费
  独立 `ok` 项；无匹配、字段异常或失败不猜相邻价格。
- 包月 `Price` 已包含对应 `Times` 的完整期限，不再乘月份；匿名表不是账号折扣、库存、
  数量或完整整单证据。

磁盘包月配置码使用当前模板确认的 `.month` 编码，例如
`system-EBS_ESSD_PL0.month`、`EBS_ESSD_FlexPL.month`。同一调用可批量查两种盘，复用缓存：

```bash
python3 scripts/fast_pricing.py --region "${region:?}" --sku system-EBS_ESSD_PL0.month \
  --sku EBS_ESSD_FlexPL.month --period monthly --attr-value 1 --cache-file "${cache_file}"
```

`AttrValue` 固定为 1，不传实际容量。仅 `price_basis=per_gib_for_period` 时按
`Decimal(Price) × 容量 GiB × 每台盘数 × 实例数` 算盘费，不能重复乘期限。

MySQL/SQL Server 匿名价格或配套数据库预算，按需读取 [RDS 询价](rds-pricing.md)：
`rds_pricing.py` 批量精确匹配配置与计费项，分产品缓存；价格表缺项时用 `rds_catalog.py`
查当前计算器模板，已确定的包月节点/存储用 `calculator_quote.py --live`。
公开期限优惠不等于账号优惠，主备节点与存储的数量分别确认，不能套用 ECS 的 SKU 规则。

需要正式账号询价、其他 RDS 产品或共享带宽时使用 billing；正式编码、计费项、
付费方式、数量、Count、UseDuration 已确认后，将请求写入 `billing-request.json`
（以下占位必须替换为已核实值；用户明确选择正式询价时直接保留此路径）：

```json
{"confirmed":true,"payment_method":"subscription","items":[
  {"id":"rds-a","product":"RDS for MySQL","configuration_code":"<confirmed-code>","charge_item_code":"<confirmed-charge-item>","quantity":1,"count":"1","use_duration":1}
]}
```

```bash
python3 scripts/billing_quote.py --request "${run_dir}/billing-request.json" --caller-name "${caller_name:?}"
```

按量 `payment_method=pay_as_you_go`；`confirmed=true` 表示询价信息已确认，不是创建授权。
Product 支持 RDS for MySQL、RDS for PostgreSQL、RDS_for_SQL_Server、veDB for MySQL、EIP、
BandwidthPackage；公网先区分后两者与 ECS 自带公网。每 Product 预付费最多 20、后付费最多
50 个配置，超限拆请求。读取各项 `status`，仅用成功项的 `currency`、
`total_original_amount`、`total_discount_amount` 原样报告原价/折后价（不是减免额）；
按 Product 分组并发、透传服务端总额，不手加 Price 或合计互斥方案。
缺合法编码、业务错误或金额掩码停止对应询价，不扫描匿名子表或拼编码。

所有费用统一地域、数量、期限、币种和折扣条件，分列计算、盘、公网/IP；缺项只列小计，
不保证完整预算达标。注明来源、时间、范围、未计项及“估算值，以实际使用出账为准”。
