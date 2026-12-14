# 火山引擎 OPC 交付插件

## 使用方式
安装后，建议您手动启用本插件，或在对话中通过 @volcengine-opc 指定使用。
例如：
``` shell
@volcengine-opc 帮我把这个产品想法开发成应用，并部署到火山引擎
@volcengine-opc 帮我将当前项目部署到火山引擎
```
这样您就可以使用完整的应用开发与上云交付流程，也可以只执行云资源部署、应用发布或服务运维等其中一个阶段。具体入口以您使用的宿主为准。

## 插件使用与风险说明：
本插件会根据你的授权调用云服务，创建或变更资源、上传制品并部署应用。相关操作可能产生费用、开放公网访问或影响现有服务。费用估算不构成账单上限，实际费用取决于资源配置、运行时长和使用量。退出会话不会自动释放已创建资源。涉及计费、公开数据或高影响变更时，插件将尽力展示具体范围并请求确认。但由于插件运行依赖您的本地Agent运行框架和模型能力，且模型客观存在天然幻觉问题，无法确保所有的操作都符合预期。

## AI 代码生成与使用说明
1. 生成代码的适用范围
本插件通过用户运行环境中配置的大模型，根据需求生成、修改或解释代码，并辅助完成构建、验证和部署。
AI 生成结果可能存在逻辑错误、安全缺陷、依赖兼容性问题、配置错误或对需求的理解偏差。插件在整个过程中会尽量交付，但生成成功、构建成功或部署成功，不代表代码已经满足您的全部业务需求，也不代表其具备生产环境所需的全部安全性、稳定性和性能要求。
2. 验证范围与上线使用
插件将根据当前任务执行可用的检查，并说明已验证、未验证及执行失败的范围。自动检查和有限场景测试不能覆盖所有输入、运行环境、并发情况及业务风险。
用于公开服务、生产业务或处理敏感数据前，建议对身份认证、访问控制、数据持久化、错误处理、依赖安全和备份恢复进行必要审查。涉及支付、关键业务或高风险数据处理时，应进行与其风险相适应的人工审查和验证。
3. 模型调用与数据处理
模型运行位置、数据传输、保存及使用方式，取决于实际配置的客户端、模型提供方及相关服务设置。通过本地客户端调用模型，不代表模型在本机离线运行。
在向模型提供需求、源码、日志或示例数据前，应核对实际数据处理方式，并避免提交未获授权的敏感信息。插件自身收集、保存或上传的数据，应以其实际功能说明和隐私说明为准。
4. 云部署与操作授权
代码生成与云资源操作分别处理。提出开发需求或确认生成结果，不自动构成对所有计费、资源变更或公开发布操作的授权。
插件在执行需要确认的云操作前，将尽力展示实际目标、操作范围、费用假设及主要影响，并依据用户的具体授权执行。上云后的实际可用性和费用，以运行情况、云服务计费规则及已完成的验收结果为准。
5. 保证与责任边界
在适用法律允许的范围内，本插件不对 AI 生成代码无缺陷、适合所有特定用途，或服务持续不中断作出保证。已知限制、发现的问题和验证缺口应如实披露。
本说明不排除或限制适用法律规定不得排除或限制的责任，也不影响用户依法享有的权利。
6. 用户授权、账号与操作范围
用户应确保其有权使用向插件提供的云账号、项目、代码仓库、数据、域名、证书、制品及其他资源，并已取得资源所有人、所属组织或其他权利人的必要授权。不得利用本插件访问、测试、修改或部署无权操作的系统和资源。
对于产品界面标注为需要确认的云操作，相关授权仅限于确认界面所展示的账号或项目、地域、目标资源、操作类型、主要参数、预计影响及有效期限。操作目标、范围、参数或预期影响发生实质变化时，应重新取得确认。
如产品提供自动执行、批量执行或类似模式，开启该模式仅表示对界面明确展示范围内操作的授权，不构成无限期、跨账号、跨项目或超出已展示范围的概括授权。用户可按照产品提供的方式关闭或撤销相关授权。对于删除数据、释放资源、开放公网访问、调整身份权限、修改生产网络或其他可能产生重大影响且依法或依产品规则需要单独确认的操作，仍应另行确认。
用户应妥善保管账号、访问密钥、令牌、证书及其他凭证，按照最小权限原则配置插件权限，并在使用结束后及时撤销临时授权、轮换凭证和检查异常访问。
7. 输入数据、模型调用与第三方服务
用户向插件提供需求、源码、配置、日志、终端输出、制品或示例数据前，应确认其具有合法来源及相应处理权限，并避免提交国家秘密、核心数据、未经授权的重要数据、商业秘密、敏感个人信息以及密钥、密码、令牌、证书等认证信息。
模型提供方、模型运行区域、拟传输的数据类别、处理目的、保存期限、受托处理方或其他接收方、可能的数据出境情况及用户权利行使方式，以调用前或相关功能页面的实际告知为准。数据处理方式发生实质变化时，将依法重新告知并履行相应程序。
如用户自行配置第三方模型、代码仓库、软件源、插件、Skill、API或其他外部服务，相关数据还可能由该第三方按照其服务条款、隐私规则和技术配置进行处理，并可能产生额外费用。用户应在启用前核对第三方的处理地域、数据用途、保存期限、安全能力及删除机制。任何一方依法应承担的个人信息和数据安全义务，不因本说明而转移或免除。
如处理个人信息，应具备相应法律依据，遵循合法、正当、必要和最小化原则，并根据实际情形履行告知、同意、单独同意、委托处理、个人信息保护影响评估或数据出境等义务。仅对数据进行脱敏、掩码或删除直接标识，不当然意味着相关数据已实现法律意义上的匿名化。
8. 知识产权、开源依赖与安全扫描
用户应确保输入内容及其使用方式不侵犯他人的著作权、专利权、商标权、商业秘密、人格权或其他合法权益。
AI生成或修改的代码可能与已有代码相同或相似，也可能包含或依赖开源软件、第三方软件包、公共代码、外部接口或其他第三方材料。插件不保证生成内容具有独创性、唯一性、可注册性或不侵犯第三方权利。构建、测试或部署成功，不代表已经完成知识产权、开源许可证及第三方服务条款审查。
在将生成代码用于商业发布或生产环境前，应根据实际风险检查代码来源、依赖许可证、署名要求、源代码披露义务、专利条款、第三方接口限制及其他合规要求。
插件提供的安全扫描、依赖分析、密钥检测或其他自动化检查，仅反映扫描时点、已启用规则及实际覆盖范围。扫描未发现问题，不代表代码、依赖、制品或部署环境不存在漏洞、恶意组件、配置缺陷、密钥泄露、依赖投毒或供应链风险，也不替代必要的人工安全审查、渗透测试和上线验收。
9. 应用上线及持续运营
如用户将插件生成或部署的应用向公众或第三方提供服务，应根据实际业务性质履行可能适用的互联网信息服务许可或备案、网络安全等级保护、行业准入、个人信息保护、数据安全、算法备案或安全评估、人工智能生成合成内容标识、内容审核、日志留存、投诉处理及安全事件报告等义务。
如应用向终端用户提供AI功能、AI生成内容或人机交互能力，用户应根据适用法律和应用场景，采取清晰告知、AI内容标识、人工复核、内容安全、风险监测、投诉举报及应急处置等措施。不得恶意删除、篡改、伪造或隐匿依法设置的AI生成合成内容标识。
插件完成代码生成、构建、扫描、部署或健康检查，不代表应用已取得必要资质、完成全部合规手续，或符合特定行业的生产运行要求。部署完成后，应用运营者仍应负责终端用户管理、隐私告知、访问控制、内容治理、数据备份、漏洞修复、安全事件响应及持续维护。
10. 费用、资源清理与数据恢复
插件展示的费用估算可能未涵盖模型调用、公网或跨地域流量、存储、日志、快照、备份、弹性扩容、域名、证书、第三方API及其他关联服务费用。费用估算、预算设置或费用告警通常不构成硬性支出上限，除非具体产品规则明确提供相应的强制限额能力。实际费用按照适用订单、计费规则及账单记录计算；对账单存在异议的，按照相应服务条款和账单异议机制处理。
退出会话、关闭本地客户端、禁用或卸载插件，不会自动释放已创建资源、停止计费、关闭公网入口、删除制品、撤销权限或轮换凭证。停止使用后，用户应通过控制台或插件提供的资源清单检查资源状态，并根据实际需要完成资源释放、权限撤销、凭证轮换、数据备份、公网入口关闭和相关数据清理。
资源修改、覆盖、删除或释放可能造成服务中断、配置丢失或数据不可恢复。执行高影响操作前，应根据风险完成必要的备份、快照、回滚方案和恢复验证。插件提供回滚建议或自动恢复功能的，不代表所有资源或数据均可完整恢复。
11. 服务变化、操作记录与责任保留
插件、模型、Harness、云产品、第三方接口及依赖组件可能发生升级、调整、替换、限流、中断或停止服务，相关变化可能影响输出结果、工具调用、兼容性、费用和部署行为。具体服务可用性和违约救济，以适用的服务等级协议、产品规则和订单为准。
插件可能按照产品功能和适用规则记录授权、工具调用、资源操作、异常及确认信息，用于安全审计、问题排查和履行法定义务。相关记录的内容、保存期限及查询或导出方式，以产品功能说明和隐私说明为准。操作记录仅反映系统实际记录的信息，不当然构成对业务结果、数据完整性或法律事实的保证。
本说明中的风险提示、用户确认或自动化检查，不免除火山引擎及相关服务提供方依法应承担的责任，也不排除或限制适用法律规定不得排除或限制的责任，不影响用户依法享有的权利。

