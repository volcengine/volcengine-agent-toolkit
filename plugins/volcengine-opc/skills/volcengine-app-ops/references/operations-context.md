# 运维上下文保存与交接

完整 OPC 应用交付沿用项目运行目录，在固定位置 `.runtime/ops/service-context.json` 保存本服务的实际资源、机器人、源码与制品引用。各阶段更新同一文件中的所属字段，保留其他阶段已经记录的信息。仅保存现有创建、查询和发布结果，缺项列入 `pending`；独立资源、只读及本地任务沿原交付范围处理。

已完成交付的既有项目尚未生成该文件时，从现有资源绑定、发布记录、验收报告与会话交接恢复项目及项目运行目录，按下表补建同一路径的上下文文件。仅对本次运维请求缺少的信息补充必要只读查询，`delivery` 字段依据实际验收和报告交付记录回填。复用已经完成的开发、部署和验收结果，补齐输入后继续本次运维请求。

## 保存位置与内容

| 字段 | 保存内容 | 更新时机 |
|---|---|---|
| `application` | `name`、`project_root`、`version`、`public_entry`、`health_endpoint`、`ready_endpoint`、`normal_endpoint` | 发布交接时 |
| `deployment` | `account_id`、`region`、`platform`、`primary_instance_id`、`instances`（ECS/EIP）、`runtime`、`execution_ref` | 资源就绪后；发布或实例变化时更新 |
| `notifications` | `space_id`、`bot.name`/`bot.app_id`、`target.type`/`target.id`（user/union_id 或 chat/chat_id）、`policy_id`、`webhook_id`、`webhook_ref` | 资源就绪后的 volcengine-app-ops 读取；应用通知配置后回填 |
| `tos` | `bucket`、`region`、`source`（key/acl/url）、`deployed_artifact`（key/format/version）、`releases_prefix`、`rollback_artifact` | volcengine-app-deploy 上传及发布后 |
| `cp` | `workspace_id`、`app_id`、`host_group_id`、`release_pipeline_id`、`release_run_id`、`release_webhook_ref`；已有 `recovery_pipeline_id`、`recovery_pipeline_name`、`recovery_webhook_ref` | 发布后；自愈配置已有时记录 |
| `observability` | `workspace`、`service_name`、`error_rule_id`、`cpu_rule_id`、`error_plan_id`、`cpu_plan_id` | volcengine-app-ops 配置后 |
| `scaling` | `group_id`、`group_name`、`configuration_id`、`desired`、`min`、`max` | 从环境绑定读取；容量变化后更新 |
| `delivery` | `report_path`、`report_presented`、`completed_at` | volcengine-app-verify 完成验收并交付报告后 |
| `pending` | 所缺信息或需要用户手动完成的事项 | 随前述记录更新 |

JSON 使用上述字段分组，尚未取得的值保存为 `null`；ID 按产品返回值保存为字符串。制品已有摘要直接保留，不新增摘要或版本校验。上下文文件的绝对路径留在会话交接记录中；后续请求复用同一项目运行目录，从该文件恢复本服务信息。

## 机器人与 Webhook

资源就绪进入 volcengine-app-ops 后，用现有 `devops.lark-bot.list` 读取当前 Space 已绑定的机器人；接收人或群沿已有通知配置及相应只读查询保存。读取信息复用当前绑定，实际换绑按官方生产 manifest 安装的 `devops-agent` 技能中 `devops-lark-bot-binding/SKILL.md` 执行。

用户尚未创建或绑定机器人时，提示：“请在[火山控制台](https://console.volcengine.com/)的 DevOps Agent 飞书机器人设置中手动创建并完成绑定，完成后告知机器人名称或 ID。”将所需操作记入 `pending`，继续应用交付；用户完成后只读刷新记录。查询失败时保存查询错误，按实际结果判断绑定状态。

告警回调使用 `alert.webhook.list` 查询当前服务已经选用的对象。需要新建回调时提供[创建回调入口](https://console.volcengine.com/observe/alert/notify/webhook/create)，由用户手动操作。DevOps Agent 应用机器人、告警回调和 CP 入站触发器分别记录：机器人 app_id 用于身份绑定，告警 Webhook 用于通知，CP Webhook 用于流水线触发。单聊机器人没有 HTTP 回调时，通知 Webhook 标明“不适用”，沿用真实单聊接收目标。

Webhook 地址由工具从已有配置获取，保存到 `.runtime/ops/private/webhooks.json`，目录权限 `0700`、文件权限 `0600`；普通上下文只保存如 `notifications.webhook_ref`、`cp.recovery_webhook_ref` 的文件路径与字段名。只读接口返回脱敏地址时保留已有受控配置文件引用，或请用户在本地文件补齐地址后刷新引用。后续执行进程按引用读取并注入，输出只显示名称、ID 和受控引用。原始地址、Token 和机器人 app_secret 保留在受控配置中，沿既有凭据规范处理。

## 可复用输入

后续运维从上述记录取得 `<region>`、`<ecs_instance_id>`、`<public_entry>`、`<app>`、`<service_name>`、`<workspace>`、`<space_id>`、`<union_id>`/`<chat_id>`、`<bucket>`、`<releases_prefix>`、当前包版本与路径，以及 `<asg_id>`/`<asg_name>`/`<min>`/`<max>`。所用桶与对象以各自真实地域为准。

`cp.release_pipeline_id` 保存首发流水线；`cp.recovery_pipeline_id`、`cp.recovery_pipeline_name` 和 `cp.recovery_webhook_ref` 仅保存已有且实际支持自愈发布的流水线。正常交付保存已有能力及缺项，按后续请求范围补齐相应运维能力。
