---
name: volcengine-app-deploy
description: 使用已上传 TOS 制品，通过脚本部署 CP 托管应用、创建流水线、验证服务并最后触发。用于首次上线、发版、恢复或回退。
metadata:
  display_name: 应用发布
  display_description: CP 服务部署和流水线创建，验证后触发。
---

# 应用发布

遵守[关键约束](../volcengine-infra-validate/references/constraints.md)。Terraform 阶段完成资源和私有 TOS 制品上传后，CP 统一调用[cp_release.py](references/cp-release-script.md)，由脚本完成工作区、主机组/ECS 绑定、托管应用、制品仓库选择或创建、流水线配置、Webhook 触发和发布终态等待。Agent 只填写入参、调用脚本、汇报及修复，不逐条执行 ve cp 创建、更新或触发。

仅出现脚本错误、pending 或缺少本次运行关联信息时读取[CP 问题排查](../volcengine-cp-api/SKILL.md)，用 ve CLI 查询对应配置、状态或日志；修复后重新执行同一脚本，不切换到手工 API 发布。

## 步骤 1 · 接收已创建资源和已上传制品

**提前试部署入口**：主 Agent 架构/规格和同方案完整报价齐备同轮询问，明确资源+候选试部署授权后云工人先创建资源。接收步骤 3/4 已实际构建归档的不可变候选、源码/构建引用、版本/sha256、CP 原启停脚本、目标运行时和依赖供应；同候选满足[源码安全检查完成条件](../volcengine-app-prepare/references/sdlc-scan.md#返工后的用户选择与完成条件) 且完成既有安全报告展示处理，资源 ready、实际成员角色绑定、必需 collector/运行时 prepared、artifact.status=uploaded/reused 后**立即调用步骤 3**，不等本地文字测试、功能确认或五类最终文档。历史仅资源同意不能扩展 CP，须补明确试部署同意，不重复同范围费用确认。候选/源码安全检查未齐仅等待发布，资源准备继续；不以空包/占位或计划代替真实候选，不称已验收。

默认 ECS 业务制品是 tar.gz，包含当前源码、必要构建输出、依赖声明及启停配置；CP 按 `DeployType=Binary` 下载并运行，不要求容器镜像、Dockerfile 或 CR 推送。服务直接使用 CP 配置的启动方式，镜像路径仅适用于原项目已采用的容器或用户明确选择的 VKE。

直接接收开发阶段已按[制品兼容要求](../volcengine-app-prepare/references/engineering-standards.md#cp-binary-制品与启停脚本)实现的启停脚本，将实际内容填入 CP StartConfig/StopConfig，保持包布局、版本、执行用户、下载目录、服务名及依赖准备一致。缺失时修复原脚本，不在发布阶段另写一套；兼容首次停止、业务包与模板测试包、`.tar.gz`/`.gzip` 和已解包文件，不增加独立预检。

消费开发的 `managed_app.AdvancedConfig.ExecUser`、绝对非根 `BinaryDownloadPath` 和真实启停 `CustomScript.Content`，新发布由现有脚本在 CP 写入前校验；已接受旧运行续查不追补必填项。显式 PORT/APP_PORT 与 app_url 有效端口、功能 URL、Terraform app_port 对齐，代理映射据实核实；不猜别名或把本地检查称为服务端契约保证。[具体边界](references/cp-release-script.md) 首发 StartConfig/systemd 加载已有 0600 OTEL EnvironmentFile，保留重复变量 guard 和有效进程检查；协议、traces endpoint、headers 沿 collector/context，不另建来源或事后重启补环境。

接收 volcengine-infra-deploy 已完成的 AS 派生 ECS/EIP、MySQL 端点、KMS 非秘密引用和 artifact.bucket/key/region/sha256，展示目标与版本。资源与 TOS 上传已在资源部署阶段完成，本阶段直接使用该 TOS 对象。依赖数据库的运行配置此时注入，不在伸缩配置中提前引用未就绪端点；部署包不包含凭据。

应用首发 TOS 业务包与流水线模板测试 Artifact 分别配置和记录。流水线严格保留前段测试制品生成/上传、后段继承输出并原生部署，不改为业务构建或 TOS 下载；运行内容按本次实际配置与版本验证，测试制品成功不等于真实业务通过。

TOS 上传失败时回 volcengine-infra-deploy 修复同一资源与对象，不在 CP 阶段补建资源或重新上传。

## 步骤 2 · 准备脚本入参

即使输入 prompt 要求“资源重新部署”“重新部署资源”“重建资源”“全部重建”“全部新建”或“不复用资源”，CP 制品实例及仓库仍选择当前账号已有可用对象，保持 `reuse_artifacts=true`；不将泛化重部署或重建要求解释为删除、重建制品库，已有可用实例时不配置 `artifact_instance_create`。工作区、机器组、托管应用和流水线仍按新任务创建，同一任务恢复沿原对象。

按[配置样例](assets/cp-release-config.example.json)填写本任务新派生 ECS、新 TOS 桶中的包和新 CP 对象。Basic 制品基础实例每账号仅一个，优先使用本账号已验证配置中的实例 ID，填 `pipeline.artifact.instance`、保持 `reuse_artifacts=true`，不配置 `artifact_instance_create` 或重复新建。已有仓库 URL 直接填入；需要选择仓库时由脚本查询、优先复用，未找到才创建。实例 ID 缺失或归属有问题时才通过 CLI 排查，不猜测 ID 或接口。后端按[ECS KMS 接入](../volcengine-app-prepare/references/volcengine-kms-ecs/SKILL.md)使用本任务实例角色自动读 Key，CP 只传本任务 KMS 引用。停止脚本兼容首次服务不存在。

工作区 VisibleUsers 与应用 UserRoles 必须同时包含当前 STS 主账号（AccountId、UserId=0）和实际 IAM 执行者（User 身份的 IdentityId），两者均显式授予应用 Administrator。脚本在创建前只读核验实际调用身份，缺失或无法映射即阻塞，不自动补成员；caller_name 与 ECS ExecUser 均不代表 IAM 身份。具体字段及旧失败任务恢复边界见[CP 发布脚本](references/cp-release-script.md#1-填写配置)。

## 步骤 3 · 部署初始 TOS，暂不触发流水线

首发前 volcengine-app-ops 交接的私有 0600 OTEL 文件及 resolved context 正式值必须真实存在且就绪，实际启停配置按业务环境文件、观测文件的顺序加载；仅声明不存在的 `EnvironmentFile` 路径不满足前置条件。具体准备方式沿已核验接入契约，未解决即阻塞首次 CP 业务启动，不发明补写命令。

```bash
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --execute
```

SKILL_DIR 为本 Skill 目录。新任务使用新的 RELEASE_DIR；选用已有兼容 PyYAML 的解释器，缺失时在项目运行目录内独立环境按 scripts/requirements.txt 安装，并用同一解释器执行脚本。脚本强制创建新工作区、机器组及 ECS 绑定、托管应用和流水线，制品实例/仓库优先复用；同一任务续跑沿用已创建对象。应用创建后等待 10 秒，完成流水线及触发器配置，等待 TOS 首发入口 HTTP 2xx 后返回 `application_ready`，**绝不自动 POST Webhook**。这只是入口就绪，不是 CP 原生首发终态或业务通过。新发布云写入前须提供有效 `functional_test` 配置和私有请求文件元数据；请求正文仅测试工人读取。

<a id="步骤-4--完成发布后启动并行收尾"></a>

## 步骤 4 · 初始应用就绪即并行收尾，流水线最后触发

资源创建、实际 ECS/EIP 就绪、CP 对象配置与初始 TOS 入口就绪后即进入并行收尾，不等待流水线触发或终态。[阶段与发布完成判断](references/cp-release-script.md)。主 Agent 仅路由：服务验证工人兼任入口检查与 `--test-only`，使用同一 RELEASE_CONFIG/RELEASE_DIR 对实际公网业务 API 执行一次真实文字请求、具体 JSON 属性非空断言，安全证据保存到已有私有 release-state.json；成功同上下文复用，不重复付费请求。该工人沿既有发布锁串行写状态，期间云 owner 不并行 execute/check/trigger 或写同一发布状态。缺失、失败、pending/unknown、请求文件或应用/配置/首发版本不匹配的证据均阻止触发，不接受手填 passed 或旁路开关。

失败按[对应阶段](references/cp-release-script.md#4-失败修复)区分：首发入口不可达先查安装与启停；首发成功但流水线部署失败查测试包兼容；流水线和应用已成功但缺运行/RecordID/版本证据时记录终态关联未完成，不笼统认定制品安装失败，也不因此重建资源或重发 Webhook。

`status=application_ready` 且实际首发版本已知后、Webhook 触发前，主 Agent 默认直接启动以下三个 fresh context 独立平级工人，不先等 configure-app 完成再启动 volcengine-app-verify：

此规则也适用于提前试部署，可与 volcengine-app-prepare 本地验证/功能确认等待并行；只记实际发布状态，不记最终功能通过。主轮次或步骤 5 暂停不取消已授权云工人；沿既有确认/execution-state 保存任务、原 CP 配置/对象/运行目录及状态，恢复先查原任务，不重复工人/apply/对象创建。新候选只补受影响 gate/验证、同目录 upload-only，再沿既有支持的 CP 修复发版路径，不承诺 cp_release 支持任意脚本配置更新。

- **服务验证（必选）**：volcengine-app-verify CLI curl/HTTP 入口检查及同配置/状态 `cp_release.py --test-only` 的一次公网真实文字操作，由同一有能力工人完成，不再单独派入口/测试工人。独占 `.runtime/verify/` 的服务证据、`.runtime/records/core-acceptance.md` 及锁内既有 release-state 功能结果，不占后台 core 结果文件，不执行浏览器、点击、截图或图片测试。
- **安全（必选）**：volcengine-app-verify 内嵌 security-penetration，沿授权范围只读扫描、补查及复核；独占 `.runtime/security-acceptance/`，返回真实结论与生成器实际 HTML/ZIP 路径。
- **观测与告警（必选，唯一写入者）**：volcengine-app-ops configure-app，独占 `.runtime/ops/`、`.runtime/observability/` 及已有观测上下文/报告；沿 onboard.py 和 `observability/context.resolved.json` 配置/核验 TLS、VMP、APMPlus 日志/指标/Trace、告警、联系人及看板，不另派重复配置或脚本工人。

架构已属于 volcengine-app-prepare 步骤 5 的必选同次预览联合验收，不列为部署后可选验收工人。实际资源/观测增量交原开发/架构 owner 回填同一 `.runtime/records/deployment-architecture.json`，用既有模板和 `render_architecture.py` 更新 HTML，交最终 `.runtime/docs/deployment-architecture.html` 给主 Agent；仅必要时 fresh context 替代原 owner，不新增串行云阶段或第四路默认验收。

只传项目运行目录和项目根目录、发布记录、实际入口、资源绑定、同一版本/实例/请求时间窗、上下文及安全证据引用和必要非秘密摘要；不 fork 父会话历史，不传源码/demo 正文、原始日志或秘密。子 Agent 不再 spawn；主 Agent 仅调度、收短状态/版本/证据引用、展示报告、确认和交接，不自行 curl/测试、扫描或重复调用观测脚本。优先复用仍运行且具备职责能力的工人；已结束工人必须 fresh context 替代，不能 send_message-resume，沿原目录/结果继续，不并发接管同一输出。宿主无独立子 Agent 能力时明确受限、请求切换支持环境，必选项保持未完成，不静默主 Agent 兜底。

入口通过后由同一服务验证工人执行上述 `--test-only`，该次公网真实文字功能通过是流水线触发硬前置，不以“后台非阻塞”略过。额外核心核验仍为原可选非阻塞范围，仅复用有效业务证据，不新增付费调用或默认工人，不嵌套派发。各路共享本次发布的安全业务证据引用、实例及启动后时间窗，观测工人不另做业务测试；测试 Artifact/HTTP 2xx 不代替业务证据，不做 UI 或图片测试。

观测操作可能改变应用运行时、启动配置或版本时，工人必须先告知主 Agent，暂停受影响验收/扫描；主 Agent 协调 CP 发布 owner 沿 volcengine-app-deploy 实施，确认新的实际最终版本后仅定向复检受影响项，禁止固定基线扫描中并行重启或发布。观测工人接到已有联系人引用直接使用；缺联系人时后台不提问，由主 Agent 沿 volcengine-app-ops 原一次可选问题询问，未提供按原 advisory 继续。告警配置与真实触发/恢复/通知送达分开记录，未经明确授权不发送测试消息。

完成原有必选触发前检查并冻结本轮运行时/版本；若观测需要改运行时，先串行完成该变更再测试/扫描固定基线，不能用旧证据触发。服务验证工人返回 `functional_passed` 并交出发布状态写入权后，主 Agent 最后路由原云工人：

```bash
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --test-only
# Above: service verification worker only. Below: cloud owner, dispatched last.
python3 "$SKILL_DIR/scripts/cp_release.py" \
  --config "$RELEASE_CONFIG" --work-dir "$RELEASE_DIR" --trigger-only
```

`--trigger-only` 只复用原 CP 对象，检查匹配功能证据和当前健康后 POST/等待本次运行、RecordID、目标版本终态；最终 `succeeded` 只表示流水线测试 Artifact 发布成功。首发 TOS 功能结果单列，不能验证改变后的制品；按原最终版本策略只定向复检受影响项，不强制全量或图片复测。已接受运行可沿 `--check-only` 只查，重复 `--execute` 仅跟踪原运行、不重建或重发；只有 `--trigger-only` 在明确失败时允许重查入口后一次重试，跨重启累计最多两次 Webhook，未知/仅超时不重发。禁止手工 Webhook curl/ve API。

主 Agent 独占 `delivery-confirmations.md`、`execution-state.json`、最终 `.runtime/docs/delivery-report.html` 和交付索引；工人只写所属结果，不改这些文件。主 Agent 展示本轮安全 HTML/ZIP 和架构等成品；观测工人结束并交出上下文写入权后，才汇总最终报告及 `.runtime/ops/service-context.json` 的 `delivery` 最终字段。完整交付须本轮实际最终版本入口 PASS、必选观测配置及真实数据到达（含本轮新 Span，配置读回/查询失败不算通过）、授权扫描及复核实际完成并生成 HTML/ZIP，再沿原报告展示规则交付。保留安全发现、执行错误和覆盖缺口，不把扫描完成写成无风险；必选证据不足不记完成，后台核心核验仍非阻塞。

**最终报告必须使用固定模板**：主 Agent 生成首份草稿前，亲自读取[交付报告规范](../volcengine-app-verify/references/delivery-report.md#输出与模板)与[原始模板](../volcengine-app-verify/assets/delivery-report.html)，以原模板为输入，仅替换 `{{FIELD}}` 占位符；不能从空文件手写 HTML、另设计 CSS 或删改模板模块，也不能用工人已读规范代替主 Agent 读取。每次更新仍从原模板和当前字段映射生成。按规范完成模板一致性、资源/费用/用时行及相对链接核对后才展示和记录完整交付；正文可见不等于模板符合要求。模板缺失、无法读取或核对未通过时保留准确待办，不另写页面兜底，不标记完整交付。

报告草稿随已返回的资源、费用、架构和报告引用增量更新，不等全部工人结束才整理，未齐项保持待验证。最后一次实际 CP 流水线/业务重启或基线变更后，由原工人仅做一次受影响最终复检：唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置或重启应用；轻量 GET 必须经过真实应用 HTTP 埋点，读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span，不用 Collector `fakeSpan`、首发/历史 Span 代替，不追加付费文字生成、全量 core 或源码审计。制品变化仍须重查受影响安全/核心项，旧业务 proof 不验证新 Artifact；无可归属新 Span 或查询失败不通过，全部必选证据与联合接受齐备后主 Agent 一次最终汇总。

由既有脚本结果传递实际 ID、版本与入口，不新增交接契约、独立预检或全量后置测试。不把独立测试服务成功扩展为数据库业务、KMS 或观测接入通过。

完整交付另须 volcengine-app-prepare 一次本地文字验证、用户功能/架构联合接受及五类最终产物（含源码和最终架构）；已接受候选与当前实际发布版本/摘要须对应且所有必选上线证据绑定同一候选。TOS 首发与模板测试 Artifact 分别记录，若当前仅测试 Artifact 成功，不能代替已接受业务候选的最终验收。失败保留真实阶段/status/state，不宣称最终完成或删除重建；同对象/运行目录恢复、明确失败重查入口后累计最多两次 Webhook，未知/仅超时不重触发。

保留 volcengine-app-verify 公网入口快速验收与非阻塞后台核心功能核验分工，以及 volcengine-app-ops 既有接入、联系人配置和运维上下文能力。源码归档按 [TOS 源码上传](references/ecs-release.md#tos-源码上传默认)调用既有 tos_release.py，默认使用 `upload --acl private`，仅记录对象 URI 和摘要；已上传业务部署包不重复传输或重建制品。
