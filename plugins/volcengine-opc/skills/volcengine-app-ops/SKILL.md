---
name: volcengine-app-ops
description: 为 OPC 应用准备 ECS/VKE 采集端，配置监控、日志、Trace、告警、DevOps Agent 告警值守（默认支持飞书免拉群单聊与群聊交互通知，含私有 TOS 修复 + CP Webhook 发布/门禁与 AS 弹性伸缩组扩容两类精简 4 步 Runbook）和看板，诊断故障、执行已授权恢复及 ECS 伸缩组扩容；按 veops-cli 官方生产 manifest 安装 CLI 与全栈可观测/运维技能，并以本机 schema 发现实际能力。首次观测接入、告警与值守配置、AS/伸缩组扩容、配置调整或排障时使用；独立上线验收使用 volcengine-app-verify。
metadata:
  display_name: 应用运维
  display_description: 为 OPC 应用准备 ECS/VKE 采集端，配置监控、日志、Trace、告警与看板，诊断故障并执行已授权恢复，按官方生产 manifest 安装 veops-cli 与可观测技能包。
---

# 应用运维

平台选择、执行准备、复用与中断恢复按[统一执行约定](../volcengine-infra-validate/references/execution-contract.md)处理，阶段顺序和原用户确认节点沿本 Skill。

完整 OPC 上云默认执行 prepare-collectors 与 configure-app 两阶段，准备并验证日志采集、关键指标、Trace、基础告警和看板，优先复用已有平台与预置配置。平台选型由 Agent 完成，费用、权限与通知接收人沿原授权节点处理；Trace 为完整 OPC 上云必选，额外采集组件按实际服务需要选择。仅本地、只读或独立资源任务沿原交付边界。

两阶段不是两次全量 onboard。CP 首发前交接已有 collector/context 的协议、traces endpoint、headers 及受保护 OTEL 环境文件引用，开发的 unit/CP 首次启动加载该文件；保留重复变量 guard 与有效进程检查，不另建第二文件或首发后手工补配置重启。首发就绪后唯一观测工人复用准备记录和公网请求证据，仅补缺失配置/验证；初始 Span 可作阶段证据，最终 CP/流水线运行重启后只读一个明确的最终新 Span 窗口，不重复全量接入或付费调用。

私有 0600 OTEL 文件及 resolved context 的正式值须在第一次 CP 业务启动前真实就绪，不能只交接不存在的路径。正式观测端点就绪后调用现有 `onboard.py prepare-collectors --context <ctx>`，经云助手写入同一私有 OTEL 文件，不要求业务 unit 已存在，也不配置或重启应用；该命令仅准备环境文件，不代表采集端安装、业务就绪或数据验收。CP 原启动脚本负责加载并保留该文件，不以应用级 `all/apply` 代替启动前准备。最终验收在最后一次实际 CP 流水线/业务重启后复用该 resolved context 执行 `onboard.py verify --context <resolved> --require-data`；verify 不重新配置或重启应用，只以轻量真实应用埋点 HTTP 请求及后端读回取证。要求当前 ECS、时间不早于本次最终 verify 开始的新请求 Span；Collector `fakeSpan`、首发/历史 Span、无数据或查询失败均不通过，不追加付费文字生成。

提前获授权资源 ready 后即可 prepare-collectors，候选构建/源码 gate/本地验证继续并行；不要求应用候选已获功能接受。实际角色绑定、必需采集端与目标运行时 prepared 才交 CP；真实构建候选及同版 gate/报告、上传就绪后可试部署，不等本地文字测试/功能确认。初始 application_ready/首发版本已知即可唯一 configure-app 工人与公网测试/安全并行，不等流水线终态；独立公网文字通过后主 Agent 最后路由 trigger-only，沿实际 SDK/候选核验，不将候选称已验收。完整交付仍等功能接受、同候选实际最终版本和全部必选数据/新 Span/安全证据，首发证据不验证改变后的流水线 Artifact。原脚本与准备/配置职责不变。

## 步骤 1 · 读取交接并确定模式

沿用交接的项目根目录下的 `.runtime` 和记录路径；独立运维已有应用项目时使用该目录，没有应用项目时沿用户指定工作目录。从实际部署记录读取 `platform`、地域、资源、运行方式、应用/制品及配置版本、数据目的地、时间窗和授权。OPC 新服务默认 ECS，用户明确要求时才规划 VKE；已有运行环境按指定发布/恢复范围处理；只有实际 VKE 环境才使用 namespace、Pod 和 CRD。