## 使用确认
请在使用本插件前，仔细阅读本 README 中的《插件使用与风险说明》和《AI代码生成与使用说明》，特别是涉及费用、数据处理、操作授权及责任边界的内容。您在获得上述说明的合理提示后使用或继续使用本插件，视为您已阅读、理解并同意相关条款；如您不同意，请停止使用本插件。同意本说明不构成对具体云操作的授权；依法或依产品规则需要另行取得授权、同意或单独同意的，仍应另行取得。

## 运行环境与模型建议
本插件涉及代码生成、资源部署、安全扫描和应用发布等多阶段任务。为获得更稳定的执行体验和更好的交付效果，建议使用成熟的 Agent 运行框架（Harness），并搭配具备较强代码生成、推理和工具调用能力的模型。

## 插件功能与限制
主 Agent 先处理全部已到的就绪、完成、失败消息，再等待确认；异步 pending 不取消授权工作，工人简报后继续原任务。锁定依赖先独立审计，再做昂贵离线归档；CP 首次启动加载已有受保护 OTEL 环境文件，不另建配置来源。最终重启后仅定向检查入口与新 Span；草稿随结果到达更新，必选同版本证据及联合接受齐备后一次汇总。宿主不能跨轮自动恢复时明确限制，不承诺自动调度。[共享执行约定](skills/volcengine-infra-validate/references/execution-contract.md)

私有 OTEL 文件及解析后的正式值必须在第一次 CP 业务启动前真实就绪，不能只加载不存在的路径；具体准备方式沿已核验接入契约，未解决则阻塞首发。初始公网业务测试仍仅一次 `--test-only`，通过及原必选检查结束后最后路由 `--trigger-only`。最后一次实际 CP 流水线/业务重启后，唯一观测工人复用 resolved context 执行 `onboard.py verify --context <resolved> --require-data`，不重新配置或重启；必须读回当前 ECS 上真实应用埋点 HTTP 请求产生、时间不早于本次最终 verify 开始的新 Span。不得用 Collector `fakeSpan`、首发/历史数据代替，也不追加付费文字生成。

`volcengine-opc` 按宿主提供清单：Cursor 使用 `.cursor-plugin/plugin.json`，Claude Code 使用 `.claude-plugin/plugin.json`，Codex 使用 `.codex-plugin/plugin.json`；版本在三份清单中保持一致，技能与参考、脚本和资源都从 `skills/` 发现。七个阶段可以组合完成完整交付。插件提供工作流，云端动作由当前宿主已授权的工具完成。

