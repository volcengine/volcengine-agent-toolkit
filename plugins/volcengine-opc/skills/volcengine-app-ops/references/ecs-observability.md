# ECS 采集端准备、应用配置与数据验收

按实际部署平台执行。本手册是 OPC 适配层，复用内嵌官方能力；不修改官方主机接入范围或输出枚举。VKE 使用实际集群接入流程，不套用 ECS 主机命令。

## 交接契约

各阶段沿用同一个项目根目录下的 `.runtime`，以下 `.runtime/` 路径均相对于已确定的应用源码根目录。运行必需配置保存在应用的配置/部署目录，生成说明保存在 `.runtime/records`，实际资源绑定、执行记录、原始查询和脱敏证据保存在 `.runtime` 中。默认可使用 `.runtime/records/observability-preparation.md` 和 `.runtime/records/observability-report.md`，交接始终传实际路径及版本。

| 字段组 | 读取与交付内容 |
|---|---|
| 部署绑定 | `platform=ecs`、region、环境；伸缩组模式增加 `computeManager=autoscaling`、`scalingGroupId`、`scalingConfigurationId`、实际期望数/上下限、当前 ECS/EIP 清单及版本；VPC/子网、云助手引用及采集端管理权限、CP 工作区/主机组/AppId |
| 应用目标 | 服务名、语言、`runtime_type=systemd`、完整 unit 名、`artifact_source=tos://<bucket>/<key>`、归档 hash、CP 应用与配置版本 |
| 组件准备 | 已有组件归属、版本、AgentId/collector ID、健康、有效模块、监听、网络及检查时间 |
| 数据目的地 | APMPlus workspace、TLS project/topic/机器组/规则/索引、按需 VMP workspace/job、告警策略与看板引用 |
| 应用采集 | 日志源和解析、指标协议/受控端口/路径/频率、OTLP 协议/地址、实例属性、采样/队列/保留及容量 |
| 验收定位 | 发布时间、实际启动时间、当前实例标识、request_id/trace_id、查询窗口和证据路径 |

伸缩组扩容或替换后按 [组内扩容](ecs-scaling.md)刷新实际成员：对新增实例准备采集、更新日志机器组/指标目标并验收本轮数据，对退出实例清理本应用目标；服务和环境维度可关联组 ID，实例维度仍使用真实实例标识，不能沿用旧实例清单。

ECS `instance_id`、集成中心 `AgentId`、本机 collector ID 和 APM `service.instance.id` 是不同标识。只保存实际查得的映射，不能互相代填。地域读取已确认记录，并与主机元数据及目的地核对；目标或权限确实缺失时列出具体缺口。

## 阶段一 · `prepare-collectors`

主机准备与采集端管理使用已核验云助手；应用发布、配置变更和回退沿[CP 发布路径](../../volcengine-app-deploy/references/ecs-release.md)。版本、schema、参数与采集范围提前核对，独立只读检查批量执行。

Before CP's first business start, prepare the missing OTEL binding through the
existing entrypoint (run from `scripts/observability-onboard`):

```bash
python3 onboard.py prepare-collectors --context context.json
```

This command only resolves the APM workspace AppKey and writes the existing
private `/etc/systemd/system/<app.serviceUnit>.d/20-opc-otel.env` (0600) using
`apm_collector.py:environment_values` and the shared writer over the existing
ECS cloud-assistant path. The context needs the instance, region, service name
and planned unit name, but no existing app/unit, TLS/VMP IDs or collector role.
It exits before unit inspection, creates no drop-in/second environment file,
does not configure/restart the app or perform probes, alerts or data waits, and
does not reprovision TLS/VMP or install a collector. Its `prepared` result with
`dataVerified=false` proves only the startup binding is written. Continue any
other required collector preparation below; CP owns preserving and loading
this file after the business environment file before its first start.