| 模式 | 进入条件与结束边界 |
|---|---|
| `prepare-collectors` | 目标资源已交付，按 ECS/VKE 准备或复用采集端；交付组件就绪和启动配置绑定后进入 volcengine-app-deploy。没有应用时到此结束。 |
| `configure-app` | 应用已发布，或已有应用需要接入；单一观测告警工人配置监控、日志、Trace、告警、联系人及看板，核验本轮数据后交主 Agent 汇总，与入口/安全并行。 |
| `diagnose` | 根据发布、请求、指标、日志、链路与资源状态只读定位故障，输出证据和处置建议后结束。 |
| `recover` | 执行已授权的具体处置，复验受影响路径并记录观察结果。 |
| `scale` | 读取已交接的 ECS 伸缩组 ID，在本次容量授权内调整期望实例数，完成新增实例的采集、发布和业务验证后交付实际容量与清单。 |

完整应用交付在资源就绪后，按[运维上下文](references/operations-context.md)将环境绑定、当前机器人及通知 Webhook 引用保存到 `.runtime/ops/service-context.json`。缺少机器人时提示用户在火山控制台手动创建并绑定，记录待办后继续当前交付。

ECS 伸缩组环境必须读取正式绑定中的 `scalingGroupId`、`scalingConfigurationId`、实际期望数/上下限和当前 ECS/EIP 清单版本；按 [组内扩容](references/ecs-scaling.md)查询当前成员，不用实例 ID 或 CP 主机组 ID 代替组 ID。`scale` 使用原生 ve 完成容量调整，再按新增成员进入下述接入与发布阶段，不要求先安装仅用于观测的工具来执行组管理。