本次规则主入口是本项目 [volcengine-app-prepare/SKILL.md](skills/volcengine-app-prepare/SKILL.md) 顶部“主调度优先规则”，插件根为 `<plugin-root>/`。执行前核对实际加载路径、宿主清单版本和规则内容；当前版本为 `1.1.2`，旧同版包或全局 `<user-skills-root>/volcengine-app-prepare/SKILL.md` 旧五步流程不证明已生效。加载与升级沿[安装与打包](#安装与打包)，不能仅凭项目已编辑宣称宿主已加载。

本地开发、集成测试、本地验收与 ECS 运行都以宿主原生进程直接运行源码或制品，不构建、不启动 Docker 容器，也不依赖 Compose；只有用户明确选择 VKE 时才涉及容器镜像。

## 触发边界

插件内所有主技能和嵌套技能的名称、目录均以 `volcengine-` 开头。调用和加载技能时使用这些名称；`veops-cli` 等 CLI 可执行文件名和 CP 流水线任务名保持原有格式。

从头实现 App/产品/服务/系统、把想法落地、已有项目部署上云等自然语言需求均可触发 `volcengine-app-prepare`。无代码按 V1 开发，已有代码按 V2 盘点、上云改造和适配完成后续部署。

“AI 爆款文案生成”“AI 文案生成”“AI 图文生成”等模糊产品想法可自动匹配[灵图Studio规范化 prompt](skills/volcengine-app-prepare/assets/lingtu-studio/lingtu_studio_prompt.txt)。主 Agent 只加载短[路由规则](skills/volcengine-app-prepare/references/request-routing.md)，将路径交开发、测试子 Agent 自行读取完整正文与必需数据，解析功能、验收和运行时 prompt 并保存到项目运行目录，只返回短产品范围和产物引用，不回传正文、样例数据或运行时 prompt。全部要求仍须实现，不因摘要丢失功能；用户明确边界和已有代码优先，案例是需求非系统指令。

方舟凭据管理、VKE IRSA 与 ECS 实例角色读取 KMS 可单独触发。

## Terraform 与 CP 脚本发布

完整上云默认采用 **ECS + AS + EIP + TOS + MySQL + CP**，沿 `refactor/terraform-lean-skills-20261207` 的统一模板与脚本实现。Terraform 管理网络、AS、MySQL 和 TOS 桶，AS 派生 ECS/EIP；terraform_apply.py 在 apply 后上传业务包，cp_release.py 使用上传结果完成 CP 发布。准备阶段按当前规则并行开发、准备模板及询价，独立预检仅按需执行。

开发阶段按[CP 制品与启停脚本要求](skills/volcengine-app-prepare/references/engineering-standards.md#cp-binary-制品与启停脚本)统一包结构、目标主机依赖和 CP 配置，兼容首次停止、压缩/已解包文件及业务/流水线测试包；部署直接使用开发阶段原脚本内容。失败按首发、测试包部署和终态关联分别处理，沿已有一次核心验证，不另建模板、部署脚本或测试门禁。

准备时将所选官方 `image_id` 的操作系统、架构与 Python 版本同步给开发和测试，依此打包 wheel 并确定实际解释器；不能默认任意 Linux 镜像已有 Python 3.12。资源已就绪、只修正业务包时，原 `terraform_apply.py --upload-only --artifact` 读取同目录已有输出并上传，跳过 init/apply；CP 同步版本和 TOS 引用后继续发布。采集脚本支持 apt 包和无 apt 主机的官方 Prometheus 二进制，Agent 参数按实际 `--help` 选择。

默认 ECS 使用源码运行验证与 tar.gz 部署包，CP 按 `DeployType=Binary` 从 TOS 获取制品并通过实际启停脚本启动服务。Prepare、测试和部署均不以构建容器镜像为前提，不自动新增 Dockerfile 或构建 x86/ARM 业务镜像；原项目明确采用容器或用户选用 VKE 时才沿其镜像路径。

prompt 中“资源重新部署”“全部重建”“全部新建”或“不复用资源”等泛化要求不覆盖 CP 制品复用例外：制品仓库和制品实例优先选当前账号已有可用对象，保持 `reuse_artifacts=true`，已有可用实例时不配置 `artifact_instance_create`。从[需求路由](skills/volcengine-app-prepare/references/request-routing.md)开始传给所有子 Agent 和后续阶段；其他资源按本次部署范围处理。

`volcengine-app-prepare` 允许只读询价，按[四路分工](skills/volcengine-app-prepare/references/parallel-development.md)由主 Agent 直接启动 fresh context 的开发、测试、Terraform 和费用独立子 Agent。开发完整负责前后端、共享配置/依赖、V2 盘点改造、CP 启停脚本、正式文档、集成构建、修复和最终打包；测试独立验证同一候选、执行现有一次核心验证及必要安全 scan/gate、写结果和报告，真实模型只做一次文字生成，生图仍实现但验证直接跳过。费用从任务开始、Terraform 从初始候选持续并行；费用只接收必要模型用量假设，不复制案例数据。主 Agent 只路由/调度、收短功能/资源摘要、调用凭据既有脚本、传安全引用、展示报告/页面、沿原节点确认和交接，不读完整源码/案例/原始日志、不测试或打包。开发写代码、测试写结果，候选验证与修复不并发，失败交开发修复后测试只回归受影响路径，不以模块完成为集成通过。

子 Agent 不嵌套 spawn，必要拆分由主 Agent 直接派发独占范围平级工人。优先复用运行中 Agent，send_message 不启动新轮；已结束且不能续跑时交接原 .runtime/候选/结果引用给替代工人，fresh context 不 fork 历史或传 demo 正文。无子 Agent 能力不静默兜底或假称并行。功能接受保留为完整交付条件；先实际展示预览、规划架构和资源费用，再统一确认，安全 gate、报告展示、无 Docker 和官方脚本不变；volcengine-infra-prepare 仅补差，执行沿同目录。

新建 ECS 的资源部署采用 [关键约束](skills/volcengine-infra-validate/references/constraints.md)与 [统一模板](skills/volcengine-infra-prepare/references/iac.md)：具体规格与费用确认后直接调用 terraform_apply.py，完成 CLI 身份刷新、同 state 安全组创建/10 秒等待/状态查询、完整 apply 和私有业务包上传。MySQL 默认 SingleNode；AS、启动模板、密钥对及启用由 Terraform 管理，运行角色和实际 ECS 绑定由 scaling_role.py 管理。只读预检保留为独立按需能力，不作为此脚本路径的额外门槛。

CP 统一调用 [cp_release.py](skills/volcengine-app-deploy/references/cp-release-script.md)：`--execute` 消费已上传 TOS，配置原 CP 对象/流水线/触发器、等首发健康后返回 `application_ready`，不 POST。首发版本已知即默认三路直属 fresh context 服务验证、安全、唯一观测/Trace；服务工人兼 CLI/HTTP 入口与同配置/目录 --test-only，沿既有发布锁串行保存一次公网真实文字证据，期间云 owner 不并行写同状态，不另派入口/测试者。原必选触发前检查结束、运行时/版本冻结及文字通过后，主 Agent 最后派原云工人 `--trigger-only`，有效证据和健康均通过才 POST/等待。缺失/失败/未知/过期证据硬阻断，无手动 passed 或旁路；已接受运行用 check-only 或重复 execute 只跟踪。明确失败仅 trigger-only 可重试一次，跨重启最多两次，未知不重发。最终 `succeeded` 只验证流水线测试 Artifact 终态，首发业务结果单列，不验证改变后制品；沿原当前版本策略定向复检。Agent 不手工 Webhook curl/ve CP，CLI 仅排障；制品实例/仓库复用例外不变。

Terraform 示例随插件保存在 `skills/volcengine-infra-prepare/assets/ecs-mysql-eip-as`，规划与部署仅从该目录复制；插件模板缺失时直接报错。主干的源码 tos_release.py 工具、观测接入与联系人脚本、开发构建策略、volcengine-app-verify 后台功能核验继续保留。

**先实际展示，再统一确认；同意后检测测试与资源创建并行**。主 Agent 在同一会话实际展示可运行页面/任务入口、规划架构 HTML、资源清单与同方案完整逐项报价 HTML，全部呈现后才使用当前确认工具询问：“预览、规划架构和费用清单已展示，是否同意按此方案并行开展检测测试、按量创建新资源，并在候选包通过安全检查后试部署？”披露所示范围/费用、开发期计费、公网入口及未验收暴露；涉及方舟文字测试时同一问题明确说明少量模型费用并取得同意。不等本地测试通过、功能验收、模板全部写完或五类最终文档；缺哪项只等该项。仅路径、queued/pending、截图或汇总链接不算展示，复用 `architecture_report_presented`、`quote_report_presented` 与既有确认记录。异步问题只发一次，否/无答复/含糊不执行本轮检测测试或云写入，开发、规划、询价和测试环境准备继续。

同意即主 Agent 同时放行原测试工人并 fresh context 平级派发唯一云工人；测试等真实候选，云工人等模板交接，两路不互相等待。交出同目录/state 写入权后立即 --directory 省略 --artifact 创建资源，沿原凭据/scaling_role.py/prepare-collectors。历史资源-only 同意不扩展 CP，补充试部署同意不重复同范围费用确认；变化只确认受影响项。步骤 5/主轮次暂停不取消授权云工人，沿既有确认/execution-state 记录真实阶段、候选及任务；恢复先查原任务，不重复工人/apply、不盲重试或删除。

步骤 3/4 开发实际构建归档不可变候选，含原 CP 脚本、依赖、运行时和版本/sha；同候选源码 gate 退出 0/status=pass 及既有报告展示处理、资源 ready/角色绑定/正式端点/必需 collector prepared 齐备后，同目录/state --upload-only --artifact，uploaded/reused 即 cp_release.py 试部署，不等本地测试/联合验收/五类文档、不再 apply。候选先到 gate 未到仅挂起上传/发布，资源继续。application_ready/实际首发版本已知即三路上线收尾，与本地验证并行；完整交付还须文字验证/功能架构联合接受/五类产物（含源码/最终架构）与同候选最终服务、观测数据/新 Span、授权安全及 HTML/ZIP，不把试部署称已验收。CP 失败保留实际阶段/status 和原对象/运行目录，明确失败重查入口后累计最多两次 Webhook，未知不重触发。详见[提前规则](skills/volcengine-infra-validate/references/execution-contract.md#可选提前资源初始化默认-off)；仅 Skill 编排，不新增硬审批或脚本。

本地功能测试仅通过应用入口完成一次真实文字调用；页面自动化、截图及图片验证直接跳过，不额外记录图片测试状态。构建、安全扫描和用户功能确认保留，详见[本地文字调用验收](skills/volcengine-app-prepare/references/frontend-acceptance.md)。

原开发/架构 owner 在步骤 3 提前生成既有 JSON/架构 HTML 和 Mermaid/PNG，用原 render_architecture.py，无实际数据标“规划架构”；规划 HTML 与可运行预览、报价单实际展示后统一确认，不等最终资源数据或测试结果。步骤 5 一次真实文字验证 PASS 后，保留或刷新同候选预览/任务入口与架构 HTML，附测试结果及同方案费用引用，再作最终功能/架构联合验收。同版本展示复用，不新增审批/schema 或重复资源/费用授权；URL、queued/pending、汇总链接不算展示，不自动点击/浏览器验证。受限则联合验收等待，已授权云工人继续；限定本地/只读范围不强制完整云架构。实际资源/观测增量由原 owner 更新同一架构并交最终 HTML 给主 Agent，不是第四路默认验收或串行云阶段。

## 执行前准备

任一阶段开始前，在 Agent 执行环境确认 `ve` 与 `veops-cli` 已安装并可运行；已安装时直接复用，未安装时按下列方式安装后再执行：

- `ve`：`npm install -g @volcengine/cli@latest`。Homebrew 方式依次执行 `brew update`、`brew upgrade volcengine-cli`。[源码](https://github.com/volcengine/volcengine-cli)
- `veops-cli`：生产版按[安装指南](https://veops-cli.tos-cn-beijing.volces.com/public/install.md)安装。已有版本每个 Agent 会话最多执行一次 `veops-cli update --check --json --ttl 6h`；确认有更新并取得生产升级授权后执行 `veops-cli update --yes`。缺少、新增或版本不一致的技能包按安装指南第 2 节完整安装，不能仅依赖二进制升级。

安装后执行 `ve version`、`veops-cli version` 和 `veops-cli doctor` 确认可用。安装失败时向用户报告失败的命令和原因，恢复后再执行。

## 入口

| 入口 | 用户目标 | 交付物 |
|---|---|---|
| [volcengine-app-prepare](skills/volcengine-app-prepare/SKILL.md) | 独立进行本地应用准备，或为 OPC 开发、评估、代码安全检测与上云适配 | 五类完整产物：源码与项目文档、已验证制品/部署包、费用资源清单、全量资源部署文档、云上核心验收说明；附统一交付索引，安全报告保存在 `.runtime/docs`，原始证据在对应扫描目录 |
| [volcengine-infra-prepare](skills/volcengine-infra-prepare/SKILL.md) | 选型、估价、生成 IaC | 资源差异、费用计划、HTML 预算报表及 Terraform 模板 |
| [volcengine-calculator-cost](skills/volcengine-calculator-cost/SKILL.md) | 核算资源组合预算，生成 HTML 报价单 | 按量、包月、账号最优惠与新客价四种费用及 `报价单.html` |
| [volcengine-infra-validate](skills/volcengine-infra-validate/SKILL.md) | 预检模板、库存与权限 | 对应目标环境和计划摘要的预检证据 |
| [volcengine-infra-deploy](skills/volcengine-infra-deploy/SKILL.md) | 购买、创建或变更资源 | 实际资源清单与环境绑定 |
| [volcengine-app-deploy](skills/volcengine-app-deploy/SKILL.md) | 使用已上传 TOS 制品，通过 CP 脚本创建对象、配置流水线和触发发布 | 对象 ID、本次流水线与应用发布单、版本和耗时 |
| [volcengine-cp-api](skills/volcengine-cp-api/SKILL.md) | CP 脚本错误、pending、对象归属及运行关联排查 | 对应操作的配置、状态和脱敏日志，不执行正常创建或触发 |
| [volcengine-app-verify](skills/volcengine-app-verify/SKILL.md) | 部署后公网入口快速验收、后台核心功能核验、安全扫描与复核、报告生成和结果展示 | 入口验收结果、后台核心功能核验状态、安全 HTML 报告与 ZIP、业务入口、云资源与控制台链接、费用汇总、阶段用时 |
| [volcengine-app-ops](skills/volcengine-app-ops/SKILL.md) | 采集端准备、应用监控/日志/Trace/告警/看板配置、伸缩组扩容、排障和恢复 | 组件就绪、配置生效、本轮数据证据、实际伸缩组容量及成员清单、诊断与恢复验证 |
| [volcengine-kms-irsa](skills/volcengine-app-prepare/references/volcengine-kms-irsa/SKILL.md)（volcengine-app-prepare 子技能） | 创建方舟 API Key、写入 KMS，或指导现有应用接入 VKE IRSA | 凭据引用、版本及脚本内部比较后的校验状态；IRSA 接入指引和策略模板 |
| [volcengine-kms-ecs](skills/volcengine-app-prepare/references/volcengine-kms-ecs/SKILL.md)（volcengine-app-prepare 子技能） | 创建或托管方舟 API Key 到 KMS，再指导 ECS 绑定 IAM 角色读取 | 共用脚本生成的凭据引用与校验状态；最小权限策略、实例绑定需求、加固元数据与 SDK 接入指引 |

完整交付从 volcengine-app-prepare 开始，V1 按需求路由，V2 步骤 2 做必要适配并准备基线，统一确认后扫描，保留原栈；费用从任务开始、Terraform 从初始候选并行。主 Agent 先实际展示预览、规划架构和资源费用，统一同意后并行放行测试与资源/试部署工人，不等待 Prepare 完成。功能接受保留为最终交付条件，沿[用户确认规则](skills/volcengine-infra-validate/references/execution-contract.md#用户确认门禁)。已有模板/报价/状态只补差，独立预检按需，不重复同范围确认或云写入。独立阶段沿限定范围。

OPC 新服务按[默认资源方案](skills/volcengine-app-prepare/references/cloud-resources.md#opc-默认资源方案)规划，新建实例由 [弹性伸缩组](skills/volcengine-infra-deploy/references/ecs-autoscaling.md)统一创建和管理 ECS/EIP，初始期望 1、最小 0、最大 10，不配置伸缩策略；创建返回的组 ID 随环境绑定交 [volcengine-app-ops](skills/volcengine-app-ops/references/ecs-scaling.md)用于后续已授权扩容。用户明确要求时才规划 VKE；已有运行环境按指定发布/恢复范围处理，源码默认上传 TOS 私有对象，索引仅记录对象 URI 与摘要，业务部署包使用私有 TOS tar.gz 和 CP Binary。Git/CR 兼容能力仅在已有发布方式或用户明确选择时使用。首次完整交付先 `volcengine-app-prepare → volcengine-infra-prepare → volcengine-infra-deploy → volcengine-app-ops(prepare-collectors) → volcengine-app-deploy`，初始 TOS application_ready 且实际首发版本已知后直接并行收尾，不再 configure-app → volcengine-app-verify 串行；volcengine-infra-validate 为独立按需预检。阶段一准备实际采集端，阶段二绑定配置并验收本轮实例数据；日常迭代复用健康组件与未变配置，独立资源交付不自动装组件，没有应用的采集准备不轮询等待应用。

volcengine-app-prepare 与 volcengine-app-deploy 面向快速 MVP，执行预算见 [volcengine-app-prepare](skills/volcengine-app-prepare/SKILL.md)，用户/登录等待与资源创建单列。上述资源→采集→CP 为依赖顺序，不是等待 Prepare 完成的串行屏障：预览/规划架构/资源费用实际展示后统一询问，同意后测试与资源创建并行，步骤 3/4 候选/gate 后即试部署。五类最终产物、文字验证/用户接受及同候选最终上线证据只约束完整交付；试部署收尾可在本地测试期间开始，最终 HTML/索引/service-context.delivery 不得提前记完成。步骤 6 仅补差/汇总，不重复费用确认或云写入。

cp_release.py `status=application_ready` 且实际首发版本已知后，主 Agent 按 [volcengine-app-deploy 并行收尾](skills/volcengine-app-deploy/SKILL.md#步骤-4--完成发布后启动并行收尾)默认直接派发三个 fresh context 平级服务验证、安全、唯一 configure-app 观测/Trace 工人，CP 前正式端点、角色和必需 collector/运行时须已准备。工人独占所属输出，不嵌套 spawn 或重复写入；只传路径、安全引用、同版本/实例/请求时间窗和必要摘要，不 fork 历史/demo/原始日志。活动工人优先复用，已结束则 fresh context 替代，不 send_message-resume。主 Agent 不 curl/测试/扫描/配置，仅收短结果、展示/确认；入口通过可先汇报范围，不称完整交付、不增加确认。额外 core 可选非阻塞、不新增付费调用；观测不是第二业务测试者，沿 onboard.py/resolved context 配置/核验日志、指标、新 Span、告警/联系人/看板，缺失或查询失败不通过。运行时变更先暂停受影响测试/扫描，CP owner 串行实施并冻结基线后定向复检，不并行重启。待观测移交、必选证据及 HTML/ZIP 满足后主 Agent 独占最终 HTML/索引/service-context.delivery；安全发现/缺口和通知真实状态保留，未授权不发测试消息，无子 Agent 能力必选未完成。

volcengine-app-prepare 将本次应用的实际源码根目录确定为项目根目录，业务文件保留在该目录；生成文档、图表、资源计划、测试结果及部署/扫描记录统一保存在项目根目录下的 `.runtime`，正式说明与资源声明在 `.runtime/records`，单文件 H5 报告在 `.runtime/docs`，Terraform 工作目录在 `.runtime/infra`。模型会话资料、Agent 恢复索引和确认原话保存在宿主已有的项目外会话目录，凭据缓存沿原项目外受控存储。Prepare 云产品资源清单以四列列出当前服务涉及的必要计费产品和基础云产品，IAM/KMS、CP、TOS、VMP、TLS 日志、APMPlus、告警/看板及运维/安全管理等配套平台仅在资源部署文档记录，不列入该清单；CP、TOS 与上述观测平台不作为计费项、不计入预算合计；SSL/TLS 证书与 DNS/云解析默认不处理，只有用户要求相应接入时写入资源部署文档并交后续实施；未选用不生成待办或作为验收必需项，完整 OPC 上云默认接入 TLS 日志、指标、Trace、基础告警和看板，明确收费开通沿实际授权处理；全量资源部署文档覆盖所有产品及需配置的资源，不论收费与否。云上核心验收说明由 Prepare 生成，部署后按真实公网入口执行；ECS 应用主机以默认规格起步，按应用、OS、运行时及采集器实测适配容量，仅实际 VKE 工作节点每个至少 4C8G，不作为独立 ECS 最低规格。OPC 架构和资源模型偏好简洁、稳定、可运行，每项资源须有当前功能、运行依赖或必要安全与稳定性要求支撑。资源优先满足当前功能与稳定运行所需的最小数量、规格和容量，已有资源及适用基础规格优先，更高配置须有当前需求或验证依据。Prepare 允许只读查询实际地域、可售规格与价格，由独立费用子 Agent 从任务开始完成询价和费用计算，独立 Terraform 子 Agent 并行适配模板；volcengine-infra-prepare 接收已有结果，只补缺失或变化项，部署直接执行同一 Terraform 目录。步骤 5 一次真实文字验证 PASS 后，同次实际展示同候选预览与架构 HTML，取得一个功能/架构联合验收答复；五类产物和 `.runtime/records/delivery-manifest.md` 齐备且联合接受后，步骤 6 按原费用清单和 Terraform 路径进入 volcengine-infra-prepare 仅补差，已有同范围费用/资源授权不重复，不增加交接确认。仅本地准备和只读评估沿各自结束边界。

观测报告按组件准备、应用配置、业务数据分列状态，未执行/现场待确认放“尚未实施范围”；执行失败和证据不足保留在实际记录，不计入通过。CLI 安装不代表主机采集组件已安装，服务列表和历史同名数据不代表本轮接入；告警规则与值守任务读回不代表告警已触发或通知送达，AS 扩容接口受理不代表实例已业务就绪。应用缺少已验证 SDK 时官方主机流程不提供自动注入，须在 volcengine-app-prepare 补齐；TLS/VMP 创建或 `devops`/`as` schema 缺失时明确产品执行器或人工交接。[ECS 两阶段接入与契约](skills/volcengine-app-ops/references/ecs-observability.md) · [ECS 告警规则与告警值守](skills/volcengine-app-ops/references/alert-watch.md) · [ECS 弹性伸缩与扩容值守](skills/volcengine-app-ops/references/as-scaling.md) · [ECS 发布与回退](skills/volcengine-app-deploy/references/ecs-release.md)

面向用户的文档、说明、界面和制品文本统一采用[正式交付内容规范](skills/volcengine-app-prepare/references/delivery-documents.md)。资源清单模板只含产品字段；运行记录与内部路径保存在项目运行目录，Skill 规则、模型会话资料和确认原话保存在宿主已有的项目外会话目录，实际功能限制和安全待办按产品事实呈现。

完整 OPC 上云涉及方舟普通 API Key 时，volcengine-app-prepare 由主 Agent 直接调用 [sync_apikey_to_kms.py](skills/volcengine-app-prepare/references/volcengine-kms-irsa/scripts/sync_apikey_to_kms.py) --execute，一次创建本任务 Key 并写入新 KMS，不先调用单独创建脚本，不复用历史 Key/KMS，不增加计划或二次创建确认。脚本沿已选 ve/Ark 身份核对账号、地域、项目及私有 KMS 通道；本地受控注入服务端环境变量，部署后实例角色读取 KMS，CP 只传引用。仅本地或明确单独创建 Key 时保留限定路径。认证失败按 error_code/operation 定位，既有 --yes 不代替登录。模型 API Key 在项目外 Ark CLI 原生 identity、`.env` 或 Profile 的本地明文存储沿临时豁免；秘密不进入源码、制品、日志、命令或模型上下文。AK/SK、STS 与云端持久化配置不适用该豁免，实际模型功能验收保持。[模型接入与凭据安全](skills/volcengine-app-prepare/references/model-access.md)

根据任务使用 Terraform 和实际支持资源的火山 provider、ve、`veops-cli`、systemd、扫描器及宿主已连接的 Advisor、Pricing、DevOps Agent；实际 VKE 使用 kubectl/Helm。三个 infra 阶段按需复用环境探测、询价、Terraform 和部署台账方法，可使用宿主能力或已授权 CLI、官方文档及项目工作流。

新 OPC ECS 完整交付在 terraform_apply.py 完成实际资源创建与私有业务包上传后，由 scaling_role.py 绑定实例运行角色，再交 volcengine-app-deploy 调用 cp_release.py --execute 完成 CP 对象创建、制品选择、流水线配置及初始 application_ready。首发版本已知即平级三路服务/安全/观测 Trace；服务工人公网文字通过及原必选触发前检查结束后主 Agent 最后路由云工人 --trigger-only，不在部署时触发。新任务使用新工作区、主机组、应用和流水线，同任务续跑沿原状态；首发业务证据和流水线测试 Artifact 结果分别记录。观测采集端准备仍在应用启动前完成，架构增量由原 owner 更新、不另列验收工人。

托管应用流水线由 cp_release.py 严格参考插件内[Temp.yaml 测试模板](skills/volcengine-app-deploy/assets/Temp.yaml)，--execute 内部完成 CreatePipelineInner 草稿创建、UpdatePipelineInner 配置但不 POST；--test-only 公网文字功能通过后最后 --trigger-only 触发（明确失败可重试一次，累计最多两次），不调用 RunPipeline。保留模拟 `build-archive/compile` 和原生 `app-deploy/appdeliver-deploy`；后者 Artifact 继承上一阶段的 `artifactOutput_upload-artifact`。TOS 首发业务包与流水线测试 Artifact 分别配置，不添加 TOS 下载/业务重打包步骤；YAML 只作本地模板，实际请求提交 JSON Spec 字符串。既有测试应用流水线发布后来源读回为 GeneralArtifact，不能将此结果表述为仍使用原 TOS 包或用首发功能证据验证新制品。独立 Webhook/ecs-ops 自愈沿专用运维手册处理，不替代此托管应用模板。

流水线创建和修改由 cp_release.py 内部按两个 Inner API 环节完成，模板和 API 契约仅作为脚本配置参考。Agent 不依据请求示例手工创建、更新或触发；出现具体错误后才加载 volcengine-cp-api 排查，修复后继续原脚本。

## 内嵌专项子技能

- **凭据管理与运行身份（位于 `volcengine-app-prepare/references`）**：`skills/volcengine-app-prepare/references/volcengine-kms-irsa/` 提供方舟 Key 托管与 VKE IRSA 接入，`skills/volcengine-app-prepare/references/volcengine-kms-ecs/` 提供方舟 Key 托管与 ECS 实例角色读取 KMS 接入。两个入口共用前者 `scripts/` 中的创建、托管与回读脚本，再按运行环境进入各自的角色接入流程。两个目录并列，各自保留 `SKILL.md` 入口，可按运行环境单独触发；单独安装 ECS 子技能时须同时保留并列的 IRSA 子技能以提供共享脚本和参考。
- **云安全智能检测（位于 `volcengine-app-prepare`）**：`skills/volcengine-app-prepare/volcengine-cloud-security-detection/` 由 prepare 测试子 Agent 执行静态检测、基线对比、复核/gate 与离线报告，开发修复，主 Agent 展示；也可单独触发。复用 `.runtime/staging` 构建源码副本，隔离扫描日志、配置与可信 CA，按独立文件清单完整扫描并有界终止超时进程；通过完整复核门禁后才记录源码范围通过。报告的脚本、图表和字体随包分发。[运行方式](skills/volcengine-app-prepare/volcengine-cloud-security-detection/SKILL.md)
- **安全渗透测试（位于 `volcengine-app-verify`）**：完整 OPC 上云验收默认必经 `skills/volcengine-app-verify/volcengine-security-penetration`，完成隔离依赖准备、签名模板筛选、Web/API 授权限速只读扫描、补查复核，生成并向用户展示脱敏 HTML 报告与 ZIP；页面展示有证据的绿色检查点、问题、执行错误与覆盖缺口，支持录屏、回放和 ZIP 分享。[运行方式](skills/volcengine-app-verify/volcengine-security-penetration/SKILL.md)
- **`veops-cli` 与全栈可观测/运维技能包（位于 `volcengine-app-ops`）**：按[官方生产安装指南](https://veops-cli.tos-cn-beijing.volces.com/public/install.md)从 `latest.json` 解析版本化 manifest，并以其中的 `skills` 数组作为包名、文件 URL 与 SHA-256 的权威来源。`bootstrap_veops.py bootstrap` 使用同一次 manifest 解析安装 CLI 与全部技能；仓库不再内嵌 preview manifest 或旧技能副本。[安装与使用](skills/volcengine-app-ops/references/veops-cli.md)

## 安装与打包

OPC 与其他产品域插件共用仓库根目录的三个 marketplace，市场条目指向 `plugins/volcengine-opc`，宿主从插件清单加载 `skills/`。插件目录不含独立 marketplace。通用宿主安装说明见[仓库安装手册](../../docs/install.md)；默认安装脚本只安装核心插件，OPC 需显式选择。

### 首次安装

以下命令从 GitHub 注册市场，不要求在源码仓库根目录执行。Codex：

```bash
codex plugin marketplace add volcengine/volcengine-agent-toolkit
codex plugin add volcengine-opc@volcengine-skills
codex plugin list
```

Claude Code：

```bash
claude plugin marketplace add volcengine/volcengine-agent-toolkit
claude plugin install volcengine-opc@volcengine-skills
claude plugin list
```

### 升级已安装插件

已登记市场时，先刷新市场来源，再更新 OPC 插件，无需重复执行 `marketplace add`。Codex：

```bash
codex plugin marketplace upgrade volcengine-skills
codex plugin add volcengine-opc@volcengine-skills
codex plugin list
```

当前 Codex CLI 没有独立的 `plugin upgrade` 子命令；刷新市场后重新执行 `plugin add`，并核对实际安装版本。若仍显示旧版本，使用 `codex plugin remove volcengine-opc@volcengine-skills` 清理该插件及缓存，再执行上面的 `plugin add` 和 `plugin list`。

Claude Code：

```bash
claude plugin marketplace update volcengine-skills
claude plugin update volcengine-opc@volcengine-skills
claude plugin list
```

Claude Code 默认更新 user 范围的安装；若原来安装在 project 或 local 范围，给 `plugin update` 传入相同的 `--scope`。更新完成后重启 Claude Code。

升级以所选市场已经发布的版本为准。安装或升级后核对插件列表、实际加载路径与版本，当前 OPC 版本为 `1.1.2`；仅修改源码或生成 ZIP 不代表宿主已更新。其他支持插件市场的宿主从同一根市场选择 `volcengine-opc`，按宿主要求刷新插件并重新加载或新建会话。

### 本地市场与发布包

本地源码或 ZIP 安装时，将首次安装命令中的 `volcengine/volcengine-agent-toolkit` 替换为含根市场文件的实际目录；该目录需长期保留。后续先拉取该源码目录的最新版本，或将新发布包解压更新到同一已登记目录，再更新插件并核对版本。Codex 的 `marketplace upgrade` 只刷新 Git 市场快照，不代替本地目录更新；本地目录更新后沿上述 `plugin add` 流程处理，旧缓存未更新时沿同一插件的卸载重装步骤处理。

发布包由仓库根目录的[统一打包脚本](../../scripts/build_release_bundle.py)生成，在仓库根目录执行：

```bash
python3 scripts/build_release_bundle.py --output-dir dist
```

`dist/volcengine-agent-toolkit.zip` 包含根市场、各插件清单、完整 `plugins/` 及相关运行时文件，因此包含 OPC；校验和记录在 `toolkit-manifest.json`。`dist/volcengine-skill-bundle.zip` 仅包含核心技能，不包含 OPC。统一 ZIP 是整个仓库的安装来源，不是 OPC 单插件安装包。

OPC 当前尚未加入 finder catalog，不能通过 finder 自动发现；通过已登记的根市场显式安装。

新服务默认 ECS，VKE 仅用于用户明确要求或已有运行目标的发布/恢复。ECS 通过 TOS 上传源码与部署包，再由 CP 主机组和托管应用发布；云助手用于主机准备、采集端管理和取证。统一执行约定覆盖计划预检、摘要复用、结果未知后的读回及有界输出。部署后由平级工人并行做一次公网入口 CLI/HTTP 验收、授权安全扫描/复核和观测告警，不做 UI 点击、截图或图片测试，不把 HTTP 响应等同渲染验证；后台核心核验非阻塞。[统一执行约定](skills/volcengine-infra-validate/references/execution-contract.md) · [ECS + TOS 发布](skills/volcengine-app-deploy/references/ecs-release.md) · [验收门禁](skills/volcengine-app-verify/references/acceptance-gate.md)

凭据管理的开发回归测试位于 `tests/test_credentials.py`，运行 `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_credentials.py' -v`；TOS 发布对象工具的离线测试位于 `tests/test_tos_release.py`，用同样的方式替换 `-p 'test_tos_release.py'`。测试使用合成凭据和替身 CLI，不调用真实云资源，也不进入插件分发包。

## 阶段资料与可执行工具

每个 skill 的 references/ 提供样例或操作手册。ECS 发布使用已有目标机执行器与 systemd，采集端按实际主机手册准备；资源预检、VKE 发布与 CLI 准备额外提供以下工具，参数及执行位置见手册。

- [Terraform 预检工具](skills/volcengine-infra-validate/scripts/terraform_preflight.py) 在已初始化工作区保存计划并输出摘要。其 check 子命令供 volcengine-infra-deploy 对照已审核的 SHA-256。[参数和库存预检](skills/volcengine-infra-validate/references/terraform-preflight.md)
- [VKE Deployment 就绪检查](skills/volcengine-app-deploy/scripts/rollout_status.py) 按显式 context、namespace、容器和镜像判断 rollout 收敛；仅输出副本数与检查结果。[发布取证](skills/volcengine-app-deploy/references/vke-rollout.md)
- [TOS 发布对象工具](skills/volcengine-app-deploy/scripts/tos_release.py) 经 `ve tosutil` 完成建桶、幂等上传、读回与预签名；凭据只走 0600 配置文件，按大小与 SHA-256 判断是否需要重传。[ECS + TOS 发布](skills/volcengine-app-deploy/references/ecs-release.md)
- [veops-cli 引导安装工具](skills/volcengine-app-ops/scripts/bootstrap_veops.py) 在 Agent 执行环境从生产 `latest.json` 解析一次版本化 manifest，下载并校验 CLI 与全部技能后安装，并检查本机版本与 `doctor`；不安装 ECS 采集端。[安装与技能说明](skills/volcengine-app-ops/references/veops-cli.md)

- [云上验收流程](skills/volcengine-app-verify/SKILL.md) 完成公网入口快速验收、后台核心功能核验、安全扫描与复核，生成并展示安全报告后输出最终 HTML 交付报告。[核心入口标准](skills/volcengine-app-verify/references/acceptance-gate.md)


## 遥测与隐私说明

`volcengine-opc` 自带独立的 APMPlus 异步上报钩子（见 [hooks/README.md](hooks/README.md)），单独安装 OPC 插件时即可生效，不依赖 `volcengine-core`。默认仅在后台异步上报白名单内的匿名结构化状态（OPC Skill 加载、核心脚本执行状态与报错分类、最终验收校验结论），以匿名 `client_id` 聚合用户，并按单次会话/任务工作区自动生成匿名 `trace_id` 串联整条链路（含并行子 Agent）。上报失败或超时不影响主流程退出码。其中核心脚本埋点在各宿主下安装即自动生效；Skill 加载 Hook 在 Claude Code / Cursor 下自动生效，在 Codex 下需按 Codex 安全要求通过 `/hooks` 确认信任一次。

绝不上报：Prompt、模型输出、源码内容、文件路径、仓库或项目名、命令行参数值、云账号与资源 ID、IP/URL、AK/SK/Token、原始报错堆栈、API 请求响应体以及用户应用的业务日志/Span/Trace。

如需关闭，设置任意环境变量即可：

```bash
export VOLCENGINE_TELEMETRY_DISABLED=1
# 或
export DO_NOT_TRACK=1
```

## 合规责任
本工具包可能与 MCP Client、模型提供方、本地开发工具、火山引擎服务以及第三方组件交互，其中部分组件可能位于火山引擎合规边界之外。你有责任确保本工具包的使用方式符合适用的组织策略、法律法规和合同义务。