1. 在 Agent 执行环境检查生产 CLI、官方 manifest 技能和 schema，按需执行完整安装或技能同步。记录版本和校验和；CLI 健康仅证明查询工具可用。
2. 在实际 ECS 上按受控执行路径检查系统/架构、sudo、网络、已有 daemon/collector、LogCollector、exporter 及端口。复用已有健康组件，保留其配置归属；端口冲突和已有其他探针先明确兼容路径，不覆盖同机其他采集。
3. APMPlus 读取生产 `integration-center` 技能中 `apmplus-onboarding/references/env-host.md` 的 preflight/install。没有应用时只走采集端准备分支。按已授权范围使用官方 `o11yagentd_cloud.sh`；ECS 实例身份与 TLS 安装认证分别核实。
4. 开启 `opentelemetry,self_monitoring`，检查实际版本、运行状态及所用 OTLP 端口。**兼容兜底**：若 `o11yagentd_cloud.sh` 因逗号参数在 `oneagentctl` 解析处报错 `panic: invalid env:self_monitoring`，则改传 `--o11yagent.pipeline_template_modules opentelemetry` 重新拉起，核对 `o11yagent_cloud` 在线、`4317/4318` 监听正常且 `integration-center.agent.list`（`deploy_env=ecs`）心跳在线。只有 `self_monitoring` 不能接收应用数据。已有 collector 修改模块时保留原环境和其他模块，评估共享流水线中断；检查输出在工具内脱敏。
5. TLS 按 [日志手册](tls-logging.md)准备/复用 LogCollector，核对健康、机器标识和采集授权。CM 基础指标按元数据确认是否需主机组件；VMP 自定义指标按实际设计准备 exporter、内网接口和托管采集网络。只执行计划需要的组件动作。
6. 在约定的有界窗口核验版本、健康、模块和网络，保存退出状态与时间。失败先保留现场证据，不无界重装或等待应用出现。