首次交付先 `volcengine-infra-deploy → volcengine-app-ops(prepare-collectors) → volcengine-app-deploy`；cp_release.py `status=application_ready` 且实际首发版本已知后，按 [volcengine-app-deploy 并行收尾](../volcengine-app-deploy/SKILL.md#步骤-4--完成发布后启动并行收尾)，主 Agent 直接派发平级入口、安全和单一 configure-app 工人，不串行等待观测再验收。观测工人独占 `.runtime/ops/`、`.runtime/observability/`、观测上下文及报告，统一沿 onboard.py 和 resolved context 处理接入、告警、联系人及看板；不另派重复脚本/云写入工人、不再 spawn。已有环境复用健康组件与未变配置，以共享本轮 `request_id`/`trace_id` 验证数据，不重复安装配置或付费请求。主 Agent 只收短状态/版本/引用、展示和确认；缺联系人由主 Agent 沿步骤 4 一次可选问题处理，后台工人不提问，未提供按原 advisory 继续。按 [ECS 两阶段接入](references/ecs-observability.md)读取运行方式和能力边界。

## 步骤 2 · 准备操作工具与读取能力

初始 application_ready 且实际首发版本已知后，主 Agent 默认直接 fresh context 平级派发服务验证、安全、唯一 configure-app 三路，不等流水线 succeeded。观测工人统一沿 onboard.py/已解析 context 处理配置及日志/指标/新 Span/告警验收，不另派观测写入者或业务测试者；服务工人兼任 CLI/HTTP 入口与同配置/状态锁内 cp_release.py --test-only，主 Agent 不 curl/测试。活动工人优先复用，已结束则 fresh context 替代，不 send_message-resume。会改变运行时、启动或版本的操作先报主 Agent、暂停受影响测试/扫描，由 CP owner 串行变更、冻结新基线后定向复检；原必选触发前检查及公网文字通过后，主 Agent 最后派云工人 --trigger-only。流水线测试 Artifact 改变制品时，首发证据不验证新版本。架构增量交原开发/架构 owner 更新既有 JSON/HTML 并渲染给主 Agent，不是第四路验收。

`scale` 先按 [组内扩容](references/ecs-scaling.md)执行原生 ve 容量动作；新增实例需要准备采集时再按本步骤加载对应观测工具。其他观测模式在 Agent 执行环境按 [veops-cli 安装与技能说明](references/veops-cli.md)检查或安装生产 CLI 与 manifest 技能，核对版本、校验和、`doctor` 和本机 schema。`bootstrap_veops.py install-cli` 只安装操作工具，不能作为技能包或 ECS 采集端安装完成的证据；完整接入使用 `bootstrap`，仅补技能使用 `sync-skills`。命令字段从实际 schema 获取，不用 VKE 的自动注入配置创建接口代替 ECS 主机安装。

按场景加载官方生产 manifest 已安装的 `veops-cli`、`devops-agent`、`alertcenter`、`dashboard`、`vmp` 或 `integration-center` 技能；缺失、落后或位于非标准目录时，先按官方安装指南重新同步全部生产技能。具体可用操作始终以本机 `veops-cli schema <product>` 输出为准。先核对动作、目标、重启/中断、费用和授权；已有授权覆盖同一具体动作时沿用，新增范围或影响再取得授权。外部通知发送须有明确授权。

## 步骤 3 · 阶段一准备采集端

仅 `prepare-collectors` 执行。在目标 ECS 上通过已核验的云助手核对 Linux/架构、权限、网络、已有组件和端口，优先复用健康组件。APMPlus 按生产 `integration-center` 技能中 `apmplus-onboarding/references/env-host.md` 的主机流程准备采集端并核对 `opentelemetry,self_monitoring` 模块（若安装脚本因逗号参数触发 `panic: invalid env:self_monitoring`，按 [ECS 两阶段接入](references/ecs-observability.md)降级为 `opentelemetry` 并核验 `4317/4318` 监听与在线心跳）；TLS LogCollector 和按需 VMP 采集独立记录。实际 VKE 按 integration-center 的集群接入分支准备组件，不执行主机安装命令。安装和配置读取在工具内脱敏，不输出完整环境变量或凭据。

保存各组件的实际版本、健康、模块、监听/连通、检查时间和证据。没有应用目标时不等待服务出现；APMPlus 可交付原生 `collector_ready`，其他能力保留独立准备状态。CP 首发前必须完成所需正式观测端点配置、实际角色绑定及必需 collector/运行时准备，将组件记录、resolved context 和真实就绪的私有 OTEL 文件引用交 [volcengine-app-deploy](../volcengine-app-deploy/SKILL.md)；未就绪时交回阻塞，不把组件准备写成应用已接入。ECS 采集准备沿 [可观测接入脚本与阶段边界](references/observability-onboarding.md) 的已核验契约执行，不在无应用阶段运行会配置/重启业务或要求应用数据的 `all/apply --require-data`，具体首发前文件准备方式未核实时保留阻塞，不推测命令。TLS/VMP 对象、采集器 IAM 策略及实际角色绑定仍沿既有 provision 能力，复用其 `observability/context.resolved.json`；脚本非零退出按报告 `error_code` 阻塞交接，不另开手工安装流程。

## 步骤 4 · 阶段二配置应用并验收数据

以下 `all` 仅用于确有缺项的接入配置，不是每次 configure-app 或最终收尾的默认动作；已有配置复用 resolved context，最终仅运行上述独立 `verify --context <resolved> --require-data`。任何实际业务配置/重启仍须先交 CP owner 串行处理；verify 不承担这些写入。

仅 `configure-app` 执行。读取实际制品（含 `artifact_source`）、启动时间、实例标识及准备记录，复用 volcengine-app-prepare 的 SDK、日志和正式配置。ECS 通过云助手只读检查有效启动参数，所需应用配置或启动变更交 volcengine-app-deploy 通过 CP 实施；若本机 `o11yagent_cloud` 转发 APMPlus 报 `401 Unauthorized`（如 ECS 默认角色缺少 `apmplus_server` 写权限），按 [ECS 两阶段接入](references/ecs-observability.md)保留 `o11yagentd` 主机心跳并通过 CP 配置将应用切换至 APMPlus 内网 gRPC `4317` 直连。ECS 应用按 OPC 的已验证 SDK 配置核验进程到 collector 的网络，当前官方主机流程不提供自动注入。VKE 按真实工作负载及官方集群配置分支核验。依赖或适配缺失时回 volcengine-app-prepare，不在运行期临时安装依赖。采集端与数据接入部分复用 [可观测接入脚本](references/observability-onboarding.md) 执行 `onboard.py all --context <ctx> --provision --ephemeral-readback-role --require-data`，脚本报告只作为其实际覆盖的 TLS 日志、VMP 指标、APMPlus 采集端、告警规则与通知对象证据，新 Span 另沿已有观测查询实际核验：脚本按服务名创建/对齐 HTTP 5xx、P95 延迟、目标不可用（VMP）与 ECS CPU（CloudMonitor）四类告警规则并读回求值，`alerts_configured` 为必过项；默认建议配置 `alert.contactFile`（建议项，不作门禁）：配置后脚本会创建/复用联系人、复用 `alert.contactGroupId` 或创建 `<namePrefix>-contacts` 联系组并绑定通知策略，报告只保留脱敏邮箱和激活状态；未配置时接入仍通过，报告 `advisories` 给出 `ALERT_CONTACTS_NOT_CONFIGURED`，交付报告需注明告警暂无收件人。上下文既没有 `alert.contacts` 也没有 `alert.contactFile` 时，只在有用户通道的交互式会话里询问一次要接入的告警联系人（姓名、邮箱，手机可选），并明确说明可以暂不提供；用户提供后写入上下文 `alert.contacts`（建议把上下文文件设为 0600）再执行脚本，用户选择跳过则直接继续，不再重复询问。后台子 agent、无人值守或流水线执行时不要提问，按未提供继续，由报告 `advisories` 记录 `ALERT_CONTACTS_NOT_CONFIGURED`。联系人首次激活需收件人点击云监控验证链接，未激活时 `alerts_contacts_activated` 失败并报 `pending_verification`，点击后重跑 `verify`；已有规则只补联系人可单独执行 `onboard.py contacts --context <ctx>`。看板仍按本步骤后续流程配置。

按 [日志](references/tls-logging.md)和 [指标、链路、告警与看板](references/observability.md)绑定目的地、采集源、指标目标、采样、规则及通知策略；按[可观测必选接入](../volcengine-app-prepare/references/observability-prepare.md#opc-上云必选接入)逐项完成 TLS 日志、监控指标、Trace、基础告警和看板，并验证本轮数据可用。需要配置 ECS 告警规则并联动 DevOps Agent 告警值守（代码缺陷自愈 + CP Webhook 发布/人工门禁，或高负载 + AS 弹性扩容）时，分别按 [ECS 告警规则与告警值守](references/alert-watch.md) 与 [ECS 弹性伸缩与扩容值守](references/as-scaling.md)完成 schema 探测、IAM 核验、飞书单聊（免拉群，经 `devops.lark-bot.user.list` 查 `union_id`，单人 OPC 默认推荐）或群聊接收目标确认、二次确认写入与读回核验。CP 流水线发布结果若配置了出站通知到运维群，值守任务可复用同一群作为通知目标并读回流水线结果；通知送达不等于发布成功。TLS/VMP 创建操作缺失时使用已核实且已授权的产品执行器，否则明确待人工配置或缺能力；查询对象存在不能替代配置执行。

用共享的本轮真实请求/任务、启动后时间窗及当前实例分别核验 TLS 日志、指标和看板；完整 OPC 上云及已启用 Trace 的限定任务必须沿已有观测能力实际读回本轮新 Span 与日志关联，`--require-data` 或脚本成功不自动保证新 Span 到达，仅配置读回、历史数据、无数据或查询失败不能通过，报告只按实际结果。告警配置读回、规则求值、实际触发/恢复及通知送达分别记录；未经明确授权不发测试消息。将本轮运维绑定回填[运维上下文](references/operations-context.md)，结束后交出写入权并返回短结果/引用供主 Agent 汇总，不写 `delivery` 最终字段或最终报告/交付索引；主 Agent 在必选结果满足后独占回填。发现需改变应用运行时、启动或版本（含脚本将 reload/restart 业务服务）时先报主 Agent，暂停受影响验收/扫描，由 CP owner 沿 volcengine-app-deploy 实施后只定向复检新最终版本，不在固定基线扫描中并行重启。

## 步骤 5 · 诊断或恢复

`diagnose` 按 [事件排查](references/incident.md)对齐发布、请求和资源事件，查询 CM / VMP / TLS / APMPlus / 告警中心及实际平台状态，输出影响、假设和证据后结束。连接 DevOps Agent 时仅传必要资源 ID、发布摘要及脱敏证据，记录任务 ID。

`recover` 先记录具体请求、目标、影响和回退办法，在授权内选择最小可逆动作；`--allow-write` 使用已核实请求与有效授权。版本回退走 volcengine-app-deploy；已交接 ECS 伸缩组内的期望数调整按 [组内扩容](references/ecs-scaling.md)由 volcengine-app-ops 执行，规格、网络、持久化、容量上限或架构变更走 infra 流程。恢复后复核错误率、延迟及告警，并交 volcengine-app-verify 执行公网入口核心验收，在项目运行目录记录处置结果。

配置更新或恢复操作可能改变当前验收基线；将最后变更时间、当前制品/配置与本轮业务 request_id 一并交给 volcengine-app-verify。观测查询尽量复用同一批业务请求，避免重复付费模型调用；缺工具或权限按既定能力边界交接，不切换工具绕过限制。

## 输出 · 分层状态与覆盖范围

`scale` 将组 ID、实际期望数/上下限、成员/EIP 清单和版本回填原环境绑定，分别记录容量完成与新增应用可接流量结果。其他观测结果在项目运行目录分列组件准备、应用配置、业务数据三个状态层，并关联目标、版本、时间和证据；保留官方 APMPlus 原生输出枚举，不将其改成 OPC 自定义枚举。已执行但失败、查询失败或证据不足的项保留在对应记录；未执行和现场状态待确认的项放入“尚未实施范围”，不计入就绪、配置生效或数据已验证数量。必需项未完成时不给整体接入成功结论。
