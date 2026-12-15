# 云上核心验收标准

提前试部署 application_ready/实际首发版本已知后默认立即三路服务验证、安全、唯一观测/Trace，不等本地文字验证/功能架构联合验收。完整交付才须本地一次文字验证、用户联合接受、五类最终产物（含源码/最终架构）与已接受候选对应实际最终版本/摘要，必选上线证据均绑定同候选；测试 Artifact 成功不代替业务候选验收。架构增量由原开发/架构 owner 更新，不新增第四路默认验收；联合接受未齐时保存真实结果，不写整体完成，额外 core 可选非阻塞。

公网入口快速验收仅通过 CLI curl/HTTP 确认入口可达与响应可读，不执行浏览器、点击、截图或图片测试，不声称渲染或脚本运行已验证。按 [volcengine-app-deploy 并行收尾](../../volcengine-app-deploy/SKILL.md#步骤-4--完成发布后启动并行收尾)，主 Agent 直接派发 fresh context 平级服务验证、安全、唯一观测/Trace 三个工人，不先等 volcengine-app-ops 完成，子 Agent 不再 spawn。活动工人优先复用，已结束则 fresh context 替代，不 send_message-resume；主 Agent 不 curl/测试/扫描。服务、可观测和安全分别记录实际结果。

CP 首发 application_ready 后，由同一服务验证工人兼入口与同配置/目录 `cp_release.py --test-only`，不再额外派入口/测试者；实际公网业务 API 一次真实文字请求并断言具体 JSON 属性非空，正文只留测试进程，安全证据沿既有发布锁串行写私有 release-state.json，云 owner 不并行写同状态。公网文字通过是最后 `--trigger-only` 的硬前置，失败/未知/过期不触发，不能以后台 core 豁免。主 Agent 只路由，原必选触发前检查结束并冻结运行时/版本后最后派云工人，不手工 POST。首发通过与流水线测试 Artifact 终态分列，旧证据不验证改变后制品，只定向复检当前版本受影响项。

## 主流程通过条件

| 检查 | 通过依据 |
|---|---|
| 公网入口 | 从云资源私网之外访问实际入口，HTTP/HTTPS 返回成功，无证书、跳转或网络错误 |
| 入口响应可读 | HTTP 返回预期 HTML/业务入口内容，必要静态资源 HTTP 可访问；不以此推断页面渲染、脚本运行或图片效果 |

完整交付还须实际最终版本的必选观测配置及本轮数据到达（含当前实例、本次启动后的新 Span；仅配置读回、历史数据、无数据或查询失败不通过），以及按[步骤 3](../SKILL.md#安全发现后的用户选择)实际完成授权安全扫描与复核，或用户明确跳过且最新报告/决定已记录；HTML/ZIP 生成并按原规则展示。保留安全发现、执行错误和覆盖缺口，不把检测完成等同无风险。应用运行时/启动/版本变更先告知主 Agent，暂停受影响检查，由 CP owner 实施后只定向复检新最终版本受影响项。

最后一次实际 CP 流水线/业务重启后，只由原工人一次复查受影响项；唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置/重启。轻量 GET 须经过真实应用 HTTP 埋点，后端必须读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span；Collector `fakeSpan`、首发/历史 Span、无数据或查询失败不通过，不追加付费文字生成、全量 core 或全局源码审计。初始一次公网 test-only 仍在最后 trigger-only 前，制品变化仍须对应新版本复查受影响安全/核心项，旧业务 proof 不验证新 Artifact。

## 后台核心功能核验

入口检查通过后，主 Agent 仅在原可选范围直接路由平级后台工人，或复用仍运行且具备能力的工人并传结果引用，不新增默认工人或嵌套派发。主 Agent 不等待、不轮询、不以过程输出阻塞当前会话，安全和观测已并行推进。后台工人按 `.runtime/records/cloud-acceptance.md`（存在时）核验核心业务，仅 CLI/API，不做 UI/图片测试；共享本轮 request_id/trace_id 和业务证据，真实生成/计费部分仅复用 volcengine-app-deploy/cp_release 有效结果，缺证据记未验证，不另发付费请求。

核验范围只覆盖核心业务闭环。轻微问题、非核心业务缺陷和非核心功能不可用不修复、不升级，静默跳过，不写入主报告、主上下文或交付结论。子 agent 将最小结果写入 `.runtime/verify/background-function-check.json`（`status`、入口、版本、检查时间；仅 `core_failed` 时附失败项和一行原因），不写入非核心问题；核心失败作为非阻塞待办，不改变入口验收结论，不阻塞交付。子 agent 的最终回复只返回 `passed` 或 `core_failed: <一行原因>`，不罗列非核心问题。宿主没有子 agent 能力时记录 `background_check=unavailable` 并继续。

## 结果记录

入口工人独占入口证据及 `.runtime/records/core-acceptance.md`，记录本次入口结论、URL、实际版本、访问时间、HTTP/响应结果与证据路径。后台工人只写 `.runtime/verify/background-function-check.json`，不并入入口结论；结果只覆盖本次入口、版本和时间。工人只返回短摘要/引用，不改主 Agent 的最终报告、交付索引、确认或执行状态记录。

入口不可用时记录具体错误，交 [volcengine-app-ops](../../volcengine-app-ops/SKILL.md) 的 `diagnose` 排障或 [volcengine-app-deploy](../../volcengine-app-deploy/SKILL.md) 恢复。恢复后重新执行本核心验收。

Prepare 在 `.runtime/records/cloud-acceptance.md` 提供入口检查和后台核心功能核验的操作说明，供部署后直接执行。
