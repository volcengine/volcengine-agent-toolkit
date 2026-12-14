# 事件排查与恢复

1. 以环境、组件、异常起止时间及最近发布确定影响面。优先按 [veops-cli 安装与技能说明](veops-cli.md)执行只读取证（先运行 `veops-cli schema <product>` 核对字段），并按场景加载官方生产 manifest 已安装的 `veops-cli`、`devops-agent`、`alertcenter`（告警未通知排查与规则核验）、`vmp`（慢查询/写入归因/看板分析）或 `integration-center`（探针与接入检查）技能。需要配置或核验 DevOps Agent 自动值守任务（代码修复 + CP Webhook 发布/门禁，或高负载 AS 扩容）时分别加载 [ECS 告警规则与告警值守](alert-watch.md) 与 [ECS 弹性伸缩与扩容值守](as-scaling.md)。给 DevOps Agent 的证据仅含必要资源 ID、聚合指标和脱敏样本，记录任务 ID。
2. ECS 伸缩组环境先读取正式绑定的 `scalingGroupId` 并查询当前成员、容量和伸缩活动；已授权的组内期望数调整按 [组内扩容](ecs-scaling.md)执行，通过 DevOps Agent 值守触发的 `as.group.scale` 自动扩容与活动验收按 [ECS 弹性伸缩与扩容值守](as-scaling.md)执行；新增规格、网络或容量上限变更交 infra。
3. 按版本、入口及后端切分错误。将 `request_id` / `trace_id` 对齐入口日志、TLS、VMP、APMPlus 和 CM。ECS 读取实际实例、systemd unit 状态、进程退出、资源限制、collector/LogCollector 状态；实际 VKE 再取 Pod/rollout/事件。TLS 无数据检查 ECS 机器组、源、规则、索引和时间窗，VKE 检查 namespace/标签。比较失败和成功路径，区分业务、组件、配置和数据证据。
4. `diagnose` 输出影响、假设、证据与缺口后结束。`recover` 先保留当前制品、配置、流量和数据状态，核对目标版本及迁移兼容性。写操作先记录具体请求、影响和回退，沿用覆盖该动作的有效授权，新增范围再确认。版本回退按 volcengine-app-deploy 的实际平台路径，不能对 ECS 执行 VKE rollout。恢复后从原入口复验，在约定窗口观察失败率、延迟及告警；记录残余影响、配置归属、清理时间和项目运行目录内实际拓扑。
