# ECS 弹性伸缩（AS）容量管理与告警值守扩容

本手册定义在 `volcengine-app-ops` 中结合 `veops-cli` 的 `as.*` 能力与官方 `ve auto_scaling` CLI，为 ECS 应用准备**支持期望实例数的弹性伸缩组（AS）**、配置**云监控高负载告警规则**以及编写**极简精准的 DevOps Agent AS 扩容值守 Runbook**，实现 **告警通知 → 高负载诊断 → AS 受控扩容与活动验收 → 演练后缩容复位** 闭环。

---

## 1. 运行时能力探测与 IAM 前置授权

### 1.1 探测 `as` 与 `devops` Schema

执行 AS 扩容或值守配置前，先确认已按官方生产 manifest 安装 `veops-cli` 技能，并核验本机运行版本实际支持的 `as.*`、`devops.*` schema：

```bash
veops-cli doctor
veops-cli schema as       # 确认具备 as.group.list / as.group.get / as.group.scale / as.activity.list
veops-cli schema devops   # 确认具备 devops.response-plan.create / get / update
```

- 4 个标准 AS 操作底层映射 `auto_scaling` / `2020-01-01`，地域沿用 `--region <region>`：
  - `as.group.list`：按名称、ID 或项目发现已有伸缩组；
  - `as.group.get`：查询单个伸缩组实时状态（保留 `Result.ScalingGroups` 数组，空数组代表无匹配而非接口失败）；
  - `as.group.scale --allow-write`：调整 `desired_instance_number`（映射 `ModifyScalingGroup.DesireInstanceNumber`），可选显式传入 `min_instance_number` / `max_instance_number`；
  - `as.activity.list`：按伸缩组与起止 UTC 时间窗查询扩容/缩容活动进度与实例级报错（`StatusCode`：`Init | Running | Success | PartialSuccess | Error | Rejected | Exception`）。
- 若本机运行版本缺少 `as` schema，如实标注 `missing_capability`，转由官方 `ve auto_scaling` CLI 或控制台处理，不编造命令。

### 1.2 Space 角色 IAM 权限核验（关键实测结论）

- 火山系统策略 `DevOpsAgentFullAccess` **不包含 `auto_scaling:*` 权限**。
- 若由 DevOps Agent 在告警值守中自动调用 `as.group.list / get / scale / activity.list`，必须先核验 Space 关联 IAM Role（默认 `default` Space 角色）的已挂策略；缺少 AS 权限时，经用户确认后补充挂载系统策略 **`AutoScalingFullAccess`**（或仅含 `auto_scaling:DescribeScalingGroups`、`auto_scaling:ModifyScalingGroup`、`auto_scaling:DescribeScalingActivities` 的最小自定义策略）：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent_name>" VE_SKILL_NAME="app-ops" \
  ve iam ListAttachedRolePolicies --RoleName "<space_role_name>"
# 经用户确认后补齐：
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent_name>" VE_SKILL_NAME="app-ops" \
  ve iam AttachRolePolicy --RoleName "<space_role_name>" --PolicyName AutoScalingFullAccess --PolicyType System
