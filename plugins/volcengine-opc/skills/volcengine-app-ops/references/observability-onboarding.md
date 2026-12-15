# 可观测接入脚本（观测采集准备 + 应用观测接入）

脚本入口：`scripts/observability-onboard/onboard.py`，配套 `host/` 主机侧模板、`context.example.json`
参数样例、`README.md` 使用说明；云侧 TLS/VMP 对象由 `provision.py` 经 cloudcontrol 创建，不依赖额外 IaC 模板。云资源就绪后，用部署记录填写上下文，
执行一条命令完成 TLS 日志、VMP 指标、APMPlus 采集端接入、基础告警规则与三层验证；本文件所述脚本是这两个阶段
（含告警规则）的唯一执行入口，不再逐步手工安装或逐项拼命令。

| 阶段 | 命令 | 说明 |
|---|---|---|
| 预检 | `onboard.py plan --context context.json --ephemeral-readback-role` | 只读：实例状态、主机组件、TLS 日志检索、VMP 序列，输出待执行动作 |
| 执行 | `onboard.py apply --context context.json [--reinstall]` | 三条云助手命令并行安装/对齐；无变更零写入零重启 |
| 验收 | `onboard.py verify --context context.json [--ephemeral-readback-role] [--require-data]` | 服务状态、配置枚举、OTLP 端口、TLS 日志命中、VMP 序列、告警规则读回与求值 |
| 建对象 | `onboard.py provision --context context.json` | 从零创建 TLS 工程/主题/索引/机器组/规则、VMP 工作区、采集器 IAM 策略与角色绑定 |
| 回收 | `onboard.py deprovision --context context.json [--allow-delete] [--keep-objects]` | 反向依赖顺序删除本上下文创建的云对象并撤销命名空间 IAM 策略，默认 dry-run；`--keep-objects` 只撤 IAM 附加 |
| 闭环 | `onboard.py all --context context.json --provision --ephemeral-readback-role --require-data` | provision→plan→apply→verify，报告含每阶段耗时与 `withinBudget`（300s） |

上下文关键字段：`instance.id`、`region`、`app.service/serviceUnit/port/metricsPath`、`provision.namespace`、
`apm.workspace/protocol/endpoint`、`alert.*`（见 README 告警上下文）。启用 `--provision` 时 `iam.collectorRole`、`tls.projectId/topicId/
hostGroupId/ruleId`、`vmp.workspaceId` 都不必预先提供，脚本创建后写回 `observability/context.resolved.json`；
不启用时这些字段仍为必填。
已有环境可按实际单元名覆盖 `paths.*`，脚本会接管既有安装而不是再装一套。

`--ephemeral-readback-role` 让云端读回自包含：运行内创建仅含 9 个 TLS 读动作、限定本项目（含项目下主题）的临时角色，
假定后查询工程/主题/索引与日志，结束时（含失败）删除角色和策略并以 404 复核；报告 `readback` 字段记录角色名与删除结论，
不记录凭证。不具备 IAM 写权限时改用 `--tls-role` 复用已准备的只读角色。
`--require-data` 把 TLS 日志命中、VMP 序列与当前实例的本轮新应用 Span 提升为必过项。
`apply` 不带此参数时不等待数据，但仍会配置 APM 应用并可能重启业务，不能作为无应用的采集端准备命令。
最终数据读回在最后一次实际 CP 流水线/业务重启后，使用同一 resolved context 执行
`onboard.py verify --context <resolved> --require-data`，不重复 `all/apply`、配置或重启应用。
轻量 GET 必须经过真实应用 HTTP 埋点，沿现有查询路径读回属于当前 ECS、时间不早于本次最终 verify 开始的新请求 Span；
Collector `fakeSpan`、首发/历史 Span、无数据或查询失败均不通过。首发公网业务仍仅一次 `--test-only`，通过及原必选检查结束后
最后路由 `--trigger-only`；共享该业务证据，不追加付费文字生成，首发 Span 不证明重启后的数据到达。

