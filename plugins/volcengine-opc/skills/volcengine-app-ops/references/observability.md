# 指标、链路、告警和看板

先核对部署平台、运行方式、采集端准备记录与正式配置。ECS 按 [两阶段接入](ecs-observability.md)执行；实际 VKE 才使用集群/namespace/CRD。V2 沿用原技术栈和有效埋点，日志字段由 volcengine-app-prepare 上云改造步骤盘点并补注；新增采集纳入资源与费用计划，盘点样本量、保留、Trace 采样和通知开销。

| 能力 | 接入与取证 |
|---|---|
| ECS 基础监控 | 用 CM 元数据核对指标是否需主机组件，按实际实例及地域查询 CPU、内存、磁盘和网络等适用数据；指标可用性逐项验证，不用资源监控替代应用 RED。 |
| VMP 指标 | ECS 核对 workspace、接入任务、exporter 和受控 `/metrics`，按实例/标签/子网及实际目标列表约束范围；创建任务缺接口时列出待办。VKE 按实际 CRD 精确过滤 namespace/标签。用低基数维度查询本轮业务曲线。 |
| APMPlus 链路与 RED | 完整 OPC 上云的 Trace 按[必选接入](../../volcengine-app-prepare/references/observability-prepare.md#opc-上云必选接入)执行，复用已就绪且开启 `opentelemetry` 的 collector，按语言配置 SDK/探针、协议、采样与异步导出；若 ECS 上 `o11yagent_cloud` 经实例角色转发持续返回 `401 Unauthorized`，保留 `o11yagentd` 主机心跳并将应用切换为 APMPlus 内网 gRPC 直连（`apmplus-<region>.ivolces.com:4317` + 受控注入 `x-byteapm-appkey`）。按实际主机网络检查进程到 collector 的连通性。以当前实例、启动时间和本轮 trace_id 验证数据，再检查调用指标；历史同名服务不足以验收。 |
| 告警 | 按实际数据源、ECS 实例/服务或 VKE 工作负载配置阈值、持续时间、无数据行为、聚合、接收人和恢复条件；需要联动 DevOps Agent 自动值守（含私有 TOS 代码修复与受控 CP Webhook 人工确认门禁 Runbook）时按 [ECS 告警规则与告警值守](alert-watch.md)完成 schema 探测、规则创建与 Response Plan 读回。分别记录配置读回、规则求值、触发/恢复、通知送达；外部投递演练由 volcengine-app-ops 在明确授权范围执行。 |
| 看板 | 复用所选平台已有 CM/APMPlus/VMP 看板，再按需增加业务面板；VKE 才复用其预置看板。核对本轮数据源、实例/服务范围和时间窗，记录工作区、面板与查询位置。 |

用本机 schema 和工具帮助核对可用操作；查询不代替创建或投递。APMPlus RED 与 VMP 自定义指标按需求分工，避免重复摄入。采集和导出故障应保持业务行为。回填组件、配置和数据的分层证据，注明采集规则与工作区的停用、保留和费用边界。[VKE 可观测最佳实践](https://docs.volcengine.com/docs/6460/2656063) · [VMP 服务发现](https://docs.volcengine.com/docs/6460/1117851) · [APMPlus 接入](https://docs.volcengine.com/docs/6431/81123) · [告警中心](https://docs.volcengine.com/docs/86845/2538013)