```

---

## 2. 准备支持期望实例数的 AS 伸缩组（防误删主节点设计）

若目标 ECS 尚未纳入 AS 伸缩组，按以下顺序创建，避免重复起机或缩容时误删挂载 EIP / CP 主机组的主节点：

1. **创建伸缩组时必须显式启用期望实例数**：
   - `as.group.scale` 依赖目标组支持修改 `DesireInstanceNumber`；官方文档对“创建后能否开启期望实例数”口径不一致，因此**必须在 `CreateScalingGroup` 时显式传入 `--DesireInstanceNumber`**（先以 `MinInstanceNumber=0, DesireInstanceNumber=0, MaxInstanceNumber=<max>` 创建，避免启用瞬间拉起多余机器）。
   - **缩容策略设为 `NewestInstance`**（`--InstanceTerminatePolicy NewestInstance`），确保缩容优先释放新扩出的临时节点；冷却时间按业务或演练节奏设置（如 `--DefaultCooldown 60`）。
2. **创建并启用启动配置（`CreateScalingConfiguration` → `EnableScalingConfiguration`）**：
   - 复用目标 VPC 子网、安全组、与主节点同架构镜像及实例规格（建议提供 2 个同档位规格兜底库存），使用已有或新建 KeyPair（避免密码硬编码），数据盘按需设 `DeleteWithInstance=true`。
   - 若新扩出的 ECS 需要访问私网 RDS，同步将 RDS 白名单由单机 IP 放宽至目标子网 CIDR（例如 `<subnet_cidr>`）。
3. **启用组、移入主节点并开启缩容保护**：
   - `EnableScalingGroup` → `AttachInstances --InstanceIds.1 <primary_ecs_id> --Entrusted false` → `SetInstancesProtection --InstanceIds.1 <primary_ecs_id> --ProtectedFromScaleIn true` → `ModifyScalingGroup --MinInstanceNumber 1 --DesireInstanceNumber 1`。
   - 经 `veops-cli --region <region> as.group.get` 与 `ve auto_scaling DescribeScalingInstances` 读回核对：主节点状态应为 `Protected`，组状态为 `Active`、`TotalInstanceCount=1`、`DesireInstanceNumber=1`、`SuspendedProcesses=[]`。

---

## 3. 扩容执行与异步验收契约（`as.group.scale`）

严格遵守 `veops-cli` 的 `as.*` 执行与汇报边界：

1. **查现状再提案**：先用 `as.group.get` 读取 `TotalInstanceCount`、`DesireInstanceNumber`、`MinInstanceNumber`、`MaxInstanceNumber`、`LifecycleState` 与 `SuspendedProcesses`，并用近期 `as.activity.list` 排除进行中的冲突活动。
2. **不擅自调整上下限**：未获明确授权时只传 `scaling_group_id` 与 `desired_instance_number`（落在既有 `[Min, Max]` 内），禁止自动提高上限或修改下限；仅提高 `max_instance_number` 不会主动扩容。
3. **接口受理 ≠ 扩容就绪**：`as.group.scale --allow-write` 返回 `Result.ScalingGroupId` 仅代表接口受理，必须异步回读验证：
   - 回读 `as.group.get` 对比 `DesireInstanceNumber` 与 `TotalInstanceCount`（注意停用中实例不计入期望数，不能仅凭二者相等判定全部就绪）；
   - 按执行起止 UTC 时间窗（如 `2026-12-04T12:00Z`）调用 `as.activity.list`，核对 `StatusCode`、`ActualAdjustInstanceNumber`、`ResultMsg` 及 `RelatedInstances[].Message`（不把时间窗内历史活动直接当成本次结果）；
   - 结合业务健康检查（如负载均衡后端健康或实例 `/healthz` / `/readyz`）判断服务就绪；遇到 `PartialSuccess` / `Error` / `Rejected` / `Exception` 时完整保留实例级报错原因。

```bash
# 1. 查询组容量与状态
veops-cli --region "<region>" as.group.get \
  --input '{"scaling_group_id":"<asg_id>"}'

# 2. 获授权后调整期望实例数（不改上下限）
VEOPS_READ_ONLY=false veops-cli --region "<region>" as.group.scale --allow-write \
  --input '{"scaling_group_id":"<asg_id>","desired_instance_number":2}'

# 3. 按执行时间窗核对活动日志与实例级状态
veops-cli --region "<region>" as.activity.list \
  --input '{"scaling_group_id":"<asg_id>","start_time":"<start_utc>","end_time":"<end_utc>","page_number":1,"page_size":10}'