VMP 的 `metrics_collector.py` 已有 Prometheus 时保留二进制；缺失时，有 apt-get 使用原包安装路径，无 apt-get（如 CentOS/RPM 主机）使用官方 Linux amd64/arm64 release，HTTPS 下载并核对官方 SHA256 后只提取两个常规二进制。默认 release 为 3.5.0，可通过 `vmp.prometheusVersion` 指定版本，该参数仅影响无 apt 的首次安装。实际 `--help` 有 `--agent` 时采用该参数，否则仅在帮助包含 feature 与 Agent 存储参数时使用 Prometheus 2 的 `--enable-feature=agent`；不支持时在写入新 unit 前失败。保留实例身份写入桥与健康探测，不用安装成功代替数据到达。参数依据：[Prometheus 3.5 源码](https://github.com/prometheus/prometheus/blob/v3.5.0/cmd/prometheus/main.go)；下载与校验和来自同一官方 release。

输出组件准备记录和 volcengine-app-deploy 所需启动配置绑定。APMPlus 原生 `collector_ready` 只表示采集端就绪；日志、指标、Trace 和告警的数据状态仍待应用接入。独立组件准备到此结束；完整应用交付在必需组件就绪后进入 volcengine-app-deploy。

## 阶段二 · `configure-app`

### 核对发布与运行方式

先读取 volcengine-app-deploy 的实际版本、启动/请求时间窗、配置及实例映射。cp_release.py `status=application_ready` 且实际首发版本已知、Webhook 未触发时，主 Agent 默认直接 fresh context 派发服务验证、安全、唯一 configure-app 三路，不等流水线终态；服务工人兼入口与锁内 --test-only，观测工人不是第二个业务测试者。观测工人独占 `.runtime/ops/`、`.runtime/observability/` 及观测上下文/报告，沿既有 onboard.py 和 resolved context 统一处理日志/指标/新 Span/告警/联系人/看板，不重复写入或嵌套 spawn。CP 首发前正式端点、实际角色及必需 collector/运行时须已就绪，SDK/探针与启动参数沿 volcengine-app-prepare；只补缺项，不重复注入或重启。运行时/参数/环境/启动变更先报主 Agent，暂停受影响测试/扫描，由 CP owner 更新并冻结基线后定向复检；云助手不直接注入或重启业务，固定基线扫描中不并行重启。公网文字及原必选触发前检查通过后主 Agent 最后路由 trigger-only，首发证据不验证改变后的流水线 Artifact。

| 运行方式 | 执行路径及边界 |
|---|---|
| Linux/systemd | 云助手只读核验完整 `.service` unit 与有效参数；将所需环境、drop-in 和探针合入 CP 启动配置或固定 TOS 包，由 volcengine-app-deploy 发布，避免环境文件覆盖。 |
| 缺 SDK、版本不兼容或网络未验证 | 回 volcengine-app-prepare 补齐并测试制品，或记录当前未支持；不能声称官方主机自动注入覆盖缺 SDK 的应用。 |

应用与 Collector 同机运行时 `127.0.0.1` 指向本机，按实际部署选择受控 collector 地址并实测协议与可达性；不为 OTLP 或 `/metrics` 放开公网。验证应用实际读取 `OTEL_RESOURCE_ATTRIBUTES`，以启动时间及当前实例定位数据。

systemd 的业务环境文件和 CP 通用环境变量禁止重复定义 `OTEL_*`；独立观测环境文件由 drop-in 的 `EnvironmentFile=` 在业务文件之后加载。环境文件覆盖 `Environment=`，文件名靠后不能改变优先级。现有[接入脚本](../scripts/observability-onboard/README.md)在写入前拒绝重复变量，修改后 reload/restart，并在执行器内部核对实际进程环境；涉及业务服务时必须先按上述主 Agent/CP owner 协调边界处理，不能与固定基线验收/扫描并行执行。只返回端点协议、主机、端口与匹配结果，不输出认证头、端点路径或凭据路径。仅配置来源存在、服务 active 或 CP 发布成功均不足以验收，须继续确认本轮新应用 Span 到达。

The historical `runtime.env` override is already fixed by the private 0600
environment file, duplicate-source guard and effective-process check. A later
CP startup omitting that file is a separate business-configuration gap: the CP
owner must preserve and load the observation file prepared by
`onboard.py prepare-collectors` before the first business start, with
`daemon-reload`, rather than repair it by a later observation-worker restart.
Reuse the existing
[protocol and startup contract](../scripts/observability-onboard/README.md#startup-configuration-contract);
do not print AppKeys, headers or environment contents.

### 按能力配置

| 能力 | 操作与配置读回 |
|---|---|
| 应用监控/RED | 确认 APMPlus 调用指标或 VMP 指标来源，绑定服务、环境、实例及工作区；CM 主机资源指标单独记录，避免重复采集同一指标。 |
| Trace（完整 OPC 上云必选） | 核对 SDK/语言探针、OTLP 协议/地址、workspace、采样、实例属性及进程有效参数，确认业务健康和导出限额。**ECS 写入 401 兜底**：若 `o11yagent_plugins.log` 持续报 `401 Unauthorized`（常见于 ECS 默认角色 `ServiceRoleForVolcECS` 仅含 `cloudmonitor/ecs/vmp:RemoteWrite`、不含 `apmplus_server` 权限），保留 `o11yagentd` 维持集成中心主机心跳，通过 CP 配置将应用 OTLP 切换为 APMPlus 官方内网 **gRPC `4317`** 直连（`OTEL_EXPORTER_OTLP_PROTOCOL=grpc`、`OTEL_EXPORTER_OTLP_ENDPOINT=apmplus-<region>.ivolces.com:4317`、`OTEL_EXPORTER_OTLP_HEADERS=x-byteapm-appkey=<受控配置引用，禁止打印>`；注意直连 HTTP `/v1/traces` 会返回 `400 Bad Request`），由 volcengine-app-deploy 发布后以 `service.instance.id` 验收本轮 Trace。 |
| TLS 日志 | 核对实际源、LogCollector、机器组、规则、解析、主题、索引和保留；source 范围精确到本应用及已授权入口。 |
| APMPlus 日志 | 核对语言 logging 插桩、OTLP handler/exporter、级别和传播配置。Python 的 stdout/print 或仅注入 trace_id 不证明日志已经上报。 |
| VMP 业务指标 | 核对受控端口/路径、频率、实例/标签/子网筛选、实际接入任务和目标列表；默认关闭子网过滤可能发现所选 VPC 的所有子网，不根据选中子网推断范围。 |
| 告警/看板 | 按数据源绑定规则、阈值、持续时间、无数据行为、范围、通知策略与必要面板，读回实际对象及版本；联动 DevOps Agent 自动值守时按 [ECS 告警规则与告警值守](alert-watch.md) 与 [ECS 弹性伸缩与扩容值守](as-scaling.md) 执行。 |

### 当前 CLI 执行边界

以下是 OPC 当前使用的执行边界；实际可用操作与字段始终以生产安装后的本机 `veops-cli schema <product>` 为准。

| 动作 | 可用路径与禁止替代 |
|---|---|
| ECS 探针发现 | `integration-center.agent.list` 支持 `deploy_env=ecs`；按 region 和真实 AgentId 查询，不能传 ECS 实例 ID 冒充 AgentId。 |
| 主机采集端安装 | 通过已核验云助手在目标 ECS 执行官方安装脚本；当前 veops-cli 没有主机安装写操作。 |
| APMPlus 自动注入配置创建 | VKE Pod 自动注入配置以实际 schema 或控制台为准，不能用于 ECS（systemd）。 |
| TLS 采集配置 | 当前 schema 支持规则/主题/索引读回及日志查询，不提供采集规则创建。使用已核实产品 CLI/API 或控制台完成缺失动作。 |
| VMP ECS 采集任务 | 不提供 ECS 采集任务创建；内嵌 VMP 手册用于指标/费用/配额诊断，采集任务在控制台核对。 |
| 告警通知对象 | 适用规则和通知策略按 schema 操作；可观测接入脚本从本地 0600 `alert.contactFile` 创建/复用联系人、联系组并绑定策略（报告脱敏，激活由收件人点击验证链接）；Webhook 新建仍走控制台。 |
| DevOps Agent 告警值守与 AS 扩容 | 先运行 `veops-cli schema devops` 与 `veops-cli schema as` 核对运行时能力；支持时分别按 [ECS 告警规则与告警值守](alert-watch.md) 与 [ECS 弹性伸缩与扩容值守](as-scaling.md) 执行（写操作需 `VEOPS_READ_ONLY=false` 与 `--allow-write` 且不接受 `--extra-headers`），不支持时标 `missing_capability`。 |

可用执行器必须先核对真实帮助/API、目标、权限及有效授权。执行器缺失时标 `manual_required` 或 `missing_capability`，给出具体待办和回填依据，不编造命令、不将查询写成创建成功。控制台完成的对象也要读回目标与配置再计入生效。

## 数据验收

与入口/安全/后台核心工人共享本轮业务证据引用、request_id/trace_id 和时间窗，优先复用 cp_release 的有效真实业务证据，避免重复付费请求或写入用户数据。将制品、配置、启动时间、当前实例与各数据源关联。

| 能力 | 数据已验证的依据 |
|---|---|
| Trace（完整 OPC 上云必选） | 本次启动后、属于当前实例且对应本轮请求的 Span/trace_id；服务列表或历史同名数据不足以判成功。 |
| TLS/APMPlus 日志 | 本轮日志命中实际主题/服务，关联 request_id 和适用 trace_id，字段脱敏且采集源一致；两个日志目的地分别验证。 |
| 应用/主机指标 | 当前服务或 ECS 实例在本轮时间窗的数据、正确维度及适用的业务变化；主机指标不能替代应用 RED。 |
| 看板 | 正确数据源和范围的面板能显示本轮数据，记录查询/面板位置。 |
| 告警 | 配置读回和规则求值分别有证据；实际触发、恢复、通知送达分别验收，不能从规则存在推断通知成功。 |

`--require-data` 或 onboard.py 成功不自动保证本轮新 Span 到达，观测工人仍须沿已有查询能力实际核验，报告只按实际结果。无流量时记录“待流量验收”；有流量无可归属数据时检查模块、网络、采集范围、索引、SDK 和时间窗后记录证据不足。查询报错记录查询失败。通知演练由 volcengine-app-ops 在明确授权的目标和渠道执行，内嵌告警配置 Skill 的读回不承担实际投递验收。

Final receipt uses standalone `onboard.py verify --require-data` on the existing
resolved context after the LAST pipeline/business restart, not another
configure-app/apply/all. The readback requires the configured workspace,
service, current `instance_id` and Span time at or after final verify begins.
Its one local GET burst is not another model test; it only works when the actual
SDK instruments and samples that route. Reuse initial functional evidence,
but never count initial Spans as post-restart receipt. Configuration-only
success is not data receipt.

```bash
python3 onboard.py verify --context /path/to/project/.runtime/observability/context.resolved.json --require-data
```

No ephemeral-role flag is enabled by default. This final step is
configuration-read-only: host probes and lightweight GETs are permitted, but
no application configuration/restart or resource creation is performed.

## 报告与结束边界

对每个能力记录适用性、目标/版本、实际动作、三层状态、检查时间、证据、缺口及下一步。按层分别统计，不能将一个绿色状态同时用于组件、配置和数据。

| 层次 | OPC 状态口径 |
|---|---|
| 组件准备 | 未执行、已就绪、失败、现场状态待确认 |
| 应用配置 | 未执行、配置已生效、失败、当前未支持 |
| 业务数据 | 待流量验收、数据已验证、证据不足、查询失败 |

保留官方 APMPlus 原生枚举及原始证据引用，OPC 的三层字段在独立报告中组织。未执行/现场待确认的事项放“尚未实施范围”，不混入已完成统计；已执行失败或证据不足保留在对应验收记录。未支持、缺权限、缺执行器与无流量须写明原因。不适用项给出需求依据，不计为数据验证通过。

入口/安全不等待观测完成才开始；观测工人将配置与本轮真实数据结果、上下文/报告路径和具体阻塞以短摘要交主 Agent，必需能力未完成不给整体成功结论。工人结束后移交上下文写入权，主 Agent 才汇总最终报告/索引并写 `service-context.delivery` 最终字段。报告、下载文件和摘要采用同一口径；只保存非敏感绑定与脱敏证据，凭据使用受控引用。
