---
name: volcengine-app-verify
description: 部署后完成公网入口快速验收、后台核心功能核验、已授权 Web/API 安全扫描和复核，生成并展示安全报告及 HTML 交付报告。上线后验收、指定版本复验或故障恢复后的入口验证时使用。
metadata:
  display_name: 上线验收
  display_description: 独立工人通过 HTTP 验证公网入口，并行安全扫描与观测告警，后台核验核心功能，主 Agent 展示与汇总。
---

# 上线验收

平台选择、执行准备、复用与中断恢复按[统一执行约定](../volcengine-infra-validate/references/execution-contract.md)处理。

完整 OPC 上云验收按 [volcengine-app-deploy 并行收尾](../volcengine-app-deploy/SKILL.md#步骤-4--完成发布后启动并行收尾)由主 Agent 直接派发三个 fresh context 平级工人：服务验证（入口与公网文字同一工人）、安全、唯一观测/Trace 与告警；以下步骤是各路职责，不是主 Agent 串行执行顺序，不等待 volcengine-app-ops 结束才开始服务或安全检查。架构是 Prepare 同次预览联合验收的必选内容，部署增量由原开发/架构 owner 更新，不另列默认验收工人。主 Agent 只调度、收短摘要/引用、展示、确认和最终汇总，不读完整源码/demo/原始日志，不自行 curl/测试、扫描或观测配置。工人不再 spawn；运行中工人优先复用，已结束则 fresh context 替代，不 send_message-resume；无宿主子 Agent 能力时必选项保持未完成，不静默接管。额外核心核验可选非阻塞、不新增付费调用；独立入口复验按限定范围处理。

提前试部署 `status=application_ready` 且实际首发版本已知即可启动上述平级收尾，与本地文字测试/功能确认等待并行，不等五类最终文档。仅最终完整交付须 volcengine-app-prepare 一次文字验证、用户明确接受、五类最终产物与已接受候选/实际最终发布版本及摘要对应；所有必选入口、观测数据/新 Span、安全证据绑定该候选。流水线测试 Artifact 成功不能代替已接受业务候选验收。证据先齐而功能尚未接受时仅保存/展示实际结果和草稿，不填写最终完成状态；新候选只复检受影响证据。

## 步骤 1 · 锁定验收对象

接收发布记录、环境绑定、项目运行目录和项目根目录与观测上下文路径，锁定实际公网入口、平台、region、实例/运行方式、实际部署版本和启动/请求时间窗；各工人按需读取所属记录，不传秘密或正文。cp_release.py `status=application_ready` 且实际首发版本已知即可开始三路，不等流水线 succeeded。服务验证工人沿同配置/目录 `--test-only` 完成一次实际公网文字测试，沿既有发布锁串行写 release-state 功能证据，期间云 owner 不并行写同状态；主 Agent 在原必选触发前检查结束后最后路由云工人 `--trigger-only`，不以后台 core 豁免。流水线 `succeeded` 单列测试 Artifact 终态，不验证改变后业务版本。沿用项目运行目录和当前版本策略，只复检受影响项。共享安全证据及 request_id/trace_id 引用；运行时、启动或版本变更先报主 Agent，暂停受影响检查，由 CP owner 实施后再验证固定基线。

<a id="步骤-2--公网入口快速验收与后台核验"></a>

## 步骤 2 · 服务验证与可选后台核验

以下“入口工人”即同一服务验证工人，从云资源私网之外，仅用 CLI curl/HTTP 按[核心验收标准](references/acceptance-gate.md)完成一次入口检查：

- 入口可访问：HTTP/HTTPS 返回成功，无证书、跳转或网络错误。
- 入口响应可读：返回预期 HTML/业务入口内容，必要静态资源 HTTP 可访问；不据此声称已验证页面渲染、脚本运行或图片效果。

入口工人独占入口证据与 `.runtime/records/core-acceptance.md`，记录实际 URL、版本、访问时间、HTTP 状态和响应证据路径，只返回短结论/引用。禁止浏览器、UI 点击、截图或图片测试。入口不可用时报告具体错误，由主 Agent 协调 [volcengine-app-ops](../volcengine-app-ops/SKILL.md) 的 `diagnose` 或 [volcengine-app-deploy](../volcengine-app-deploy/SKILL.md) 恢复，不与同基线扫描并行重启。

入口检查与 volcengine-app-deploy `--test-only` 必选公网文字验证由同一服务验证工人完成，已有有效同版证据直接复用，不额外派入口/测试工人；公网功能未通过不得触发流水线。额外后台核验只在原可选范围内由主 Agent 平级路由或复用活动工人，传发布记录、`.runtime/records/cloud-acceptance.md`（存在时）、实际入口及已有结果引用，不嵌套派发或增加付费调用。仅额外后台过程不阻塞，不能把必选公网文字门禁降为后台待办。

后台子 agent 按 `.runtime/records/cloud-acceptance.md` 的核心功能范围核验；真实生成或计费部分仅复用 volcengine-app-deploy 本轮有效业务证据，缺证据记未验证，不另发付费请求。核验范围限于核心业务闭环；轻微问题、非核心业务缺陷和非核心功能不可用不修复、不升级，静默跳过，不写入主报告、主上下文或交付结论。子 agent 将最小结果写入 `.runtime/verify/background-function-check.json`（`status`、入口、版本、检查时间；仅 `core_failed` 时附失败项和一行原因），不写入非核心问题；主会话仍按入口验收结果继续，不等待该文件。子 agent 的最终回复只返回 `passed` 或 `core_failed: <一行原因>`，不罗列非核心问题。宿主没有子 agent 能力时记录 `background_check=unavailable` 并继续，不改为同步阻塞检查。

## 步骤 3 · 安全扫描与报告交付

授权及范围/主机版本已知即启动，不等待无关用户问题，按安全子技能既有超时和进程树终止能力有界执行。人工等待不延长期限，但宿主暂停也可能暂停 watchdog，不承诺独立自动调度。保存进度、已完成范围和缺口，恢复仅重跑仍适用的未完成项；未生成 checkpoint 不宣称 Nuclei resume，不新增无限轮询/换主机循环。基线变化只复查受影响项，不能盲用旧版本报告。

独立安全工人必须加载并执行[安全渗透测试](volcengine-security-penetration/SKILL.md)。从发布记录接收实际目标、环境、版本和授权范围，独占 `.runtime/security-acceptance/` 的运行证据和 `.runtime/docs/security-penetration.html` 的正式报告，与开发期扫描证据分开。沿子技能依次完成扫描、只读补查和匹配复核，复用仍有效且覆盖本轮目标的授权；不自行变更应用或再派子 Agent。执行器支持的环境与方法按子技能契约处理。

### 安全发现后的用户选择

渗透安全扫描识别到安全问题、安全隐患或命中风险/规则时，安全工人立即保存当前证据并交回短风险摘要和最新报告引用，主 Agent **首先询问用户：“渗透安全扫描识别到安全隐患,是否进行修复?”**，选项为“修复”“跳过”。询问触发包含待复核的规则匹配和加固项，沿报告实际分类描述；取得明确答复前，暂停该项修复、重复扫描及追加补查/复核请求，其它已授权且独立的工作继续。未答复或含糊答复保持等待。

- **修复**：主 Agent 沿原开发、发布和安全复验流程协调 owner 修复；安全工人暂停受影响扫描，CP owner 完成变更并固定新版本后，使用原授权、相同目标范围和模板定向复验，保留版本及报告记录。复验仍识别到问题或命中风险/规则时，再次先询问同一问题。
- **跳过**：以当前最新渗透安全扫描报告为最终依据，保留问题、规则匹配、加固建议、执行状态和覆盖缺口。在已有 `delivery-confirmations.md` 和执行记录中关联用户原始答复、实际部署版本/摘要及报告路径，记录“渗透安全扫描已完成，用户选择跳过修复”，可进入下一步骤。结束本轮安全扫描，不再修复该报告中的问题，不再重复扫描、补查或复验，不为交接、恢复或最终汇总补扫；报告已生成则直接复用，需补齐 HTML/ZIP 时仅从已有证据生成。风险结论继续保留，扫描完成与风险处置分别记录。

跳过决定绑定当前部署版本、目标范围及最新报告，工人替代直接沿用。独立功能修复造成版本或运行配置变化时，只验证实际受影响的新内容，保留已跳过风险的处置；安全修复仍先取得用户选择。授权不足、扫描未执行或仅执行失败仍按原阻塞和缺口规则处理。

### 报告与完成交接

安全工人在项目运行目录生成脱敏 HTML 报告和 ZIP 分享包，将已有单文件 HTML 复制为 `.runtime/docs/security-penetration.html`，只返回短实际状态、版本、摘要/复核引用、正式 HTML 与生成器实际 `report`、`archive` 路径。主 Agent 按[报告展示](../volcengine-infra-validate/references/execution-contract.md#报告展示)主动打开本轮正式安全 HTML 并核对主体可见；子技能已实际展示同版本报告时复用记录。主 Agent 提供正式报告入口，通过既有文件交付通道提供项目运行目录中的 ZIP，说明已执行范围、已确认问题、加固建议、执行错误与覆盖缺口；分别记录扫描/复核、报告生成和展示状态，不能用汇总页面替代安全报告，不能把扫描完成写成安全通过。

扫描已有合法目标上下文后执行失败，仍从现有证据生成报告并交主 Agent 展示，保留真实失败状态。授权或环境条件不满足时报告所需条件；报告生成失败时报告具体错误。安全必选项完成以实际扫描/复核完成，或用户按上述规则明确跳过并已记录最新报告为依据；HTML/ZIP 与报告展示继续沿原要求完成，单纯执行失败按原规则保留未完成状态。

## 步骤 4 · 输出结果

入口工人写 `.runtime/records/core-acceptance.md`；后台核心功能工人只写既有 `.runtime/verify/background-function-check.json`，不改变入口结论。观测告警由一个 volcengine-app-ops 工人沿 configure-app、onboard.py 及 resolved context 完成，独占 `.runtime/ops/`、`.runtime/observability/` 和所属上下文/报告，不重复派发云写入。主 Agent 关联各路短结果及证据引用，分别保留公网入口、可观测、安全的实际结论。完整验收须实际最终版本入口 PASS、必选观测配置及本轮日志/指标/Trace 数据到达（含本次启动后当前实例的新 Span，配置读回、历史数据或查询失败不能通过）、步骤 3 的安全完成依据及 HTML/ZIP 已生成并沿原规则展示。安全发现、用户处置及覆盖缺口如实保留；必选未完成不记整体完成。后台核验不阻塞这些条件，仅最终报告生成前已自然落盘的核心业务闭环失败列非阻塞待办，非核心和轻微问题不进入报告。恢复或变更由主 Agent 协调 owner 后仅定向复检。

## 步骤 5 · 输出交付报告

**先读取模板，再填充报告**：本步骤由主 Agent 亲自读取[交付报告规范](references/delivery-report.md#输出与模板)与[固定模板](assets/delivery-report.html)，从原模板替换 `{{FIELD}}` 生成草稿和最终 `.runtime/docs/delivery-report.html`，保留 Logo、字体、CSS、折叠面板和业务入口/资源/费用/用时模块。禁止从空文件手写或自行重排 HTML；子 Agent 读取不能代替主 Agent 读取。按规范核对输出与模板替换结果一致、结构化数据和正式报告相对链接齐备后才展示及记完整交付；只确认页面可见不算通过，模板缺失或核对失败不以自写页面替代。

主 Agent 在工人运行期间持续用已返回资源、费用、架构和报告引用更新草稿，收到全部已到事件先处理再等确认。最后一次实际 CP 流水线/业务重启后原服务与唯一观测工人只做一次受影响检查；观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置或重启。轻量 GET 须经过真实应用 HTTP 埋点，读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span，Collector `fakeSpan`、首发/历史 Span、无数据或查询失败不通过，不追加付费文字生成/core/全局源码审计；制品变化仍复查受影响安全与核心项。该最终窗口、同版本扫描/入口及联合接受齐备后才一次最终汇总，初始一次公网 `--test-only` 业务测试仍在最后 `--trigger-only` 前，不因最终观测重复调用。

步骤 4 必选证据只是线上结果条件；完整报告/交付索引与 service-context.delivery 最终完成状态还必须等待上述本地验证、用户功能接受及同候选最终版本条件。试部署失败/未知保留实际阶段/status、资源/state 和原 CP 任务，不虚报通过或删除重建；主轮次暂停不取消已授权云工人，恢复先查原任务，沿原对象/运行目录与既有重试上限处理。

原开发/架构 owner 按[交付报告规范](references/delivery-report.md)回填同一架构的实际资源/观测增量，沿既有生成器交最终 HTML 给主 Agent，不新增第四路默认验收或串行云阶段。完整交付须同候选功能/架构联合接受、所需源码/架构产物和步骤 4 必选证据齐备。主 Agent 独占 `delivery-confirmations.md`、`execution-state.json`、最终 `.runtime/docs/delivery-report.html` 及交付索引；观测工人结束并移交上下文写入权后，主 Agent 才填充最终报告、按[报告展示](../volcengine-infra-validate/references/execution-contract.md#报告展示)展示并提供链接，最后按[运维上下文](../volcengine-app-ops/references/operations-context.md)回填 `.runtime/ops/service-context.json` 的 `delivery` 最终字段和实际路径。工具不可用时沿原规则记录限制，不伪造展示/完整交付成功；缺失数据标未采集，不估算，不等待后台核心核验。
