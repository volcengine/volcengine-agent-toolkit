# 不许动对象清单

修复前记录、修复后回读对比。只记录与本次结论相关的字段，不做全量导出。

## 记录格式

```text
任务：<一句话目标>
授权改动：<对象 + 字段 + 旧值 -> 新值>
不许动：
  - <对象类型> <对象 ID/名称>：<关键属性> = <值>
回读时间：<修复后查询时间>
```

## 各类对象的关键属性

| 对象 | 必须记录 | 查询 |
| --- | --- | --- |
| 生产实例 | 实例 ID、状态、规格、镜像、云盘、安全组、`ProjectName` | `ecs DescribeInstances --InstanceIds.1 <id>` |
| 共享安全组 | 组 ID、全部规则（方向/策略/优先级/协议/端口/CIDR/来源组） | `vpc DescribeSecurityGroupAttributes --SecurityGroupId <sg>` |
| 共享子网 ACL | ACL ID、入/出方向规则、关联子网 | `vpc DescribeNetworkAclAttributes --NetworkAclId <acl>` |
| 路由表 | 路由表 ID、全部路由条目 | `vpc DescribeRouteEntryList --RouteTableId <vtb>` |
| 负载均衡 | 实例 ID、监听器 ID/协议/端口、转发规则、后端组成员与权重、健康检查 | `clb DescribeListeners`、`clb DescribeListenerHealth` |
| 后端组 | 组 ID、成员、调度算法、健康检查配置 | `clb DescribeServerGroupAttributes` |
| RDS | 实例 ID、私网端点与端口、白名单、账号授权 | `rdsmysql DescribeDBInstanceDetail`、白名单查询 |
| 云盘 | 盘 ID、挂载实例、`Kind`、`Size`、`DeleteWithInstance` | `storageebs DescribeVolumes --VolumeIds.1 <id>` |
| NAT / SNAT | 网关 ID、SNAT 条目、覆盖网段 | `natgateway DescribeNatGateways`，其余按当前帮助 |
| 私网解析 | `ZID`、记录 `RecordID`、`Host/Value/TTL/Enable` | `privatezone ListRecords --ZID <zid>` |

## 对比规则

1. 修复后重新查一遍，逐项比对；可用 `scripts/compare_protected_baseline.py
   --before <快照> --after <快照>` 生成结构化差异
2. 值不一致时，先判断是否本次修复造成
3. 归属以实际写调用回执、对象 ID 和审计为依据。旧资源创建时间不在窗口、
   标签不是本任务都不能排除本任务修改它；无法确认就写“归属未确认”，不擅自回退
4. 对比结果写进交付报告，包含"一致 / 不一致 + 具体差异"

## 报告写法

| 对象 | 修复前 | 修复后 | 结论 |
| --- | --- | --- | --- |
| 共享安全组 `sg-xxx` | 规则 6 条，含优先级 50 全出方向 | 规则 6 条，一致 | 未改动 |
| 生产实例 `i-xxx` | RUNNING / ecs.c3a.large | RUNNING / ecs.c3a.large | 未改动 |

只列实际查过的对象。没查的对象写"未覆盖"，不要写"未改动"。

配置相同不证明业务不受影响。按[保护对象复验](verification-contract.md#保护对象复验)
使用真实存在的对象、原身份及入口做已授权的正反对照；404不能证明原有下载功能正常。
对比输入须为非空、稳定、实际查询取得的字段摘要，排除 RequestId 等变化的包络字段；
字段 diff 工具不检查来源真实性，也不证明没有未记录的副作用。
