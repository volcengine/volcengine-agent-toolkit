# ECS 告警规则与 DevOps Agent 告警值守

本手册定义在 `volcengine-app-ops` 中通过 `veops-cli` 为 ECS 应用配置**告警规则（`alert.rule.create`）**与 **DevOps Agent 告警值守（`devops.response-plan.create/update`）**的标准化流程，覆盖两大闭环场景：
- **场景一（代码缺陷自愈）**：`APMPlus-Server` 业务错误率告警 → 堆栈根因定位 → Coding 沙箱拉取私有 TOS 修复并回传新包 → CP Webhook 流水线自动部署与公网自恢复；
- **场景二（高负载弹性扩容）**：`CloudMonitor` ECS CPU 高负载告警 → 指标诊断与 AS 容量盘点 → `as.group.scale` 触发 ECS 扩容与活动验收（详见 [ECS 弹性伸缩与扩容值守](as-scaling.md)）。

> **与 `volcengine-app-deploy` / CP 边界**：应用首次与日常发布按[ECS 发布与回退](../../volcengine-app-deploy/references/ecs-release.md)、[CP 主机准备与直连恢复](../../volcengine-app-deploy/references/cp-host-deploy.md)及[CP 流水线发布](../../volcengine-app-deploy/references/cp-managed-pipeline.md)执行；本手册中的 TOS 制品路径/前缀与 CP Webhook URL 均在运行时绑定受控生成值，严禁把真实 URL/Token、AK/SK 或账号敏感信息硬编码进技能、代码仓、日志或飞书群正文。若 CP 流水线配置了出站结果通知到运维群，值守任务复用同一群作为通知目标并在需要时只读回查流水线结果；通知送达不等于发布成功。

---

## 1. 前置能力探测与输入绑定

执行任何写操作前，先在 Agent 环境核对生产 CLI 与技能安装状态；`alert`、`apmplus-server`、`cm`、`devops`、`as` 与 Coding 的实际支持范围只以本机 `schema` 输出为准。值守配置细节使用官方生产 manifest 安装的 `devops-agent` 技能：

```bash
veops-cli doctor
veops-cli schema alert
veops-cli schema apmplus-server   # 或 veops-cli schema cm
veops-cli schema devops           # 检查是否支持 DevOps Agent 值守与 Coding 操作
veops-cli schema as               # 场景二：检查是否支持 AS 伸缩组查询、扩容与活动日志
```

- 若 `veops-cli schema devops` 或 `as` 不可用，如实标注 `missing_capability` 并引导升级至对应 CLI 版本或交由控制台配置，不得编造子命令。
- 所有写操作均要求显式 `--allow-write` 与 `VEOPS_READ_ONLY=false`，且**不接受 `--extra-headers`**；执行前在项目运行目录落盘完整请求体及 SHA-256 占用记录，遵守“一次授权只提交一次、超时先读回不盲重试”。

### 需从实际部署记录读取的参数（全部参数化）

