# ECS 伸缩组 Terraform 编排

组/配置/激活/启用继续按下述 Terraform 路径；仅实例运行角色/权限和绑定交给 [角色脚本](scaling-role-script.md)。脚本接收实际 scaling_group_id，只查询 AS 并绑定 ECS，后续用 --reconcile/--watch 补绑，不创建或修改 AS。

## 关键约束

- 组、实例配置、激活、启用与 MySQL、网络等依赖写入同一 Terraform 根模块。
- ECS/EIP 由组派生，不独立声明或用 CLI 补建；新建默认最小/期望/最大 0/1/10，无伸缩策略。
- 运维调整后的容量在资源重放时保留，不重置为初始值。
- MySQL 与 AS 分支按实际网络/权限依赖并行；数据库端点在 CP 应用启动配置中注入，不让伸缩模板等待 MySQL。

## 1. 创建资源

具体规格与费用确认后按官方 provider 字段执行同一次 init/apply，复用 `.runtime/cache/providers` 插件缓存。组配置、激活和启用在模板中表达；仅创建停用组不能交付期望实例。

## 2. 使用实际成员

使用必要 outputs，缺具体实例时查询当前成员，继续 CP 关联和采集准备；不新增固定绑定文件或后置检查。

## 3. 恢复容量

日常调整使用[已有组运维](../../volcengine-app-ops/references/ecs-scaling.md)。未知结果先查原组和活动，保留持久数据与共享资源。
