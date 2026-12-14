# 交付报告

提前试部署 application_ready 及实际首发版本已知即可默认并行三路服务验证、安全、唯一观测/Trace，与本地测试和联合验收等待重叠。架构属于 Prepare 测试 PASS 后与预览同次实际展示、一个问题的功能/架构联合验收；实际资源/观测增量交原开发/架构 owner 更新，不新增第四路默认验收或串行云阶段。最终报告、索引及 service-context.delivery 完成状态须等一次本地文字验证、用户联合接受、五类最终产物（含源码/最终架构）和同一已接受候选/实际最终版本的全部必选证据；同版复用包/结果，不新增构建/测试。失败/未知如实保存阶段/status，不称完成。

服务、安全和唯一观测工人并行，主 Agent 随已返回资源、费用、架构、报告引用更新草稿，未齐项保持待验证，不等工人结束才整理。联合接受/产物及实际最终同版本服务 PASS、日志/指标/新 Span、安全完成依据（按[用户选择](../SKILL.md#安全发现后的用户选择)实际完成扫描/复核，或用户明确跳过且最新报告/决定已记录）和 HTML/ZIP 齐备后一次最终汇总；保留发现/用户处置/缺口，额外 core 非阻塞且不新增付费调用。

首发 application_ready、独立 test-only 公网文字功能结果与最后 trigger-only 流水线终态分别列示。首发证据仅验证初始 TOS 业务版本；流水线可能切换为测试 Artifact，不声称旧业务证据验证改变后制品。最终已接受业务版本仍按原策略定向复检受影响项，不强制全量/图片测试；报告只含安全状态/时间/哈希及证据路径，不含功能请求或响应正文。

## 输出与模板

- 唯一模板：[assets/delivery-report.html](../assets/delivery-report.html)；主 Agent 在首份草稿生成前亲自读取本规范及原模板，最终 `.runtime/docs/delivery-report.html` 由其独占填充，不新增默认报告工人。模板必须取自本次实际加载的 OPC 插件，不能以历史报告或自行设计页面作为模板；缺失或不可读时直接报告阻塞。
- 从原模板读取 HTML，以当前字段映射仅替换 `{{FIELD}}`；文本和属性值按 HTML 转义，表格行及说明列表按字段要求生成片段。每次更新重新从原模板填充，保留模板其余字节，包括 Logo、内嵌字体、CSS、脚本、模块和折叠面板；不得从空文件手写整页、重排模块或另写 CSS。
- 页面使用部署架构模板的内嵌 Logo、字体、配色和折叠面板，保留业务入口、资源清单、费用和流程用时四个模块。
- 数据来源：发布记录、核心验收结果 `.runtime/records/core-acceptance.md`、资源部署文档 `.runtime/records/resource-deployment.md`、费用计划与 `.runtime/docs/报价单.html`、本轮安全报告的 `结果摘要.json` 与复核记录、各阶段运行记录。
- 原开发/架构 owner 按[部署架构页面](../../volcengine-app-prepare/references/deployment-architecture.md)独占同一 `.runtime/records/deployment-architecture.json` 与 `.runtime/docs/deployment-architecture.html`，接收资源/观测增量后只补受影响信息，用既有 `render_architecture.py` 和模板渲染最终 HTML 交主 Agent 展示；仅必要时 fresh context 替代，不 send_message-resume 或成为第四路默认验收，报告链接指向同目录文件。
- 最终架构 HTML 必须通过[架构模板核对](../../volcengine-app-prepare/references/deployment-architecture.md#生成与交接)，与当前原生成器对同 JSON 的输出一致，除架构数据块外保持原模板。主 Agent 亲自核对后才展示同一份正式文件；自制页面、未核对文件或模板核对失败不能作为完整交付的架构产物，仅存在报告链接不算通过。
- 报价、安全检测和部署架构成品分别按[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)在当前侧边面板各自打开并读回主体；汇总报告中的链接不代替各份报告的主动展示，同版本已展示时复用。
- 所有单文件 H5 报告沿[统一目录](../../volcengine-app-prepare/references/project-boundary.md#h5-报告统一目录)保存在 `.runtime/docs`；架构和报价直接引用同目录成品，源码及渗透安全报告分别使用 `source-security.html`、`security-penetration.html` 的相对链接。已有同版安全报告仅复制现有单文件 HTML 到该目录再引用，不重新扫描或维护两份正式报告。外置资源和 ZIP 留在项目运行目录，需要 ZIP 时通过既有文件交付通道提供同版包；报告链接不得依赖本机绝对路径或另一个 localhost 端口；业务公网入口仍使用实际 URL。
- 生成时用同一原模板和字段映射重算期望 HTML，与落盘文件逐字比较，并检查无残留 `{{FIELD}}`；不一致先修复，不能仅以页面可见判通过。按下表核对本地文件和内容后，再沿报告展示规则打开最终 HTML；不为本核对执行浏览器点击、重跑部署、业务测试或安全扫描。

| 交付前核对 | 通过依据 |
|---|---|
| 模板与模块 | 输出等于原模板的字段替换结果，品牌资源、四个业务模块及折叠面板保留 |
| 资源清单 | 本次实际资源逐项记录数量/规格和控制台链接；无法确认链接时保留资源标识并明确“待补充” |
| 费用汇总 | 常态月费、弹性上限、一次性费用及清理后仍计费项均有结构化行；不适用或金额未核实如实注明，不用零或基础费用冒充完整总额 |
| 流程用时 | 保留阶段用时行和总 elapsed；缺少记录写“未采集”，不删模块、不将并行时段相加 |
| 报告与下载 | 架构、报价、安全 HTML 的相对链接对应真实存在的单文件报告，安全 HTML 可独立打开及下载内嵌附件；ZIP 沿既有文件交付通道提供项目运行目录中的同版包；业务入口沿实际发布记录 |

生成/结构核对、页面实际展示和业务验收分别成立。模板或上述核对未通过时，保留原阶段和待办，不能写完整交付成功或 `service-context.delivery` 完成状态；修复只重填报告和补齐相关文件，不触发新的云操作。本规范是 Skill 执行要求，不是已接入宿主的硬拦截，不新增校验脚本或审批框架。

各工人仅返回短状态、实际版本和证据/报告引用，不回传源码/demo/原始日志。主 Agent 独占交付确认、`execution-state.json`、最终报告和交付索引；观测工人结束并移交 `.runtime/ops/service-context.json` 写入权后，主 Agent 才写 `delivery` 最终字段，避免并发覆盖。缺必选证据不记完整交付；展示能力受限按既有规则记录，不伪造成功。

## 业务入口

| 字段 | 来源 |
|---|---|
| `PUBLIC_ENTRY` | 发布记录中的实际公网入口 |
| `ENTRY_LABEL` | 入口用途，例如“进入应用” |
| `ARCHITECTURE_REPORT_LINK` | 同目录 `deployment-architecture.html` |
| `BUSINESS_INTRO` | 功能清单或设计文档中的一句话产品简介 |
| `CORE_ACCEPTANCE_STATUS` / `CLASS` | 核心验收结论；通过用 `ok`，失败用 `warn` |
| `CORE_ACCEPTANCE_DETAIL` | CLI/HTTP 入口可达、响应可读、必要静态资源 HTTP 可访问的实际结果，不宣称渲染、脚本或图片验证 |

## 云资源清单

`RESOURCE_ROWS` 每行一条实际资源：

```html
<tr><td>应用服务器</td><td>ECS · 4C8G · cn-beijing</td><td><a href="控制台地址">控制台</a></td></tr>
```

优先复用运行记录中已保存的控制台地址。没有记录时按产品控制台实际路径生成，并在报告说明中标注链接来源；无法确认时保留资源 ID 并写“待补充”。覆盖本次实际创建或使用的 ECS、EBS、EIP、CLB、RDS、TOS、CR、TLS、VMP、CP 等资源。

## 费用汇总

`COST_ROWS` 从费用计划和 `报价单.html` 提取，至少包含：

- 常态月费
- 弹性上限
- 一次性费用
- 清理后仍计费的项目（如有）

`COST_TOTAL` 填实际付费组合的合计；`QUOTE_REPORT_LINK` 指向同目录 `报价单.html`。费用口径与报价单保持一致，不重复计算。

`COST_ROWS`、`COST_TOTAL` 和费用说明中的所有价格/金额固定保留两位小数，按十进制四舍五入展示；先用完整精度计算合计再格式化，不累加已经舍入的展示值。零显示 `0.00`，非零小额舍入为零显示 `约0.00` 并注明非零小额；缺价或不适用保留原状态，不填零。

## 流程用时

`TIMING_ROWS` 按阶段填写：

| 阶段 | 取数范围 |
|---|---|
| 应用准备与本地验证 | volcengine-app-prepare 开始到准备交接完成，包含并行前后端开发、Terraform 准备及费用计算；各路实际起止时间与重叠时段按记录列明 |
| 资源方案与费用补差 | volcengine-infra-prepare 开始到当前方案和费用确认完成，仅记录缺失或变化项处理及确认，不重复计入 Prepare 已完成的询价 |
| 部署准备核验 | volcengine-infra-validate 开始到计划确认完成 |
| 云上资源创建 | volcengine-infra-deploy 开始到资源就绪 |
| 观测采集准备 | volcengine-app-ops prepare-collectors 开始到采集端就绪 |
| 云上部署 | volcengine-app-deploy 开始到发布交接完成 |
| 应用观测接入 | volcengine-app-ops configure-app 开始到本轮接入验证完成 |
| 业务与安全验证 | volcengine-app-verify 开始到入口验收、安全扫描与复核、报告生成和结果展示完成 |

起止使用实际记录，缺项写“未采集”。`TOTAL_DURATION` 为实际 elapsed；命令运行、人工/登录等待、自动空闲、后台生命周期和并行重叠分列，不把重叠阶段相加当总耗时。18:03–19:42 仅为所给 99 分钟基线，不推导实测缩短目标；节省区间只能标估计，说明依据且不叠加重叠收益，人工响应和 CP/网络耗时未测，必要隐私/确认门禁不删除。

## 说明

`REPORT_NOTES` 引用唯一观测工人的配置与真实数据结论。最后一次实际 CP 流水线/业务重启后，原工人一次定向复检，唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置/重启；轻量 GET 必须经过真实应用 HTTP 埋点，后端读回当前 ECS、时间不早于本次最终 verify 开始的新请求 Span，不追加付费文字生成。Collector `fakeSpan`、首发/历史 Span、配置读回、无数据或查询失败不通过。初始一次公网 test-only 仍在最后 trigger-only 前，制品变化仍复查受影响安全/core，不能用旧 proof 验证新 Artifact。告警配置、联系人/激活、触发/恢复/送达分列，未授权不测试通知，未提供联系人保留 advisory。

完整 OPC 上云交付的 `REPORT_NOTES` 必须包含本轮源码与渗透安全报告的可点击相对链接，以及已执行范围、复核结论、执行错误和覆盖缺口的摘要；链接分别使用同目录的 `source-security.html` 和 `security-penetration.html`，面向用户的标签使用对应报告名称。需要 ZIP 时通过既有文件交付通道提供项目运行目录中的同版包，HTML 中保留单文件导出已有的附件下载能力。沿用本轮展示结果，并记录报告范围、数据时间和必要待办，例如费用以实际账单为准、控制台链接来源、未采集的阶段用时。报告只呈现事实，不写入 Skill 规则、内部路径或 Agent 推理。

后台核心功能核验不阻塞交付。仅在最终报告生成前已自然落盘的核心业务闭环失败，作为非阻塞待办写入 `REPORT_NOTES`；轻微问题、非核心业务缺陷和非核心功能不可用不写入报告。
