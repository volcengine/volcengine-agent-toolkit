# 服务与入口检查

最后一次实际 CP 流水线/业务重启后，原服务工人仅一次复查受影响入口，默认轻量 GET，不重复真实模型调用或全量 core。唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置/重启；GET 必须经过真实应用 HTTP 埋点，读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span，Collector `fakeSpan`、首发/历史数据、无数据或查询失败不通过，不追加付费文字生成。共享该最终窗口，制品变化仍须验证受影响核心路径，首发文字 proof 不验证改变后的 Artifact。

| 对象 | 实测证据 |
|---|---|
| 公网入口 | 入口工人从云资源私网之外用 CLI curl/HTTP 访问实际入口，记录 URL、版本、时间、HTTP/HTTPS 状态及响应证据 |
| 入口响应可读 | 返回预期 HTML/业务入口内容，必要静态资源 HTTP 可访问；不推断渲染、脚本运行或图片效果 |

本表由独立入口工人执行，标准见[核心验收](acceptance-gate.md)，不做浏览器、点击、截图或图片测试。入口、安全和单一观测告警工人由主 Agent 平级并行派发；其他核心功能按[后台核心功能核验](acceptance-gate.md#后台核心功能核验)非阻塞执行，工人不再 spawn。安全按 [volcengine-app-verify 步骤 3](../SKILL.md#步骤-3--安全扫描与报告交付)执行，主 Agent 只收摘要/引用并展示汇总。

首发 application_ready 且版本已知即可开始默认三路服务验证、安全、唯一观测/Trace，不等流水线 succeeded；本表的入口工人即服务验证工人，同一工人沿同配置/目录 cp_release.py --test-only 完成必选公网真实文字证据，沿既有发布锁串行写 release-state，期间云 owner 不并行写同状态，不另派入口/测试者。公网文字通过及原必选触发前检查结束、基线冻结后主 Agent 最后路由 --trigger-only，不自行 curl/测试。HTTP 2xx 或后台 core 待办不能代替功能通过；额外 core 可选非阻塞、不新增付费调用。首发与改变后的流水线 Artifact 分列，旧证据不验证新制品，只定向复验当前版本受影响项。