The private 0600 OTEL file and resolved production values must actually be ready
before the first CP business start; referencing a nonexistent file is insufficient.
With the production endpoint resolved, run
`python3 onboard.py prepare-collectors --context <ctx>` through the existing
cloud-assistant path. It writes the same private environment file without an
existing application unit, application configuration or restart; it does not
install collectors or establish application/data readiness. Application-level
`all/apply` is not a collector-only preparation path; `all` below applies only
to missing onboarding configuration, never final verification.
CP business-startup owner must load the existing private 0600 observation
`EnvironmentFile=` before the first application start. The historical
`runtime.env` precedence defect is already guarded; omitting this file at CP
startup is a separate gap. Protocol/base versus signal URL and header mapping
are specified in [Startup Configuration Contract](../scripts/observability-onboard/README.md#startup-configuration-contract).

脚本内置的已知坑与判定口径：

- LogCollector 的 `role_provider` 必须是 `ECSRoleProvider`（传 `ecs` 会让守护进程崩溃），日志级别必须是 `Info`；
  安装后同时对齐 `logcollector.yml` 与 `filebeat.yml`，权限 0600，systemd 限额按上下文写入。
- 本脚本的 APM 模板配置已有 SDK 的 OTLP 导出，不安装 O11yAgent 或切换其模块。
  HTTP 使用 common base 与 AppKey 路径；显式 gRPC 使用无 HTTP 路径的端点与 AppKey header。
  配置 ready、端口监听或探针 2xx 均不替代最终新应用 Span 的读回。
- 官方安装脚本下载先走 urllib，失败回退 curl，并记录 `download_method` / `download_attempts`。
- 失败以 JSON 报告返回 `error_code` / `error`，退出码非零；不会只抛堆栈。
- 告警规则按服务名派生稳定名称（`<namePrefix>-http-5xx/-latency-p95/-unavailable/-cpu-high`，超长前缀只截前缀、保留后缀）：缺失创建、
  配置漂移原地 `update`（同 ID）、被停用时走专用 `alert.rule.enable` 重新启用、无变更 `no-op`；通知策略留空时自动查找或创建并绑定联系组，
  策略创建返回空 ID 时立即失败；阈值按数值比较避免字符串/数字类型误判；每条 VMP 规则执行 PromQL 记录序列数，求值报错判失败；
  `verify` 的 `alerts_configured` 为必过项。逻辑由 72 个离线用例（含对抗性）覆盖，全量 274 用例通过。

边界：`--provision` 覆盖 TLS 工程/主题/索引/机器组/采集规则、VMP 工作区与采集器 IAM 策略/角色绑定，
因此「只有 ECS 和服务」即可用一条命令完成接入；告警规则、通知策略、联系组与联系人由脚本创建/对齐。已有环境只补联系人时
执行 `onboard.py contacts --context context.json`。联系人是默认建议项、不作门禁：未配置 `alert.contactFile` 时接入照常通过，报告 `advisories` 给出 `ALERT_CONTACTS_NOT_CONFIGURED` 并提示告警暂无收件人；配置后才校验绑定与激活。联系人有两个来源：用户输入后写入上下文 `alert.contacts`（`[{name,email,phone}]`），
或本地 0600 `alert.contactFile`（也可用 `OPC_ALERT_CONTACT_FILE`），两者同时配置时脚本拒绝执行；
命令行与报告都不出现完整地址，同名联系人邮箱不一致时拒绝改投。云监控要求收件人点击一次验证链接，脚本会把未激活状态报为 `pending_verification` 并让
`alerts_contacts_activated` 失败，点击后重跑 `verify` 即通过；`requireDelivery=false` 可把该检查降为告警项。
VMP 看板不在脚本范围；应用侧 SDK 注入与 OTLP 参数仍由 volcengine-app-deploy 通过 CP 发布。实例角色以
`DescribeInstancesIamRoles` 判定并优先复用，已有角色只追加按主题限定的策略。
脚本产出的是组件准备与接入证据，写入 `.runtime/observability/runs/<UTC 时间戳>/<phase>.json`，作为 `prepare-collectors`
和 `configure-app` 的检查点证据引用。

实测（lingtu，cn-beijing，单 ECS，2026-12-07）：全新命名空间 `opc-lingtu-cold4` 冷启动
`all --provision --ephemeral-readback-role --require-data` 188.7s（provision 36.6s / plan 11.6s / apply 125.4s，
其中等待首条日志与首个序列 91.2s / verify 9.7s），11 项检查全过，4 条告警规则读回 `enable` 且求值正常；
同一上下文复跑 `provision` 7 个对象全部 `reused`（7.4s）。含告警的幂等复跑 `all --ephemeral-readback-role` 24.3s，
严格 `verify --require-data` 11.9s（8/8 检查通过，`alerts_configured=true`）；4 条告警规则（HTTP 5xx、P95 延迟、
目标不可用、ECS CPU）全部就绪，复跑全部 `no-op`；CPU 阈值 80→90→80 漂移测试确认原地 `update` 同一规则 ID 并自愈。
不存在的实例 ID 负向测试退出码 1、`error_code=ECS_COMMAND_FAILED`，临时角色在失败路径同样被删除；每轮结束 IAM 无
`opc-obs-readback-*` 残留。停用→`apply` 实测确认脚本以 `alert.rule.enable` 重新启用 http-5xx 规则并读回 `enable`、无漂移。
