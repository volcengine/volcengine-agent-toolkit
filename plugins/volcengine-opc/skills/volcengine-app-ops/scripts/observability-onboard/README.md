# OPC 可观测接入脚本（观测采集准备 + 应用观测接入 + 告警）

把 TLS 日志、VMP 指标、APMPlus Trace 接入，以及基础告警规则，固化成参数化、幂等的脚本。云资源创建完成后，
注入上下文参数执行**一条命令**，即可完成采集端安装/对齐、告警规则创建/对齐与三层验证，不需要额外手工步骤。

## 一条命令闭环

```bash
# 1. 从部署记录填写上下文（模型只注入实例、地域、应用信息）
cp context.example.json context.json

# 可选：告警联系人放在本地 0600 文件，上下文只写文件路径
cat > observability/alert-contacts.json <<'JSON'
{"contacts":[{"name":"oncall","email":"oncall@example.com"}]}
JSON
chmod 600 observability/alert-contacts.json

# 2. 预检（只读）
python3 onboard.py plan --context context.json --ephemeral-readback-role

# 3. 一次接入：建云对象 + 安装/对齐 + 三层验证 + 临时只读角色自动清理
python3 onboard.py all --context context.json --provision --ephemeral-readback-role --require-data
```

已有告警规则、只需要补联系人或通知策略时，单独执行：

```bash
python3 onboard.py contacts --context context.json
```

`--provision`（或上下文里写 `"provision": {"enabled": true}`）让脚本先从零创建观测侧对象，只需要
`instance.id`、`region` 和应用信息：TLS 工程/主题/索引/机器组/采集规则、VMP 工作区、采集器 IAM 策略与角色绑定。
建完后把 ID 写回上下文（默认 `<workdir>/observability/context.resolved.json`，可用 `--resolved-out` 指定），
再交给 plan/apply/verify。所有对象按精确名称查找，重跑复用已有对象，不会重复创建。

`all` 依次执行 `plan → apply → verify`；报告给出每阶段耗时、`withinBudget`（300s）、
失败组件与 `error_code`。退出码 `0` 表示全部必需项通过，`1` 表示有失败项。`--skip-alerts` 可跳过告警段，
只做采集端接入（如应用尚未产生流量）。

`--ephemeral-readback-role`：本次运行内自动创建仅含 9 个 TLS 读动作（限定到本项目及主题）和 2 个 APMPlus 只读动作的临时角色，
`sts:AssumeRole` 后做云端读回，结束（含异常退出）时删除角色与策略，并用 `GetRole` 404 复核。
`--require-data`：把“TLS 日志命中”“VMP 序列 > 0”“APMPlus 有本轮应用 Span”提升为必过项，用于发布后的接入验收；
只准备采集端、应用尚未产生数据时可省略。APM 的判定只认应用自己导出的 Span：脚本自发的 `opc.probe`
不计入，且 Span 必须属于当前 `instance.id + "." + app.service`，起始时间不早于最终 verify 开始，
因此首发或流水线重启之前的 Span 不会让最终检查假通过；
verify 只向应用发送一批本地 GET `/` 请求触发真实 Span（默认 10 次，按应用采样率调整
`timeouts.apmWarmupBurst`；lingtu 的 `TraceIdRatioBased(0.1)` 下单次请求大概率不出 Span），
并最多等待 60s 让批量导出落库。

### Startup Configuration Contract

The previous `runtime.env` override is already guarded: `EnvironmentFile=` wins
over `Environment=`, external duplicate `OTEL_*` definitions are rejected, and
the effective main-process environment is checked. A CP startup that omits the
private file is a separate business-startup defect, owned by the CP worker.
Before the first business start, execute the existing entrypoint:

```bash
python3 onboard.py prepare-collectors --context context.json
```