| 参数占位 | 含义 | 来源与约束 |
|---|---|---|
| `<region>` | 规则、服务与伸缩组所属物理地域（推荐与 Coding 环境同地域） | 来自已确认部署绑定；APMPlus/VMP/AS 所有云调用显式传 `--region` |
| `<ecs_instance_id>` / `<public_entry>` | 目标 ECS 实例 ID 与公网业务入口 | 来自项目运行目录的当前成员绑定，扩容或替换后刷新 |
| `<asg_id>` / `<scaling_group_id>` / `<asg_name>` | 已启用期望实例数的 ECS 伸缩组稳定 ID 与名称 | 来自 volcengine-infra-deploy 保存的创建返回值或经 `as.group.list` / `as.group.get` 实测（主节点开启缩容保护）；不以实例 ID 或 CP 主机组 ID 代填 |
| `<service_name>` / `<workspace>` | APMPlus-Server 注册服务名与数据工作区（如 `default`） | 经 `apmplus-server.workspace.list`、`apmplus-server.service.list` 实测 |
| `<notification_policy_id>` | 已有告警中心通知策略 ID 或明确选定的 `"default"` | 经 `alert.notification-policy.list` 实测并核对产品渠道支持 |
| `<space_id>` | DevOps Agent Space ID（未指定默认 `default`） | 经 `devops.space.get` 核验关联 IAM 角色权限 |
| `<lark_user_union_id>`（单聊推荐） | 飞书单聊接收人 `union_id`（形如 `on_xxx`，免拉群） | **单人 OPC 默认推荐**；经 `devops.lark-bot.user.list` 按邮箱或姓名查询（`type="user"`），严禁填 `open_id` 或机器人 `app_id` |
| `<lark_chat_id>`（群聊可选） | 飞书接收群 `chat_id`（形如 `oc_xxx`） | 仅当用户选择多人协作群通知时经 `devops.lark-bot.chat.list` 获取（`type="chat"`） |
| `<tos_source_archive>` / `<tos_fixed_prefix>` | 当前线上私有 TOS 源码归档（`tos://<bucket>/<prefix>/<app>-<ver>.tar.gz`）与修复产物前缀 | 来自实际部署记录；`coding-tos-task` 要求 `.tar.gz` 归档，Runbook 对旧对象严格只读、新包含 `fixed` 且输出 `SHA-256` |
| `<cp_webhook_url>` / `<cp_webhook_ref>`（场景一） | 实际生成的 CP Webhook 触发地址或受控引用（自愈流水线内置 `ecs-ops@1.0.0`） | 运行时由受控本地密文/配置注入 Runbook，严禁硬编码或回显到日志、报告及飞书群消息 |
| `<cp_pipeline_id>` / `<cp_pipeline_run_id>`（可选） | CP 流水线 ID 与本次或最近一次运行 ID | 来自 volcengine-app-deploy 发布记录；需开启发布回流核对时用于只读查询 |
| `<ops_chat_id>`（可选） | 接收 CP 出站通知的运维群 `chat_id` | 与 CP 出站通知及 `<lark_chat_id>` 一致，经 `devops.lark-bot.chat.list` 核验 |

伸缩组 ID 随必要运维上下文传递。手动组内容量调整按 [组内扩容](ecs-scaling.md)执行；通过 DevOps Agent 值守规则触发的 `as.group.scale` 自动扩容与 IAM/Runbook 配置按 [ECS 弹性伸缩与扩容值守](as-scaling.md)执行，默认不把告警值守授权扩大为未经确认的自动扩缩容。

### CP 发布结果回流契约（开启 CP 出站通知联动时适用）

当 CP 流水线通过出站通知将任务开始、成功、失败推送到运维群且值守任务共用同一群时，可在调查前先只读核对 `<cp_pipeline_id>` 最近运行的状态、阶段与失败原因：

| 边界 | 要求 |
|---|---|
| 通知与事实 | 群通知只证明结果已送达；发布是否成功以流水线运行、任务、应用变更和主机健康读回为准 |
| 触发 | 值守任务由告警规则触发；CP 通知不直接创建告警事件，不据此声称 DevOps Agent 已自动接手 |
| 权限 | 读回流水线使用只读身份；不在无新告警触发下替用户擅自发起业务流水线 |
| 敏感信息 | Webhook URL、Token 和群 ID 通过受控引用保存，不进入报告或群消息正文 |

---

## 2. 步骤一：创建并读回 ECS 告警规则（`alert.rule.create`）

严格遵守官方生产 manifest 安装的 `alertcenter` 技能边界与规则产品路由：

| 监控场景 | `MonitorType` | 规则范围与 `rule_refs` 地域契约 |
|---|---|---|
| ECS 应用错误率 / 延时（场景一 · 代码修复自愈） | `apmplus-server` | 区域化规则；`match_rule.rule_refs` **必须**填真实物理 `region` |
| ECS 主机资源 CPU / 内存（场景二 · AS 弹性扩容） | `cloudmonitor` | 全局 ID 后缀固定 `00`；`match_rule.rule_refs` **不填** `region` |
| 托管 Prometheus 指标 | `vmp` | 区域化规则，`rule_refs` 必填 `region`；**严禁 Agent 代写或补全 PromQL**（仅原样使用用户完整表达式） |

### `apmplus-server` 必查发现链路（禁止猜字段）

