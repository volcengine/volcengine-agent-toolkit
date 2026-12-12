# MySQL 与 SQL Server 匿名询价

仅在询问这两种 RDS 的价格或 ECS 方案包含数据库预算时读取。
产品键为 `RDS for MySQL` 和 `RDS_for_SQL_Server`。不要把数据库查询当作 ECS 表查询。

## 收敛口径

复用已知地域、数据库版本、规格、实例形态、存储类型/容量、只读节点、数量和期限。
MySQL 区分主备/单节点/多节点与本地盘/云盘；SQL Server 区分标准/企业/Web、
基础/高可用/集群和只读实例。缺少影响价格的关键选择时先澄清，不按最低价替用户选。
版本、形态与 SKU 兼容性仍须独立核验；模板含某编码不保证该组合可购买。

## 批量价格表

每产品一个任务缓存，冷启动一次导航加一次 GetTable，900 秒内本地过滤所有候选。
`--charge-item` 必须是包含地域的完整计费项编码，可重复传入；`--configuration` 消除
同计费项对应多配置的歧义。没有编码时先以窄 `--search` 发现，不能把搜索结果直接当选型。

```bash
python3 scripts/rds_pricing.py --product 'RDS for MySQL' --region "${region:?}" \
  --period monthly --times 12 --charge-item "${charge1:?}" --charge-item "${charge2:?}" \
  --cache-file "${run_dir}/mysql-pricing.json"
```

SQL Server 使用 `--product RDS_for_SQL_Server` 和独立缓存。按量单价用
`--period hourly --times 1`；包月使用真实月数。无该期限不推算相邻期限。
返回 `results[].status/matches`，只消费独立 ok 项；多配置或同键价格冲突为 ambiguous，
不自动选最低价。跨表完全相同的存储行去重，不能重复计费。

配置码通常对应规格组，精确价格必须同时匹配 ConfigurationCode、ChargeItemCode、
地域、Period 和 Times。`Price` 可能已经包含公开期限优惠，原价使用 `original_amount`，
匿名应付使用 `discount_amount`；它们已覆盖 Times，不再乘期限。AttrValue/UsedAmount
只表示此行计价基数，不是整台数据库总价。无单位依据时不自行把行价乘容量。

## 计算器编码与包月报价

价格表可能没有计算器的某些存储编码；缺项时只查当前 Type-2 模板，不改拼 SKU：

```bash
python3 scripts/rds_catalog.py --product 'RDS for MySQL' --region "${region:?}" \
  --period monthly --search localssd --cache-file "${run_dir}/mysql-pricing.json"
```

返回精确配置/计费项对、Unit 和 ChargeItemRange，`quote_scope=metadata_only`，
没有价格或可售承诺。模板使用同缓存前缀加 `.calculator`，与价格表及另一产品隔离。
两个脚本均可用 `--refresh-cache` 刷新各自缓存；查询结果不缓存。

已确认的包月节点与基础存储使用以下 plan，每候选独立询价：

```json
{
  "product": "RDS for MySQL", "region": "cn-beijing", "months": 3, "quantity": 2,
  "coverage": {"compute": "included", "storage": "included", "readonly": "not_required", "backup": "not_required", "proxy": "not_required", "storage_performance": "not_required"},
  "components": [
    {"id": "nodes", "role": "compute", "product": "RDS for MySQL", "configuration_code": "<template-node-config>", "count_per_instance": 2, "charge_items": [{"code": "<template-node-charge>", "attr_value": "1"}]},
    {"id": "storage", "role": "storage", "product": "RDS for MySQL", "configuration_code": "<template-storage-config>", "count_per_instance": 1, "charge_items": [{"code": "<template-storage-charge>", "attr_value": "100"}]}
  ]
}
```

示例仅解释字段，不是默认购买方案；替换所有编码，并按真实部署确认计费单位数量。
`quantity` 是购买实例数；每个组件显式填写 `count_per_instance`，请求 Quantity 为二者乘积。
MySQL 主备分别计节点，若规格相同可合并为 2；存储按其计费口径填写次数，不能自动乘副本数。
SQL Server 高可用规格已有对应配置计价，不能因底层有主备就再乘 2。
只读节点使用 readonly，相关存储另列 storage。节点 AttrValue=1，存储传真实 GiB。
脚本核对当前模板的产品/配置/计费项/地域/单位及容量范围步长，不负责推断拓扑。

2026-10-19 核对官网 MySQL 计算器：单节点限定通用规格和云盘；比较单节点与主备时
保持相同规格类型和盘类型。北京通用 2C8G + PL0 的存储公式为节点数 × 每节点容量：
单节点 100 GiB 用 storage `count_per_instance=1`，主备各 100 GiB 用 2，
两者 `attr_value=100`，业务可用容量仍为 100 GiB。不能把上面字段示例中的 1
直接当作主备 PL0 的存储数量，也不能把该公式推广到未核实的其他产品或存储类型。
依据为 https://www.volcengine.com/pricing?product=RDS+for+MySQL&tab=2 的 Type-2 模板
Dependencies 与存储项 CalcMethod。rds_catalog 输出是精简元数据，不包含完整联动公式；
不同形态/盘型须另核当前模板或官网界面，不能只凭编码存在判断组合兼容。

```bash
python3 scripts/calculator_quote.py --plan "${run_dir}/rds-plan.json" \
  --cache-file "${run_dir}/mysql-pricing.json" --live
```

节点与存储必须 included。backup、proxy、storage_performance 只有确实无此付费需求时
才标 not_required；需要这些费用或按量整单时使用当前官网界面/已核实正式询价，
本脚本不能把缺项当零价。此路径仅报价已声明的包月组件，不覆盖存储包或跨地域组合。
服务端总额已含数量、容量和期限，不重复乘算；沿用整单业务状态、响应匹配和金额校验。
`account_discount_verified=false`，公开优惠不能冒充账号折扣；报价不证明库存、配额或下单成功。
需要账号报价且正式编码已确认时，使用正文 billing 流程，不把网页配置码直接视作正式编码。
估算值，以实际使用出账为准。