```

---

## 4. 云监控高负载告警与极简 AS 值守 Runbook

### 4.1 云监控 ECS CPU 告警规则关键约定（`MonitorType=cloudmonitor`）

按官方生产 manifest 安装的 `alertcenter` 技能完成 `cm.alert.rule.layout`、`cm.metric.docs-list`（确认 `TypeAlertEnable == true`）、`cm.alert.comparator.list` 与 `alert.notification-policy.list` 发现后再二次确认创建：

- `Namespace="VCM_ECS"`、`SubNamespace="Instance"`、`MetricName="CpuTotal"`（或带外 `Instance_CpuBusy`），原生单位与请求编码均为 `Percent`，80% 阈值直接填写字符串 `"80"`（不写 `"0.8"` 或 `"80%"`）。
- 固定监控主节点时采用 `RuleType="static"`、`DetectType="static"`，只填 `OriginalDimensions={"ResourceID":["<primary_ecs_id>"]}`，**禁止手填展开数组 `Dimensions`**。
- 推荐快速检测组合：`CheckInterval=1`（分钟）、`Period="60"`、`EvaluationWindow=1`、`EvaluationCount=2`、`EvaluationInterval=2`（连续 2 分钟）、单等级 `critical`（避免多等级重复触发）、`SilenceTime=5`（官方最小档位）、`NotifyMode="resource"`、`RecoveryNotify.Enable=true`、`NoData.Enable=false`。
- 创建后用 `alert.rule.list` 按返回全局 ID（`cm-<raw_id>-00`）读回，控制台详情链接使用原生 `Rules.CloudMonitor.Id`：
  `https://console.volcengine.com/observe/cloud-monitor/alert/strategy/detail?id=<raw_id>`

### 4.2 极简精准 4 步 AS 值守 Runbook 模板（`devops.response-plan.create`）

> 绑定 `match_rule.source="cloudmonitor"` 时，`rule_refs` 仅填 `[{"rule_id":"<cm_global_rule_id>"}]`（不填 `region`）。通知目标在单人 OPC 场景下**默认推荐飞书单聊（免拉群）**：通过 `devops.lark-bot.user.list` 按邮箱/姓名获取 `union_id`，配置 `notification.targets: [{"type":"user","id":"<union_id>"}]`（多人协作可切换 `type="chat"` + `chat_id`），实测单聊可正常推送高负载诊断与 `as.group.scale` 交互确认卡片。遵循 [ECS 告警规则与告警值守](alert-watch.md) 的 Runbook 极简原则：**不提及旁路飞书卡片机制，不堆叠繁琐显式审批约束**（关键写操作前由 DevOps Agent 平台自然发起确认）。

```text
目标：地域 <region> ECS 实例 <primary_ecs_id>（服务 <service_name>），所属弹性伸缩组 <asg_name>（ID：<asg_id>）。

1. 诊断取证：查询告警前后 <region> 云监控 VCM_ECS/Instance 的 CpuTotal 与 MemoryUsedUtilization 指标，结合 APMPlus（workspace=<workspace>, service=<service_name>）确认属于高负载而非代码异常。
2. 盘点容量：调用 veops-cli --region <region> as.group.get 查询 <asg_id> 的当前实例数、期望数、上下限（<min>–<max>）及状态，并检查近期 as.activity.list 排除冲突活动。
3. 触发扩容：将期望实例数调大（建议由当前值扩至 <target_min> 或 <target_max> 台，不超过既有上限，不修改上下限），执行 veops-cli --region <region> as.group.scale --allow-write。
4. 验收回报：接口受理后回读 as.group.get，并按执行时间窗查询 as.activity.list 确认 StatusCode、实际调整数及新增实例 ID，如实汇报扩容结果（若失败/部分成功保留实例报错信息）。
```

---

## 5. 演练后缩容复位

高负载演练或压测完成后，停止压测进程并执行缩容复位：

```bash
VEOPS_READ_ONLY=false veops-cli --region "<region>" as.group.scale --allow-write \
  --input '{"scaling_group_id":"<asg_id>","desired_instance_number":1}'
```

通过 `as.group.get`、`as.activity.list` 与 `ve auto_scaling DescribeScalingInstances` 确认：
- 仅移除新扩出的 `AutoCreated` 临时实例（`SCALE_IN` `StatusCode=Success`）；
- 开启缩容保护的主节点 `<primary_ecs_id>` 保持 `Protected` 且业务健康接口持续 `200`。