This phase prepares only the missing first-start APM binding, not a full
collector install or reprovision. It resolves the workspace AppKey if absent,
uses `apm_collector.py:environment_values` and the same private-file writer to
create/update `/etc/systemd/system/<unit>.d/20-opc-otel.env` (0600), then exits
before inspecting any app unit. No unit or process needs to exist. It writes no
drop-in or second environment file, performs no application configuration,
restart, endpoint probe, data wait or alert action, and creates no readback role.
It uses the existing ECS cloud-assistant renderer and reports `prepared` with
`dataVerified=false`, not application readiness.

The context needs `instance.id`, `region`, `app.service`, and the planned
`app.serviceUnit`; `apm.workspace`, `apm.protocol`, `apm.endpoint` and a private
`apm.appKey` may be supplied as usual. TLS/VMP IDs and a collector role are not
required for this OTEL-only phase. Keep AppKeys and file contents private.
CP must preserve the prepared file, load it with `EnvironmentFile=` after the
business file, and run `daemon-reload` before the first business start.
Do not rely on exporting variables in the shell that calls `systemctl start`.

`apm.protocol` defaults to the existing `http/protobuf` path. Its `apm.endpoint`
is the common base; the helper appends the workspace AppKey once and removes a
supplied trailing `/v1/traces`. The HTTP SDK adds `/v1/traces` for traces.
A signal-specific `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, when business code uses
one instead, is already the full traces URL: no second suffix. Do not mix the
two sources. For the documented direct gRPC route, explicitly set
`apm.protocol=grpc` and the actual gRPC endpoint/transport (4317, no HTTP path);
the helper sets `OTEL_EXPORTER_OTLP_HEADERS=x-byteapm-appkey=<resolved AppKey>`.
HTTP/4317 and gRPC/4318 or HTTP paths are rejected. No gRPC library is installed
and no synthetic gRPC probe is emitted; configuration readiness is not receipt.

`apply` without `--require-data` does not wait for
data, but it still configures all three components and may restart the business
unit, so it is not an application-free collector-preparation command.
`provision` only prepares TLS/VMP/IAM resources, not APM application startup.
After the last pipeline/business restart, use standalone verification with the
existing resolved context (no ephemeral-role flag by default):

```bash
python3 onboard.py verify --context /path/to/project/.runtime/observability/context.resolved.json --require-data
```

It performs no configuration writes or application restart; host probes and
lightweight local GETs are permitted. Reuse the initial functional
request evidence; final GET traffic is lightweight and must actually be
instrumented by the SDK. No extra paid model call is needed. If GETs are
excluded or unsampled, receipt stays unverified. Never use an initial Span as
post-restart evidence or rerun `all`/`apply` just to perform final receipt checks.

`deprovision`：按反向依赖顺序删除本上下文创建的 TLS 规则/机器组/主题/工程与 VMP 工作区，
并从实例角色上摘下、删除本命名空间的 `*-collector-runtime` 策略；角色本身和实例绑定保留（实例凭据依赖它），
报告里 `roleRetained` 说明原因。默认 dry-run，需 `--allow-delete` 才执行；`--keep-objects` 只撤 IAM 附加、
保留 TLS/VMP 对象（用于保留证据的环境）。用于回收临时验证环境。

```bash
python3 onboard.py deprovision --context ctx.json              # 列出会删哪些对象
python3 onboard.py deprovision --context ctx.json --allow-delete
```

`teardown`：只删除与当前上下文规则名完全一致的告警规则（默认 dry-run 列出目标，需 `--allow-delete` 才执行），
删除后按 ID 复读确认已不存在；通知策略与其它规则不动。用于临时验证上下文和回滚。

联系人、联系组和通知策略是账号级共享对象，`teardown` / `deprovision` 不会自动删除，避免误删其他应用仍在使用的
接收人或策略。临时验证请使用唯一 `namePrefix`，在确认没有其他规则/策略引用后，按报告中的 ID 单独清理联系组和策略；
联系人可能被多个组复用，默认保留。

```bash
python3 onboard.py teardown --context ctx-alertcheck.json              # 只看会删哪些
python3 onboard.py teardown --context ctx-alertcheck.json --allow-delete
```

已有只读角色时用 `--tls-role trn:iam::<acct>:role/<name>`，或环境变量
`VOLCENGINE_ACCESS_KEY/SECRET_KEY[/SESSION_TOKEN]` 提供读回凭证。

## 覆盖范围

| 能力 | 脚本动作 | 验证证据 |
|---|---|---|
| TLS 日志 | 官方 LogCollector 安装（`ECSRoleProvider` + `level Info` 直接规避两个已知坑）、双配置对齐、systemd 限额、按需重启；云端读回走已安装的生产 `veops-cli`（`tls.topic.list`/`tls.index.get`/`tls.search`） | 服务 active、配置枚举正确、主题/索引读回、云端日志检索命中 |
| VMP 指标 | prometheus agent + 仅回环写代理（实例角色短期凭证）、按需 apt 安装、配置变更才重启 | 抓取 target `up`、VMP 写入探测 200/204、PromQL 返回序列 |
| APMPlus Trace | 读取工作区 AppKey，写独立 `20-opc-otel.env`（0600）并用 `20-opc-otel.conf` 的 `EnvironmentFile=` 加载；拒绝其他来源重复 `OTEL_*`，daemon-reload/重启后检查实际进程环境，发送探针 Span 并请求应用触发真实 Span | 进程环境与受控文件一致、单元 active、探针 HTTP 2xx、`apmplus-server.span.list` 读回本轮应用 Span（探针 Span 与历史 Span 不计入） |
| 告警联系人 | 从本地 0600 `alert.contactFile` 读取姓名/邮箱/手机；按姓名幂等创建联系人、按 `alert.contactGroupId` 复用已有组或按 `<namePrefix>-contacts` 创建组、把联系人加入组、把组绑定到通知策略；报告只保留 ID、脱敏邮箱和激活状态 | 联系人/联系组/策略读回；`EmailActivated` / `PhoneActivated` 决定 `alerts_contacts_activated`；未激活时明确返回 `pending_verification`，不伪造送达 |

业务 `runtime.env` 和 CP 通用环境变量只管理业务配置。`EnvironmentFile=` 覆盖 `Environment=`，不能依靠更晚命名的 drop-in 改变此优先级；多个环境文件按加载顺序覆盖，但脚本仍在写入前检查其他环境文件和 unit/drop-in 的重复 `OTEL_*`，发现冲突返回 `APM_ENV_CONFLICT`，只列变量名。旧版插件自己的 `20-opc-otel.conf` 可迁移，不视为外部冲突。发布保留同目录观测环境文件，避免下一次 CP 启动重新写入本机端点。

配置就绪检查读取 `/proc/<MainPID>/environ`，只返回端点协议/主机/端口及匹配结果；不返回完整环境、认证头、AppKey 或凭据路径。实际环境不可读取或不匹配即失败，不能用 `systemctl show -p Environment` 代替。配置 ready 不等于数据验收通过；完整接入继续使用 `--require-data` 查询本轮真实应用 Span，未完成读回时 Trace 保持未验证。

### provision：从「只有 ECS 和服务」开始

`--provision` 补齐了此前由 infra Terraform 负责的对象，脚本用 Cloud Control API（Terraform provider 用的同一套
接口）创建 TLS 工程/主题/索引/机器组/采集规则，用 VMP 原生接口创建标准工作区（`vmp.standard.15d`），
用 IAM 接口创建按主题限定的采集策略并绑定到实例角色：

| 对象 | 幂等键 | 创建接口 |
|---|---|---|
| TLS 工程 / 主题 / 索引 | 工程名 / 主题名 / 主题 ID | `ve cloudcontrol CreateResource`（`Volcengine::TLS::*`） |
| TLS 机器组 / 采集规则 | 机器组名 / 规则名 | 同上（`HostGroup`、`Rule`） |
| VMP 工作区 | 工作区名 | 同上（`Volcengine::VMP::Workspace`） |
| 采集器 IAM 策略 | `<ns>-collector-runtime` | `ve iam CreatePolicy/UpdatePolicy/AttachRolePolicy` |
| 采集器 IAM 角色 | 实例已有用户角色优先 | `ve iam CreateRole` + `ve ecs AssociateInstancesIamRole` |

实例角色以 `DescribeInstancesIamRoles` 为准：`DescribeInstances.IamRoleName` 不返回实例角色，按它判断会在已有角色
的主机上再建一个角色，而实例实际只保留原角色，采集器就写不进新主题。现在脚本优先复用实例已绑定的用户角色，
只把限定到新主题的策略附加上去，因此同一台 ECS 可以先后接入多个命名空间。

新建主题和工作区需要一轮采集周期才有数据，而告警的指标发现依赖已有序列；`apply` 在 `--require-data` 下会等待
首个序列与首条日志（默认上限 120s，`timeouts.dataReady` 可调），再创建依赖指标的告警规则。

剩余范围：联系人的邮箱/手机验证链接必须由收件人点击一次，这是云监控的身份校验，脚本无法代替；首次运行会创建联系人并返回
`pending_verification`，点击验证邮件/短信后重跑 `verify` 即通过 `alerts_contacts_activated`。VMP 看板不在本工具范围内；
应用侧 SDK 注入与 OTLP 参数仍由 volcengine-app-deploy 通过 CP 发布。

## 设计要点

- **单入口**：`onboard.py` 是唯一入口，主机模板在 `host/`，由脚本渲染成云助手命令下发；不需要在 ECS 上手工执行步骤。
- **复用现有能力**：TLS 读回、告警规则、指标查询统一经 `veops.py` 调用已安装的生产 `veops-cli`，不维护自研签名客户端；
  临时角色凭证只经子进程环境变量传递，不进 argv。主机侧只用官方安装器（LogCollector）和官方 OTLP 端点，
  唯一的自研主机组件是 VMP 回环写代理——官方 remote write 只支持在 `prometheus.yml` 里落 AK/SK，
  而实例角色凭证需要 SigV4 + `X-Security-Token`，该代理用于避免在主机上保存长期密钥。
- **幂等**：按「二进制/单元是否存在 + 配置文本是否一致 + 服务是否 active」判断，无变更时零写入、零重启。
- **并行**：三个组件各自一条云助手命令并发执行，总耗时由最慢组件决定。
- **已知坑内置**：`role_provider` 必须是 `ECSRoleProvider`（`ecs` 会让守护进程崩溃）；日志级别必须是 `Info`；
  O11yAgent 的 APMPlus 内部 flusher 在本环境持续 `401 Unauthorized`（端口正常但数据不入库），
  因此 APM 走官方 OTLP 直连端点，以 Span 读回为准而不是端口监听；`tls.topic.get` 对非默认 project 的主题返回空列表，读回改用 `tls.topic.list` 按项目过滤。
- **下载韧性**：官方安装脚本下载 urllib 失败时回退 curl，并记录 `download_method` / `download_attempts`。
- **失败可见**：每个组件独立返回 JSON，失败带 `error_code`；阶段级异常也转成结构化报告，不会只抛堆栈。
- **凭证不落盘**：STS 凭证只在内存中使用，报告不包含密钥；临时角色名与删除结论写入 `readback` 字段。
- **告警幂等收敛**：按稳定规则名比对，缺失即建、漂移即原地更新（同 ID）、无变更不写入；指标名从 VMP 工作区
  自动发现 `*_requests_total` / `*_request_seconds_bucket`，可用 `alert.metrics` 显式覆盖。
- **联系人失败前置**：联系人/联系组已配置但通知策略绑定失败时，`apply` 在创建规则前返回
  `ALERT_CONTACT_BINDING_FAILED`，不落一套没有有效接收目标的告警规则；外部指定的策略保持原样，不静默改写。

## 本地测试（离线，无云调用）

告警模块 `alerts.py` 的逻辑用内存后端替身覆盖，不发起任何 `veops-cli`/网络调用：

```bash
python3 -m unittest discover -s skill/volcengine-opc/tests -p "test_*.py"
```

`tests/test_observability_onboard_tls_read.py` 共 21 个用例，用假 CLI 记录 argv/环境并回放固定信封，覆盖：topic/index/search
信封映射、`--no-save` 与 `limit` 参数、临时输入文件清理、凭证只走环境变量不进 argv、`--allow-write` 仅在写操作出现、
瞬时 `UPSTREAM_TIMEOUT`/空列表重试一次、持续失败两次后报错、非 JSON 输出与空 `data` 不崩溃。

`tests/test_observability_onboard_alerts.py` 共 72 个用例（40 个规则/策略 + 32 个联系人），覆盖：规则名/指标名派生与
缺失跳过、VMP/CloudMonitor 漂移检测（PromQL、Levels、阈值、enableState）、`plan` 的 create/no-op/enable、
`apply` 的 create/原地 update（复用同 ID）、`verify` 的序列解析（`data.data.result` 回归用例）、缺失规则判失败、
通知策略查找/创建与 `unconfigured` 送达标记。对抗性用例专门尝试打破收敛与安全边界：

- 阈值以字符串回显（`"0.05"` vs `0.05`）不得误判为漂移；
- 规则被停用后必须走专用 `alert.rule.enable` 重新启用（`alert.rule.update` 不含 enableState，单靠它不会收敛）；
- 启停漂移叠加配置漂移时两者都要执行；
- 通知策略创建返回空 ID 时 `apply` 立即失败，绝不创建无 `NotifyPolicySource` 的规则；
- 指标名歧义（`demo2_requests_total` vs `demo_requests_total`）优先精确前缀；
- PromQL 求值报错判为失败规则；
- 单条规则 disabled、`alert.enabled=false` 整体跳过、超长 `namePrefix` 截断后名称仍唯一、重复 `apply` 不重复建。

全量 274 个用例通过（含告警 72 + TLS 读回 21）。

## 实测基线（lingtu，cn-beijing，1 台 ECS，2026-12-07）

| 场景 | 命令 | 总耗时 | 结果 |
|---|---|---|---|
| 冷路径（重跑官方安装器 + 修配置 + 重启 + 三层验证 + 告警） | `all --reinstall --ephemeral-readback-role` | ~36s | 8/8 检查通过，TLS 日志命中，VMP 10 条序列，4 条告警规则就绪 |
| 幂等复跑（无变更） | `all --ephemeral-readback-role` | 24.3s | 8/8 通过，4 条告警规则全部 `no-op`，零写入零重启 |
| 严格验收（数据必过） | `verify --require-data --ephemeral-readback-role` | 11.9s | 8/8 通过，`alerts_configured=true` |
| 告警漂移自愈（CPU 阈值 80→90→80） | `apply` | 7.0s | 检测 `threshold` 漂移，原地 `update` 同一规则 ID，恢复后 `no-op` |
| 负向测试（不存在的实例 ID） | `plan` | 6.7s | 退出码 1，`error_code=ECS_COMMAND_FAILED`，角色仍被删除 |
| 上下文直填联系人（复用默认告警联系组） | `contacts` | 3.8s | `created=1`、`inGroup=true`、`explicitGroup=true`，报告只有 `i***@example.com`；删除后联系人与组成员均归零 |
| 联系人闭环（新前缀，真实云新建联系人/联系组/策略/4 条规则） | `all --ephemeral-readback-role --require-data` | 32.6s | 13/13 检查通过，`alerts_contacts_bound=true`，联系人如实报 `pending_verification`（未点验证邮件）；`teardown --allow-delete` 删除 4 条规则后无残留 |

目标预算 300s，实测最慢约 36s；每轮结束 IAM 中 `opc-obs-readback-*` 角色与策略均为空（已复核）。
真实空机器会多出 prometheus 的 apt 安装（约 20–40s），仍在预算内。

## 前置条件

- 目标 ECS 已绑定采集实例角色（TLS 写入 + VMP RemoteWrite），且云助手可达。
- 应用暴露 `/metrics`，日志写入 `logGlob` 指定路径。
- 使用 `--ephemeral-readback-role` 需要当前调用身份具备创建/删除 IAM 角色与自定义策略的权限；
  不具备时用 `--tls-role` 复用已准备的只读角色。
- 告警段需要 `veops-cli` 具备 `alert.rule.*` / `alert.notification-policy.*` / `alert.contact.*` /
  `alert.contact-group.*` 权限；`alert.notificationPolicyId` 留空时脚本按 `<namePrefix>-alerts` 自动查找或创建通知策略并绑定联系组。
  配置了 `alert.contactFile` 时，脚本还要求 `alert.contact.create` / `alert.contact.update` 权限。

### 告警上下文（`alert`）

```json
"alert": {
  "enabled": true,
  "projectName": "default",
  "aggregationPolicyId": "sys_default",
  "notificationPolicyId": "",
  "contacts": [],
  "contactGroupId": "",
  "contactFile": "observability/alert-contacts.json",
  "contactGroupName": "",
  "requireDelivery": true,
  "namePrefix": "opc-my-app",
  "metrics": { "requestsTotal": "", "latencyBucket": "" },
  "rules": {
    "http5xx":    { "enabled": true, "threshold": 0.05, "for": "5m", "level": "P1" },
    "latencyP95": { "enabled": true, "threshold": 2,    "for": "5m", "level": "P2" },
    "unavailable":{ "enabled": true, "threshold": 1,    "for": "2m", "level": "P1" },
    "cpuHigh":    { "enabled": true, "threshold": 80,   "level": "warning" }
  }
}
```

- `metrics.requestsTotal` / `metrics.latencyBucket` 留空时，脚本从 VMP 工作区自动发现匹配 `*_requests_total` /
  `*_request_seconds_bucket` 的指标；找不到时对应规则记入 `skipped` 并在报告中说明原因，不静默跳过。
- 联系人是默认建议项而非门禁：不配置 `contactFile` 时 `verify` 仍然通过，`notification.recommendation` 与报告 `advisories` 给出 `ALERT_CONTACTS_NOT_CONFIGURED`，提示告警暂无收件人；配置后绑定与激活才进入必过项。
- 联系人来源二选一：上下文 `alert.contacts`（用户输入，格式 `[{"name":"oncall","email":"oncall@example.com","phone":""}]`，
  手机可省略），或本地 0600 `contactFile`（相对路径按上下文文件目录解析，也可用 `OPC_ALERT_CONTACT_FILE`，格式同上）。
  两者同时配置时脚本直接拒绝，避免两个来源不一致。命令行与报告都不出现完整地址，报告里是 `oncall`、联系人 ID 和
  `o***@example.com` 这类脱敏值；文件权限不是 0600/0400 时脚本直接拒绝。用上下文直填时建议把上下文文件也设为 0600。
- `contactGroupId` 非空时直接复用该已有联系组，不创建第二个组；`contactGroupName` 留空时使用 `<namePrefix>-contacts`。
  已有组会保留原有成员，只追加本次联系人。同名联系人的邮箱/手机与文件不一致时脚本拒绝继续，避免把告警静默改投到另一个地址。
- `notificationPolicyId` 留空时按同名策略查找，缺失则创建并绑定 `alert.contactGroupId`（未给则用账号默认联系组）。
- 告警配置读回、PromQL 求值（序列数）、联系人激活、实际触发/送达分别记录：脚本保证规则、策略、联系组和绑定；
  `alerts_contacts_activated` 只有在所有配置联系人都至少有一个渠道激活时通过。`requireDelivery` 默认 `true`，
  未点击验证链接时 `all` 会以 `alerts_contacts_activated=false` 失败并给出 `pending_verification`；设为 `false` 可把激活作为告警项继续。
