---
name: volcengine-cp-api
description: 排查 CP 发布脚本错误、pending、配置、运行关联和任务日志。仅问题场景使用 ve CLI；正常创建、更新、发布和触发使用 volcengine-app-deploy 的 cp_release.py。
---

# CP 问题排查

正常发布、创建、更新及触发直接交 [volcengine-app-deploy 的 cp_release.py](../volcengine-app-deploy/references/cp-release-script.md)。本入口仅处理明确的脚本错误、pending、对象归属或运行关联问题，查询失败步骤所需配置、状态和日志，修复入参或原脚本后沿同一目录恢复。运行中或等待超时先调用原脚本 `--check-only`，不改为逐条 CLI 等待。

## 调用约束

- 使用已授权 `ve` profile，显式指定实际地域、CP 接入点、方法与版本。北京实测接入点为 `cp.cn-beijing.volcengineapi.com`，版本 `2023-05-01`、方法 POST；其他地域按[官方服务地址](https://docs.volcengine.com/docs/6461/1802289)核实。
- 设置 `VE_CALLER_TYPE=ai_agent`、实际 `VE_CALLER_NAME` 和 `VE_SKILL_NAME=volcengine-cp-api`。Inner 接口加 `--force`，只绕过本地元数据检查，仍使用官方鉴权。
- [Inner 契约](references/inner-api.md)的请求结构仅供修复原脚本和配置；不把 JSON 样例改为 Agent 手工创建或更新命令。[查询手册](references/queries.md)仅供问题排查。
- 应用参数错误时读取[应用契约](../volcengine-app-deploy/references/cp-host-deploy.md)。`CreateManagedApp` 自动首发；恢复/回退沿明确授权及原应用配置处理，不扩大为新的正常发布路线。
- 已接受或结果未知的 Webhook 只查同次运行，不追加 `RunPipeline`、POST Webhook 或重新创建对象。
- prompt 要求资源重新部署、全部重建或不复用资源，也保留 CP 制品实例/仓库复用，保持 `reuse_artifacts=true`，已有可用实例时不配置 `artifact_instance_create`；工作区、主机组、应用与流水线按新任务创建，同任务恢复使用原 ID。Basic 制品基础实例每账号仅一个。
- 原始 Spec、应用配置、任务日志和 Webhook URL 仅在私有目录处理；只展示非秘密 ID、状态、版本、RequestId 和脱敏错误。分页查询不能以第一页未命中判定对象不存在。
- `ListApps`、`GetManagedEnvInstance`、`GetManagedAppConfig` 属于另行核验的 `2021-03-03` POST 接口，需 `--force`；没有本环境准确契约时不猜字段或套用 `2023-05-01`。
