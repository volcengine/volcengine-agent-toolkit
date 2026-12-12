# ECS 伸缩组运维扩容

供 volcengine-app-ops 的 `scale` 模式及已授权容量恢复使用。读取 [volcengine-infra-deploy 的环境绑定](../../volcengine-infra-deploy/references/ecs-autoscaling.md#环境绑定与交接)，按稳定的 `scalingGroupId` 调整已有组期望数，不新建 ECS/EIP 或伸缩策略。初始 1、最小 0、最大 10 是新建默认值；运维以当前组和本次请求为准。

## 目标与范围

从交接指定的实际文件/版本读取 region、账号、computeManager、scalingGroupId、scalingConfigurationId、上下限、当前成员/EIP、执行器、应用制品/配置和观测目的地。缺组 ID 时先回查原创建记录，不能按名称模糊选择或新建组替代；存量独立 ECS/VKE 沿原管理方式。

用原生 ve DescribeScalingGroups/DescribeScalingInstances/DescribeScalingActivities 核对当前容量、配置、成员和活动。先记录本次请求的期望数、增量费用、影响与回退范围，沿用覆盖该动作的有效授权；新增范围按原授权节点处理。未授权的告警或容量建议仅交付建议，不自动扩容。超过实际组上限、修改规格/网络/持久化或架构时交 infra 规划对应变更。

## 扩容与成员交接

1. 记录当前容量和清单版本，通过宿主 volcengine-cli 核对 ModifyScalingGroup 的实际帮助；沿用已确定身份/地域及 CLI 安全策略。仅调整本次授权的期望数，组启用及配置沿现有状态。

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=codex VE_SKILL_NAME=app-ops \
ve autoscaling ModifyScalingGroup \
  --ScalingGroupId "$SCALING_GROUP_ID" --DesireInstanceNumber "$REQUESTED_INSTANCE_NUMBER"
```

2. 保存请求 ID；查询活动和成员，以有界 deadline 等待目标容量及新增实例 InService / RUNNING，逐实例读回身份和 Agent/执行器；公网负载另核对 EIP Attached 与绑定，内网负载沿实际入口/出网方案。响应成功不等于扩容完成；超时先查同一组和活动，不重复提交不同容量或独立补建实例。
3. 比较新旧成员，以实际新增集合准备采集端，再交 volcengine-app-deploy 按已确定制品/配置发布，随后 configure-app 更新日志机器组、指标目标、告警/看板范围并验收本轮数据，交 volcengine-app-verify 复验公网入口。未变节点沿用有效结果，不重复安装。
4. CP 主机组按 [真实成员接口](../../volcengine-app-deploy/references/cp-host-groups.md)核对增量关联及流水线目标；伸缩组 ID 与 CP 主机组 ID 分别保存。未验证或不支持关联时记具体部署阻塞，不把资源容量完成写成新增应用可接流量。
5. 更新同一环境绑定的实际期望数、当前成员/EIP、清单版本、活动 ID、执行时间、部署/观测结果及待办。资源管理再次执行时保留当前容量，不重置为新建默认 1。将新清单/入口及最后变更时间交后续验收与恢复。

## 缩容与恢复

只有本次请求或恢复授权覆盖缩容时执行。先核对业务排空、状态/持久化和数据恢复要求，再通过组调整期望数；期望为 0 会停止全部组内应用。release 模式及 EIP/磁盘保留参数按资源计划执行，不默认删除共享或保留的数据资源。

缩容后读回退出成员、ECS/EIP 释放和相应磁盘状态，更新本应用部署/采集目标；恢复容量仍使用同一组 ID。新实例和 EIP 地址可能变化，重新解析实际成员与公网入口，不沿用旧实例、SSH 或观测映射。恢复结果分列资源容量、应用部署、业务和观测数据。