1. `apmplus-server.workspace.list` → 确认 `<workspace>`；
2. `apmplus-server.service.list` → 确认注册服务 `<service_name>`（保留 `Env`、`Status` 元数据）；
3. `apmplus-server.alert.type-list` → 确认 `alert_type`（服务监控取 `"service"`）；
4. `apmplus-server.alert.metric-list`（必填 `metric_category` 如 `"service"`）→ 完整保留 `metric`、`label`、`unit`、`metric_category`、`metric_source`、`metric_type`（含真实空值）；
5. `apmplus-server.alert.aggregator-list`、`apmplus-server.alert.group-by-fields`、`apmplus-server.alert.rollup-methods`、`apmplus-server.metrics.filter-keys` → 分别发现空间聚合、分组维度、时间聚合与筛选字段；
6. `alert.notification-policy.list` → 核验通知策略渠道兼容性（例如 `oos` 仅支持 `cloudmonitor`/`cloudevent`，不支持 `apmplus-server`；`api`/`lark_bot` 四产品均支持），列出不兼容渠道但不私自修改共享策略。

### `cloudmonitor` 关键校验点（场景二）

- 按 [ECS 弹性伸缩与扩容值守](as-scaling.md#41-云监控-ecs-cpu-告警规则关键约定monitortypecloudmonitor) 先查 `cm.alert.rule.layout`、`cm.metric.docs-list`（校验 `TypeAlertEnable == true`）与 `cm.alert.comparator.list`；
- 手动实例模式只写 `OriginalDimensions={"ResourceID":["<ecs_instance_id>"]}`，禁止手写展开数组 `Dimensions`；`Percent` 阈值直接填 `"80"`。

### 通用提交与读回

- **命名与描述**：新建规则名以 `AI-` 开头（与内层同步）；`Description` 按 UTF-8 字节数 `≤ 255` 保守校验。
- **`apmplus-server` 静态多等级完整性**：每条 `metric_config` 的 `compare_config_list` 必须完整覆盖 `alert_level` 全部级别（如 `Warn` 与 `Fatal`），`%` 阈值直接写百分数（如 `5`、`20`），`0 < granularity ≤ scan_window × 60`，逐项确认 `execute_interval`（最小 `60` 秒）、`no_data_notify` 与 4 个发送字段；不绑定聚合策略。
- 展示完整参数表与原始 JSON、取得二次确认后，执行一次：

```bash
VEOPS_READ_ONLY=false veops-cli --region "<region>" alert.rule.create \
  --allow-write --input "@<项目根目录>/.runtime/alert-rule-create-request.json"
```

创建完成后，按返回的**完整告警中心全局 ID**（`Result.Data[0]`）调用 `alert.rule.list` 完整读回并按名称复查防重。交付时始终使用完整全局 ID，控制台详情链接使用读回的原生 ID：
- `apmplus-server`（使用数值 `Rules.APMPlusServer.id`，禁用字符串 `uid`）：
  `https://console.volcengine.com/observe/apmplus-server/region:apmplus-server+<region>/server/alarm/detail?isFromHistory=false&rule_id=<numeric_id>&name=<rule_name>`
- `cloudmonitor`（使用 `Rules.CloudMonitor.Id`）：
  `https://console.volcengine.com/observe/cloud-monitor/alert/strategy/detail?id=<raw_id>`

---

## 3. 步骤二：核验 Space、IAM 权限与飞书通知前置

1. **Space 与角色权限核对**：调用 `devops.space.get` 核验目标 Space（默认 `default`）及关联服务角色，再用 `ve iam ListAttachedRolePolicies` 按所需能力核对最小必要策略（缺少权限时单独展示策略与影响，经用户二次确认后挂载）：
   - 基础调查：`DevOpsAgentFullAccess`；
   - 场景一（Coding 沙箱 + 私有 TOS 修复）：额外核对 `AgentKitFullAccess` + `TOSFullAccess`（若需调 CP OpenAPI 另挂 `CPAdminAccess`）；
   - 场景二（AS 弹性扩容）：**`DevOpsAgentFullAccess` 不含 `auto_scaling:*`**，必须补挂 **`AutoScalingFullAccess`**（或最小自定义 AS 策略）。
2. **现有值守任务查重**：调用 `devops.response-plan.list --input '{"space_id":"<space_id>","page":1,"page_size":50}'` 检查同名或同目标规则的已有任务，不覆盖未要求修改的任务。
3. **飞书机器人与接收目标（单聊免拉群优先，亦支持群聊）**：
   - 调用 `devops.lark-bot.list` 查询当前绑定机器人；**若已绑定，必须先告知当前机器人名称/ID 并由用户明确确认“保留”或“换绑”，不可静默沿用**；
   - **单聊模式（免拉群，单人 OPC 默认推荐）**：无需创建飞书群或将机器人拉群；调用 `devops.lark-bot.user.list --input '{"space_id":"<space_id>","query":"<email_or_name>"}'` 按邮箱或姓名查得目标接收人真实 `union_id`（形如 `on_xxx`），在 `notification.targets` 中配置 `{"type": "user", "id": "<union_id>"}`。已实测验证单聊可直接接收告警调查通知与写操作交互确认卡片（如 AS 扩容确认卡片）。
   - **群聊模式（多人协作或复用 CP 出站运维群）**：调用 `devops.lark-bot.chat.list --input '{"space_id":"<space_id>"}'`（仅支持 `space_id` 与 `query`，无分页参数 `page`）获取目标群真实 `chat_id`（形如 `oc_xxx`），配置 `{"type": "chat", "id": "<chat_id>"}`。
   - 不可使用机器人 `app_id`、个人 `open_id` 或告警中心通知对象 ID 代填；未选择飞书通知时省略 `notification` 字段。

---

## 4. 步骤三：创建/更新值守任务与极简 4 步 Runbook

### 请求结构契约

```json
{
  "space_id": "<space_id>",
  "name": "<plan_name>",
  "description": "<简短任务说明>",
  "config": {
    "runbook_content": "<下方 4 步极简 Runbook 渲染文本>"
  },
  "match_rule": {
    "rule_selection_mode": "direct",
    "source": "<MonitorType: apmplus-server|cloudmonitor|vmp|cloudevent>",
    "rule_refs": [
      {
        "rule_id": "<步骤一读回确认的告警中心完整全局 ID>",
        "region": "<仅 apmplus-server/volcengine-vmp 必填真实物理地域；cloudmonitor/cloudevent 省略本字段>"
      }
    ]
  },
  "notification": {
    "enabled": true,
    "targets": [
      {
        "type": "user",
        "id": "<单聊推荐：devops.lark-bot.user.list 返回的真实 union_id；群聊则改为 type=chat 且填 chat_id>"
      }
    ]
  }
}
```

- `source` 与告警规则真实 `MonitorType` 一致，不使用旧版 `apmplus`；`rule_id` 保留告警中心完整全局 ID。
- `notification.targets[].type` 支持 `"user"`（飞书单聊免拉群，填 `union_id`，读回后服务端会自动补全 `Name`）与 `"chat"`（飞书群聊，填 `chat_id`）；单人 OPC 默认推荐 `"user"` 单聊，多人值班或复用 CP 出站运维群时按用户确认使用 `"chat"`。
- 未显式指定的 `enabled`、`cooldown_seconds`（显式设置须 `≥ 3600`）、`max_concurrency`、`report_config`、`use_legacy_execution` 均省略走服务端默认。
- 若开启飞书通知时返回 `enabling plan notifications requires Rule Watch`，先确认账号能力或改用省略 `notification` 的纯调查模式，禁止试图通过 `--extra-headers` 绕过。

### Runbook 编写三原则（实测提炼）

1. **不提旁路飞书卡片**：飞书单聊/群聊消息与交互卡片推送对 Agent 属于平台旁路，Runbook 正文不写“发送飞书卡片 / 同步到飞书群 / 私聊通知”，避免 Agent 误寻发卡工具。
2. **精简至 4 步，不堆叠多余显式确认约束**：关键变更操作（CP Webhook 发布、AS `as.group.scale`）前平台会自动发起确认，精简精准的 4 步指令执行最稳。
3. **保留决定成败的技术锚点**：
   - Coding 沙箱（Python 3.12 独立构建）建 `venv` 易异常，固定使用 `/opt/python3.12/bin/python3.12 -m pip install --target /tmp/pydeps --no-index --find-links wheelhouse --require-hashes -r requirements-linux.lock` + `PYTHONPATH=.:/tmp/pydeps` 离线跑单测（秒级完成）；
   - 新修复包禁止覆盖线上旧包，文件名按约定含 `fixed` 且以 `.tar.gz` 结尾，方便 CP Webhook 流水线中的 ECS 部署脚本按时间自动选中最新修复包；
   - 输出报告与日志中必须对含 Token 的 CP Webhook URL 脱敏。

### 场景一极简 4 步 Runbook 模板（代码缺陷自愈 + CP Webhook 发布）

```text
目标：地域 <region> ECS 实例 <ecs_instance_id> 上的服务 <service_name>（公网入口 <public_entry>）。

1. 诊断取证：查询告警前后 <region> APMPlus-Server（workspace=<workspace>, service=<service_name>）的错误率指标与异常 Trace 堆栈，锁定报错接口、异常类型及源码文件与行号。
2. 代码修复：从私有 TOS 拉取线上包 <tos_source_archive>（<region>），在 Coding 沙箱用 /opt/python3.12/bin/python3.12 -m pip install --target /tmp/pydeps --no-index --find-links wheelhouse --require-hashes -r requirements-linux.lock 安装依赖（不建 venv），运行 PYTHONPATH=.:/tmp/pydeps /opt/python3.12/bin/python3.12 -m unittest discover -s tests -p 'test_*.py' -v 复现失败并做最小修复（不改测试断言、递增 VERSION），全量非 MySQL 单测通过后重新打包（排除 __pycache__/*.pyc，保留 wheelhouse）上传至新对象 tos://<bucket>/<releases_prefix>/<app>-<new_version>-fixed-linux-amd64.tar.gz（不覆盖旧包，文件名含 fixed 且以 .tar.gz 结尾）。
3. 触发发布：向 CP 流水线 <cp_pipeline_name> 的 Webhook 发起 HTTP POST（Content-Type: application/json，Body: {}）触发自动部署最新 *-fixed*.tar.gz 修复包至目标 ECS（报告中对 Webhook URL 脱敏）：
   <actual_cp_webhook_url>
4. 验收回报：发布后等待约 20 秒，校验 <public_entry>/healthz、/readyz、<normal_endpoint> 均返回 HTTP 200（非法参数返回 400、/metrics 返回 403），汇总根因、修复摘要、新包路径与验收结果。
```

> **可选变体（CP 流水线只读回溯与人工门禁）**：若需严格对照前序 CP 流水线运行并在发布前额外经群内显式回复审批，可在第 1 步前补充“只读核对 `<cp_pipeline_id>` 最近运行 `<cp_pipeline_run_id>` 与 `<ops_chat_id>` 出站通知（通知送达不等于发布成功）”，并在第 3 步先输出根因/修复 diff/单测与新包 SHA-256 等待值班人员在群内确认后再触发 Webhook。

### 场景二极简 4 步 Runbook 模板（高负载诊断 + AS 弹性扩容）

见 [ECS 弹性伸缩与扩容值守](as-scaling.md#42-极简精准-4-步-as-值守-runbook-模板devopsresponse-plancreate)。

确认全部配置与 Runbook 后执行一次写入（更新已有 Plan 使用 `devops.response-plan.update` 并保持请求文件 `0600` 权限且不打印含 Token 的 Runbook 原文）：

```bash
VEOPS_RUNTIME_MODE=direct VEOPS_READ_ONLY=false veops-cli --region "<region>" --allow-write \
  devops.response-plan.create --input "@<项目根目录>/.runtime/response-plan-create-request.json"
```

---

## 5. 步骤四：读回核验与结果交付边界

写入返回 `PlanId` 后，必须独立执行只读读回并检查列表防重（注意 OpenAPI 读回字段为 PascalCase，与 CLI 输入的 snake_case 不同；若 Runbook 内嵌真实 Webhook URL，读回检查时仅输出脱敏摘要）：

```bash
VEOPS_RUNTIME_MODE=direct veops-cli --region "<region>" devops.response-plan.get \
  --input '{"space_id":"<space_id>","plan_id":"<PlanId>"}'
VEOPS_RUNTIME_MODE=direct veops-cli --region "<region>" devops.response-plan.list \
  --input '{"space_id":"<space_id>","page":1,"page_size":50}'
```

逐项核对 `Enabled=true`、`ExecutionMode=rule_watch`、`AlertTrigger.Enabled=true`、`MatchRule.Source/RuleRefs`、`Notification.Enabled/Targets` 及 `CurrentVersionNo`，并将脱敏核验记录保存在项目运行目录。

### 严格分层交付声明（禁止混淆）

- **配置已核验 ≠ 演练已通过**：规则与 Response Plan 读回一致，仅证明配置保存并生效，**不代表告警已实际触发、DevOps Agent 已完成调查、飞书卡片已送达、CP Webhook 或 AS 扩容已执行**。
- **禁止破坏性验证**：告警配置阶段禁止为“验证触发”而压低阈值、制造故障/负载、发模拟事件或新建临时测试规则。
- 告警规则交付后提醒用户在控制台复核配置，实际触发、恢复与通知投递由用户自行验证。
